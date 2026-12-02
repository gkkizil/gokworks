"""Small 2D drawing surface for creating a part inside the nesting workspace."""

from math import ceil, floor, log10
from pathlib import Path
import re

from PySide6.QtCore import QLineF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
    QGraphicsScene, QGraphicsView, QGridLayout, QGroupBox, QHBoxLayout, QLineEdit,
    QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from gui_qt.components import ElidedLabel, button, label
from gui_qt.icons import icon
from gui_qt.theme import COLORS
from .sketch import Arc, Circle, Line, arc_through, distance, drawn_part, fillet, rectangle, save_sketch_dxf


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
    pointClicked = Signal(float,float,bool)
    pointMoved = Signal(float,float,bool)
    shiftChanged = Signal(bool)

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

    def set_appearance(self, appearance):
        self.colors = COLORS[appearance]
        self.setBackgroundBrush(QColor(self.colors['canvas']))
        self.outline.setPen(self.pen('text'))
        self.preview.setPen(self.pen('accent',Qt.DashLine))
        self.viewport().update()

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
            self.pointClicked.emit(scene.x(),-scene.y(),bool(event.modifiers() & Qt.ShiftModifier))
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
            self.pointMoved.emit(scene.x(),-scene.y(),bool(event.modifiers() & Qt.ShiftModifier))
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

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Shift and not event.isAutoRepeat():
            self.shiftChanged.emit(True)
        super().keyPressEvent(event)

    def keyReleaseEvent(self,event):
        if event.key()==Qt.Key_Shift and not event.isAutoRepeat():
            self.shiftChanged.emit(False)
        super().keyReleaseEvent(event)


def millimetres(minimum, initial):
    control = QDoubleSpinBox()
    control.setDecimals(3)
    control.setRange(minimum,100000.)
    control.setValue(initial)
    control.setKeyboardTracking(False)
    return control


class SketchPage(QWidget):
    TOOLS = (('Çizgi','line'),('Daire','circle'),('Yay','arc'),('Dikdörtgen','rectangle'))

    def __init__(self, nesting):
        super().__init__(nesting)
        self.nesting = nesting
        self.setObjectName('nestingDrawing')
        self.entities, self.past, self.future = [],[],[]
        self.pending = []
        self.line_steps = 0
        self.active_tool = 'line'
        self.fitted = False
        self.last_transfer = None
        self.pointer = None
        panel = QVBoxLayout(self)
        panel.setContentsMargins(0,4,0,0)
        panel.setSpacing(5)
        details = QHBoxLayout()
        panel.addLayout(details)
        self.code = QLineEdit('Çizilen parça')
        self.material = QComboBox()
        self.material.setMinimumContentsLength(7)
        self.material.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.material.setMaximumWidth(100)
        self.thickness = millimetres(.001,2.)
        self.thickness.setFixedWidth(100)
        self.quantity = QSpinBox(); self.quantity.setRange(1,10000)
        self.quantity.setFixedWidth(72)
        for title,widget in (('Parça kodu',self.code),('Malzeme',self.material),('Kalınlık',self.thickness),
                             ('Adet',self.quantity)):
            widget.setAccessibleName(title)
            details.addWidget(label(title,wrap=False)); details.addWidget(widget,1 if widget is self.code else 0)
        self.code.setMinimumWidth(0)
        self.thickness.setAccessibleName('Kalınlık (mm)')
        self.thickness.setToolTip('Sac kalınlığı (mm)')

        self.view = SketchView(nesting.context.appearance,self)
        panel.addLayout(self.build_toolbar())
        panel.addWidget(self.view,1)
        numeric = QHBoxLayout(); panel.addLayout(numeric)
        self.x = millimetres(-100000.,0.); self.y = millimetres(-100000.,0.)
        for title,field in (('X (mm)',self.x),('Y (mm)',self.y)):
            field.setAccessibleName(title); numeric.addWidget(label(title,wrap=False)); numeric.addWidget(field)
        add_point = button('Noktayı işle',lambda:self.accept_point(self.x.value(),self.y.value()))
        add_point.setToolTip('Girilen X ve Y koordinatlarını aynen kullanır.')
        numeric.addWidget(add_point)
        self.cursor_position = ElidedLabel()
        self.cursor_position.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        numeric.addWidget(self.cursor_position,1)

        status_tools = QHBoxLayout()
        self.ortho = self.command('Ortho (F8)','ortho')
        self.ortho.setCheckable(True)
        self.ortho.setToolTip('Çizgiyi yatay veya düşey çizer. Shift basılıyken geçici olarak tersine çevirir.')
        self.ortho.toggled.connect(self.update_preview)
        self.snap = self.command('Uç yakala','snap')
        self.snap.setCheckable(True)
        self.snap.setChecked(True)
        self.snap.toggled.connect(self.update_preview)
        for action in (self.ortho,self.snap,self.command('Sığdır','fit',self.view.fit)):
            status_tools.addWidget(action)
        status_tools.addStretch()
        panel.addLayout(status_tools)
        self.note = label(''); panel.addWidget(self.note)
        footer = QHBoxLayout()
        self.clear_button = button('Temizle',self.clear)
        self.clear_button.setToolTip('Çizimi temizler. Geri al ile tekrar getirebilirsiniz.')
        footer.addWidget(self.clear_button)
        footer.addStretch()
        self.save_button = button('DXF kaydet…',self.save_dxf)
        self.save_button.setToolTip('Çizimi DXF dosyasına kaydeder.')
        footer.addWidget(self.save_button)
        self.transfer_button = button('Nesting’e aktar',self.transfer,primary=True)
        self.transfer_button.setToolTip('Kapalı konturu açık projeye ekler ve Yerleşim sekmesinde seçer.')
        footer.addWidget(self.transfer_button)
        panel.addLayout(footer)
        self.view.pointClicked.connect(lambda x,y,shift:self.accept_point(*self.snapped(x,y,shift)))
        self.view.pointMoved.connect(self.hover)
        self.view.shiftChanged.connect(self.shift_preview)
        for name,action in ((QKeySequence.Undo,self.undo),(QKeySequence.Redo,self.redo)):
            shortcut = QShortcut(QKeySequence(name),self.view)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)
        QShortcut(QKeySequence(Qt.Key_F8),self,activated=self.ortho.toggle,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_Escape),self.view,activated=self.cancel_points,
                  context=Qt.WidgetWithChildrenShortcut)
        nesting.jobs.busyChanged.connect(self.update_actions)
        self.update_tools()

    def prepare(self, project, sheet):
        selected = self.material.currentData()
        materials = [(row.name,row.id) for row in project.materials]
        if materials == [(self.material.itemText(i),self.material.itemData(i))
                         for i in range(self.material.count())]:
            return
        self.material.clear()
        for name,key in materials:
            self.material.addItem(name,key)
        index = self.material.findData(selected)
        if index<0 and sheet is not None:
            index = self.material.findData(sheet.material)
            if selected is None:
                self.thickness.setValue(sheet.thickness)
        self.material.setCurrentIndex(max(0,index))

    def command(self,title,image,callback=None,*,large=False):
        control = QToolButton()
        control.setProperty('ribbonCommand',True)
        control.setProperty('sketchIcon','sketch_'+image)
        control.setText(title)
        control.setAccessibleName(title)
        control.setToolTip(title)
        control.setIcon(icon(control.property('sketchIcon'),self.view.colors['accent']))
        size = 30 if large else 19
        control.setIconSize(QSize(size,size))
        style = Qt.ToolButtonTextUnderIcon if large else Qt.ToolButtonTextBesideIcon
        control.setToolButtonStyle(style)
        control.setSizePolicy(QSizePolicy.Minimum,QSizePolicy.Fixed)
        if callback:
            control.clicked.connect(callback)
        return control

    def theme_changed(self, appearance):
        self.view.set_appearance(appearance)
        for command in self.findChildren(QToolButton):
            command.setIcon(icon(command.property('sketchIcon'),self.view.colors['accent']))

    def build_toolbar(self):
        toolbar = QHBoxLayout()
        toolbar.setSpacing(5)

        def section(title):
            box = QGroupBox(title,self)
            grid = QGridLayout(box)
            grid.setContentsMargins(5,6,5,4)
            grid.setSpacing(2)
            toolbar.addWidget(box)
            return grid

        drawing = section('Çizim')
        editing = section('Düzenleme')
        self.tool_buttons = {}
        modes = QButtonGroup(self)

        def tool(title,key,*,large=False):
            control = self.command(title,key,large=large)
            control.setCheckable(True)
            modes.addButton(control)
            self.tool_buttons[key] = control
            return control

        for index,(title,key) in enumerate(self.TOOLS):
            drawing.addWidget(tool(title,key,large=True),0,index,Qt.AlignTop)
        self.tool_buttons['arc'].setToolTip('Yay (3 nokta)')
        editing.addWidget(tool('Köşe radyüsü','fillet'),0,0)
        self.close_line = self.command('Konturu kapat','close',self.close_contour)
        editing.addWidget(self.close_line,0,1)
        self.undo_button = self.command('Geri al','undo',self.undo)
        self.redo_button = self.command('Yinele','redo',self.redo)
        editing.addWidget(self.undo_button,1,0)
        editing.addWidget(self.redo_button,1,1)
        self.radius = millimetres(.001,5.)
        self.radius.setAccessibleName('Radyüs (mm)')
        editing.addWidget(label('Radyüs (mm)',wrap=False),2,0)
        editing.addWidget(self.radius,2,1)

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

    def update_actions(self):
        self.clear_button.setEnabled(bool(self.entities or self.pending))
        self.save_button.setEnabled(bool(self.entities))
        self.transfer_button.setEnabled(bool(self.entities) and not self.nesting.jobs.busy)

    def update_tools(self):
        key = self.active_tool
        self.radius.setEnabled(key in ('circle','fillet'))
        self.close_line.setEnabled(key=='line' and self.line_steps>=2)
        self.undo_button.setEnabled(bool(self.past)); self.redo_button.setEnabled(bool(self.future))
        self.update_actions()
        hints = {'line':('Başlangıç noktasını seçin.','Bir sonraki noktayı seçin veya konturu kapatın.'),
                 'arc':('Yayın başlangıcını seçin.','Yayın üzerinden geçeceği noktayı seçin.','Yayın bitişini seçin.'),
                 'rectangle':('Dikdörtgenin ilk köşesini seçin.','Karşı köşeyi seçin.'),
                 'circle':('Radyüsü girip dairenin merkezini seçin.',),
                 'fillet':('Radyüsü girip iki çizginin ortak köşesini seçin.',)}
        self.note.setText(hints[key][min(len(self.pending),len(hints[key])-1)])

    def snapped(self,x,y,shift=False):
        point = (x,y)
        axis = None
        if self.active_tool=='line' and self.pending and self.ortho.isChecked()!=shift:
            start = self.pending[-1]
            axis = 1 if abs(x-start[0])>=abs(y-start[1]) else 0
            point = (x,start[1]) if axis==1 else (start[0],y)
        if not self.snap.isChecked() and self.active_tool!='fillet':
            return point
        ends = [endpoint for entity in self.entities if isinstance(entity,(Line,Arc))
                for endpoint in (entity.start,entity.end)]
        ends.extend(self.pending)
        if axis is not None:
            ends = [end for end in ends if end[axis]==point[axis]]
        nearest = min(ends,key=lambda end:distance(end,point),default=None)
        return nearest if nearest is not None and distance(nearest,point)*self.view.transform().m11()<=9 else point

    def hover(self,x,y,shift=False):
        self.pointer = x,y,shift
        point = self.snapped(x,y,shift)
        coordinates = f'X {point[0]:.2f} · Y {point[1]:.2f} mm'
        self.cursor_position.setText(coordinates)
        self.cursor_position.setToolTip(coordinates)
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

    def update_preview(self):
        if self.pointer is not None:
            self.hover(*self.pointer)

    def shift_preview(self, shift):
        if self.pointer is not None:
            self.hover(*self.pointer[:2],shift)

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

    def clear(self):
        if self.entities:
            self.commit([])
        self.cancel_points()

    def save_dxf(self):
        filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',self.code.text()).strip(' .') or 'Cizim'
        dialog = QFileDialog(self,'Çizimi DXF olarak kaydet')
        dialog.setAcceptMode(QFileDialog.AcceptSave)
        dialog.setNameFilter('DXF (*.dxf)')
        dialog.setDefaultSuffix('dxf')
        dialog.selectFile(filename+'.dxf')
        try:
            if dialog.exec()!=QDialog.Accepted:
                return
            path = Path(dialog.selectedFiles()[0])
            if path.suffix.casefold()!='.dxf':
                raise ValueError('Çizim dosyasının uzantısı .dxf olmalı.')
            save_sketch_dxf(self.entities,path,overwrite=path.exists())
        except (ValueError,OSError) as error:
            self.note.setText(str(error))
        else:
            self.note.setText(f'{path.name} kaydedildi. Çizim açık.')
        finally:
            dialog.deleteLater()

    def transfer(self):
        try:
            name = self.code.text().strip()
            if not name:
                raise ValueError('Parça kodunu girin.')
            if self.pending and not self.line_steps:
                raise ValueError('Başlatılan çizim aracını tamamlayın veya Esc ile kapatın.')
            recipe = (tuple(self.entities),name,self.material.currentData(),self.thickness.value(),self.quantity.value())
            if self.last_transfer and self.last_transfer[0]==recipe:
                part_id = self.last_transfer[1]
                if any(part.id==part_id for part in self.nesting.project.parts):
                    raise ValueError('Bu çizim açık projeye zaten aktarıldı. Yeni parça için çizimi veya parça kodunu değiştirin.')
            part = drawn_part(*recipe)
            self.nesting.add_drawn_part(part)
        except (ValueError,OSError) as error:
            self.note.setText(str(error))
            return
        self.last_transfer = recipe,part.id
        self.note.setText(f'{part.code} Nesting’e aktarıldı. Çizim DXF olarak kaydedilebilir.')
