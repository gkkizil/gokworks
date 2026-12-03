"""Small 2D drawing surface for creating a part inside the nesting workspace."""

from math import ceil, floor, log10
from pathlib import Path
import re

from PySide6.QtCore import QLineF, QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QActionGroup, QColor, QKeySequence, QPainter, QPainterPath, QPainterPathStroker, QPen, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFrame,
    QGraphicsScene, QGraphicsView, QGridLayout, QGroupBox, QHBoxLayout, QLineEdit,
    QMenu, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from gui_qt.components import ElidedLabel, button, label
from gui_qt.icons import icon
from gui_qt.theme import COLORS
from .sketch import Circle, Line, arc_through, distance, drawn_part, fillet, rectangle, save_sketch_dxf
from .sketch_selection import SketchSelection
from .sketch_snap import DEFAULT_SNAPS, SNAP_MODES, snap_point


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
    selectionPressed = Signal(QPoint,object)
    selectionMoved = Signal(QPoint,object)
    selectionReleased = Signal(QPoint,object)
    selectionDoubleClicked = Signal(QPoint,object)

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
        self.selecting = True
        self.viewport().setCursor(Qt.ArrowCursor)
        self.current_path = QPainterPath()
        self.pan_start = None
        self.grips = ()
        self.selection_window = None
        self.edit_preview = False
        self.snap_marker = None
        self.outline = self.scene().addPath(QPainterPath(),self.pen('text'))
        self.selected = self.scene().addPath(QPainterPath(),self.pen('accent',width=2.7))
        self.preview = self.scene().addPath(QPainterPath(),self.pen('accent',Qt.DashLine))

    def set_appearance(self, appearance):
        self.colors = COLORS[appearance]
        self.setBackgroundBrush(QColor(self.colors['canvas']))
        self.outline.setPen(self.pen('text'))
        self.selected.setPen(self.pen('accent',width=2.7))
        self.preview.setPen(self.pen('accent',Qt.DashLine))
        self.viewport().update()

    def pen(self, color, style=Qt.SolidLine, *, width=1.5):
        pen = QPen(QColor(self.colors[color]),width,style)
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

    def set_selecting(self, enabled):
        self.selecting = enabled
        self.viewport().setCursor(Qt.ArrowCursor if enabled else Qt.CrossCursor)

    def world_at(self, pos):
        scene = self.mapToScene(pos)
        return scene.x(), -scene.y()

    def set_selection(self, entities, grips):
        self.selected.setPath(entity_path(entities))
        self.grips = grips
        self.viewport().update()

    def show_edit_preview(self, entities):
        path = entity_path(entities)
        self.preview.setPath(path)
        self.edit_preview = not path.isEmpty()
        self.outline.setOpacity(.35 if self.edit_preview else 1.)
        self.selected.setVisible(not self.edit_preview)
        self.viewport().update()

    def clear_edit_preview(self):
        self.selection_window = None
        self.set_snap_marker(None)
        self.show_edit_preview(())

    def set_snap_marker(self, marker):
        if marker != self.snap_marker:
            self.snap_marker = marker
            self.viewport().update()

    def window_bounds(self, start, finish):
        return self.mapToScene(QRect(start,finish).normalized()).boundingRect()

    def show_selection_window(self, start, finish):
        self.selection_window = self.window_bounds(start,finish), finish.x() < start.x()
        self.viewport().update()

    def entities_in_window(self, entities, start, finish):
        window = self.window_bounds(start,finish)
        crossing = finish.x() < start.x()
        stroke = QPainterPathStroker()
        stroke.setWidth(1 / self.transform().m11())
        selected = set()
        for index, entity in enumerate(entities):
            path = entity_path((entity,))
            bounds = path.boundingRect()
            contained = window.contains(bounds.topLeft()) and window.contains(bounds.bottomRight())
            if contained or (crossing and stroke.createStroke(path).intersects(window)):
                selected.add(index)
        return selected

    def drawForeground(self, painter, rect):
        super().drawForeground(painter,rect)
        painter.save()
        if self.selection_window is not None:
            window, crossing = self.selection_window
            color = 'success' if crossing else 'accent'
            fill = QColor(self.colors[color])
            fill.setAlpha(42)
            painter.setPen(self.pen(color,Qt.DashLine if crossing else Qt.SolidLine,width=1.))
            painter.setBrush(fill)
            painter.drawRect(window)
        if self.grips and not self.edit_preview:
            half = 3.5 / self.transform().m11()
            painter.setPen(self.pen('text',width=1.))
            painter.setBrush(QColor(self.colors['accent']))
            for x, y in self.grips:
                painter.drawRect(QRectF(x-half,-y-half,2*half,2*half))
        if self.snap_marker is not None:
            x,y = self.snap_marker.point
            half = 8 / self.transform().m11()
            pixmap = icon('sketch_osnap_'+self.snap_marker.mode,self.colors['success']).pixmap(32,32)
            painter.drawPixmap(QRectF(x-half,-y-half,2*half,2*half),pixmap,QRectF(pixmap.rect()))
        painter.restore()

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
            if self.selecting:
                self.selectionPressed.emit(point,event.modifiers())
            else:
                self.pointClicked.emit(*self.world_at(point),bool(event.modifiers() & Qt.ShiftModifier))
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
        elif self.selecting:
            self.selectionMoved.emit(point,event.modifiers())
        else:
            self.pointMoved.emit(*self.world_at(point),bool(event.modifiers() & Qt.ShiftModifier))
        event.accept()

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MiddleButton:
            self.pan_start = None
            self.set_selecting(self.selecting)
        elif event.button()==Qt.LeftButton and self.selecting:
            self.selectionReleased.emit(event.position().toPoint(),event.modifiers())
        event.accept()

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.LeftButton and self.selecting:
            self.selectionDoubleClicked.emit(event.position().toPoint(),event.modifiers())
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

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
    TOOLS = (('Seç','select'),('Çizgi','line'),('Daire','circle'),('Yay','arc'),('Dikdörtgen','rectangle'))

    def __init__(self, nesting):
        super().__init__(nesting)
        self.nesting = nesting
        self.setObjectName('nestingDrawing')
        self.entities, self.past, self.future = [],[],[]
        self.pending = []
        self.line_steps = 0
        self.active_tool = 'select'
        self.fitted = False
        self.last_transfer = None
        self.pointer = None
        self.current_snap = None
        self.saved_coordinates = {False:(0.,0.), True:(0.,0.)}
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
        self.selection = SketchSelection(self)
        panel.addLayout(self.build_toolbar())
        panel.addWidget(self.view,1)
        numeric = QHBoxLayout(); panel.addLayout(numeric)
        self.x = millimetres(-100000.,0.); self.y = millimetres(-100000.,0.)
        self.x_label, self.y_label = label('',wrap=False), label('',wrap=False)
        for field_label,field in ((self.x_label,self.x),(self.y_label,self.y)):
            numeric.addWidget(field_label); numeric.addWidget(field)
        self.coordinate_button = button('',self.apply_coordinates)
        numeric.addWidget(self.coordinate_button)
        numeric.addStretch()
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
        panel.addWidget(self.build_status_bar())
        self.view.pointClicked.connect(lambda x,y,shift:self.accept_point(*self.snapped(x,y,shift)))
        self.view.pointMoved.connect(self.hover)
        self.view.shiftChanged.connect(self.shift_preview)
        for name,action in ((QKeySequence.Undo,self.undo),(QKeySequence.Redo,self.redo)):
            shortcut = QShortcut(QKeySequence(name),self.view)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)
        QShortcut(QKeySequence(Qt.Key_F8),self,activated=self.ortho.toggle,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_F3),self,activated=self.snap.toggle,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_Escape),self.view,activated=self.escape,
                  context=Qt.WidgetWithChildrenShortcut)
        self.edit_shortcuts = [
            QShortcut(QKeySequence(QKeySequence.SelectAll),self.view,
                      activated=lambda:self.selection.select(range(len(self.entities))),
                      context=Qt.WidgetWithChildrenShortcut),
            QShortcut(QKeySequence(QKeySequence.Delete),self.view,activated=self.selection.delete,
                      context=Qt.WidgetWithChildrenShortcut),
        ]
        for name,dx,dy in (('Left',-1,0),('Right',1,0),('Down',0,-1),('Up',0,1)):
            for sequence,step in ((name,1),('Shift+'+name,10)):
                self.edit_shortcuts.append(QShortcut(QKeySequence(sequence),self.view,
                    activated=lambda x=step*dx,y=step*dy:self.selection.translate(x,y),
                    context=Qt.WidgetWithChildrenShortcut))
        nesting.jobs.busyChanged.connect(self.update_actions)
        self.configure_coordinates()
        self.update_tools()

    def build_status_bar(self):
        status = QFrame()
        status.setObjectName('sketchStatus')
        row = QHBoxLayout(status)
        row.setContentsMargins(0,3,0,0)
        row.setSpacing(3)
        settings = self.nesting.settings
        self.ortho = self.command('Ortho (F8)','ortho')
        self.ortho.setCheckable(True)
        self.ortho.setChecked(settings.get('nesting_sketch_ortho',False) is True)
        self.ortho.setToolTip('Çizgiyi ve fareyle taşımayı eksene kilitler. Shift basılıyken durumu tersine çevirir.')
        self.ortho.toggled.connect(lambda enabled: settings.set('nesting_sketch_ortho',enabled))
        self.ortho.toggled.connect(self.update_preview)
        self.snap = self.command('Yakalama (F3)','snap')
        self.snap.setProperty('sketchSnapMenu',True)
        self.snap.setCheckable(True)
        self.snap.setChecked(settings.get('nesting_sketch_snap_enabled',True) is True)
        self.snap.setToolTip('Nokta yakalamayı aç veya kapat. Türleri açılır menüden seçin.')
        self.snap.setPopupMode(QToolButton.MenuButtonPopup)
        self.snap_menu = QMenu(self.snap)
        self.snap_menu.setToolTipsVisible(True)
        self.snap_actions = {}
        saved = settings.get('nesting_sketch_snap_modes',list(DEFAULT_SNAPS))
        modes = saved if isinstance(saved,list) else DEFAULT_SNAPS
        for mode,title in SNAP_MODES.items():
            action = self.snap_menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(mode in modes)
            action.toggled.connect(self.snap_modes_changed)
            self.snap_actions[mode] = action
        self.show_snap_checks()
        self.snap_actions['perpendicular'].setToolTip('Çizginin önceki noktasından dik izdüşüm.')
        self.snap_actions['tangent'].setToolTip('Çizginin önceki noktasından yay veya daireye teğet.')
        self.snap_menu.addSeparator()
        enabled = self.snap_menu.addAction('Yakalama etkin')
        enabled.setCheckable(True)
        enabled.setChecked(self.snap.isChecked())
        enabled.toggled.connect(self.snap.setChecked)
        self.snap.toggled.connect(enabled.setChecked)
        self.snap.toggled.connect(lambda active: settings.set('nesting_sketch_snap_enabled',active))
        self.snap.toggled.connect(self.update_preview)
        self.snap_indicators = self.snap_menu.addAction('Yakalama işaretini göster')
        self.snap_indicators.setCheckable(True)
        self.snap_indicators.setChecked(settings.get('nesting_sketch_snap_marker',True) is True)
        self.snap_indicators.toggled.connect(lambda shown: settings.set('nesting_sketch_snap_marker',shown))
        self.snap_indicators.toggled.connect(self.update_preview)
        distances = self.snap_menu.addMenu('Yakalama mesafesi')
        group = QActionGroup(distances)
        self.snap_radius = settings.get('nesting_sketch_snap_radius',9)
        if self.snap_radius not in (6,9,14):
            self.snap_radius = 9
        for radius in (6,9,14):
            action = distances.addAction(f'{radius} px')
            action.setCheckable(True)
            group.addAction(action)
            action.setChecked(radius==self.snap_radius)
            action.triggered.connect(lambda checked,radius=radius:self.set_snap_radius(radius))
        self.snap.setMenu(self.snap_menu)
        self.delete_button = self.command('Seçiliyi sil','delete',self.selection.delete)
        self.delete_button.setToolTip('Seçili öğeleri sil (Delete)')
        for control in (self.ortho,self.snap,self.command('Sığdır','fit',self.view.fit),self.delete_button):
            row.addWidget(control)
        self.cursor_position = ElidedLabel()
        self.cursor_position.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.cursor_position,1)
        self.set_snap_icons()
        return status

    def set_snap_icons(self):
        for mode,action in self.snap_actions.items():
            action.setIcon(icon('sketch_osnap_'+mode,self.view.colors['accent']))

    def show_snap_checks(self):
        # The Windows menu style shares the check and icon slot.
        for mode,action in self.snap_actions.items():
            check = '☑' if action.isChecked() else '☐'
            action.setText(f'{check}  {SNAP_MODES[mode]}')

    def snap_modes_changed(self):
        modes = [mode for mode,action in self.snap_actions.items() if action.isChecked()]
        self.nesting.settings.set('nesting_sketch_snap_modes',modes)
        self.show_snap_checks()
        self.update_preview()

    def set_snap_radius(self, radius):
        self.snap_radius = radius
        self.nesting.settings.set('nesting_sketch_snap_radius',radius)
        self.update_preview()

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
        self.set_snap_icons()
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
        self.tool_buttons['select'].setToolTip('Öğe seçin ve sürükleyin. Ctrl ile çoklu seçim, çift tıkla kontur seçimi.')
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
        was_selecting = self.active_tool=='select'
        self.selection.cancel()
        self.selection.sync(())
        self.active_tool = key
        selecting = key=='select'
        self.view.set_selecting(selecting)
        if selecting != was_selecting:
            self.saved_coordinates[was_selecting] = self.x.value(),self.y.value()
            x,y = self.saved_coordinates[selecting]
            self.x.setValue(x)
            self.y.setValue(y)
            self.configure_coordinates()
        self.cancel_points()
        self.view.setFocus()

    def configure_coordinates(self):
        selecting = self.active_tool=='select'
        for axis,field,field_label in (('X',self.x,self.x_label),('Y',self.y,self.y_label)):
            title = ('Δ' if selecting else '')+axis+' (mm)'
            field_label.setText(title)
            field.setAccessibleName(title)
        self.coordinate_button.setText('Seçimi taşı' if selecting else 'Noktayı işle')
        self.coordinate_button.setToolTip('Seçili öğeleri girilen mesafeler kadar taşır.' if selecting
                                          else 'Girilen X ve Y koordinatlarını aynen kullanır.')
        for shortcut in self.edit_shortcuts:
            shortcut.setEnabled(selecting)

    def apply_coordinates(self):
        x,y = self.x.value(),self.y.value()
        if self.active_tool=='select':
            self.selection.translate(x,y)
        else:
            self.accept_point(x,y)

    def showEvent(self,event):
        super().showEvent(event)
        if not self.fitted:
            self.view.fit()
            self.fitted = True

    def hideEvent(self,event):
        if self.selection.gesture is not None:
            self.selection.cancel()
        super().hideEvent(event)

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
        selected = key=='select' and bool(self.selection.indices)
        self.coordinate_button.setEnabled(key!='select' or selected)
        self.delete_button.setEnabled(selected)
        if key=='select':
            self.note.setText(self.selection.note())
            return
        hints = {'line':('Başlangıç noktasını seçin.','Bir sonraki noktayı seçin veya konturu kapatın.'),
                 'arc':('Yayın başlangıcını seçin.','Yayın üzerinden geçeceği noktayı seçin.','Yayın bitişini seçin.'),
                 'rectangle':('Dikdörtgenin ilk köşesini seçin.','Karşı köşeyi seçin.'),
                 'circle':('Radyüsü girip dairenin merkezini seçin.',),
                 'fillet':('Radyüsü girip iki çizginin ortak köşesini seçin.',)}
        self.note.setText(hints[key][min(len(self.pending),len(hints[key])-1)])

    def snapped(self,x,y,shift=False):
        point = (x,y)
        axis = None
        start = self.pending[-1] if self.active_tool=='line' and self.pending else None
        if start is not None and self.ortho.isChecked()!=shift:
            axis = 1 if abs(x-start[0])>=abs(y-start[1]) else 0
            point = (x,start[1]) if axis==1 else (start[0],y)
        return self.acquire_snap(point,self.entities,reference=start,axis=axis,
                                 pending=self.pending,endpoint_only=self.active_tool=='fillet')

    def acquire_snap(self, point, entities, *, endpoint_only=False, **options):
        modes = {'endpoint'} if endpoint_only else set()
        if not endpoint_only and self.snap.isChecked():
            modes = {mode for mode,action in self.snap_actions.items() if action.isChecked()}
        tolerance = self.snap_radius / self.view.transform().m11()
        self.current_snap = snap_point(point,entities,modes,tolerance,**options) if modes else None
        self.view.set_snap_marker(self.current_snap if self.snap_indicators.isChecked() else None)
        return self.current_snap.point if self.current_snap is not None else point

    def clear_snap(self):
        self.current_snap = None
        self.view.set_snap_marker(None)

    def hover(self,x,y,shift=False):
        self.pointer = x,y,shift
        point = self.snapped(x,y,shift)
        self.show_coordinates(point)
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

    def show_coordinates(self, point):
        coordinates = f'X {point[0]:.2f} · Y {point[1]:.2f} mm'
        if self.current_snap is not None:
            coordinates += ' · '+SNAP_MODES[self.current_snap.mode]
        self.cursor_position.setText(coordinates)
        self.cursor_position.setToolTip(coordinates)

    def update_preview(self):
        if self.active_tool=='select':
            self.selection.refresh_preview()
        elif self.pointer is not None:
            self.hover(*self.pointer)
        else:
            self.clear_snap()

    def shift_preview(self, shift):
        if self.active_tool=='select':
            self.selection.refresh_preview(shift)
        elif self.pointer is not None:
            self.hover(*self.pointer[:2],shift)

    def commit(self, entities, selected=()):
        if entities==self.entities:
            return
        self.past.append((self.entities,frozenset(self.selection.indices)))
        self.past = self.past[-100:]; self.future.clear()
        self.entities = entities
        self.view.set_entities(entities)
        self.selection.sync(selected)
        self.update_tools()

    def accept_point(self,x,y):
        key = self.active_tool
        if key=='select':
            return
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
        self.pointer = None
        self.clear_snap()
        self.view.preview.setPath(QPainterPath())
        self.update_tools()

    def escape(self):
        if self.active_tool=='select':
            if not self.selection.cancel():
                self.selection.select(())
        elif self.pending:
            self.cancel_points()
        else:
            self.tool_buttons['select'].click()

    def restore(self, history, other):
        if history:
            self.selection.cancel()
            other.append((self.entities,frozenset(self.selection.indices)))
            self.entities,indices = history.pop()
            self.view.set_entities(self.entities)
            self.selection.sync(indices if self.active_tool=='select' else ())
            self.cancel_points()

    def undo(self):
        self.restore(self.past,self.future)

    def redo(self):
        self.restore(self.future,self.past)

    def clear(self):
        self.selection.cancel()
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
