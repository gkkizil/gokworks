"""Small 2D drawing surface for creating a part inside the nesting workspace."""

from math import atan2, ceil, degrees, floor, isfinite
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
from shared.numbers import parse
from .sketch import Arc, Circle, Line, distance, distance_to_entity, drawn_part, fillet, save_sketch_dxf
from .sketch_construction import METHODS, circle_with_radius, construction, coordinate, fillet_pair, position, scalar, tangent_circle
from .sketch_modify import extend, length, lengthen, trim, trim_two
from .sketch_rulers import CoordinateRuler, RULER_HEIGHT, RULER_WIDTH, draw_coordinates, measurement, ruler_spacing
from .sketch_selection import SketchSelection
from .sketch_snap import DEFAULT_SNAPS, SNAP_MODES, snap_point


def checked_menu_text(action, title):
    # Windows menus use the same space for an icon and a native check.
    return f"{'☑' if action.isChecked() else '☐'}  {title}"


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
    commandTyped = Signal(str)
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
        self.setViewportMargins(RULER_WIDTH,RULER_HEIGHT,0,0)
        self.ruler_x = CoordinateRuler(self,True)
        self.ruler_y = CoordinateRuler(self,False)
        self.readout = None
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
        self.guide = self.scene().addPath(QPainterPath(),self.pen('muted',Qt.DashLine,width=1.))

    def set_appearance(self, appearance):
        self.colors = COLORS[appearance]
        self.setBackgroundBrush(QColor(self.colors['canvas']))
        self.outline.setPen(self.pen('text'))
        self.selected.setPen(self.pen('accent',width=2.7))
        self.preview.setPen(self.pen('accent',Qt.DashLine))
        self.guide.setPen(self.pen('muted',Qt.DashLine,width=1.))
        self.refresh_rulers()
        self.viewport().update()

    def refresh_rulers(self):
        if not hasattr(self,'ruler_x'):
            return
        viewport = self.viewport().geometry()
        self.ruler_x.setGeometry(0,0,viewport.right()+1,viewport.top())
        self.ruler_y.setGeometry(0,viewport.top(),viewport.left(),viewport.height())
        self.ruler_x.update()
        self.ruler_y.update()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.refresh_rulers()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx,dy)
        self.refresh_rulers()

    def paintEvent(self,event):
        super().paintEvent(event)
        draw_coordinates(self)

    def leaveEvent(self,event):
        self.set_readout(None)
        super().leaveEvent(event)

    def set_readout(self, data):
        if self.readout!=data:
            self.readout = data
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
        self.refresh_rulers()

    def set_entities(self, entities):
        self.current_path = entity_path(entities)
        self.outline.setPath(self.current_path)
        self.show_creation_preview((),())

    def show_creation_preview(self, entities, guide):
        self.preview.setPath(entity_path(entities))
        self.guide.setPath(entity_path(guide))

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
        grid = ruler_spacing(scale)/5
        painter.setPen(self.pen('grid'))
        lines = [QLineF(i*grid,rect.top(),i*grid,rect.bottom()) for i in range(floor(rect.left()/grid),ceil(rect.right()/grid)+1)]
        lines.extend(QLineF(rect.left(),i*grid,rect.right(),i*grid) for i in range(floor(rect.top()/grid),ceil(rect.bottom()/grid)+1))
        painter.drawLines(lines)
        painter.setPen(self.pen('success',width=1.))
        painter.drawLine(QLineF(0,rect.top(),0,rect.bottom()))
        painter.setPen(self.pen('danger',width=1.))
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
            self.refresh_rulers()
        event.accept()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Shift and not event.isAutoRepeat():
            self.shiftChanged.emit(True)
        if (event.text().isprintable() and event.text().strip()
                and not event.modifiers() & (Qt.ControlModifier|Qt.AltModifier|Qt.MetaModifier)):
            self.commandTyped.emit(event.text())
            event.accept()
            return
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
    COMMANDS = {
        'l':('line',None),'line':('line',None),'çizgi':('line',None),
        'c':('circle','center_point'),'circle':('circle','center_point'),'daire':('circle','center_point'),
        '2p':('circle','diameter_points'),'3p':('circle','through_points'),'ttr':('circle','tangent'),
        'a':('arc','through_points'),'arc':('arc','through_points'),'yay':('arc','through_points'),
        'rec':('rectangle','corners'),'rectang':('rectangle','corners'),'dikdörtgen':('rectangle','corners'),
        'f':('fillet','two_lines'),'fillet':('fillet','two_lines'),'radyüs':('fillet','two_lines'),
        'select':('select',None),'seç':('select',None),
        # LibreCAD 2.2.1 aliases next to the GOKWORKS/AutoCAD ones.
        'tm':('trim','single'),'trim':('trim','single'),'modtrim':('trim','single'),'kırp':('trim','single'),'kirp':('trim','single'),
        't2':('trim','both'),'tm2':('trim','both'),'modtrim2':('trim','both'),'kırp2':('trim','both'),'kirp2':('trim','both'),
        'ex':('extend','boundary'),'extend':('extend','boundary'),'uzat':('extend','boundary'),
        'le':('extend','amount'),'lengthen':('extend','amount'),'modlengthen':('extend','amount'),
        'boy':('extend','amount'),'boyt':('extend','total'),
    }
    TARGET_TOOLS = ('trim','extend')

    HELP = ('Komutlar: L çizgi · C daire · 2P/3P/TTR daire yöntemleri · A yay · REC dikdörtgen · F radyüs · '
            'TM kırp · T2 iki öğeyi kırp · EX uzat · LE boy değiştir (eksi kısaltır) · BOYT toplam uzunluk · '
            'SEÇ seçim · C (çizgide) konturu kapat · U geri al · YİNELE · ESC iptal. '
            'Nokta: X,Y · @X,Y göreli · @mesafe<açı. Daire/radyüs: R değer, D değer (çap). '
            'Tuşlar: F3 nesne yakalama · F8 Ortho · F12 dinamik giriş · Ctrl+Z / Ctrl+Y.')

    def __init__(self, nesting):
        super().__init__(nesting)
        self.nesting = nesting
        self.setObjectName('nestingDrawing')
        self.entities, self.past, self.future = [],[],[]
        self.pending = []
        self.last_point = (0.,0.)
        self.first_target = None
        self.method_ids = {tool:next(iter(methods)) for tool,methods in METHODS.items()}
        self.diameter_override = None
        self.dynamic_input = nesting.settings.get('nesting_sketch_dynamic_input',True) is not False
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
        prompt = QHBoxLayout()
        self.note = label('')
        policy = self.note.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Ignored)
        self.note.setSizePolicy(policy)
        prompt.addWidget(self.note,2)
        self.command_input = QLineEdit()
        self.command_input.setMinimumWidth(148)
        self.command_input.setMaximumWidth(238)
        self.command_input.setAccessibleName('Komut satırı')
        self.command_input.setPlaceholderText('Komut veya X,Y')
        self.command_input.setToolTip('LINE, CIRCLE, ARC, RECTANG, FILLET, TRIM, EXTEND, LENGTHEN · X,Y · @X,Y · '
                                      '@mesafe<açı · ? komut listesi · F12 imleç ölçüleri')
        self.command_input.returnPressed.connect(self.submit_command)
        prompt.addWidget(self.command_input,1)
        panel.addLayout(prompt)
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
        self.view.commandTyped.connect(self.focus_command)
        for enter_key in (Qt.Key_Return,Qt.Key_Enter):
            QShortcut(QKeySequence(enter_key),self.radius,activated=self.apply_size_field,
                      context=Qt.WidgetWithChildrenShortcut)
        self.radius.valueChanged.connect(self.update_preview)
        self.amount.valueChanged.connect(self.update_preview)
        for name,action in ((QKeySequence.Undo,self.undo),(QKeySequence.Redo,self.redo)):
            shortcut = QShortcut(QKeySequence(name),self.view)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)
        QShortcut(QKeySequence(Qt.Key_F8),self,activated=self.ortho.toggle,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_F3),self,activated=self.snap.toggle,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_F12),self,activated=self.toggle_dynamic,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_Escape),self.view,activated=self.escape,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_Escape),self.command_input,activated=self.escape_command,
                  context=Qt.WidgetShortcut)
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
        self.snap_menu_icons = {}
        saved = settings.get('nesting_sketch_snap_modes',list(DEFAULT_SNAPS))
        modes = saved if isinstance(saved,list) else DEFAULT_SNAPS
        for mode,title in SNAP_MODES.items():
            action = self.snap_menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(mode in modes)
            action.toggled.connect(self.snap_modes_changed)
            self.snap_actions[mode] = action
            self.snap_menu_icons[action] = 'sketch_osnap_' + mode
        self.snap_actions['perpendicular'].setToolTip('Çizginin önceki noktasından dik izdüşüm.')
        self.snap_actions['tangent'].setToolTip('Çizginin önceki noktasından yay veya daireye teğet.')
        self.snap_menu.addSeparator()
        enabled = self.snap_menu.addAction('Yakalama etkin')
        self.snap_menu_icons[enabled] = 'sketch_snap'
        enabled.setCheckable(True)
        enabled.setChecked(self.snap.isChecked())
        enabled.toggled.connect(self.snap.setChecked)
        self.snap.toggled.connect(enabled.setChecked)
        self.snap.toggled.connect(lambda active: settings.set('nesting_sketch_snap_enabled',active))
        self.snap.toggled.connect(self.update_preview)
        self.snap_indicators = self.snap_menu.addAction('Yakalama işaretini göster')
        self.snap_menu_icons[self.snap_indicators] = 'sketch_snap_marker'
        self.snap_indicators.setCheckable(True)
        self.snap_indicators.setChecked(settings.get('nesting_sketch_snap_marker',True) is True)
        self.snap_indicators.toggled.connect(lambda shown: settings.set('nesting_sketch_snap_marker',shown))
        self.snap_indicators.toggled.connect(self.update_preview)
        distances = self.snap_menu.addMenu('Yakalama mesafesi')
        self.snap_menu_icons[distances.menuAction()] = 'sketch_snap_distance'
        group = QActionGroup(distances)
        self.snap_radius = settings.get('nesting_sketch_snap_radius',9)
        if self.snap_radius not in (6,9,14):
            self.snap_radius = 9
        for radius in (6,9,14):
            action = distances.addAction(f'{radius} px')
            self.snap_menu_icons[action] = f'sketch_snap_distance_{radius}'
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
        enabled.toggled.connect(self.show_snap_checks)
        self.snap_indicators.toggled.connect(self.show_snap_checks)
        group.triggered.connect(self.show_snap_checks)
        self.show_snap_checks()
        self.set_snap_icons()
        return status

    def set_snap_icons(self):
        for action, name in self.snap_menu_icons.items():
            action.setIcon(icon(name,self.view.colors['accent']))
            action.setIconVisibleInMenu(True)

    def show_snap_checks(self):
        for action in self.snap_menu_icons:
            if action.isCheckable():
                title = action.text().removeprefix('☑  ').removeprefix('☐  ')
                action.setText(checked_menu_text(action,title))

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
        self.set_method_icons()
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
        self.method_actions = {}
        modes = QButtonGroup(self)

        def tool(title,key,*,large=False):
            control = self.command(title,key,large=large)
            control.setCheckable(True)
            modes.addButton(control)
            self.tool_buttons[key] = control
            if key in METHODS:
                control.setProperty('draftMethod',True)
                control.setPopupMode(QToolButton.MenuButtonPopup)
                menu = QMenu(control)
                group = QActionGroup(menu)
                self.method_actions[key] = {}
                for method, spec in METHODS[key].items():
                    action = menu.addAction(spec.title)
                    action.setCheckable(True)
                    group.addAction(action)
                    action.setChecked(method==self.method_ids[key])
                    action.triggered.connect(lambda checked,key=key,method=method:self.choose_method(key,method))
                    self.method_actions[key][method] = action
                control.setMenu(menu)
            return control

        for index,(title,key) in enumerate(self.TOOLS):
            drawing.addWidget(tool(title,key,large=True),0,index,Qt.AlignTop)
        self.tool_buttons['select'].setToolTip('Öğe seçin ve sürükleyin. Ctrl ile çoklu seçim, çift tıkla kontur seçimi.')
        editing.addWidget(tool('Köşe radyüsü','fillet'),0,0)
        editing.addWidget(tool('Kırp','trim'),0,1)
        editing.addWidget(tool('Uzat','extend'),0,2)
        self.close_line = self.command('Konturu kapat','close',self.close_contour)
        editing.addWidget(self.close_line,1,0)
        self.undo_button = self.command('Geri al','undo',self.undo)
        self.redo_button = self.command('Yinele','redo',self.redo)
        editing.addWidget(self.undo_button,1,1)
        editing.addWidget(self.redo_button,1,2)
        self.radius = millimetres(.001,5.)
        self.radius.setMaximumWidth(105)
        self.radius.setAccessibleName('Radyüs (mm)')
        self.radius_label = label('Radyüs (mm)',wrap=False)
        editing.addWidget(self.radius_label,2,0)
        editing.addWidget(self.radius,2,1)
        self.amount = QDoubleSpinBox()
        self.amount.setDecimals(3)
        self.amount.setRange(-100000.,100000.)
        self.amount.setValue(10.)
        self.amount.setKeyboardTracking(False)
        self.amount.setMaximumWidth(105)
        self.amount_label = label('Mesafe (mm)',wrap=False)
        editing.addWidget(self.amount_label,2,0)
        editing.addWidget(self.amount,2,1)

        toolbar.addStretch(1)
        self.tool_buttons[self.active_tool].setChecked(True)
        for key,control in self.tool_buttons.items():
            control.toggled.connect(lambda checked,key=key:self.set_tool(key) if checked else None)
        for key in METHODS:
            self.update_method_tooltip(key)
        self.set_method_icons()
        return toolbar

    @property
    def method(self):
        return self.method_ids.get(self.active_tool)

    @property
    def using_diameter(self):
        if self.diameter_override is not None:
            return self.diameter_override
        return self.method=='center_diameter'

    def update_method_tooltip(self,key):
        title = METHODS[key][self.method_ids[key]].title
        self.tool_buttons[key].setToolTip(title+' · Diğer yöntemler için oku açın.')
        for method,action in self.method_actions[key].items():
            action.setText(checked_menu_text(action,METHODS[key][method].title))

    def set_method_icons(self):
        for key,actions in self.method_actions.items():
            for method,action in actions.items():
                action.setIcon(icon('sketch_method_'+key+'_'+method,self.view.colors['accent']))
                action.setIconVisibleInMenu(True)

    def choose_method(self,key,method):
        self.method_ids[key] = method
        self.method_actions[key][method].setChecked(True)
        self.update_method_tooltip(key)
        self.activate_tool(key)

    def activate_tool(self,key):
        if self.active_tool==key:
            self.set_tool(key)
        else:
            self.tool_buttons[key].setChecked(True)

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

    def focus_command(self,text):
        self.command_input.setFocus()
        self.command_input.setText(text)
        self.command_input.setCursorPosition(len(text))

    def escape_command(self):
        self.command_input.clear()
        self.escape()
        self.view.setFocus()

    def toggle_dynamic(self):
        self.dynamic_input = not self.dynamic_input
        self.nesting.settings.set('nesting_sketch_dynamic_input',self.dynamic_input)
        if self.dynamic_input:
            self.update_preview()
        else:
            self.view.set_readout(None)

    def apply_size_field(self):
        self.radius.interpretText()
        if self.active_tool=='circle' and self.method in ('center_point','center_diameter') and self.pending:
            try:
                self.store_size(self.radius.value(),self.using_diameter)
            except ValueError as error:
                self.note.setText(str(error))

    def store_size(self,value,diameter=False):
        if not 0. < value <= (200000. if diameter else 100000.):
            raise ValueError('Geçerli bir pozitif ölçü girin.')
        if not self.radius.isEnabled():
            raise ValueError('Bu yöntemde çap ve yarıçap noktalarla belirlenir.')
        circle_center = self.active_tool=='circle' and self.method in ('center_point','center_diameter')
        if diameter and not circle_center:
            raise ValueError('Çap girmek için merkezli daire yöntemini seçin.')
        if circle_center and self.pending:
            circle = circle_with_radius(self.pending[0],value/2 if diameter else value)
            self.finish_construction([*self.entities,circle])
            self.radius.setValue(circle.radius*(2 if self.using_diameter else 1))
        else:
            self.radius.setValue(value)

    def submit_command(self):
        original = self.command_input.text().strip()
        text = original.casefold()
        try:
            if self.run_command(text,original):
                self.command_input.clear()
        except ValueError as error:
            self.note.setText(str(error))
        self.command_input.setFocus()

    def run_command(self,text,original):
        if not text:
            if self.line_steps:
                self.cancel_points()
            return True
        if text in ('c','close','kapat') and self.active_tool=='line' and self.pending:
            if self.line_steps<2:
                raise ValueError('Konturu kapatmak için en az iki kenar çizin.')
            self.close_contour()
            return True
        if text in ('?','yardım','help'):
            self.note.setText(self.HELP)
            return True
        if text in self.COMMANDS:
            key,method = self.COMMANDS[text]
            if method is not None:
                self.choose_method(key,method)
            else:
                self.activate_tool(key)
            return True
        if text in ('u','undo','geri al'):
            self.undo()
            return True
        if text in ('redo','yinele'):
            self.redo()
            return True
        if text in ('esc','iptal'):
            self.escape()
            return True
        if self.measures_length():
            try:
                value = parse(original,self.amount_label.text().removesuffix(' (mm)'))
            except ValueError:
                value = None
            if value is not None:
                self.set_amount(value)
                return True
        option,_,argument = text.partition(' ')
        if self.active_tool in ('circle','fillet'):
            if option in ('r','radius','radyüs','d','dia','diameter','çap'):
                diameter = option in ('d','dia','diameter','çap')
                if self.active_tool=='circle' and self.method in ('center_point','center_diameter'):
                    self.diameter_override = diameter
                    self.update_tools()
                    self.update_preview()
                elif diameter:
                    raise ValueError('Çap girmek için merkezli daire yöntemini seçin.')
                if argument.strip():
                    self.store_size(scalar(argument),diameter)
                return True
        if not any(char in original for char in ',;<>@# ') and self.active_tool!='select':
            try:
                number = scalar(original)
            except ValueError:
                number = None
            if number is not None:
                return self.apply_scalar(number)
        if self.active_tool=='select':
            raise ValueError('Bir çizim komutu seçin. Örneğin LINE, CIRCLE, ARC veya RECTANG.')
        reference = self.pending[-1] if self.pending else self.last_point
        return self.accept_point(*coordinate(original,reference))

    def measures_length(self):
        return self.active_tool=='extend' and self.method in ('amount','total')

    def set_amount(self,value):
        if abs(value)>100000.:
            raise ValueError('Mesafe ±100.000 mm aralığında olmalı.')
        if self.method=='total' and value<=0.:
            raise ValueError('Toplam uzunluk sıfırdan büyük olmalı.')
        if self.method=='amount' and value==0.:
            raise ValueError('Sıfırdan farklı bir mesafe girin; eksi değer kısaltır.')
        self.amount.setValue(value)
        self.update_tools()

    def apply_scalar(self,value):
        if self.active_tool in ('circle','fillet'):
            self.store_size(value,self.using_diameter)
            return True
        if self.active_tool=='line' and self.pending and self.pointer is not None:
            if not 0. < value <= 100000.:
                raise ValueError('Çizgi için geçerli bir pozitif uzunluk girin.')
            anchor = self.pending[-1]
            x,y = self.snapped(*self.pointer)
            if distance(anchor,(x,y))<=1e-7:
                raise ValueError('Çizginin yönünü imleçle belirtin veya @mesafe<açı girin.')
            angle = degrees(atan2(y-anchor[1],x-anchor[0]))
            return self.accept_point(*position(anchor,value,angle))
        if self.active_tool=='arc' and self.method in ('center_ccw','center_cw') and len(self.pending)==2:
            if not 0. < value < 360.:
                raise ValueError('Yay açısı 0 ile 360 derece arasında olmalı.')
            center,start = self.pending
            angle = degrees(atan2(start[1]-center[1],start[0]-center[0]))
            sweep = -value if self.method=='center_cw' else value
            return self.accept_point(*position(center,distance(center,start),angle+sweep))
        raise ValueError('Noktayı X,Y, @X,Y veya @mesafe<açı biçiminde girin.')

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
        measured_circle = key=='circle' and self.method not in ('diameter_points','through_points')
        self.radius.setEnabled(measured_circle or key=='fillet')
        measuring = self.measures_length()
        for widget in (self.radius,self.radius_label):
            widget.setVisible(not measuring)
        for widget in (self.amount,self.amount_label):
            widget.setVisible(measuring)
        if measuring:
            title = 'Toplam uzunluk (mm)' if self.method=='total' else 'Mesafe (mm)'
            self.amount_label.setText(title)
            self.amount.setAccessibleName(title)
            self.amount.setToolTip(title+' · Eksi mesafe ucu kısaltır. Değeri yazıp Enter tuşuna basın.')
        dimension = 'Çap (mm)' if self.using_diameter else 'Radyüs (mm)'
        self.radius.setMaximum(200000. if self.using_diameter else 100000.)
        self.radius_label.setText(dimension)
        self.radius.setAccessibleName(dimension)
        self.radius.setToolTip(dimension+' · Ölçüyü yazıp Enter tuşuna basabilirsiniz.')
        self.close_line.setEnabled(key=='line' and self.line_steps>=2)
        self.undo_button.setEnabled(bool(self.past)); self.redo_button.setEnabled(bool(self.future))
        self.update_actions()
        selected = key=='select' and bool(self.selection.indices)
        self.coordinate_button.setEnabled(key!='select' or selected)
        self.delete_button.setEnabled(selected)
        if key=='select':
            self.note.setText(self.selection.note())
            return
        if key=='line':
            self.note.setText('Başlangıç noktasını belirtin.' if not self.pending
                              else 'Sonraki noktayı tıklayın, uzunluk girin veya C ile kapatın.')
            return
        method = METHODS[key][self.method]
        step = len(self.pending)+int(self.first_target is not None)
        message = method.steps[min(step,len(method.steps)-1)]
        if self.diameter_override is not None and self.pending:
            message = ('Çapı' if self.using_diameter else 'Yarıçapı')+' yazın veya çevreyi tıklayın.'
        if measuring:
            message = f'{self.amount_label.text().removesuffix(" (mm)")}: {measurement(self.amount.value())} mm · '+message
        self.note.setText(message)

    def snapped(self,x,y,shift=False):
        point = (x,y)
        if self.picks_objects():
            self.clear_snap()
            return point
        axis = None
        radial = self.active_tool=='circle' and self.method in ('center_point','center_diameter','diameter_points')
        start = self.pending[-1] if self.pending and (self.active_tool=='line' or radial) else None
        if start is not None and self.ortho.isChecked()!=shift:
            axis = 1 if abs(x-start[0])>=abs(y-start[1]) else 0
            point = (x,start[1]) if axis==1 else (start[0],y)
        reference = start if self.active_tool=='line' else None
        return self.acquire_snap(point,self.entities,reference=reference,axis=axis,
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
        coordinates = self.show_coordinates(point)
        try:
            entities,guide,detail = self.preview_at(point)
        except ValueError:
            entities,guide,detail = (),(),None
        self.view.show_creation_preview(entities,guide)
        lines = (coordinates,detail) if detail else (coordinates,)
        self.view.set_readout(((x,y),lines) if self.dynamic_input else None)

    def preview_at(self,point):
        key,method = self.active_tool,self.method
        if self.picks_objects():
            hit = self.target_at(point)
            if hit is None:
                return (),(),None
            if self.first_target is None and self.target_count()==2:
                return (),(self.entities[hit],),None
            result = self.construct_from_targets(hit,point)
            changed = [entity for i,entity in enumerate(result)
                       if i>=len(self.entities) or entity!=self.entities[i]]
            return changed,(),self.geometry_measure(changed) if changed else None
        if key in ('select','fillet'):
            return (),(),None
        points = [*self.pending,point]
        if key=='line':
            if not self.pending:
                return (),(),None
            start = self.pending[-1]
            angle = degrees(atan2(point[1]-start[1],point[0]-start[0]))%360
            detail = f'L {measurement(distance(start,point))} mm · {measurement(angle,1)}°'
            return (Line(start,point),),(),detail
        if len(points)<len(METHODS[key][method].steps):
            guide = (Line(self.pending[-1],point),) if self.pending else ()
            detail = f'L {measurement(distance(*points))} mm' if len(points)==2 else None
            return (),guide,detail
        entities = construction(key,method,points,self.radius.value())
        guide = ()
        if key=='circle' and method in ('center_point','center_diameter','diameter_points'):
            guide = (Line(points[0],point),)
        elif key=='arc' and method in ('center_ccw','center_cw'):
            arc = entities[0]
            guide = (Line(arc.center,arc.start),Line(arc.center,arc.end))
        return entities,guide,self.geometry_measure(entities)

    def geometry_measure(self,entities):
        entity = entities[-1]
        if isinstance(entity,Circle):
            size = entity.radius*(2 if self.using_diameter else 1)
            return f"{'Ø' if self.using_diameter else 'R'} {measurement(size)} mm"
        if isinstance(entity,Arc):
            return f'R {measurement(entity.radius)} mm · {measurement(abs(entity.sweep),1)}°'
        if self.active_tool=='rectangle':
            width,height = (distance(line.start,line.end) for line in entities[:2])
            return f'{measurement(width)} × {measurement(height)} mm'
        if self.active_tool in self.TARGET_TOOLS:
            return f'L {measurement(length(entity))} mm'
        return None

    def show_coordinates(self, point):
        coordinates = f'X {measurement(point[0])} · Y {measurement(point[1])} mm'
        if self.current_snap is not None:
            coordinates += ' · '+SNAP_MODES[self.current_snap.mode]
        self.cursor_position.setText(coordinates)
        self.cursor_position.setToolTip(coordinates)
        return coordinates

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
            return False
        point = (x,y)
        try:
            if not all(isfinite(value) and abs(value)<=100000. for value in point):
                raise ValueError('Koordinatlar ±100.000 mm aralığında olmalı.')
            if self.picks_objects():
                self.accept_target(point)
            elif key=='line' and self.pending:
                self.extend_line(point)
            elif key=='fillet':
                self.finish_construction(fillet(self.entities,point,self.radius.value()))
            else:
                points = [*self.pending,point]
                if key!='line' and len(points)==len(METHODS[key][self.method].steps):
                    additions = construction(key,self.method,points,self.radius.value())
                    self.finish_construction([*self.entities,*additions])
                else:
                    if self.pending and distance(self.pending[-1],point)<=1e-7:
                        raise ValueError('Bir önceki noktadan farklı bir nokta seçin.')
                    self.pending = points
                    self.update_tools()
        except ValueError as error:
            self.note.setText(str(error))
            return False
        self.last_point = point
        return True

    def extend_line(self,point):
        if distance(self.pending[-1],point)<=1e-7:
            raise ValueError('Çizgi için farklı bir bitiş noktası seçin.')
        edge = Line(self.pending[-1],point)
        if point==self.pending[0]:
            if self.line_steps<2:
                raise ValueError('Kapalı kontur için en az üç kenar çizin.')
            self.finish_construction([*self.entities,edge])
        else:
            self.line_steps += 1
            self.pending = [self.pending[0],point]
            self.commit([*self.entities,edge])

    def picks_objects(self):
        return self.method in ('two_lines','tangent') or self.active_tool in self.TARGET_TOOLS

    def target_count(self):
        return 1 if self.measures_length() else 2

    def keeps_limit(self):
        """LibreCAD keeps the limit after a trim or extend so several entities can follow it."""
        return (self.active_tool,self.method) in (('trim','single'),('extend','boundary'))

    def target_at(self,point):
        excluded = self.first_target[0] if self.first_target is not None else None
        any_kind = self.method=='tangent' or self.active_tool in self.TARGET_TOOLS
        candidates = ((distance_to_entity(entity,point),i) for i,entity in enumerate(self.entities)
                      if i!=excluded and (any_kind or isinstance(entity,Line)))
        gap,index = min(candidates,default=(float('inf'),None))
        return index if gap<=7/self.view.transform().m11() else None

    def accept_target(self,point):
        hit = self.target_at(point)
        if hit is None:
            raise ValueError('Konturun üzerinde geçerli bir nesne seçin.')
        if self.first_target is None and self.target_count()==2:
            self.first_target = hit,point
            self.view.set_selection((self.entities[hit],),())
            self.update_tools()
        elif self.keeps_limit() or self.target_count()==1:
            self.commit(self.construct_from_targets(hit,point))
            self.view.show_creation_preview((),())
            limit = (self.entities[self.first_target[0]],) if self.first_target is not None else ()
            self.view.set_selection(limit,())
        else:
            self.finish_construction(self.construct_from_targets(hit,point))

    def construct_from_targets(self,hit,point):
        key,method = self.active_tool,self.method
        if key=='extend' and method in ('amount','total'):
            return lengthen(self.entities,hit,point,self.amount.value(),total=method=='total')
        first,first_pick = self.first_target
        if key=='trim':
            if method=='single':
                return trim(self.entities,first,hit,point)
            return trim_two(self.entities,first,first_pick,hit,point)
        if key=='extend':
            return extend(self.entities,first,hit,point)
        if method=='two_lines':
            return fillet_pair(self.entities,first,first_pick,hit,point,self.radius.value())
        circle = tangent_circle(self.entities[first],first_pick,self.entities[hit],point,self.radius.value())
        return [*self.entities,circle]

    def finish_construction(self,entities):
        self.pending.clear()
        self.first_target = None
        self.line_steps = 0
        self.diameter_override = None
        self.pointer = None
        self.view.set_readout(None)
        self.clear_snap()
        self.commit(entities)

    def close_contour(self):
        if self.line_steps>=2:
            self.accept_point(*self.pending[0])

    def cancel_points(self):
        self.pending.clear(); self.line_steps = 0
        if self.first_target is not None:
            self.first_target = None
            self.view.set_selection((),())
        self.diameter_override = None
        self.pointer = None
        self.view.set_readout(None)
        self.clear_snap()
        self.view.show_creation_preview((),())
        self.update_tools()

    def escape(self):
        if self.active_tool=='select':
            if not self.selection.cancel():
                self.selection.select(())
        elif self.pending or self.first_target is not None:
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
            if (self.pending and not self.line_steps) or (self.first_target is not None and not self.keeps_limit()):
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
