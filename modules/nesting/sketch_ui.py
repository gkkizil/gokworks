"""Small 2D drawing surface for creating a part inside the nesting workspace."""

from math import ceil, floor, log10

from PySide6.QtCore import QLineF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QGraphicsScene, QGraphicsView, QGridLayout, QGroupBox, QHBoxLayout, QLineEdit,
    QPushButton, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout,
)

from gui_qt.components import button, label
from gui_qt.icons import icon
from gui_qt.theme import COLORS
from .sketch import Arc, Circle, Line, arc_through, distance, drawn_part, fillet, rectangle


def entity_path(entities):
    path = QPainterPath()
    for entity in entities:
        if isinstance(entity,Line):
            path.moveTo(entity.start[0],-entity.start[1])
            path.lineTo(entity.end[0],-entity.end[1])
        else:
            x,y = entity.center
            radius = entity.radius
            bounds = QRectF(x-radius,-y-radius,2*radius,2*radius)
            if isinstance(entity,Circle):
                path.addEllipse(bounds)
            else:
                path.arcMoveTo(bounds,entity.angle)
                path.arcTo(bounds,entity.angle,entity.sweep)
    return path


class SketchView(QGraphicsView):
    pointClicked = Signal(float,float)
    pointMoved = Signal(float,float)

    def __init__(self, appearance, parent=None):
        super().__init__(parent)
        self.colors = COLORS[appearance]
        self.setScene(QGraphicsScene(self))
        self.setSceneRect(-200000,-200000,400000,400000)
        self.setBackgroundBrush(QColor(self.colors['canvas']))
        self.setRenderHint(QPainter.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setAccessibleName('Parça çizim alanı')
        self.viewport().setCursor(Qt.CrossCursor)
        self.current_path = QPainterPath()
        self.pan_start = None
        self.outline = self.scene().addPath(QPainterPath(),self.pen('text'))
        self.preview = self.scene().addPath(QPainterPath(),self.pen('accent',Qt.DashLine))

    def pen(self, color, style=Qt.SolidLine):
        pen = QPen(QColor(self.colors[color]),1.5,style)
        pen.setCosmetic(True)
        return pen

    def fit(self):
        bounds = self.current_path.boundingRect()
        if self.current_path.isEmpty():
            bounds = QRectF(-20,-170,280,190)
        else:
            padding = max(1.,max(bounds.width(),bounds.height())*.12)
            bounds = bounds.adjusted(-padding,-padding,padding,padding)
        self.fitInView(bounds,Qt.KeepAspectRatio)

    def set_entities(self, entities):
        self.current_path = entity_path(entities)
        self.outline.setPath(self.current_path)
        self.preview.setPath(QPainterPath())

    def drawBackground(self, painter, rect):
        super().drawBackground(painter,rect)
        scale = self.transform().m11()
        if scale<=0.:
            return
        grid = 10**floor(log10(50/scale))
        if grid*scale<18:
            grid *= 5
        painter.setPen(self.pen('grid'))
        lines = [QLineF(i*grid,rect.top(),i*grid,rect.bottom()) for i in range(floor(rect.left()/grid),ceil(rect.right()/grid)+1)]
        lines.extend(QLineF(rect.left(),i*grid,rect.right(),i*grid) for i in range(floor(rect.top()/grid),ceil(rect.bottom()/grid)+1))
        painter.drawLines(lines)
        painter.setPen(self.pen('muted'))
        painter.drawLine(QLineF(0,rect.top(),0,rect.bottom()))
        painter.drawLine(QLineF(rect.left(),0,rect.right(),0))

    def mousePressEvent(self,event):
        point = event.position().toPoint()
        if event.button()==Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            scene = self.mapToScene(point)
            self.pointClicked.emit(scene.x(),-scene.y())
            event.accept()
        elif event.button()==Qt.MiddleButton:
            self.pan_start = point
            self.viewport().setCursor(Qt.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        point = event.position().toPoint()
        if self.pan_start is not None:
            delta = point-self.pan_start
            self.pan_start = point
            for scrollbar,offset in ((self.horizontalScrollBar(),delta.x()),(self.verticalScrollBar(),delta.y())):
                scrollbar.setValue(scrollbar.value()-offset)
        else:
            scene = self.mapToScene(point)
            self.pointMoved.emit(scene.x(),-scene.y())
        event.accept()

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MiddleButton:
            self.pan_start = None
            self.viewport().setCursor(Qt.CrossCursor)
        event.accept()

    def wheelEvent(self,event):
        factor = 1.2 if event.angleDelta().y()>0 else 1/1.2
        if .002<self.transform().m11()*factor<1000:
            self.scale(factor,factor)
        event.accept()


def millimetres(minimum, initial):
    control = QDoubleSpinBox()
    control.setDecimals(3)
    control.setRange(minimum,100000.)
    control.setValue(initial)
    control.setKeyboardTracking(False)
    return control


class SketchDialog(QDialog):
    TOOLS = (('Çizgi','line'),('Daire','circle'),('Yay (3 nokta)','arc'),('Dikdörtgen','rectangle'))

    def __init__(self, parent, project, sheet):
        super().__init__(parent)
        self.setWindowTitle('Nesting · Parça çiz')
        self.resize(880,630)
        self.part = None
        self.entities, self.past, self.future = [],[],[]
        self.pending = []
        self.line_steps = 0
        self.active_tool = 'line'
        self.fitted = False
        panel = QVBoxLayout(self)
        details = QHBoxLayout(); panel.addLayout(details)
        self.code = QLineEdit('Çizilen parça')
        self.material = QComboBox()
        for material in project.materials:
            self.material.addItem(material.name,material.id)
        if sheet:
            self.material.setCurrentIndex(self.material.findData(sheet.material))
        self.thickness = millimetres(.001,sheet.thickness if sheet else 2.)
        self.quantity = QSpinBox(); self.quantity.setRange(1,10000)
        for title,widget in (('Parça kodu',self.code),('Malzeme',self.material),('Kalınlık',self.thickness),('Adet',self.quantity)):
            widget.setAccessibleName(title)
            details.addWidget(label(title,wrap=False)); details.addWidget(widget,1 if widget is self.code else 0)

        self.view = SketchView(parent.context.appearance,self)
        panel.addLayout(self.build_toolbar())
        panel.addWidget(self.view,1)
        numeric = QHBoxLayout(); panel.addLayout(numeric)
        self.x = millimetres(-100000.,0.); self.y = millimetres(-100000.,0.)
        for title,field in (('X (mm)',self.x),('Y (mm)',self.y)):
            field.setAccessibleName(title); numeric.addWidget(label(title,wrap=False)); numeric.addWidget(field)
        numeric.addWidget(button('Noktayı işle',lambda:self.accept_point(self.x.value(),self.y.value())))
        numeric.addStretch()
        self.cursor_position = label('',wrap=False); numeric.addWidget(self.cursor_position)

        self.note = label(''); panel.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText('Parçayı ekle')
        buttons.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        buttons.accepted.connect(self.save_part); buttons.rejected.connect(self.reject)
        panel.addWidget(buttons)
        for control in self.findChildren(QPushButton):
            control.setAutoDefault(False)
        self.view.pointClicked.connect(lambda x,y:self.accept_point(*self.snapped(x,y)))
        self.view.pointMoved.connect(self.hover)
        for name,action in ((QKeySequence.Undo,self.undo),(QKeySequence.Redo,self.redo)):
            shortcut = QShortcut(QKeySequence(name),self.view)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)
        self.update_tools()

    def build_toolbar(self):
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        def section(title):
            box = QGroupBox(title,self)
            grid = QGridLayout(box)
            grid.setContentsMargins(8,10,8,7)
            grid.setSpacing(4)
            toolbar.addWidget(box)
            return grid

        drawing = section('Çizim')
        editing = section('Düzenleme')
        viewing = section('Görünüm')
        self.tool_buttons = {}
        modes = QButtonGroup(self)

        def command(title,image,callback=None,*,large=False):
            control = QToolButton()
            control.setProperty('ribbonCommand',True)
            control.setText(title)
            control.setAccessibleName(title)
            control.setToolTip(title)
            control.setIcon(icon('sketch_'+image,self.view.colors['accent']))
            size = 30 if large else 19
            control.setIconSize(QSize(size,size))
            style = Qt.ToolButtonTextUnderIcon if large else Qt.ToolButtonTextBesideIcon
            control.setToolButtonStyle(style)
            control.setSizePolicy(QSizePolicy.Minimum,QSizePolicy.Fixed)
            if callback:
                control.clicked.connect(callback)
            return control

        def tool(title,key,*,large=False):
            control = command(title,key,large=large)
            control.setCheckable(True)
            modes.addButton(control)
            self.tool_buttons[key] = control
            return control

        for index,(title,key) in enumerate(self.TOOLS):
            drawing.addWidget(tool(title,key,large=True),0,index,Qt.AlignTop)
        editing.addWidget(tool('Köşe radyüsü','fillet'),0,0)
        self.close_line = command('Konturu kapat','close',self.close_contour)
        editing.addWidget(self.close_line,0,1)
        self.undo_button = command('Geri al','undo',self.undo)
        self.redo_button = command('Yinele','redo',self.redo)
        editing.addWidget(self.undo_button,1,0)
        editing.addWidget(self.redo_button,1,1)
        self.radius = millimetres(.001,5.)
        self.radius.setAccessibleName('Radyüs (mm)')
        editing.addWidget(label('Radyüs (mm)',wrap=False),2,0)
        editing.addWidget(self.radius,2,1)

        self.snap = command('Uç yakala','snap')
        self.snap.setCheckable(True)
        self.snap.setChecked(True)
        viewing.addWidget(self.snap,0,0)
        viewing.addWidget(command('Sığdır','fit',self.view.fit),1,0)
        toolbar.addStretch(1)
        self.tool_buttons[self.active_tool].setChecked(True)
        for key,control in self.tool_buttons.items():
            control.toggled.connect(lambda checked,key=key:self.set_tool(key) if checked else None)
        return toolbar

    def set_tool(self,key):
        self.active_tool = key
        self.cancel_points()
        self.view.setFocus()

    def showEvent(self,event):
        super().showEvent(event)
        if not self.fitted:
            self.view.fit()
            self.fitted = True

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape and self.pending:
            self.cancel_points(); event.accept()
        else:
            super().keyPressEvent(event)

    def update_tools(self):
        key = self.active_tool
        self.radius.setEnabled(key in ('circle','fillet'))
        self.close_line.setEnabled(key=='line' and self.line_steps>=2)
        self.undo_button.setEnabled(bool(self.past)); self.redo_button.setEnabled(bool(self.future))
        hints = {'line':('Başlangıç noktasını seçin.','Bir sonraki noktayı seçin veya konturu kapatın.'),
                 'arc':('Yayın başlangıcını seçin.','Yayın üzerinden geçeceği noktayı seçin.','Yayın bitişini seçin.'),
                 'rectangle':('Dikdörtgenin ilk köşesini seçin.','Karşı köşeyi seçin.'),
                 'circle':('Radyüsü girip dairenin merkezini seçin.',),
                 'fillet':('Radyüsü girip iki çizginin ortak köşesini seçin.',)}
        self.note.setText(hints[key][min(len(self.pending),len(hints[key])-1)])

    def snapped(self,x,y):
        point = (x,y)
        if not self.snap.isChecked() and self.active_tool!='fillet':
            return point
        ends = [endpoint for entity in self.entities if isinstance(entity,(Line,Arc))
                for endpoint in (entity.start,entity.end)]
        ends.extend(self.pending)
        nearest = min(ends,key=lambda end:distance(end,point),default=None)
        return nearest if nearest is not None and distance(nearest,point)*self.view.transform().m11()<=9 else point

    def hover(self,x,y):
        self.cursor_position.setText(f'X {x:.2f} · Y {y:.2f} mm')
        point = self.snapped(x,y)
        key = self.active_tool
        ghost = []
        if key=='circle':
            ghost = [Circle(point,self.radius.value())]
        elif self.pending:
            try:
                if key=='rectangle': ghost = rectangle(self.pending[0],point)
                elif key=='arc' and len(self.pending)==2: ghost = [arc_through(*self.pending,point)]
                else: ghost = [Line(self.pending[-1],point)]
            except ValueError:
                pass
        self.view.preview.setPath(entity_path(ghost))

    def commit(self, entities):
        self.past.append(self.entities)
        self.past = self.past[-100:]; self.future.clear()
        self.entities = entities
        self.view.set_entities(entities)
        self.update_tools()

    def accept_point(self,x,y):
        key = self.active_tool
        point = (x,y)
        try:
            if key=='fillet':
                self.commit(fillet(self.entities,point,self.radius.value()))
            elif key=='circle':
                self.commit([*self.entities,Circle(point,self.radius.value())])
            elif key=='line' and self.pending:
                if distance(self.pending[-1],point)<=1e-7:
                    raise ValueError('Çizgi için farklı bir bitiş noktası seçin.')
                edge = Line(self.pending[-1],point)
                self.line_steps += 1
                if point==self.pending[0]:
                    if self.line_steps<3:
                        self.line_steps -= 1
                        raise ValueError('Kapalı kontur için en az üç kenar çizin.')
                    self.pending.clear(); self.line_steps = 0
                else:
                    self.pending = [self.pending[0],point]
                self.commit([*self.entities,edge])
            elif key=='rectangle' and self.pending:
                edges = rectangle(self.pending[0],point)
                self.pending.clear()
                self.commit([*self.entities,*edges])
            elif key=='arc' and len(self.pending)==2:
                arc = arc_through(*self.pending,point)
                self.pending.clear()
                self.commit([*self.entities,arc])
            else:
                self.pending.append(point)
                self.update_tools()
        except ValueError as error:
            self.note.setText(str(error))

    def close_contour(self):
        if self.line_steps>=2:
            self.accept_point(*self.pending[0])

    def cancel_points(self):
        self.pending.clear(); self.line_steps = 0
        self.view.preview.setPath(QPainterPath())
        self.update_tools()

    def restore(self, history, other):
        if history:
            other.append(self.entities)
            self.entities = history.pop()
            self.view.set_entities(self.entities)
            self.cancel_points()

    def undo(self):
        self.restore(self.past,self.future)

    def redo(self):
        self.restore(self.future,self.past)

    def save_part(self):
        try:
            name = self.code.text().strip()
            if not name:
                raise ValueError('Parça kodunu girin.')
            if self.pending and not self.line_steps:
                raise ValueError('Başlatılan çizim aracını tamamlayın veya Esc ile kapatın.')
            self.part = drawn_part(self.entities,name,self.material.currentData(),self.thickness.value(),self.quantity.value())
        except (ValueError,OSError) as error:
            self.note.setText(str(error))
            return
        self.accept()
