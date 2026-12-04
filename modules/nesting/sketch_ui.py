"""Small 2D drawing surface for creating a part inside the nesting workspace."""

from math import atan2, ceil, degrees, floor, isfinite
from pathlib import Path
import re

from dataclasses import replace

from ezdxf.colors import aci2rgb
from PySide6.QtCore import QEvent, QLineF, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QFontMetricsF, QKeySequence, QTransform, QPainter, QPainterPath, QPainterPathStroker, QPen, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QGraphicsScene, QGraphicsView, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLayout, QLineEdit,
    QMenu, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from gui_qt.components import ElidedLabel, button, label
from gui_qt.icons import icon
from gui_qt.theme import COLORS
from shared.numbers import parse
from .sketch import Arc, Circle, Curve, Line, distance, distance_to_entity, drawn_part, fillet, save_sketch_dxf
from .sketch_blocks import Insertion, exploded, regenerate_inserts, ACI_COLORS, LAYERS, LINETYPES, LINEWEIGHTS, Pen, with_pen, checked_layer_name, color_named, color_title, inherit_pens, renamed_pens, insert_block, layer_named, layer_of, locked_change, make_block, remove_block, rename_block
from .sketch_polyline import delete_between, delete_node, join, offset_chain, trim_segments
from .sketch_construction import METHODS, orthogonal_tangent, bisector_lines, circle_with_radius, line_construction, orthogonal_line, relative_line, tangent_arc, tangent_between, tangent_from_point,\
     circle_by_arc, construction, coordinate, ellipse_inscribed, fillet_pair, tangent_circle_through, position, scalar, tangent_circle
from .sketch_annotation import ALIGNMENTS, FONTS, GUIDE_LAYER, AngularDimension, Guide, Hatch, Leader, Mark, Note, RadialDimension, Segment, angular_dimension, guide_segment, guide_through, hatch_at, layout, leader, leader_points_left, linear_dimension, nearest_annotation
from .sketch_properties import properties, with_properties
from .sketch_info import entity_distance, entity_length, line_angle, point_distance, polygon_area, total_length
from .sketch_modify import crossed_by, extend, length, lengthen, reversed_entity, trim, trim_two
from .sketch_transform import (bevel, distance_to_support, divide, mirror_copy, move_copy, move_rotate_copy, offset,
                               rotate_copy, rotate_two_copy,
                               scale_copy, stretch)
from .sketch_extras import (ANCHORS, CORNERS, CROSS_MODES, EDGE_MODES, EDGES, JOIN_EDGES, TICK_SNAPS, break_divide, cross, duplicated,
                            freehand, letters, line_join, line_points, nearest_parabola, parabola_focus, parabolas_through,
                            point_to_line, rectangle_at, slice_divide, star)
from .sketch_rulers import CoordinateRuler, RULER_HEIGHT, RULER_WIDTH, draw_coordinates, measurement, ruler_spacing
from .sketch_selection import SketchSelection
from .sketch_snap import DEFAULT_SNAPS, SNAP_MODES, distance_point, grid_point, snap_point


def checked_menu_text(action, title):
    # Windows menus use the same space for an icon and a native check.
    return f"{'☑' if action.isChecked() else '☐'}  {title}"


def entity_path(entities):
    path = QPainterPath()
    for entity in entities:
        if isinstance(entity,Curve):
            path.moveTo(entity.points[0][0],-entity.points[0][1])
            for x,y in entity.points[1:]:
                path.lineTo(x,-y)
        elif isinstance(entity,Line):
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


def annotation_paths(annotations):
    """(segments, filled text) paths of dimensions and notes in scene units (y flipped)."""
    lines, text = QPainterPath(), QPainterPath()
    fonts = {}
    for item in annotations:
        family = FONTS.get(getattr(item,'font','standard'),FONTS['standard'])[3]
        if family not in fonts:
            font = QFont(family) if family else QFont()
            font.setPixelSize(100)
            fonts[family] = font,QFontMetricsF(font).capHeight() or 70.
        font,cap = fonts[family]
        segments,anchor,angle,content = layout(item)
        for start,end in segments:
            lines.moveTo(start[0],-start[1])
            lines.lineTo(end[0],-end[1])
        glyphs = QPainterPath()
        rows = content.split('\n')
        vertical,_,horizontal = getattr(item,'align','bottom_left').partition('_')
        last = (len(rows)-1)*cap*1.6
        shift = {'top':cap,'middle':(cap-last)/2}.get(vertical,-last) if isinstance(item,Note) else 0.
        for row,line in enumerate(rows):                       # multi-line notes: rows 1,6 × height apart
            run = QPainterPath()
            run.addText(0,row*cap*1.6+shift,font,line)
            if isinstance(item,Note) and horizontal!='left':      # LibreCAD alignment, row by row
                run.translate(-run.boundingRect().width()*(.5 if horizontal=='center' else 1.),0.)
            glyphs.addPath(run)
        width = glyphs.boundingRect().width()
        centred = not isinstance(item,(Note,Leader))
        transform = QTransform()
        transform.translate(anchor[0],-anchor[1])
        transform.rotate(-angle)
        transform.scale(item.height/cap,item.height/cap)
        right = isinstance(item,Leader) and leader_points_left(item)     # text ends at a leader turning left
        transform.translate(-width/2 if centred else -width if right else 0.,0.)
        text.addPath(transform.map(glyphs))
    return lines, text


KEEP = '__değiştirme__'                         # attribute left as it is (Nitelikler, several entities)
LINE_STYLES = {'DASHED':Qt.DashLine,'CENTER':Qt.DashDotLine,'DOT':Qt.DotLine}


def scale_factor(center, reference, target):
    """LibreCAD 2.2.1.6 isotropic scale by points: the target is projected on the centre–reference line."""
    dx,dy = reference[0]-center[0],reference[1]-center[1]
    factor = ((target[0]-center[0])*dx+(target[1]-center[1])*dy)/(dx*dx+dy*dy)
    if factor<=1e-9:
        raise ValueError('Hedef nokta, merkezden referans noktası yönünde olmalı.')
    return factor


class SketchView(QGraphicsView):
    hidden_layers = frozenset()
    pointClicked = Signal(float,float,bool)
    pointMoved = Signal(float,float,bool)
    shiftChanged = Signal(bool)
    commandTyped = Signal(str)
    confirmed = Signal()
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
        self.view_history = []                        # LibreCAD zoom previous (zv)
        self.grips = ()
        self.selection_window = None
        self.edit_preview = False
        self.snap_marker = None
        self.relative_zero = ((0.,0.),False)          # LibreCAD relative zero: point, locked
        self.outline = self.scene().addPath(QPainterPath(),self.pen('text'))
        self.selected = self.scene().addPath(QPainterPath(),self.pen('accent',width=2.7))
        self.preview = self.scene().addPath(QPainterPath(),self.pen('accent',Qt.DashLine))
        self.guide = self.scene().addPath(QPainterPath(),self.pen('muted',Qt.DashLine,width=1.))
        self.annotation_lines = self.scene().addPath(QPainterPath(),self.pen('muted',width=1.))
        self.guide_lines = self.scene().addPath(QPainterPath(),self.pen('muted',Qt.DashDotLine,width=1.))
        self.annotation_text = self.scene().addPath(QPainterPath(),Qt.NoPen,QColor(self.colors['muted']))
        self.annotation_draft = self.scene().addPath(QPainterPath(),self.pen('accent',Qt.DashLine,width=1.))
        self.styled = []                              # entities with their own colour / line type
        self.drawn = ((),())

    def set_annotations(self, annotations):
        annotations = [item for item in annotations if layer_of(item) not in self.hidden_layers]
        lines,text = annotation_paths([item for item in annotations if not isinstance(item,(Guide,Segment))])
        self.guide_lines.setPath(annotation_paths([item for item in annotations if isinstance(item,(Guide,Segment))])[0])
        self.annotation_lines.setPath(lines)
        self.annotation_text.setPath(text)
        self.show_annotation_preview(())

    def show_annotation_preview(self, annotations):
        lines,text = annotation_paths(annotations)
        lines.addPath(text)
        self.annotation_draft.setPath(lines)

    def set_appearance(self, appearance):
        self.colors = COLORS[appearance]
        self.setBackgroundBrush(QColor(self.colors['canvas']))
        self.outline.setPen(self.pen('text'))
        self.selected.setPen(self.pen('accent',width=2.7))
        self.preview.setPen(self.pen('accent',Qt.DashLine))
        self.guide.setPen(self.pen('muted',Qt.DashLine,width=1.))
        self.annotation_lines.setPen(self.pen('muted',width=1.))
        self.guide_lines.setPen(self.pen('muted',Qt.DashDotLine,width=1.))
        self.annotation_text.setBrush(QColor(self.colors['muted']))
        self.annotation_draft.setPen(self.pen('accent',Qt.DashLine,width=1.))
        self.draw_styled()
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

    def remember_view(self):
        self.view_history = [*self.view_history[-19:],(QTransform(self.transform()),
                                                        self.mapToScene(self.viewport().rect().center()))]

    def previous_view(self):
        """LibreCAD Zoom previous (``zv``): the view before the last zoom or pan."""
        if not self.view_history:
            return False
        transform,center = self.view_history.pop()
        self.setTransform(transform)
        self.centerOn(center)
        self.refresh_rulers()
        return True

    def zoom_window(self,first,second):
        """LibreCAD Zoom window (``zw``): the rectangle of two world points fills the view."""
        rect = QRectF(QPointF(first[0],-first[1]),QPointF(second[0],-second[1])).normalized()
        if rect.width()<=1e-9 or rect.height()<=1e-9:
            raise ValueError('Yakınlaştırma penceresinin iki köşesi farklı X ve Y değerlerinde olmalı.')
        self.remember_view()
        self.fitInView(rect,Qt.KeepAspectRatio)
        self.refresh_rulers()

    def pan_between(self,first,second):
        """LibreCAD Zoom pan (``zp``): the drawing moves so ``first`` lands on ``second``."""
        self.remember_view()
        center = self.mapToScene(self.viewport().rect().center())
        self.centerOn(center+QPointF(first[0]-second[0],-(first[1]-second[1])))
        self.refresh_rulers()

    def fit(self):
        """Zoom to the drawing together with its dimensions, text and points."""
        if self.isVisible():
            self.remember_view()
        paths = [path for path in (self.current_path,self.annotation_lines.path(),self.annotation_text.path())
                 if not path.isEmpty()]
        bounds = QRectF()
        for path in paths:
            bounds = bounds.united(path.boundingRect())
        if not paths:
            bounds = QRectF(-20,-170,280,190)
        else:
            padding = max(1.,max(bounds.width(),bounds.height())*.12)
            bounds = bounds.adjusted(-padding,-padding,padding,padding)
        self.fitInView(bounds,Qt.KeepAspectRatio)
        self.refresh_rulers()

    def set_entities(self, entities, looks=None):
        """Draw the entities; ``looks`` gives each one's (ACI colour, line type), None meaning the theme pen."""
        entities = list(entities)
        looks = list(looks) if looks is not None else [(None,None)]*len(entities)
        self.drawn = entities,looks
        self.current_path = entity_path(entities)
        self.draw_styled()
        self.show_creation_preview((),())

    def draw_styled(self):
        entities,looks = self.drawn
        groups = {}
        for entity,look in zip(entities,looks):
            groups.setdefault(look,[]).append(entity)
        self.outline.setPath(entity_path(groups.pop((None,None),[])))
        for item in self.styled:
            self.scene().removeItem(item)
        self.styled = []
        for (color,linetype),members in groups.items():
            pen = self.pen('text',LINE_STYLES.get(linetype,Qt.SolidLine))
            if color is not None:
                pen.setColor(QColor(*aci2rgb(color)))
            item = self.scene().addPath(entity_path(members),pen)
            item.setZValue(-1)
            item.setOpacity(self.outline.opacity())
            self.styled.append(item)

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
        for item in self.styled:
            item.setOpacity(self.outline.opacity())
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
        (zx,zy),locked = self.relative_zero
        size = 6 / self.transform().m11()
        painter.setPen(self.pen('accent' if locked else 'muted',width=1.))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(zx,-zy),size,size)
        painter.drawLine(QPointF(zx-1.6*size,-zy),QPointF(zx+1.6*size,-zy))
        painter.drawLine(QPointF(zx,-zy-1.6*size),QPointF(zx,-zy+1.6*size))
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
            self.remember_view()
            self.scale(factor,factor)
            self.refresh_rulers()
        event.accept()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Shift and not event.isAutoRepeat():
            self.shiftChanged.emit(True)
        if event.key() in (Qt.Key_Return,Qt.Key_Enter) and not event.modifiers() & ~Qt.KeypadModifier:
            self.confirmed.emit()
            event.accept()
            return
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


class WrapRow(QLayout):
    """Tool options on one line while they fit; in a narrow window the rest wraps onto the next line.

    A caption never leaves the value it names, and every control keeps its preferred width (readable)."""

    def __init__(self,parent=None):
        super().__init__(parent)
        self.items = []

    def addItem(self,item):
        self.items.append(item)

    def addStretch(self,_stretch=0):
        """Left-aligned anyway; kept so the row reads like the QHBoxLayout it replaced."""

    def count(self):
        return len(self.items)

    def itemAt(self,index):
        return self.items[index] if 0<=index<len(self.items) else None

    def takeAt(self,index):
        return self.items.pop(index) if 0<=index<len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self,width):
        return self.place(QRect(0,0,width,0),False)

    def setGeometry(self,rect):
        super().setGeometry(rect)
        self.place(rect,True)

    def groups(self):
        groups = []
        for item in self.items:
            if item.isEmpty():
                continue
            if groups and len(groups[-1])==1 and isinstance(groups[-1][0].widget(),QLabel):
                groups[-1].append(item)                    # caption + its value
            else:
                groups.append([item])
        return groups

    def group_width(self,group):
        return sum(item.sizeHint().width() for item in group)+self.spacing()*(len(group)-1)

    def place(self,rect,apply):
        margins,gap = self.contentsMargins(),self.spacing()
        width = rect.width()-margins.left()-margins.right()
        lines,line,used = [],[],0
        for group in self.groups():
            need = self.group_width(group)
            if line and used+need>width:
                lines.append(line); line,used = [],0
            line.append(group); used += need+gap
        if line:
            lines.append(line)
        y = rect.y()+margins.top()
        for number,line in enumerate(lines):
            height = max(item.sizeHint().height() for group in line for item in group)
            if apply:
                x = rect.x()+margins.left()
                for group in line:
                    for item in group:
                        size = item.sizeHint()
                        item.setGeometry(QRect(x,y+(height-size.height())//2,size.width(),size.height()))
                        x += size.width()+gap
            y += height+(gap if number<len(lines)-1 else 0)
        return y-rect.y()+margins.bottom()

    def sizeHint(self):
        margins,groups = self.contentsMargins(),self.groups()
        width = sum(self.group_width(group) for group in groups)+self.spacing()*max(0,len(groups)-1)
        height = max((item.sizeHint().height() for group in groups for item in group),default=0)
        return QSize(width+margins.left()+margins.right(),height+margins.top()+margins.bottom())

    def minimumSize(self):
        margins = self.contentsMargins()
        widest = max((self.group_width(group) for group in self.groups()),default=0)
        height = max((item.sizeHint().height() for group in self.groups() for item in group),default=0)
        return QSize(widest+margins.left()+margins.right(),height+margins.top()+margins.bottom())


class SketchPage(QWidget):
    TOOLS = (('Seç','select'),('Çizgi','line'),('Daire','circle'),('Yay','arc'),('Dikdörtgen','rectangle'),
             ('Çokgen','polygon'),('Eğri','curve'),('Nokta','point'))
    COMMANDS = {
        'l':('line','chain'),'li':('line','chain'),'line':('line','chain'),'çizgi':('line','chain'),
        'aline':('line','angle'),'lh':('line','horizontal'),'lv':('line','vertical'),'bi':('line','bisector'),
        'pl':('line','polyline'),'polyline':('line','polyline'),'çokluçizgi':('line','polyline'),
        'lt':('line','tangent_point'),'lc':('line','tangent_circles'),'or':('line','orth_tangent'),'linetancper':('line','orth_tangent'),'lr':('line','relative'),'xl':('line','construction'),'xline':('line','construction'),'yardımcı':('line','construction'),'lo':('line','orthogonal'),
        'c':('circle','center_point'),'circle':('circle','center_point'),'daire':('circle','center_point'),
        '2p':('circle','diameter_points'),'3p':('circle','through_points'),'ttr':('circle','tangent'),
        'pp':('polygon','center_corner'),'pv':('polygon','center_side'),'p2':('polygon','two_corners'),
        'polygon':('polygon','center_corner'),'çokgen':('polygon','center_corner'),
        'c2':('circle','diameter_points'),'c3':('circle','through_points'),'cr':('circle','fixed_radius'),
        'a3':('arc','through_points'),'at':('arc','tangential'),
        'a':('arc','through_points'),'arc':('arc','through_points'),'yay':('arc','through_points'),
        'rec':('rectangle','corners'),'rectang':('rectangle','corners'),'dikdörtgen':('rectangle','corners'),
        'f':('fillet','two_lines'),'fi':('fillet','two_lines'),'fillet':('fillet','two_lines'),'radyüs':('fillet','two_lines'),
        'select':('select',None),'seç':('select',None),
        # Long and alternative LibreCAD 2.2.1.6 names (rs_commands.cpp); the short GOKWORKS ones stay.
        'line2p':('line','chain'),'lineang':('line','angle'),'linehor':('line','horizontal'),'linever':('line','vertical'),
        'linerec':('rectangle','corners'),'re':('rectangle','corners'),'rect':('rectangle','corners'),
        'rect2':('rectangle','corners'),'re2':('rectangle','corners'),'rect3':('rectangle','rotated'),'re3':('rectangle','rotated'),
        'linepar':('offset','side'),'lineoff':('offset','side'),'pa':('offset','side'),'ll':('offset','side'),
        'lineparthro':('offset','through'),'lp':('offset','through'),'ptp':('offset','through'),
        'linebisect':('line','bisector'),'bisect':('line','bisector'),'linetancp':('line','tangent_point'),'tanpc':('line','tangent_point'),
        'linetan2c':('line','tangent_circles'),'lineperp':('line','orthogonal'),'ortho':('line','orthogonal'),
        'linerelang':('line','relative'),'angleline':('line','angle'),
        'polygoncencor':('polygon','center_corner'),'polycp':('polygon','center_corner'),'pcp':('polygon','center_corner'),
        'polygoncentan':('polygon','center_side'),'polyct':('polygon','center_side'),
        'polygon2v':('polygon','two_corners'),'poly2':('polygon','two_corners'),
        'ci':('circle','center_point'),'circle2p':('circle','diameter_points'),'c2p':('circle','diameter_points'),
        'circle3p':('circle','through_points'),'c3p':('circle','through_points'),'circlecr':('circle','fixed_radius'),'ccr':('circle','fixed_radius'),
        'ar':('arc','center_ccw'),'arc3p':('arc','through_points'),'arctan':('arc','tangential'),
        'ds':('dimension','aligned'),'dimaligned':('dimension','aligned'),'dl':('dimension','horizontal'),'dimlinear':('dimension','horizontal'),
        'dimhorizontal':('dimension','horizontal'),'dimvertical':('dimension','vertical'),'dimradius':('dimension','radius'),
        'dimradial':('dimension','radius'),'dimdiameter':('dimension','diameter'),'dimdiametric':('dimension','diameter'),
        'dan':('dimension','angular'),'dimleader':('text','leader'),'mtext':('text','place'),'mtxt':('text','place'),'txt':('text','place'),
        'modmove':('transform','move'),'modrotate':('transform','rotate'),'modscale':('transform','scale'),'modmirror':('transform','mirror'),
        'modmovrot':('transform','move_rotate'),'mod2rot':('transform','rotate_two'),'modoffset':('offset','side'),
        'modbevel':('fillet','bevel'),'bev':('fillet','bevel'),'modfillet':('fillet','two_lines'),'moddivide':('divide','point'),
        'modstretch':('transform','stretch'),'linejoin':('trim','join'),'lj':('trim','join'),
        'infodistance':('info','distance'),'dpp':('info','distance'),'infodistep':('info','point_entity'),'dep':('info','point_entity'),
        'infoangle':('info','angle'),'infoarea':('info','area'),
        # LibreCAD 2.2.1 aliases next to the GOKWORKS/AutoCAD ones.
        'tm':('trim','single'),'trim':('trim','single'),'modtrim':('trim','single'),'kırp':('trim','single'),'kirp':('trim','single'),
        't2':('trim','both'),'tm2':('trim','both'),'modtrim2':('trim','both'),'kırp2':('trim','both'),'kirp2':('trim','both'),
        'ex':('extend','boundary'),'extend':('extend','boundary'),'uzat':('extend','boundary'),
        'le':('extend','amount'),'lengthen':('extend','amount'),'modlengthen':('extend','amount'),
        'boy':('extend','amount'),'boyt':('extend','total'),
        'mv':('transform','move'),'move':('transform','move'),'taşı':('transform','move'),'tasi':('transform','move'),
        'mr':('transform','move_rotate'),'r2':('transform','rotate_two'),'rotate2':('transform','rotate_two'),'moverotate':('transform','move_rotate'),
        'ro':('transform','rotate'),'rotate':('transform','rotate'),'döndür':('transform','rotate'),
        'sz':('transform','scale'),'scale':('transform','scale'),'ölçekle':('transform','scale'),
        'mi':('transform','mirror'),'mirror':('transform','mirror'),'aynala':('transform','mirror'),
        'ss':('transform','stretch'),'stretch':('transform','stretch'),'gerdir':('transform','stretch'),
        'mo':('offset','side'),'moff':('offset','side'),'offset':('offset','side'),'ötele':('offset','side'),
        'ch':('fillet','bevel'),'bevel':('fillet','bevel'),'chamfer':('fillet','bevel'),'pah':('fillet','bevel'),
        'da':('dimension','angular'),'dh':('dimension','horizontal'),'dv':('dimension','vertical'),
        'dimangular':('dimension','angular'),'açıölçü':('dimension','angular'),
        'dr':('dimension','radius'),'dd':('dimension','diameter'),'dim':('dimension','aligned'),'olcu':('dimension','aligned'),
        'ölçü':('dimension','aligned'),
        'ha':('text','hatch'),'hatch':('text','hatch'),'tara':('text','hatch'),'tarama':('text','hatch'),
        'ld':('text','leader'),'leader':('text','leader'),'kılavuz':('text','leader'),'tx':('text','place'),'mt':('text','place'),'text':('text','place'),
        'yazı':('text','place'),
        'dist':('info','distance'),'distance':('info','distance'),'mesafe':('info','distance'),'bilgi':('info','distance'),
        'len':('info','length'),'uzunluk':('info','length'),'ang':('info','angle'),'açıölç':('info','angle'),
        'area':('info','area'),'alan':('info','area'),
        'ip':('info','point_entity'),'dpe':('info','point_entity'),'öğemesafe':('info','point_entity'),
        'id':('info','distance'),'ii':('info','point_entity'),'ia':('info','angle'),'aa':('info','area'),
        'ea':('curve','ellipse_axes'),'ellipsec2p':('curve','ellipse_axes'),'el':('curve','ellipse_axes'),'elips':('curve','ellipse_axes'),
        'ae':('curve','ellipse_arc'),'arcellc2ax':('curve','ellipse_arc'),'eliptikyay':('curve','ellipse_arc'),
        'ef':('curve','ellipse_foci'),'ellipse3p':('curve','ellipse_foci'),
        'e3':('curve','ellipse_center3'),'ellipsec3p':('curve','ellipse_center3'),
        'e4':('curve','ellipse_points4'),'ellipse4p':('curve','ellipse_points4'),
        'ei':('curve','ellipse_lines'),'ie':('curve','ellipse_lines'),'ellipseinscribed':('curve','ellipse_lines'),
        'eb':('curve','ellipse_box'),'elipskutu':('curve','ellipse_box'),
        'spl':('curve','spline_control'),'sf':('curve','spline_control'),'spline':('curve','spline_control'),
        'sp':('curve','spline_points'),'stp':('curve','spline_points'),'spline2':('curve','spline_points'),'eğri':('curve','spline_points'),
        'tc':('circle','tangent'),'circletan2cr':('circle','tangent'),
        'cc':('circle','two_points_radius'),'circle2pr':('circle','two_points_radius'),
        'td':('circle','tangent_two_points'),'circletan2p':('circle','tangent_two_points'),
        'tr':('circle','tangent_two_point'),'circletan2cp':('circle','tangent_two_point'),
        't3':('circle','tangent_three'),'ct3':('circle','tangent_three'),'tan3':('circle','tangent_three'),
        'circletan3':('circle','tangent_three'),'cba':('circle','by_arc'),'circlebyarc':('circle','by_arc'),
        'po':('point','single'),'point':('point','single'),'nokta':('point','single'),
        # LibreCAD 2.2.1.6 additions: star, re1, p2l, fh, parabolas, lpoints, cross, break/divide, slice, dup, xt.
        'st':('polygon','star'),'star':('polygon','star'),'yıldız':('polygon','star'),
        're1':('rectangle','one_point'),'rect1':('rectangle','one_point'),
        'p2l':('line','point_to_line'),'point2line':('line','point_to_line'),
        'fh':('line','freehand'),'fhl':('line','freehand'),'free':('line','freehand'),'serbest':('line','freehand'),
        'pl4':('curve','parabola4'),'parabola4p':('curve','parabola4'),'parabol':('curve','parabola4'),
        'plfd':('curve','parabola_focus'),'parabolafd':('curve','parabola_focus'),
        'lpoints':('point','line_points'),'linepoints':('point','line_points'),
        'cx':('point','cross'),'cross':('point','cross'),'artı':('point','cross'),
        'sll':('divide','slice'),'slicel':('divide','slice'),'slc':('divide','slice_circle'),'slicec':('divide','slice_circle'),
        'dilimle':('divide','slice'),
        'bd':('divide','break'),'breakdivide':('divide','break'),'kır':('divide','break'),
        'dup':('transform','duplicate'),'duplicate':('transform','duplicate'),'çoğalt':('transform','duplicate'),
        'xt':('text','explode'),'modexpltext':('text','explode'),'harfler':('text','explode'),
        'pi':('divide','point'),'plineadd':('divide','point'),
        'pd':('divide','node_delete'),'plinedel':('divide','node_delete'),
        'pr':('divide','node_between'),'plinedeltwn':('divide','node_between'),
        'pt':('divide','segments'),'plinetrm':('divide','segments'),
        'pe':('offset','chain'),'plinepar':('offset','chain'),
        'pn':('line','polyline'),'plineapp':('line','polyline'),
        'bc':('block','create'),'blockcreate':('block','create'),'blokoluştur':('block','create'),
        'ib':('block','insert'),'blockinsert':('block','insert'),'blokekle':('block','insert'),
        'be':('block','edit'),'blockedit':('block','edit'),'blokdüzenle':('block','edit'),
        'di':('divide','point'),'div':('divide','point'),'cut':('divide','point'),'böl':('divide','point'),
    }
    SELECTION_COMMANDS = {'er':'delete','del':'delete','erase':'delete','sil':'delete',
                          'md':'revert','rev':'revert','revert':'revert','yönçevir':'revert',
                          'jo':'join','join':'join','pj':'join','plinejoin':'join','birleştir':'join',
                          'sa':'all','selectall':'all','tümü':'all','is':'invert','invertselect':'invert','tersseç':'invert',
                          'tn':'none','deselectall':'none','seçimikaldır':'none','kesişenseç':'crossing','selectintersected':'crossing',
                          'modrevert':'revert','modproperties':'properties','prop':'properties',
                          'modattr':'attributes','attr':'attributes','modexplode':'explode','moddelete':'delete',
                          'mp':'properties','properties':'properties','özellik':'properties','ozellik':'properties',
                          'ma':'attributes','attributes':'attributes','nitelik':'attributes',
                          'xp':'explode','explode':'explode','patlat':'explode'}
    TARGET_TOOLS = ('trim','extend','offset','divide')
    # Circle methods that pick entities, then points: (entities, points).
    CIRCLE_PICKS = {'tangent_two_points':(1,2),'tangent_two_point':(2,1),'tangent_three':(3,0),'by_arc':(1,0),
                    'ellipse_lines':(4,0)}
    INFO_TARGETS = ('length','angle')

    HELP = ('Komutlar: L çizgi · PL çoklu çizgi (Yay kutusu) · C daire · 2P/3P/TTR daire yöntemleri · A yay · AT teğet yay · PO nokta · REC dikdörtgen · F radyüs · '
            'TM kırp · T2 iki öğeyi kırp · EX uzat · LE boy değiştir (eksi kısaltır) · BOYT toplam uzunluk · '
            'EA elips · AE eliptik yay · EI dört çizgiye teğet elips · EB kutuya elips · EF/E3/E4 elips · SPL/SP spline · ALINE açılı, LH/LV yatay/dikey, BI açıortay, LT teğet, LC iki daireye teğet, LO dik çizgi, OR çizgiye dik daireye teğet, LR çizgiye göre açılı, XL yardımcı çizgi · PP/PV/P2 çokgen (sayı: kenar) · DS/DH/DV/DR/DD hizalı/yatay/dikey/yarıçap/çap ölçü, DA açı ölçüsü · TX yazı · LD kılavuz · ID/DIST mesafe · IP/II nokta-öğe mesafesi · LEN uzunluk (seçimde toplam) · IA açı · AA alan · MV taşı · MR taşı ve döndür · R2 iki merkezli döndür · RO döndür · SZ ölçekle · MI aynala · SS gerdir · MO ötele · CH pah · DI böl · '
            'N sayı kopya · ER sil · MD yön çevir (seçime) · SA tümünü seç · TN seçimi kaldır · KESİŞENSEÇ çizginin kestiklerini seç · MP özellikler · IS seçimi ters çevir · '
            'BC/IB blok oluştur/ekle · BR yeniden adlandır · BLOKSİL bloğu sil · LA <katman> göster/gizle (yalnız LA: açılı çizgi) · KATMAN liste · LK katman kilidi · SEÇ seçim · C (çizgide) konturu kapat · U geri al · R/RD yinele · ESC iptal · K bütün komutları bitir · ZA sığdır · ZW pencere · ZV önceki görünüm · ZP kaydır · RG yeniden çiz · SE/SM/SC/SI/NP yakalama türü, SG [aralık] ızgara, SD [mesafe] mesafe, SMM [%] elle orta, SNAPEXCL tek tür, SO serbest · RR/RN Ortho aç/kapat, RH/RV yalnız yatay/dikey · DP çizim ayarları. '
            'LibreCAD ek araçlar: ST yıldız · RE1 tek noktadan dikdörtgen · P2L noktadan çizgiye · OLINE çizgiye dik · FH serbest çizim · SL/SLX/SLY yılan çizgi · PL4/PLFD parabol · LPOINTS çizgi üstünde noktalar · CX merkez artısı · BD kır/böl, GL boşluk · SLL/SLC dilimle · LJ çizgileri birleştir · DUP çoğalt · XT yazıyı harflere ayır. '
            'Nokta: X,Y · @X,Y göreli · @mesafe<açı · RZ X,Y göreli sıfır, RZL kilitle. Daire/radyüs: R değer, D değer (çap). '
            'Tuşlar: F3 nesne yakalama · F8 Ortho · F12 dinamik giriş · Ctrl+Z / Ctrl+Y.')

    def __init__(self, nesting):
        super().__init__(nesting)
        self.nesting = nesting
        self.setObjectName('nestingDrawing')
        self.entities, self.past, self.future = [],[],[]
        self.pens = []                            # LibreCAD layer/pen of each entity, aligned with entities
        self.current_pen = Pen()
        self.annotations = []                     # dimensions and text, never cut
        self.pending = []
        self.last_point = (0.,0.)                 # relative zero for @ coordinates
        self.relative_locked = False
        self.crossing_points = None               # Seç › kesişenleri seç (SI): points of the line
        self.first_target = None
        self.dimension_lines = []                 # lines picked for an angular dimension
        self.modify_indices, self.modify_ready = set(), False
        self.method_ids = {tool:next(iter(methods)) for tool,methods in METHODS.items()}
        self.diameter_override = None
        self.dynamic_input = nesting.settings.get('nesting_sketch_dynamic_input',True) is not False
        self.line_steps = 0
        self.circle_picks = []
        self.snake_axis = None                    # LibreCAD slx / sly: 0 next segment along X, 1 along Y
        self.restriction = None                   # LibreCAD rh / rv
        self.grid_step = 10.                      # LibreCAD sg grid (mm)
        self.snap_length = 10.                    # LibreCAD sd snap distance (mm)
        self.middle_ratio = .5                    # LibreCAD smm percentage
        self.snap_exclusive = False               # LibreCAD snapexcl: one object snap at a time
        self.view_pick = None                     # (command, points) of zw / zp / smm, taken before the tool
        self.blocks = {}
        self.inserts = {}                         # referenced inserts: id → Insertion (Pen.insert of its entities)
        self.block_source = ()
        self.hidden_layers = set()
        self.locked_layers = set()
        self.user_layers = {}                     # LibreCAD layer list: user layer name → ACI colour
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
        panel.addWidget(self.build_ribbon())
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
        self.view.confirmed.connect(self.confirm_key)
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
        """Options of the active step on the left, live X/Y and Sığdır on the right."""
        status = QFrame()
        status.setObjectName('sketchStatus')
        rows = QVBoxLayout(status)
        rows.setContentsMargins(0,3,0,0)
        rows.setSpacing(3)
        self.options_row = QHBoxLayout()           # used only when the options do not fit beside X/Y
        self.options_row.setContentsMargins(0,0,0,0)
        rows.addLayout(self.options_row)
        row = self.status_row = QHBoxLayout()
        row.setSpacing(3)
        rows.addLayout(row)
        self.options_box = self.build_options()
        row.addWidget(self.options_box)
        self.cursor_position = ElidedLabel()
        self.cursor_position.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.cursor_position,1)
        self.layer_button = self.command('Katmanlar','layers')
        self.layer_button.setPopupMode(QToolButton.InstantPopup)
        self.layer_button.setToolTip('Katmanları göster / gizle (LA), kilitle (LK); kullanıcı katmanı ekle (LAN), '
                                     'güncel katman (LAC), düzenle (LAR), sil (LAD).')
        layers = self.layer_menu = QMenu(self.layer_button)
        self.layer_actions = {}
        for name,title in LAYERS:
            action = layers.addAction(f'{title} · {name}')
            action.setCheckable(True)
            action.setChecked(True)
            action.setEnabled(name!='0')                   # the cut geometry always stays visible
            action.toggled.connect(lambda shown,name=name:self.show_layer(name,shown))
            self.layer_actions[name] = action
        self.layer_section = layers.addSeparator()
        self.current_menu = layers.addMenu('Güncel katman (LAC)')
        layers.addAction('Yeni katman… (LAN)').triggered.connect(lambda checked=False:self.ask_new_layer())
        layers.addAction('Katmanı düzenle… (LAR)').triggered.connect(lambda checked=False:self.ask_edit_layer())
        layers.addAction('Boş katmanı sil… (LAD)').triggered.connect(lambda checked=False:self.ask_delete_layer())
        locks = self.lock_menu = layers.addMenu('Kilitli katmanlar (LK)')
        self.lock_actions = {}
        for name,title in LAYERS:
            action = locks.addAction(title)
            action.setCheckable(True)
            action.toggled.connect(lambda locked,name=name:self.lock_layer(name,locked))
            self.lock_actions[name] = action
        self.user_layer_items, self.current_layer_actions = [], {}
        self.rebuild_layer_menu()
        self.layer_button.setMenu(layers)
        row.addWidget(self.layer_button)
        self.block_button = self.command('Bloklar','block')
        self.block_button.setPopupMode(QToolButton.InstantPopup)
        self.block_button.setToolTip('Seçimden blok oluştur (BC), blok ekle (IB), yeniden adlandır (BR), kitaplıktan sil (BD).')
        blocks = QMenu(self.block_button)
        for method,spec in METHODS['block'].items():
            action = blocks.addAction(spec.title)
            action.triggered.connect(lambda checked=False,method=method:self.choose_method('block',method))
        blocks.addSeparator()
        blocks.addAction('Bloğu yeniden adlandır…').triggered.connect(self.ask_block_rename)
        blocks.addAction('Bloğu kitaplıktan sil').triggered.connect(lambda checked=False:self.drop_block())
        self.block_button.setMenu(blocks)
        row.addWidget(self.block_button)
        self.fit_button = self.command('Sığdır','fit',self.view.fit)
        self.fit_button.setToolTip('Çizimi pencereye sığdırır.')
        row.addWidget(self.fit_button)
        self.status_frame = status
        self.fitting_status = False
        status.installEventFilter(self)
        return status

    def fit_status(self):
        """Narrow window: Katmanlar/Bloklar/Sığdır show icons only; still too narrow, options get a row of their own."""
        status = getattr(self,'status_frame',None)
        if status is None or self.fitting_status or status.width()<=0:
            return
        self.fitting_status = True
        try:
            buttons = (self.layer_button,self.block_button,self.fit_button)
            def needed():
                return (self.options_box.sizeHint().width()+sum(b.sizeHint().width() for b in buttons)
                        +self.cursor_position.minimumSizeHint().width()+4*self.status_row.spacing())
            for style in (Qt.ToolButtonTextBesideIcon,Qt.ToolButtonIconOnly):
                for button in buttons:
                    if button.toolButtonStyle()!=style:
                        button.setToolButtonStyle(style)
                if needed()<=status.width():
                    break
            wrapped = needed()>status.width()
            if wrapped!=(self.options_row.indexOf(self.options_box)>=0):
                (self.status_row if wrapped else self.options_row).removeWidget(self.options_box)
                if wrapped:
                    self.options_row.addWidget(self.options_box)
                else:
                    self.status_row.insertWidget(0,self.options_box)
        finally:
            self.fitting_status = False

    def build_snap_controls(self):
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
        enabled.toggled.connect(self.show_snap_checks)
        self.snap_indicators.toggled.connect(self.show_snap_checks)
        group.triggered.connect(self.show_snap_checks)
        self.show_snap_checks()
        self.set_snap_icons()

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

    def command(self,title,image,callback=None):
        control = QToolButton()
        control.setProperty('ribbonCommand',True)
        control.setProperty('sketchIcon','sketch_'+image)
        control.setText(title)
        control.setAccessibleName(title)
        control.setToolTip(title)
        control.setIcon(icon(control.property('sketchIcon'),self.view.colors['accent']))
        control.setIconSize(QSize(20,20))
        control.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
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

    def build_ribbon(self):
        """The tool groups in a strip whose minimum is the icon-only width, so the page (and the
        docks beside it) may shrink below the labelled width; ``fit_ribbon`` then drops the labels."""
        ribbon = QWidget(self)
        toolbar = self.build_toolbar()
        toolbar.setContentsMargins(0,0,0,0)
        ribbon.setLayout(toolbar)
        self.ribbon = ribbon
        self.ribbon_text_width = toolbar.minimumSize().width()
        for control in self.ribbon_buttons:
            control.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.fit_titles(False)
        for box in ribbon.findChildren(QGroupBox):
            box.layout().invalidate()       # hidden widgets do not invalidate their parents' layouts
            box.updateGeometry()
        toolbar.invalidate()
        ribbon.setMinimumWidth(toolbar.minimumSize().width())
        ribbon.installEventFilter(self)
        return ribbon

    def eventFilter(self,watched,event):
        if watched is getattr(self,'ribbon',None) and event.type()==QEvent.Resize:
            self.fit_ribbon()
        if watched is getattr(self,'status_frame',None) and event.type()==QEvent.Resize:
            self.fit_status()
        return super().eventFilter(watched,event)

    def build_toolbar(self):
        toolbar = QHBoxLayout()
        toolbar.setSpacing(5)

        self.ribbon_titles = []

        def section(title,short=None):
            box = QGroupBox(title,self)
            box.setToolTip(title)
            self.ribbon_titles.append((box,title,short))    # icon-only ribbon: titles must not widen groups
            grid = QGridLayout(box)
            grid.setContentsMargins(5,6,5,4)
            grid.setSpacing(2)
            toolbar.addWidget(box)
            return grid

        drawing = section('Çizim')
        editing = section('Düzenleme','Düzen')
        dimensioning = section('Ölçülendirme','Ölçü')
        choosing = section('Seçim','Seç')
        snapping = section('Yakalama','Yakala')
        self.tool_buttons = {}
        self.method_actions = {}
        modes = self.tool_group = QButtonGroup(self)

        def tool(title,key):
            control = self.command(title,key)
            control.setCheckable(True)
            modes.addButton(control)
            self.tool_buttons[key] = control
            if len(METHODS.get(key,())) > 1:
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
            elif key in METHODS:
                control.setToolTip(f'{title} · {next(iter(METHODS[key].values())).title}')
            return control

        for index,(title,key) in enumerate(self.TOOLS[1:-1]):
            drawing.addWidget(tool(title,key),index%2,index//2)
        for index,(title,key) in enumerate((('Köşe','fillet'),('Kırp','trim'),('Uzat','extend'),
                                            ('Dönüştür','transform'),('Ötele','offset'),('Böl','divide'))):
            editing.addWidget(tool(title,key),index//4,index%4)
        self.undo_button = self.command('Geri al','undo',self.undo)
        self.redo_button = self.command('Yinele','redo',self.redo)
        self.undo_button.setToolTip('Geri al (Ctrl+Z)')
        self.redo_button.setToolTip('Yinele (Ctrl+Y)')
        editing.addWidget(self.undo_button,1,2)
        editing.addWidget(self.redo_button,1,3)
        dimensioning.addWidget(tool('Ölçü','dimension'),0,0)
        dimensioning.addWidget(tool('Yazı','text'),1,0)
        dimensioning.addWidget(tool('Bilgi','info'),0,1)
        dimensioning.addWidget(tool(*self.TOOLS[-1]),1,1)     # points are marks: never part of the cut
        choosing.addWidget(tool('Seç','select'),0,0)
        self.tool_buttons['select'].setToolTip('Öğe seçin ve sürükleyin. Ctrl ile çoklu seçim, çift tıkla kontur seçimi.')
        self.delete_button = self.command('Seçiliyi sil','delete',self.selection.delete)
        self.delete_button.setToolTip('Seçili öğeleri sil (Delete)')
        choosing.addWidget(self.delete_button,1,0)
        self.build_snap_controls()
        snapping.addWidget(self.ortho,0,0)
        snapping.addWidget(self.snap,1,0)
        self.ribbon_buttons = [*self.tool_buttons.values(),self.undo_button,self.redo_button,self.delete_button,
                               self.ortho,self.snap]
        self.close_line = self.command('Konturu kapat','close',self.close_contour)
        self.close_line.setToolTip('Çizgi zincirini ilk noktaya bağlar (C).')

        toolbar.addStretch(1)
        self.tool_buttons[self.active_tool].setChecked(True)
        for key,control in self.tool_buttons.items():
            control.toggled.connect(lambda checked,key=key:self.set_tool(key) if checked else None)
        for key in self.method_actions:
            self.update_method_tooltip(key)
        self.set_method_icons()
        return toolbar

    def build_options(self):
        """Values of the active tool and step only (radius, distances, copies)."""
        box = QWidget()
        row = WrapRow(box)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(4)

        def field(title,control):
            caption = label(title,wrap=False)
            control.setAccessibleName(title)
            control.setMaximumWidth(105)
            row.addWidget(caption); row.addWidget(control)
            return caption

        self.radius = millimetres(.001,5.)
        self.radius_label = field('Radyüs (mm)',self.radius)
        self.amount = QDoubleSpinBox()
        self.amount.setDecimals(3)
        self.amount.setRange(-100000.,100000.)
        self.amount.setValue(10.)
        self.amount.setKeyboardTracking(False)
        self.amount_label = field('Mesafe (mm)',self.amount)
        self.offset_distance = millimetres(.001,5.)
        self.offset_label = field('Öteleme (mm)',self.offset_distance)
        self.bevel_first = millimetres(.001,2.)
        self.bevel_first_label = field('Pah 1 (mm)',self.bevel_first)
        self.bevel_second = millimetres(.001,2.)
        self.bevel_second_label = field('Pah 2 (mm)',self.bevel_second)
        self.copies = QSpinBox()
        self.copies.setRange(1,100)
        self.copies_label = field('Kopya',self.copies)
        self.line_angle = QDoubleSpinBox()
        self.line_angle.setDecimals(3)
        self.line_angle.setRange(-360.,360.)
        self.line_angle.setValue(30.)
        self.line_angle.setKeyboardTracking(False)
        self.line_angle_label = field('Açı (°)',self.line_angle)
        self.second_angle = QDoubleSpinBox()
        self.second_angle.setDecimals(3)
        self.second_angle.setRange(-360.,360.)
        self.second_angle.setValue(0.)
        self.second_angle.setKeyboardTracking(False)
        self.second_angle_label = field('Açı 2 (°)',self.second_angle)
        self.line_length = millimetres(.001,50.)
        self.line_length_label = field('Uzunluk (mm)',self.line_length)
        self.hatch_spacing = millimetres(.1,3.)
        self.hatch_spacing_label = field('Tarama aralığı (mm)',self.hatch_spacing)
        self.text_height = millimetres(.1,3.5)
        self.text_height_label = field('Yükseklik (mm)',self.text_height)
        self.text_angle = QDoubleSpinBox()
        self.text_angle.setDecimals(2)
        self.text_angle.setRange(-360.,360.)
        self.text_angle.setKeyboardTracking(False)
        self.text_angle_label = field('Açı (°)',self.text_angle)
        self.text_font = QComboBox()
        for key,(title,_style,file,_family) in FONTS.items():
            self.text_font.addItem(title,key)
            self.text_font.setItemData(self.text_font.count()-1,f'DXF yazı stili: {file}',Qt.ToolTipRole)
        self.text_font_label = field('Yazı tipi',self.text_font)
        self.text_align = QComboBox()
        for key,(title,_single,_attachment) in ALIGNMENTS.items():
            self.text_align.addItem(title,key)
        self.text_align_label = field('Hiza',self.text_align)
        self.text_align.currentIndexChanged.connect(self.update_preview)
        self.text_font.currentIndexChanged.connect(self.update_preview)
        self.note_text = QLineEdit()
        self.note_text.setPlaceholderText('Yazı')
        self.note_text.setMaximumWidth(160)
        self.note_text.setAccessibleName('Yazı metni')
        row.addWidget(self.note_text)
        self.note_text.textChanged.connect(self.update_preview)
        self.block_name = QComboBox()
        self.block_name.setEditable(True)
        self.block_name.setMinimumContentsLength(8)
        self.block_name.setMaximumWidth(150)
        self.block_name_label = field('Blok',self.block_name)
        self.block_angle = QDoubleSpinBox()
        self.block_angle.setDecimals(2)
        self.block_angle.setRange(-360.,360.)
        self.block_angle.setKeyboardTracking(False)
        self.block_angle_label = field('Blok açısı (°)',self.block_angle)
        self.block_factor = QDoubleSpinBox()
        self.block_factor.setDecimals(3)
        self.block_factor.setRange(.001,1000.)
        self.block_factor.setValue(1.)
        self.block_factor.setKeyboardTracking(False)
        self.block_factor_label = field('Ölçek',self.block_factor)
        self.block_columns, self.block_rows = QSpinBox(), QSpinBox()
        for control in (self.block_columns,self.block_rows):
            control.setRange(1,100)
        self.block_columns_label = field('Sütun',self.block_columns)
        self.block_rows_label = field('Satır',self.block_rows)
        self.block_column_gap = millimetres(.001,1.)
        self.block_row_gap = millimetres(.001,1.)
        self.block_column_gap_label = field('Sütun aralığı',self.block_column_gap)
        self.block_row_gap_label = field('Satır aralığı',self.block_row_gap)
        for control in (self.block_columns,self.block_rows):
            control.setMaximumWidth(52)
        for control in (self.block_column_gap,self.block_row_gap):
            control.setMaximumWidth(80)
        self.block_name.currentTextChanged.connect(self.update_preview)
        self.bisector_count = QSpinBox()
        self.bisector_count.setRange(1,200)
        self.bisector_count_label = field('Sayı',self.bisector_count)
        self.bisector_count.setToolTip('Açıyı sayı+1 eşit parçaya bölen çizgi sayısı (LibreCAD açıortay "Number").')
        self.sides = QSpinBox()
        self.sides.setRange(3,360)
        self.sides.setValue(6)
        self.sides_label = field('Kenar sayısı',self.sides)
        self.sides.setToolTip('Çokgenin kenar sayısı · Komut satırına sayı yazarak da girilir.')
        self.copies.setToolTip('Kopya sayısı · Her kopya işlemi bir kez daha uygular (LibreCAD çoklu kopya).')
        self.keep_original = QCheckBox('Orijinali koru')
        self.keep_original.setToolTip('İşaretliyse orijinal öğeler yerinde kalır; değilse ilk kopya onların yerini alır.')
        self.bevel_trim = QCheckBox('Kırp')
        self.bevel_trim.setChecked(True)
        self.bevel_trim.setToolTip('Çizgileri yuvarlatmanın veya pahın uçlarına kadar kırpar; kapalıyken çizgiler olduğu gibi kalır.')
        self.polyline_arc = QCheckBox('Yay')
        self.polyline_arc.setToolTip('Sonraki parça, önceki parçaya teğet bir yay olur (LibreCAD çoklu çizgi yay kipi).')
        self.build_extra_options(row,field)
        for control in (self.keep_original,self.bevel_trim,self.polyline_arc,self.close_line):
            row.addWidget(control)
        row.addStretch(1)
        self.option_widgets = {
            'radius':(self.radius_label,self.radius),
            'amount':(self.amount_label,self.amount),
            'offset':(self.offset_label,self.offset_distance),
            'bevel':(self.bevel_first_label,self.bevel_first,self.bevel_second_label,self.bevel_second),
            'trim':(self.bevel_trim,),
            'copies':(self.copies_label,self.copies),
            'keep':(self.keep_original,),
            'close':(self.close_line,),
            'arc':(self.polyline_arc,),
            'sides':(self.sides_label,self.sides),
            'count':(self.bisector_count_label,self.bisector_count),
            'height':(self.text_height_label,self.text_height),
            'angle':(self.line_angle_label,self.line_angle),
            'angle2':(self.second_angle_label,self.second_angle),
            'length':(self.line_length_label,self.line_length),
            'spacing':(self.hatch_spacing_label,self.hatch_spacing),
            'text':(self.note_text,),
            'text_angle':(self.text_angle_label,self.text_angle),
            'font':(self.text_font_label,self.text_font),
            'align':(self.text_align_label,self.text_align),
            'block':(self.block_name_label,self.block_name),
            'block_angle':(self.block_angle_label,self.block_angle),
            'block_factor':(self.block_factor_label,self.block_factor),
            'block_array':(self.block_columns_label,self.block_columns,self.block_rows_label,self.block_rows,
                           self.block_column_gap_label,self.block_column_gap,self.block_row_gap_label,self.block_row_gap),
            **self.extra_option_widgets,
        }
        box.setMinimumHeight(self.radius.sizeHint().height())
        for control in (self.radius,self.amount,self.offset_distance,self.bevel_first,self.bevel_second,
                        self.copies,self.sides,self.bisector_count,self.block_angle,self.block_factor,self.block_columns,self.block_rows,
                        self.block_column_gap,self.block_row_gap,self.text_height,self.text_angle,self.line_angle,self.second_angle,self.line_length):
            control.valueChanged.connect(self.update_preview)
        self.keep_original.toggled.connect(self.update_preview)
        self.bevel_trim.toggled.connect(self.update_preview)
        self.polyline_arc.toggled.connect(self.update_tools)
        self.polyline_arc.toggled.connect(self.update_preview)
        return box

    def visible_options(self):
        key,method = self.active_tool,self.method
        extra = self.extra_options()
        if extra is not None:
            return extra
        if key=='line':
            return {'chain':{'close'},'polyline':{'close','arc'},'angle':{'angle'},'bisector':{'length','count'},
                    'relative':{'angle','length'}}.get(method,set())
        if key=='polygon':
            return {'sides'}
        if key=='block':
            return {'block'} if method in ('create','edit') else {'block','block_angle','block_factor','block_array'}
        if key=='dimension':
            return {'height'}
        if key=='text':
            return {'place':{'text','height','text_angle','font','align'},'leader':{'text','height'},'hatch':{'angle','spacing'}}.get(method,set())
        if key=='circle' and method in ('center_point','center_diameter','fixed_radius','tangent','two_points_radius'):
            return {'radius'}
        if key=='fillet':
            return {'bevel':{'bevel','trim'},'two_lines':{'radius','trim'}}.get(method,{'radius'})
        if self.measures_length():
            return {'amount'}
        if key=='offset':
            return {'offset','copies'} if method in ('side','chain') else {'copies'}
        if key=='transform':
            return {'stretch':set(),'mirror':{'keep'},'move_rotate':{'angle','copies','keep'},
                    'rotate_two':{'angle','angle2','copies','keep'}}.get(method,{'copies','keep'})
        return set()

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
        control = self.tool_buttons[key]
        control.setToolTip(f'{control.text()} · {title} · Diğer yöntemler için oku açın.')
        control.setProperty('sketchIcon',f'sketch_method_{key}_{self.method_ids[key]}')
        control.setIcon(icon(control.property('sketchIcon'),self.view.colors['accent']))
        for method,action in self.method_actions[key].items():
            action.setText(checked_menu_text(action,METHODS[key][method].title))

    def set_method_icons(self):
        for key,actions in self.method_actions.items():
            for method,action in actions.items():
                action.setIcon(icon('sketch_method_'+key+'_'+method,self.view.colors['accent']))
                action.setIconVisibleInMenu(True)

    def choose_method(self,key,method):
        self.method_ids[key] = method
        if key in self.method_actions:
            self.method_actions[key][method].setChecked(True)
            self.update_method_tooltip(key)
        self.activate_tool(key)

    def activate_tool(self,key):
        self.snake_axis = None
        if key not in self.tool_buttons:                   # Blok: started from its menu or the command line
            checked = self.tool_group.checkedButton()
            if checked is not None:
                self.tool_group.setExclusive(False)
                checked.setChecked(False)
                self.tool_group.setExclusive(True)
            self.set_tool(key)
            self.update_tools()
            return
        if self.active_tool==key:
            self.set_tool(key)
        else:
            self.tool_buttons[key].setChecked(True)

    def set_tool(self,key):
        was_selecting = self.active_tool=='select'
        carried = set(self.selection.indices) if was_selecting else set()
        if key=='block' and was_selecting:
            self.block_source = tuple(sorted(carried))
        if key!='transform' or self.active_tool!='transform':
            # LibreCAD: entities selected before a modify command are its input.
            self.modify_indices = carried if key=='transform' else set()
            self.modify_ready = bool(self.modify_indices)
        self.selection.cancel()
        self.selection.sync(())
        self.crossing_points = None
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
        text = text.replace('̇','')           # "İ".casefold() leaves a combining dot: BLOKSİL → bloksil
        turkish = original.replace('I','ı').replace('İ','i').lower()
        if text not in self.COMMANDS and text not in self.SELECTION_COMMANDS and (
                turkish in self.COMMANDS or turkish in self.SELECTION_COMMANDS):
            text = turkish                       # KIRP, TAŞI, DÖNDÜR with the Turkish dotless I
        if not text:
            self.confirm()
            return True
        if text in self.SELECTION_COMMANDS:
            self.selection_command(self.SELECTION_COMMANDS[text])
            return True
        if text in ('len','uzunluk') and self.active_tool=='select' and self.selection.indices:
            # LibreCAD: total length of the selected entities; the selection stays.
            self.note.setText(total_length([self.entities[i] for i in sorted(self.selection.indices)]))
            return True
        if text in ('c','close','kapat') and self.chaining() and self.pending:
            if self.line_steps<2:
                raise ValueError('Konturu kapatmak için en az iki kenar çizin.')
            self.close_contour()
            return True
        option,_,argument = text.partition(' ')
        if option in ('layer','katman') or (option=='la' and argument.strip()):
            if not argument.strip():
                self.note.setText('Katmanlar: '+' · '.join(f'{title}{" (gizli)" if name in self.hidden_layers else ""}'
                                                         f'{" (güncel)" if name==self.current_pen.layer else ""}'
                                                         for name,title in self.layer_titles())
                                  +' · Gizle/göster: LA <katman> · Yeni: LAN <ad>[;renk] · Güncel: LAC <ad> · Kilit: LK <katman>')
                return True
            name = self.layer_called(argument)
            if name=='0':
                raise ValueError('Kesim katmanı gizlenemez.')
            self.show_layer(name,name in self.hidden_layers)
            return True
        block_options = {'angle':self.block_angle,'açı':self.block_angle,'factor':self.block_factor,'ölçek':self.block_factor,
                         'columns':self.block_columns,'sütun':self.block_columns,'rows':self.block_rows,'satır':self.block_rows,
                         'columnspacing':self.block_column_gap,'sütunaralığı':self.block_column_gap,
                         'rowspacing':self.block_row_gap,'satıraralığı':self.block_row_gap}
        if (self.active_tool,self.method)==('block','insert') and option in block_options:
            # LibreCAD insert keywords while placing: angle, factor, columns, rows, columnspacing, rowspacing.
            control = block_options[option]
            value = parse(argument,'Değer')
            if isinstance(control,QSpinBox):
                if value!=int(value) or not 1<=value<=100:
                    raise ValueError('Sütun ve satır 1 ile 100 arasında tam sayı olmalı.')
                value = int(value)
            elif control is not self.block_angle and value<=0:
                raise ValueError('Ölçek ve aralık sıfırdan büyük olmalı.')
            control.setValue(value)
            self.update_preview()
            return True
        layer_text = original.strip().partition(' ')[2]
        if option in ('lan','layeradd','katmanekle'):
            name,_,color = layer_text.partition(';')
            self.add_layer(name,color_named(color) or 7)
            return True
        if option in ('lac','layercurrent','güncelkatman'):
            self.set_current_layer(self.layer_called(layer_text))
            return True
        if option in ('lar','layeredit','katmandüzenle'):
            old,_,rest = layer_text.partition(';')
            new,_,color = rest.partition(';')
            self.edit_layer(self.layer_called(old),new.strip() or None,color_named(color) if color.strip() else None)
            return True
        if option in ('lad','layerdelete','katmansil'):
            self.delete_layer(self.layer_called(layer_text))
            return True
        if option in ('lk','layerlock','kilit'):
            if not argument.strip():
                self.note.setText('Kilitli katmanlar: '+(', '.join(title for name,title in self.layer_titles()
                                                                   if name in self.locked_layers)
                                                        or 'yok')+' · Kilitle/aç: LK <katman>')
                return True
            name = self.layer_called(layer_text)
            self.lock_layer(name,name not in self.locked_layers)
            return True
        if option in ('br','blockrename','blokadı'):
            self.rename_current_block(original.strip().partition(' ')[2])
            return True
        if option in ('blockremove','bloksil'):
            self.drop_block()
            return True
        if option in ('rz','sıfır'):
            if argument.strip():
                self.set_relative_zero(coordinate(original.partition(' ')[2],self.last_point))
            x,y = self.last_point
            state = ' (kilitli)' if self.relative_locked else ''
            self.note.setText(f'Göreli sıfır{state}: {measurement(x)} ; {measurement(y)} mm · @ girişleri buradan ölçülür.')
            return True
        if text in ('rzl','sıfırkilit'):
            self.set_relative_zero(self.last_point,not self.relative_locked)
            self.note.setText('Göreli sıfır kilitlendi.' if self.relative_locked else 'Göreli sıfır her noktayı izler.')
            return True
        if self.librecad_setting(text):
            return True
        if text in ('?','yardım','help'):
            self.note.setText(self.HELP)
            return True
        if text in ('dup','duplicate','çoğalt') and self.active_tool=='select' and self.selection.indices:
            # LibreCAD Duplicate with a selection: every selected entity is copied at once.
            entities,made = duplicated(self.entities,self.selection.indices,self.dup_dx.value(),self.dup_dy.value())
            self.commit(entities,selected=made)
            self.note.setText(f'{len(made)} öğe çoğaltıldı (ΔX {measurement(self.dup_dx.value())}, '
                              f'ΔY {measurement(self.dup_dy.value())} mm).')
            return True
        if text in self.COMMANDS:
            key,method = self.COMMANDS[text]
            if method is not None:
                self.choose_method(key,method)
            else:
                self.activate_tool(key)
            return True
        if text in ('u','un','undo','geri al'):
            self.undo()
            return True
        if text in ('redo','rd','yinele') or (text=='r' and self.active_tool not in ('circle','fillet')):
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
        if option in ('n','kopya','copies') and 'copies' in self.visible_options():
            count = parse(argument,'Kopya sayısı')
            if count!=int(count) or not 1<=count<=self.copies.maximum():
                raise ValueError(f'Kopya sayısı 1 ile {self.copies.maximum()} arasında tam sayı olmalı.')
            self.copies.setValue(int(count))
            return True
        if self.typed_option(original):
            return True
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
        if self.active_tool=='text' and self.method in ('place','leader'):
            try:
                coordinate(original,self.last_point)
            except ValueError:
                self.note_text.setText(original.strip('"'))     # anything that is not a point is the text
                return True
        if not any(char in original for char in ',;<>@# ') and self.active_tool!='select':
            try:
                number = scalar(original)
            except ValueError:
                number = None
            if number is not None:
                return self.apply_scalar(number)
        if self.active_tool=='select' and self.crossing_points is None and self.view_pick is None:
            raise ValueError('Bir çizim komutu seçin. Örneğin LINE, CIRCLE, ARC veya RECTANG.')
        reference = self.pending[-1] if self.pending and not self.relative_locked else self.last_point
        return self.accept_point(*coordinate(original,reference))

    def typed_option(self,original):
        """A typed number for the visible value of the active step (distance, bevel, angle, factor)."""
        key,method = self.active_tool,self.method
        if key=='transform' and method in ('rotate','scale') and len(self.pending)==1:
            # Like R 8,5 for a circle: A 22,5 / F 1,5; a bare number without a comma also works.
            option,_,argument = original.strip().partition(' ')
            names = ('a','açı','angle') if method=='rotate' else ('f','çarpan','factor')
            if method=='scale' and option.casefold() in names and ';' in argument:
                # LibreCAD without "isotropic": F 2;0,5 scales X by 2 and Y by 0,5.
                first,_,second = argument.partition(';')
                values = (parse(first,'X çarpanı'),parse(second,'Y çarpanı'))
                self.finish_construction(self.transform_value(*values)[0])
                return True
            if option.casefold() in names:
                value = parse(argument,'Açı' if method=='rotate' else 'Çarpan')
            elif ',' in original:
                return False
            else:
                try:
                    value = parse(original)
                except ValueError:
                    return False
            self.finish_construction(self.transform_value(value)[0])
            return True
        if key=='transform' and method=='move_rotate':
            option,_,argument = original.strip().partition(' ')
            if option.casefold() in ('a','açı','angle'):
                self.line_angle.setValue(parse(argument,'Açı'))
                self.update_tools()
                return True
        if any(char in original for char in ';<>@#') or ', ' in original:
            return False
        try:
            values = [parse(part) for part in original.split()]
        except ValueError:
            return False
        if (key,method) in (('line','angle'),('transform','move_rotate')) and len(values)==1 and ',' not in original \
                and (key=='transform' or not self.pending):
            self.line_angle.setValue(values[0])
        elif key=='line' and method=='bisector' and len(values)==1 and ',' not in original:
            if values[0]<=0:
                raise ValueError('Açıortay uzunluğu sıfırdan büyük olmalı.')
            self.line_length.setValue(values[0])
        elif key=='polygon' and len(values)==1 and not self.pending and ',' not in original:
            if values[0]!=int(values[0]) or not 3<=values[0]<=360:
                raise ValueError('Kenar sayısı 3 ile 360 arasında tam sayı olmalı.')
            self.sides.setValue(int(values[0]))
        elif key=='offset' and method=='side' and len(values)==1:
            if values[0]<=0:
                raise ValueError('Öteleme mesafesi sıfırdan büyük olmalı.')
            self.offset_distance.setValue(values[0])
        elif (key,method)==('transform','rotate_two') and len(values) in (1,2) and ',' not in original:
            self.line_angle.setValue(values[0])
            if len(values)==2:
                self.second_angle.setValue(values[1])
        elif key=='fillet' and method=='bevel' and len(values) in (1,2):
            if min(values)<=0:
                raise ValueError('Pah uzunlukları sıfırdan büyük olmalı.')
            self.bevel_first.setValue(values[0])
            self.bevel_second.setValue(values[-1])
        else:
            return False
        self.update_tools()
        return True

    def chaining(self):
        return self.active_tool=='line' and self.method in ('chain','polyline')

    def arc_segment(self):
        return self.chaining() and self.method=='polyline' and self.polyline_arc.isChecked()

    def build(self,points):
        key,method = self.active_tool,self.method
        if key=='line':
            return line_construction(method,points,self.line_angle.value())
        return construction(key,method,points,self.radius.value(),self.sides.value())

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
        if self.active_tool=='line' and self.method in ('angle','horizontal','vertical') and self.pending:
            if not 0. < value <= 100000.:
                raise ValueError('Çizgi için geçerli bir pozitif uzunluk girin.')
            angle = {'horizontal':0.,'vertical':90.}.get(self.method,self.line_angle.value())
            return self.accept_point(*position(self.pending[0],value,angle))
        if self.chaining() and self.pending and self.snake_axis is not None:
            anchor = self.pending[-1]
            if abs(value)<=1e-9 or abs(value)>100000.:
                raise ValueError('Yılan çizgi için sıfır olmayan bir uzunluk girin (eksi ters yön).')
            target = (anchor[0]+value,anchor[1]) if self.snake_axis==0 else (anchor[0],anchor[1]+value)
            return self.accept_point(*target)
        if self.chaining() and self.pending and self.pointer is not None:
            if self.arc_segment():
                raise ValueError('Yay parçası için bitiş noktasını tıklayın veya X,Y girin.')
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

    def fit_ribbon(self):
        """Names beside the icons when there is room, LibreCAD-style icons with tooltips otherwise."""
        wide = self.ribbon.width()>=self.ribbon_text_width
        style = Qt.ToolButtonTextBesideIcon if wide else Qt.ToolButtonIconOnly
        for control in self.ribbon_buttons:
            if control.toolButtonStyle()!=style:
                control.setToolButtonStyle(style)
        self.fit_titles(wide)

    def fit_titles(self,wide):
        """Full group titles beside named buttons; with icons only, the longest title the buttons' width holds."""
        for box,title,short in self.ribbon_titles:
            text = title
            if not wide:
                room = box.layout().minimumSize().width()-12     # the title's own frame indent
                text = next((option for option in (title,short) if option
                             and box.fontMetrics().horizontalAdvance(option)<=room),'')
            if box.title()!=text:
                box.setTitle(text)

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
        self.clear_button.setEnabled(bool(self.entities or self.pending or self.annotations))
        self.save_button.setEnabled(bool(self.entities))
        self.transfer_button.setEnabled(bool(self.entities) and not self.nesting.jobs.busy)

    def update_tools(self):
        key = self.active_tool
        measured_circle = key=='circle' and self.method in ('center_point','center_diameter','fixed_radius','tangent',
                                                            'two_points_radius')
        self.radius.setEnabled(measured_circle or key=='fillet')
        measuring = self.measures_length()
        shown = self.visible_options()
        for name,widgets in self.option_widgets.items():
            for widget in widgets:
                widget.setVisible(name in shown)
        self.options_box.layout().invalidate()
        self.fit_status()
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
        self.close_line.setEnabled(self.chaining() and self.line_steps>=2)
        self.undo_button.setEnabled(bool(self.past)); self.redo_button.setEnabled(bool(self.future))
        self.update_actions()
        selected = key=='select' and bool(self.selection.indices)
        self.coordinate_button.setEnabled(key!='select' or selected)
        self.delete_button.setEnabled(selected)
        if key=='select':
            self.note.setText(self.selection.note() if self.crossing_points is None else
                              'Kesişim çizgisinin '+('ilk' if not self.crossing_points else 'ikinci')
                              +' noktasını tıklayın veya X,Y girin.')
            return
        if self.chaining():
            self.note.setText('Başlangıç noktasını belirtin.' if not self.pending
                              else 'Teğet yayın bitiş noktasını tıklayın veya C ile kapatın.' if self.arc_segment()
                              else 'Sonraki noktayı tıklayın, uzunluk girin veya C ile kapatın.')
            return
        method = METHODS[key][self.method]
        step = len(self.pending)+(len(self.circle_picks) if self.circle_picking() or self.extra_steps()
                                  else int(self.first_target is not None))
        message = method.steps[min(step,len(method.steps)-1)]
        if self.diameter_override is not None and self.pending:
            message = ('Çapı' if self.using_diameter else 'Yarıçapı')+' yazın veya çevreyi tıklayın.'
        if measuring:
            message = f'{self.amount_label.text().removesuffix(" (mm)")}: {measurement(self.amount.value())} mm · '+message
        if self.gathering():
            count = len(self.modify_indices)
            message = (f'{count} öğe seçili · Başka öğe ekleyin veya Enter ile devam edin.' if count
                       else 'Düzenlenecek öğeleri tıklayın, sonra Enter. Seçim aracında seçtikleriniz de kullanılır.')
        self.note.setText(message)

    def snapped(self,x,y,shift=False):
        point = (x,y)
        if self.picks_objects() or self.method in ('radius','diameter','erase') or self.extra_kind() not in (None,'p','axis'):
            self.clear_snap()
            return point
        axis = None
        radial = self.active_tool=='circle' and self.method in ('center_point','center_diameter','diameter_points')
        moving = self.active_tool=='transform' and self.method in ('move','stretch')
        start = self.pending[-1] if self.pending and (self.active_tool=='line' or radial or moving) else None
        if self.snake_axis is not None and self.chaining() and self.pending:
            start = self.pending[-1]
            axis = 1 if self.snake_axis==0 else 0
            point = (x,start[1]) if axis==1 else (start[0],y)
        elif start is not None and self.ortho.isChecked()!=shift:
            axis = 1 if abs(x-start[0])>=abs(y-start[1]) else 0
            point = (x,start[1]) if axis==1 else (start[0],y)
        elif self.restriction is not None and (start is not None or self.pending):
            start = start or self.pending[-1]             # LibreCAD rh / rv: only horizontal or vertical moves
            axis = 1 if self.restriction=='h' else 0
            point = (x,start[1]) if axis==1 else (start[0],y)
        reference = start if self.active_tool=='line' else None
        return self.acquire_snap(point,self.snap_entities(),reference=reference,axis=axis,
                                 pending=self.pending,endpoint_only=self.active_tool=='fillet')

    def snap_entities(self):
        """Drawing entities plus construction lines, which snap but are never cut (hidden layers do not snap)."""
        hidden = self.hidden_indices()
        helpers = [] if GUIDE_LAYER in self.hidden_layers else [
            Line(*guide_segment(item)) if isinstance(item,Guide) else Line(item.start,item.end)
            for item in self.annotations if isinstance(item,(Guide,Segment)) and distance(*layout(item)[0][0])>1e-9]
        return [*(entity for i,entity in enumerate(self.entities) if i not in hidden),*helpers]

    def acquire_snap(self, point, entities, *, endpoint_only=False, **options):
        modes = {'endpoint'} if endpoint_only else set()
        if not endpoint_only and self.snap.isChecked():
            modes = {mode for mode,action in self.snap_actions.items() if action.isChecked()}
        tolerance = self.snap_radius / self.view.transform().m11()
        self.current_snap = snap_point(point,entities,modes,tolerance,**options) if modes else None
        if self.current_snap is None and 'distance' in modes:
            self.current_snap = distance_point(point,entities,self.snap_length,tolerance)
        if self.current_snap is None and 'grid' in modes:
            self.current_snap = grid_point(point,self.grid_step)
        self.view.set_snap_marker(self.current_snap if self.snap_indicators.isChecked() else None)
        return self.current_snap.point if self.current_snap is not None else point

    def clear_snap(self):
        self.current_snap = None
        self.view.set_snap_marker(None)

    def hover(self,x,y,shift=False):
        self.pointer = x,y,shift
        point = self.snapped(x,y,shift)
        coordinates = self.show_coordinates(point)
        self.annotation_draft = ()
        try:
            entities,guide,detail = self.preview_at(point)
        except ValueError:
            entities,guide,detail = (),(),None
        self.view.show_creation_preview(entities,guide)
        self.view.show_annotation_preview(self.annotation_draft)
        lines = (coordinates,detail) if detail else (coordinates,)
        self.view.set_readout(((x,y),lines) if self.dynamic_input else None)

    def preview_at(self,point):
        key,method = self.active_tool,self.method
        if self.extra_steps():
            return self.extra_preview(point)
        if key in ('dimension','text'):
            return self.annotation_preview(point)
        if key=='info':
            return self.info_preview(point)
        if key=='block':
            block = self.blocks.get(self.block_name.currentText().strip())
            if method in ('create','edit') or block is None:
                return (),(),None
            return (self.placed_block(block,point),(),
                    f'{block.name} · {len(block.entities)} öğe')
        if self.circle_picking():
            return self.circle_pick_preview(point)
        if self.edits_nodes():
            try:
                node = self.node_at(point)
            except ValueError:
                return (),(),None
            points = [*self.pending,node]
            if len(points)<len(METHODS[key][method].steps):
                return (),(),None
            result = self.node_edit(points)
            return result[-1:],(),self.geometry_measure(result[-1:])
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
        if key=='offset':
            result = self.construct_from_targets(None,point)
            gap = distance_to_support(self.entities[self.first_target[0]],point)
            return result[len(self.entities):],(),f'Öteleme {measurement(gap)} mm'
        if key=='transform':
            return self.transform_preview(point)
        if key in ('select','fillet','point'):
            return (),(),None
        points = [*self.pending,point]
        if key=='arc' and method=='tangential' and self.first_target is not None:
            index,pick = self.first_target
            curve = tangent_arc(self.entities[index],pick,point)
            return (curve,),(),f'R {measurement(curve.radius)} mm · {measurement(abs(curve.sweep),1)}°'
        if key=='line' and method=='construction':
            if not self.pending or distance(self.pending[0],point)<=1e-9:
                return (),(),None
            return (),(Line(*guide_segment(guide_through(self.pending[0],point))),),None
        if key=='line' and method=='relative' and self.first_target is not None:
            edge = relative_line(self.entities[self.first_target[0]],point,self.line_angle.value(),self.line_length.value())
            return (edge,),(self.entities[self.first_target[0]],),f'{measurement(self.line_angle.value(),1)}°'
        if key=='line' and method=='orthogonal' and self.first_target is not None:
            edge = orthogonal_line(self.entities[self.first_target[0]],point)
            return (edge,),(),f'L {measurement(distance(edge.start,edge.end))} mm'
        if key=='curve':
            return self.curve_preview(points)
        if self.chaining():
            if not self.pending:
                return (),(),None
            start = self.pending[-1]
            if self.arc_segment():
                try:
                    curve = self.chain_segment(point)
                except ValueError:
                    return (),(),None
                return (curve,),(),f'R {measurement(curve.radius)} mm · {measurement(abs(curve.sweep),1)}°'
            angle = degrees(atan2(point[1]-start[1],point[0]-start[0]))%360
            detail = f'L {measurement(distance(start,point))} mm · {measurement(angle,1)}°'
            return (Line(start,point),),(),detail
        if len(points)<len(METHODS[key][method].steps):
            guide = (Line(self.pending[-1],point),) if self.pending else ()
            detail = f'L {measurement(distance(*points))} mm' if len(points)==2 else None
            return (),guide,detail
        entities = self.build(points)
        guide = ()
        if key=='circle' and method in ('center_point','center_diameter','diameter_points'):
            guide = (Line(points[0],point),)
        elif key=='arc' and method in ('center_ccw','center_cw'):
            arc = entities[0]
            guide = (Line(arc.center,arc.start),Line(arc.center,arc.end))
        return entities,guide,self.geometry_measure(entities)

    def curve_preview(self,points):
        method = self.method
        if self.collects_points():
            if len(points)<2:
                return (),(),None
            guide = (tuple(Line(a,b) for a,b in zip(points,points[1:]) if distance(a,b)>1e-9)
                     if method=='spline_control' else ())
            if method=='spline_control' and len(points)<4:
                return (),guide,None
            entities = self.build(points)
            return entities,guide,self.geometry_measure(entities)
        needed = len(METHODS['curve'][method].steps)
        if method=='ellipse_box' and len(points)==2:
            (x1,y1),(x2,y2) = points
            corners = ((x1,y1),(x2,y1),(x2,y2),(x1,y2),(x1,y1))
            guide = tuple(Line(a,b) for a,b in zip(corners,corners[1:]) if distance(a,b)>1e-9)
            return self.build(points),guide,f'{measurement(abs(x2-x1))} × {measurement(abs(y2-y1))} mm'
        if method in ('ellipse_foci','ellipse_center3','ellipse_points4'):
            guide = tuple(Line(a,b) for a,b in zip(points,points[1:]) if distance(a,b)>1e-9)
            if len(points)<needed:
                return (),guide,None
            entities = self.build(points)
            return entities,guide,self.geometry_measure(entities)
        if len(points)<3:
            guide = (Line(points[0],points[1]),) if len(points)==2 else ()
            return (),guide,(f'L {measurement(distance(*points))} mm' if len(points)==2 else None)
        whole = construction('curve','ellipse_axes',points[:3],0.)
        center = points[0]
        guide = (Line(center,whole[0].definition[1]),Line(center,whole[0].definition[2]))
        if len(points)==3 and needed>3:
            return whole,guide,None
        if len(points)==4:
            return (),(*guide,*whole,Line(center,points[3])),None
        entities = self.build(points)
        return entities,guide,self.geometry_measure(entities)

    def annotation_at(self,point):
        """The dimension or note made by the current points plus ``point`` (None if more are needed)."""
        key,method = self.active_tool,self.method
        height = self.text_height.value()
        if (key,method)==('text','leader'):
            return None
        if (key,method)==('text','hatch'):
            return hatch_at(self.entities,point,45.+self.line_angle.value(),self.hatch_spacing.value())
        if key=='text':
            text = self.note_text.text().strip().replace('\\P','\n').replace('\\p','\n')
            if not text:
                raise ValueError('Önce yazıyı alana veya komut satırına yazın.')
            return Note(point,text,height,self.text_angle.value(),self.text_font.currentData(),
                        self.text_align.currentData())
        if method in ('radius','diameter'):
            hit = self.target_at(point)
            if hit is None:
                raise ValueError('Bir yay veya daire tıklayın.')
            entity = self.entities[hit]
            angle = degrees(atan2(point[1]-entity.center[1],point[0]-entity.center[0]))
            return RadialDimension(entity.center,entity.radius,angle,method=='diameter',height)
        points = [*self.pending,point]
        if len(points)<3:
            return None
        if method=='angular':
            first,second = (self.entities[i] for i in self.dimension_lines)
            return angular_dimension(first,second,point,height)
        return linear_dimension(*points,kind=method,height=height)

    def annotation_preview(self,point):
        if (self.active_tool,self.method)==('text','erase'):
            return (),(),None
        if self.method=='leader':
            corners = [*self.pending,point]
            return (),tuple(Line(a,b) for a,b in zip(corners,corners[1:]) if distance(a,b)>1e-9),None
        guide = (Line(self.pending[-1],point),) if (len(self.pending)==1 and self.method!='angular'
                                                     and distance(self.pending[-1],point)>1e-9) else ()
        item = self.annotation_at(point)
        if item is None:
            return (),guide,None
        self.annotation_draft = (item,)
        detail = None if isinstance(item,(Note,Hatch)) else layout(item)[3]+('' if isinstance(item,AngularDimension) else ' mm')
        return (),(),detail

    def accept_annotation(self,point):
        if (self.active_tool,self.method)==('text','erase'):
            tolerance = 7/self.view.transform().m11()
            shown = [i for i,item in enumerate(self.annotations) if layer_of(item) not in self.hidden_layers]
            index = nearest_annotation([self.annotations[i] for i in shown],point,tolerance)
            if index is None:
                raise ValueError('Tıklanan yerde ölçü veya yazı yok.')
            index = shown[index]
            self.commit(self.entities,annotations=[a for i,a in enumerate(self.annotations) if i!=index])
            return
        if self.pending and distance(self.pending[-1],point)<=1e-7:
            raise ValueError('Bir önceki noktadan farklı bir nokta seçin.')
        item = self.annotation_at(point)
        if item is None:
            if self.method=='angular':
                hit = self.target_at(point)
                if hit is None or hit in self.dimension_lines:
                    raise ValueError('Açı ölçüsü için iki farklı çizgi tıklayın.')
                self.dimension_lines = [*self.dimension_lines[:len(self.pending)],hit]
                self.view.set_selection(tuple(self.entities[i] for i in self.dimension_lines),())
            self.pending = [*self.pending,point]
            self.update_tools()
            return
        self.finish_construction(self.entities,annotations=[*self.annotations,item])

    def transform_preview(self,point):
        points = [*self.pending,point]
        method = self.method
        guide = []
        if method=='stretch' and len(points)>=2:
            (x1,y1),(x2,y2) = points[:2]
            corners = ((x1,y1),(x2,y1),(x2,y2),(x1,y2),(x1,y1))
            guide.extend(Line(a,b) for a,b in zip(corners,corners[1:]) if distance(a,b)>1e-9)
        if method in ('rotate','scale') and len(points)==3:
            guide.extend((Line(points[0],points[1]),Line(points[0],point)))
        elif len(points)>=2 and not (method=='stretch' and len(points)==2) and distance(points[-2],point)>1e-9:
            guide.append(Line(points[-2],point))
        if len(points)<len(METHODS['transform'][method].steps):
            detail = f'L {measurement(distance(points[-2],point))} mm' if len(points)>=2 else None
            return (),tuple(guide),detail
        entities,made = self.transform_points(points)
        if method=='stretch':
            shown = [entity for entity,old in zip(entities,self.entities) if entity!=old]
        else:
            shown = [entities[i] for i in made]
        detail = None
        if method=='rotate':
            angle = degrees(atan2(point[1]-points[0][1],point[0]-points[0][0])
                            -atan2(points[1][1]-points[0][1],points[1][0]-points[0][0]))
            detail = f'{measurement((angle+180)%360-180,1)}°'
        elif method=='scale':
            detail = f'× {measurement(scale_factor(points[0],points[1],point),4)}'
        elif method in ('move','stretch','move_rotate'):
            detail = f'Δ {measurement(point[0]-points[-2][0])} ; {measurement(point[1]-points[-2][1])} mm'
        return shown,tuple(guide),detail

    def geometry_measure(self,entities):
        entity = entities[-1]
        if isinstance(entity,Curve):
            return f'L {measurement(length(entity))} mm'
        if isinstance(entity,Circle):
            size = entity.radius*(2 if self.using_diameter else 1)
            return f"{'Ø' if self.using_diameter else 'R'} {measurement(size)} mm"
        if isinstance(entity,Arc):
            return f'R {measurement(entity.radius)} mm · {measurement(abs(entity.sweep),1)}°'
        if self.active_tool=='rectangle':
            width,height = (distance(line.start,line.end) for line in entities[:2])
            return f'{measurement(width)} × {measurement(height)} mm'
        if self.active_tool in self.TARGET_TOOLS or (self.active_tool=='line' and isinstance(entity,Line)):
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

    def commit(self, entities, selected=(), annotations=None, pens=None, sources=()):
        annotations = self.annotations if annotations is None else annotations
        old_pens = self.aligned_pens()
        if pens is None:
            pens = inherit_pens(self.entities,old_pens,entities,self.current_pen,sources)
        pens = list(pens)
        if entities==self.entities and annotations==self.annotations and pens==old_pens:
            return
        refused = locked_change(self.locked_layers,self.entities,self.annotations,entities,annotations,old_pens,pens)
        if refused:
            self.draw_entities()
            self.note.setText(refused)
            return
        self.past.append((self.entities,frozenset(self.selection.indices),self.annotations,old_pens))
        self.past = self.past[-100:]; self.future.clear()
        self.entities = entities
        self.pens = pens
        if annotations is not self.annotations:
            self.annotations = annotations
            self.view.set_annotations(annotations)
        self.draw_entities()
        self.selection.sync(selected)
        self.update_tools()

    SNAP_COMMANDS = {'sg':'grid','snapgrid':'grid','sd':'distance','snapdist':'distance',
                     'se':'endpoint','snapend':'endpoint','sm':'midpoint','snapmiddle':'midpoint',
                     'sc':'center','snapcenter':'center','si':'intersection','snapintersection':'intersection',
                     'np':'nearest','sn':'nearest','snaponentity':'nearest'}

    def librecad_setting(self,text):
        """LibreCAD snap / restriction / view commands typed on the command line."""
        option,_,argument = text.partition(' ')
        if argument.strip() and option in ('sg','snapgrid','sd','snapdist','smm','snapmiddlemanual','snapmanual'):
            value = parse(argument,'Değer')
            if option in ('smm','snapmiddlemanual','snapmanual'):
                if not 0.<=value<=100.:
                    raise ValueError('Elle orta oranı 0 ile 100 arasında olmalı.')
                self.middle_ratio = value/100
                return self.librecad_setting('smm')
            if value<=0:
                raise ValueError('Aralık sıfırdan büyük olmalı.')
            if option in ('sg','snapgrid'):
                self.grid_step = value
            else:
                self.snap_length = value
            mode = 'grid' if option in ('sg','snapgrid') else 'distance'
            self.snap_actions[mode].setChecked(True)
            self.snap.setChecked(True)
            self.note.setText(f'Yakalama · {SNAP_MODES[mode]} {measurement(value)} mm.')
            return True
        if text in self.SNAP_COMMANDS:
            mode = self.SNAP_COMMANDS[text]
            action = self.snap_actions[mode]
            action.setChecked(not action.isChecked())
            if action.isChecked():
                self.snap.setChecked(True)
                if self.snap_exclusive:
                    for other,control in self.snap_actions.items():
                        control.setChecked(other==mode)
            self.note.setText(f'Yakalama · {action.text()} {"açık" if action.isChecked() else "kapalı"}.')
            return True
        if text in ('so','os','snapfree'):
            self.snap.setChecked(False)
            self.note.setText('Serbest: nesne yakalama kapalı (F3 açar).')
            return True
        if text in ('rr','restrictorthogonal','rn','restrictnothing'):
            self.restriction = None
            self.ortho.setChecked(text in ('rr','restrictorthogonal'))
            self.note.setText('Ortho açık: yatay/dikey kısıt.' if self.ortho.isChecked() else 'Kısıt yok.')
            return True
        if text in ('k','ki','kill'):
            self.escape_command()
            self.tool_buttons['select'].click()
            return True
        if text in ('za','zoomauto'):
            self.view.fit()
            return True
        if text in ('dg','dimregen'):
            self.note.setText('Ölçüler öğeleriyle birlikte her zaman güncel; yeniden oluşturmaya gerek yok.')
            return True
        if text=='setrelativezero':
            return self.run_command('rz','rz')
        if text in ('gl','gapline','boşluk'):
            self.choose_method('divide','break')
            self.break_mode.setCurrentIndex(self.break_mode.findData('gap'))
            return True
        if text in ('oline','ortline'):
            self.line_angle.setValue(90.)
            self.choose_method('line','relative')
            return True
        if text in ('sl','sli','sline','slx','slix','slinex','sly','sliy','sliney','yılan'):
            self.choose_method('line','chain')
            self.snake_axis = 0 if text.startswith('slx') or text in ('slix','slinex') else \
                1 if text.startswith('sly') or text in ('sliy','sliney') else None
            self.note.setText('Yılan çizgi: başlangıç noktasını belirtin.' if self.snake_axis is None else
                              f'Yılan çizgi: ilk parça {"X" if self.snake_axis==0 else "Y"} yönünde; '
                              'sayı yazın veya tıklayın, yön her parçada değişir.')
            return True
        if text in ('zw','zoomwindow','pencere'):
            self.view_pick = ('zw',[])
            self.note.setText('Yakınlaştırma penceresinin ilk köşesini tıklayın (Esc vazgeçer).')
            return True
        if text in ('zp','zoompan','kaydır'):
            self.view_pick = ('zp',[])
            self.note.setText('Kaydırmanın başlangıç noktasını tıklayın.')
            return True
        if text in ('zv','zoomprevious','öncekigörünüm'):
            if not self.view.previous_view():
                self.note.setText('Önceki görünüm yok.')
            return True
        if text in ('rg','zr','redraw','regen','yenile'):
            self.draw_entities()
            self.view.set_annotations(self.annotations)
            self.note.setText('Çizim yeniden çizildi.')
            return True
        if text in ('smm','snapmiddlemanual','snapmanual'):
            self.view_pick = ('smm',[])
            self.note.setText(f'Elle orta: ilk noktayı tıklayın (oran %{measurement(self.middle_ratio*100,1)}; '
                              'SMM 25 gibi oran yazılabilir).')
            return True
        if text in ('rh','restricthorizontal','rv','restrictvertical'):
            self.ortho.setChecked(False)
            self.restriction = 'h' if text.startswith('rh') or text=='restricthorizontal' else 'v'
            self.note.setText('Yalnız yatay hareket.' if self.restriction=='h' else 'Yalnız dikey hareket.')
            return True
        if text in ('snapexcl','yalnızbu'):
            self.snap_exclusive = not self.snap_exclusive
            self.note.setText('Tek yakalama: bir tür açılınca diğerleri kapanır.' if self.snap_exclusive
                              else 'Birden çok yakalama türü birlikte çalışır.')
            return True
        if text in ('dp','drawpref','çizimayarları'):
            self.drawing_preferences()
            return True
        if text=='la':
            self.choose_method('line','angle')
            return True
        return False

    def drawing_preferences(self,values=None):
        """LibreCAD Drawing preferences (``dp``): grid step, snap distance and the manual middle ratio."""
        if values is None:
            dialog = QDialog(self)
            dialog.setWindowTitle('Çizim ayarları')
            form = QFormLayout(dialog)
            grid,length,ratio = millimetres(.001,self.grid_step),millimetres(.001,self.snap_length),QDoubleSpinBox()
            ratio.setRange(0.,100.)
            ratio.setValue(self.middle_ratio*100)
            form.addRow('Izgara aralığı (mm)',grid)
            form.addRow('Yakalama mesafesi (mm)',length)
            form.addRow('Elle orta oranı (%)',ratio)
            buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            form.addRow(buttons)
            if dialog.exec()!=QDialog.Accepted:
                return False
            values = grid.value(),length.value(),ratio.value()
        grid,length,ratio = values
        if grid<=0 or length<=0 or not 0<=ratio<=100:
            raise ValueError('Izgara ve mesafe sıfırdan büyük, oran 0–100 olmalı.')
        self.grid_step,self.snap_length,self.middle_ratio = grid,length,ratio/100
        self.note.setText(f'Izgara {measurement(grid)} mm · yakalama mesafesi {measurement(length)} mm · '
                          f'elle orta %{measurement(ratio,1)}.')
        self.update_preview()
        return True

    def aligned_pens(self):
        """The pens of the entities (entities set without pens get the default layer-0 pen)."""
        pens = list(self.pens[:len(self.entities)])
        return pens+[Pen()]*(len(self.entities)-len(pens))

    def layer_titles(self):
        return [*LAYERS,*((name,name) for name in self.user_layers)]

    def layer_title(self,name):
        return dict(self.layer_titles()).get(name,name)

    def layer_called(self,text):
        wanted = text.strip().casefold()
        for name in self.user_layers:
            if name.casefold()==wanted:
                return name
        try:
            return layer_named(text)
        except ValueError:
            raise ValueError('Katman bulunamadı. Katmanlar: '+', '.join(title for _name,title in self.layer_titles())+'.') from None

    def hidden_indices(self):
        return {i for i,pen in enumerate(self.aligned_pens()) if pen.layer in self.hidden_layers}

    def pen_look(self,pen):
        color = pen.color if pen.color is not None else self.user_layers.get(pen.layer)
        return (None if color in (None,7) else color, None if pen.linetype in (None,'CONTINUOUS') else pen.linetype)

    def draw_entities(self):
        hidden = self.hidden_indices()
        shown = [(entity,pen) for i,(entity,pen) in enumerate(zip(self.entities,self.aligned_pens())) if i not in hidden]
        self.view.set_entities([entity for entity,_pen in shown],[self.pen_look(pen) for _entity,pen in shown])

    def keep_pen_layers(self):
        """Undo may bring back entities of a deleted user layer: the layer comes back too."""
        known = {name for name,_title in LAYERS}|set(self.user_layers)
        missing = [pen.layer for pen in self.aligned_pens() if pen.layer not in known]
        if missing:
            self.user_layers.update(dict.fromkeys(missing,7))
            self.rebuild_layer_menu()

    def add_layer(self,name,color=7):
        name = checked_layer_name(name,self.layer_titles())
        self.user_layers[name] = color
        self.rebuild_layer_menu()
        self.set_current_layer(name)
        self.note.setText(f'"{name}" katmanı eklendi ({color_title(color)}) ve güncel katman yapıldı.')

    def set_current_layer(self,name):
        if name!='0' and name not in self.user_layers:
            raise ValueError('Çizim öğeleri Kesim (0) veya bir kullanıcı katmanına çizilir; LAN <ad> ile katman ekleyin.')
        self.current_pen = replace(self.current_pen,layer=name)
        for layer,action in self.current_layer_actions.items():
            action.setChecked(layer==name)
        self.note.setText(f'Güncel katman: {self.layer_title(name)}. Yeni öğeler bu katmana çizilir.')

    def edit_layer(self,old,new=None,color=None):
        """LibreCAD layer edit: rename a user layer and/or change its colour (all pens and history follow)."""
        if old not in self.user_layers:
            raise ValueError('Yalnız kullanıcı katmanları düzenlenir.')
        new = checked_layer_name(new,self.layer_titles(),keep=old) if new else old
        color = self.user_layers[old] if color is None else color
        self.user_layers = {(new if name==old else name):(color if name==old else value)
                            for name,value in self.user_layers.items()}
        if new!=old:
            self.pens = renamed_pens(self.aligned_pens(),old,new)
            for history in (self.past,self.future):
                history[:] = [(*entry[:3],renamed_pens(entry[3],old,new)) for entry in history]
            for names in (self.hidden_layers,self.locked_layers):
                if old in names:
                    names.discard(old); names.add(new)
            self.view.hidden_layers = frozenset(self.hidden_layers)
            if self.current_pen.layer==old:
                self.current_pen = replace(self.current_pen,layer=new)
        self.rebuild_layer_menu()
        self.draw_entities()
        self.note.setText(f'"{new}" katmanı · {color_title(color)}.')

    def delete_layer(self,name):
        if name not in self.user_layers:
            raise ValueError('Kesim ve açıklama katmanları silinemez; yalnız kullanıcı katmanları.')
        used = sum(pen.layer==name for pen in self.aligned_pens())
        if used:
            raise ValueError(f'"{name}" katmanında {used} öğe var; önce silin veya başka katmana taşıyın (MA).')
        del self.user_layers[name]
        self.hidden_layers.discard(name); self.locked_layers.discard(name)
        self.view.hidden_layers = frozenset(self.hidden_layers)
        if self.current_pen.layer==name:
            self.current_pen = replace(self.current_pen,layer='0')
        self.rebuild_layer_menu()
        self.note.setText(f'"{name}" katmanı silindi.')

    def rebuild_layer_menu(self):
        """User layers in the Katmanlar menu: visibility, lock and the current-layer choice."""
        for action in self.user_layer_items:
            for menu in (self.layer_menu,self.lock_menu):
                menu.removeAction(action)
            action.deleteLater()
        self.user_layer_items = []
        for name in self.user_layers:
            shown = QAction(f'{name} · {color_title(self.user_layers[name])}',self.layer_menu)
            shown.setCheckable(True); shown.setChecked(name not in self.hidden_layers)
            shown.toggled.connect(lambda checked,name=name:self.show_layer(name,checked))
            self.layer_menu.insertAction(self.layer_section,shown)
            locked = QAction(name,self.lock_menu)
            locked.setCheckable(True); locked.setChecked(name in self.locked_layers)
            locked.toggled.connect(lambda checked,name=name:self.lock_layer(name,checked))
            self.lock_menu.addAction(locked)
            self.layer_actions[name], self.lock_actions[name] = shown, locked
            self.user_layer_items += [shown,locked]
        for name in [name for name in self.layer_actions if name not in dict(self.layer_titles())]:
            del self.layer_actions[name], self.lock_actions[name]
        self.current_menu.clear()
        self.current_layer_actions = {}
        for name in ('0',*self.user_layers):
            action = self.current_menu.addAction(self.layer_title(name))
            action.setCheckable(True); action.setChecked(name==self.current_pen.layer)
            action.triggered.connect(lambda checked=False,name=name:self.set_current_layer(name))
            self.current_layer_actions[name] = action

    def ask_new_layer(self):
        name,accepted = QInputDialog.getText(self,'Yeni katman','Katman adı:')
        if not accepted:
            return
        titles = [title for _number,title in ACI_COLORS]
        color,accepted = QInputDialog.getItem(self,'Yeni katman','Renk:',titles,0,False)
        if accepted:
            try:
                self.add_layer(name,ACI_COLORS[titles.index(color)][0])
            except ValueError as error:
                self.note.setText(str(error))

    def ask_layer(self,title):
        if not self.user_layers:
            self.note.setText('Kullanıcı katmanı yok; Yeni katman (LAN <ad>) ile ekleyin.')
            return None
        names = list(self.user_layers)
        name,accepted = QInputDialog.getItem(self,title,'Katman:',names,0,False)
        return name if accepted else None

    def ask_edit_layer(self):
        old = self.ask_layer('Katmanı düzenle')
        if old is None:
            return
        new,accepted = QInputDialog.getText(self,'Katmanı düzenle','Katman adı:',text=old)
        if not accepted:
            return
        titles = [title for _number,title in ACI_COLORS]
        current = color_title(self.user_layers[old])
        color,accepted = QInputDialog.getItem(self,'Katmanı düzenle','Renk:',titles,
                                              titles.index(current) if current in titles else 0,False)
        if accepted:
            try:
                self.edit_layer(old,new,ACI_COLORS[titles.index(color)][0])
            except ValueError as error:
                self.note.setText(str(error))

    def ask_delete_layer(self):
        name = self.ask_layer('Katmanı sil')
        if name is not None:
            try:
                self.delete_layer(name)
            except ValueError as error:
                self.note.setText(str(error))

    def accept_view_pick(self,point):
        """Second-level LibreCAD actions taken before the tool: zoom window, pan, snap middle manual."""
        command,points = self.view_pick
        points = [*points,point]
        if len(points)<2:
            self.view_pick = (command,points)
            self.note.setText({'zw':'Pencerenin karşı köşesini tıklayın.','zp':'Hedef noktayı tıklayın.',
                               'smm':'İkinci noktayı tıklayın.'}[command])
            return True
        self.view_pick = None
        first,second = points
        if command=='zw':
            self.view.zoom_window(first,second)
        elif command=='zp':
            self.view.pan_between(first,second)
        else:
            middle = tuple(a+(b-a)*self.middle_ratio for a,b in zip(first,second))
            if self.active_tool=='select':
                self.set_relative_zero(middle)
                self.update_tools()
                return True
            return self.accept_point(*middle)
        self.update_tools()
        return True

    def accept_point(self,x,y):
        if self.view_pick is not None:
            try:
                return self.accept_view_pick((x,y))
            except ValueError as error:
                self.view_pick = None
                self.note.setText(str(error))
                return False
        key = self.active_tool
        if key=='select':
            return self.accept_crossing((x,y)) if self.crossing_points is not None else False
        point = (x,y)
        try:
            if not all(isfinite(value) and abs(value)<=100000. for value in point):
                raise ValueError('Koordinatlar ±100.000 mm aralığında olmalı.')
            if self.extra_steps():
                self.accept_extra(point)
            elif key in ('dimension','text'):
                self.accept_annotation(point)
            elif key=='info':
                self.accept_info(point)
            elif key=='point':
                self.finish_construction(self.entities,annotations=[*self.annotations,Mark(point)])
            elif key=='block':
                self.accept_block(point)
            elif self.circle_picking():
                self.accept_circle_pick(point)
            elif self.edits_nodes():
                points = [*self.pending,self.node_at(point)]
                if len(points)==len(METHODS[key][self.method].steps):
                    self.finish_construction(self.node_edit(points))
                else:
                    self.pending = points
                    self.update_tools()
            elif self.picks_objects():
                self.accept_target(point)
            elif key=='offset':
                self.finish_construction(self.construct_from_targets(None,point))
            elif key=='transform':
                points = [*self.pending,point]
                if self.pending and distance(self.pending[-1],point)<=1e-7:
                    raise ValueError('Bir önceki noktadan farklı bir nokta seçin.')
                if len(points)==len(METHODS[key][self.method].steps):
                    self.finish_construction(self.transform_points(points)[0])
                else:
                    self.pending = points
                    self.update_tools()
            elif key=='arc' and self.method=='tangential' and self.first_target is not None:
                index,pick = self.first_target
                self.finish_construction([*self.entities,tangent_arc(self.entities[index],pick,point)])
            elif key=='line' and self.method=='construction':
                if not self.pending:
                    self.pending = [point]
                    self.update_tools()
                else:
                    item = guide_through(self.pending[0],point)
                    self.finish_construction(self.entities,annotations=[*self.annotations,item])
            elif key=='line' and self.method=='relative' and self.first_target is not None:
                edge = relative_line(self.entities[self.first_target[0]],point,self.line_angle.value(),
                                     self.line_length.value())
                self.finish_construction([*self.entities,edge])
            elif key=='line' and self.method=='orthogonal' and self.first_target is not None:
                edge = orthogonal_line(self.entities[self.first_target[0]],point)
                self.finish_construction([*self.entities,edge])
            elif self.collects_points():
                self.add_spline_point(point)
            elif self.chaining() and self.pending:
                self.extend_line(point)
            elif key=='fillet':
                self.finish_construction(fillet(self.entities,point,self.radius.value()))
            else:
                points = [*self.pending,point]
                if not self.chaining() and len(points)==len(METHODS[key][self.method].steps):
                    additions = self.build(points)
                    self.finish_construction([*self.entities,*additions])
                else:
                    if self.pending and distance(self.pending[-1],point)<=1e-7:
                        raise ValueError('Bir önceki noktadan farklı bir nokta seçin.')
                    self.pending = points
                    self.update_tools()
        except ValueError as error:
            self.note.setText(str(error))
            return False
        if not self.relative_locked:
            self.set_relative_zero(point)
        return True

    def accept_block(self,point):
        name = self.block_name.currentText().strip()
        if self.method=='edit':
            if name not in self.blocks:
                raise ValueError('Düzenlenecek bloğu listeden seçin.')
            block = make_block(self.entities,self.block_source,point,name)
            entities,pens,count = regenerate_inserts(self.entities,self.aligned_pens(),self.inserts,block)
            before = self.entities
            self.commit(entities,pens=pens)
            if count and self.entities is before:
                return                                     # refused: an insert is on a locked layer
            self.blocks[name] = block
            self.block_source = ()
            self.tool_buttons['select'].click()
            self.note.setText(f'"{name}" bloğu yeniden tanımlandı ({len(block.entities)} öğe); {count} ek güncellendi.')
            return
        if self.method=='create':
            block = make_block(self.entities,self.block_source,point,name)
            self.blocks[block.name] = block
            self.block_name.blockSignals(True)
            if self.block_name.findText(block.name)<0:
                self.block_name.addItem(block.name)
            self.block_name.blockSignals(False)
            self.block_source = ()
            self.tool_buttons['select'].click()
            self.note.setText(f'"{block.name}" bloğu oluşturuldu ({len(block.entities)} öğe). Blok ekle (IB) ile yerleştirin.')
            return
        if name not in self.blocks:
            raise ValueError('Önce bir blok oluşturun veya listeden seçin.')
        insertion = Insertion(name,point,self.block_angle.value(),self.block_factor.value(),self.block_columns.value(),
                              self.block_rows.value(),(self.block_column_gap.value(),self.block_row_gap.value()))
        placed = insertion.entities(self.blocks[name])
        number = max(self.inserts,default=0)+1
        self.inserts[number] = insertion
        pens = [*self.aligned_pens(),*[replace(self.current_pen,insert=number)]*len(placed)]
        self.finish_construction([*self.entities,*placed],pens=pens)

    def placed_block(self,block,point):
        return insert_block(block,point,self.block_angle.value(),self.block_factor.value(),
                            columns=self.block_columns.value(),rows=self.block_rows.value(),
                            spacing=(self.block_column_gap.value(),self.block_row_gap.value()))

    def set_blocks(self,blocks,current=None):
        self.blocks = blocks
        self.block_name.blockSignals(True)
        self.block_name.clear()
        self.block_name.addItems(list(blocks))
        if current is not None:
            self.block_name.setCurrentText(current)
        self.block_name.blockSignals(False)
        self.update_preview()

    def rename_current_block(self,new):
        old = self.block_name.currentText().strip()
        if not new.strip():
            raise ValueError('Yeni blok adını yazın: BR <yeni ad>.')
        self.set_blocks(rename_block(self.blocks,old,new),new.strip())
        self.inserts = {key:replace(value,block=new.strip()) if value.block==old else value
                        for key,value in self.inserts.items()}
        self.note.setText(f'"{old}" bloğunun adı "{new.strip()}" oldu.')

    def ask_block_rename(self):
        old = self.block_name.currentText().strip()
        new,accepted = QInputDialog.getText(self,'Bloğu yeniden adlandır','Yeni ad:',text=old)
        if accepted:
            try:
                self.rename_current_block(new)
            except ValueError as error:
                self.note.setText(str(error))

    def drop_block(self):
        name = self.block_name.currentText().strip()
        try:
            self.set_blocks(remove_block(self.blocks,name))
            self.inserts = {key:value for key,value in self.inserts.items() if value.block!=name}
        except ValueError as error:
            self.note.setText(str(error))
            return
        self.note.setText(f'"{name}" bloğu kitaplıktan silindi; yerleştirilmiş kopyalar çizimde kalır.')

    def lock_layer(self,name,locked):
        if locked==(name in self.locked_layers):
            return
        self.locked_layers ^= {name}
        self.lock_actions[name].setChecked(locked)
        self.note.setText(f'{self.layer_title(name)} katmanı {"kilitlendi: görünür ve yakalanır, değiştirilemez" if locked else "kilidi açıldı"}.')

    def show_layer(self,name,shown):
        if shown==(name not in self.hidden_layers):
            return
        self.hidden_layers ^= {name}
        self.view.hidden_layers = frozenset(self.hidden_layers)
        if not shown and self.current_pen.layer==name:
            self.set_current_layer('0')                     # LibreCAD 2.2.1.6: the current layer stays visible
        self.view.set_annotations(self.annotations)
        self.layer_actions[name].setChecked(shown)
        if name in self.user_layers:
            self.selection.sync(self.selection.indices)
            self.draw_entities()
        title = self.layer_title(name)
        self.note.setText(f'{title} katmanı {"gösteriliyor" if shown else "gizlendi"}.')

    # ------------------------------------------------------------ LibreCAD 2.2.1.6 extra tools
    EXTRA_STEPS = {('polygon','star'):('p','p','p'),('rectangle','one_point'):('p',),
                   ('line','point_to_line'):('p','line'),('line','freehand'):('p','p'),
                   ('curve','parabola4'):('p','p','p','p','axis'),('curve','parabola_focus'):('p','line','p','p'),
                   ('point','line_points'):('p','p'),('point','cross'):('round',),
                   ('divide','break'):('cut',),('divide','slice'):('open',),('divide','slice_circle'):('circle',),
                   ('transform','duplicate'):('any',),('text','explode'):('note',),('trim','join'):('line','line')}
    EXTRA_PICKS = {'line':'Bir çizgi seçin.','round':'Daire, yay veya elips seçin.','cut':'Çizgi, yay veya daire seçin.','open':'Çizgi veya yay seçin.','circle':'Bir daire seçin.',
                   'any':'Bir öğe seçin.','note':'Bir yazı seçin.'}

    def build_extra_options(self,row,field):
        def combo(items,title):
            control = QComboBox()
            for key,value in items.items():
                control.addItem(value[0] if isinstance(value,tuple) else value,key)
            control.setMaximumWidth(150)
            caption = field(title,control)
            control.currentIndexChanged.connect(lambda _index:self.update_tools() if hasattr(self,'option_widgets') else None)
            control.currentIndexChanged.connect(lambda _index:self.update_preview() if hasattr(self,'option_widgets') else None)
            return caption,control

        def number(title,low,high,value,decimals=3,tip=''):
            control = QDoubleSpinBox()
            control.setDecimals(decimals)
            control.setRange(low,high)
            control.setValue(value)
            control.setKeyboardTracking(False)
            caption = field(title,control)
            control.setMaximumWidth(84)                    # many options share the row (SLL: nine)
            if tip:
                control.setToolTip(tip); caption.setToolTip(tip)
            control.valueChanged.connect(self.update_preview)
            return caption,control

        def check(title,checked=False,tip=''):
            control = QCheckBox(title)
            control.setChecked(checked)
            control.setToolTip(tip)
            row.addWidget(control)
            control.toggled.connect(self.update_preview)
            return control
        star_outer_label,self.star_outer = number('Uç R (mm)',0.,100000.,10.)
        star_inner_label,self.star_inner = number('İç R (mm)',0.,100000.,0.)
        self.star_outer.setToolTip('Kol uçlarının yuvarlatma yarıçapı; 0 sivri uç. Sığmayan uç sivri kalır (LibreCAD).')
        self.star_inner.setToolTip('İç köşelerin yuvarlatma yarıçapı; 0 sivri köşe.')
        self.star_symmetric = check('Simetrik',True,'İşaretliyse iç köşeler iki kolun tam ortasındadır; değilse iç noktayı izler.')
        rect_width_label,self.rect_width = number('Genişlik (mm)',.001,100000.,100.)
        rect_height_label,self.rect_height = number('Yükseklik (mm)',.001,100000.,50.)
        shape_angle_label,self.shape_angle = number('Açı (°)',-360.,360.,0.)
        rect_anchor_label,self.rect_anchor = combo(ANCHORS,'Tutamak')
        self.rect_anchor.setCurrentIndex(list(ANCHORS).index('middle'))
        rect_corner_label,self.rect_corners = combo(CORNERS,'Köşe')
        rect_edges_label,self.rect_edges = combo(EDGES,'Kenarlar')
        self.rect_inner = check('İç ölçü',False,'Yuvarlatılmış köşede ölçüler yay merkezleri arasıdır (LibreCAD "Size inner").')
        self.rect_shift = check('Yay merkezine',False,'Tutamak köşe yayının merkezine kayar (LibreCAD "Snap shift").')
        p2l_mode_label,self.p2l_mode = combo({'intersection':'Kesişime kadar','length':'Sabit uzunluk'},'Boy')
        p2l_angle_label,self.p2l_angle = number('Açı (°)',-360.,360.,90.)
        self.p2l_angle.setToolTip('Hedef çizgiye göre açı; 90 dik çizgi.')
        part_snap_label,self.part_snap = combo(TICK_SNAPS,'Yerleşim')
        self.part_snap.setCurrentIndex(list(TICK_SNAPS).index('middle'))   # LibreCAD default: SNAP_MIDDLE
        end_offset_label,self.end_offset = number('Kayma (mm)',-100000.,100000.,0.,tip='Uç kayması: çizgi ucunun hedefin ötesine (eksi: berisine) uzaması.')
        point_edges_label,self.point_edges = combo(EDGE_MODES,'Uçlar')
        self.point_edges.setCurrentIndex(list(EDGE_MODES).index('both'))
        step_label,self.step_distance = number('Aralık (mm)',0.,100000.,0.,tip='Sabit aralık: sıfırdan büyükse Sayı yerine bu adım kullanılır.')
        self.step_distance.setToolTip('0: sayıya göre eşit bölme; büyük değer: bu aralıkla konur.')
        self.fit_within = check('Çizgiye sığdır',False,'Sabit aralıkta noktalar iki nokta arasında kalır.')
        cross_mode_label,self.cross_mode = combo(CROSS_MODES,'Ölçü')
        cross_x_label,self.cross_x = number('X',0.,100000.,2.)
        cross_y_label,self.cross_y = number('Y',0.,100000.,0.)
        self.cross_y.setToolTip('0 ise X değeri kullanılır.')
        break_label,self.break_mode = combo({'divide':'Böl','gap':'Tıklanan parçayı sil','keep':'Yalnız tıklananı bırak'},'Sonuç')
        tick_length_label,self.tick_length = number('Çentik (mm)',0.,100000.,20.)
        tick_angle_label,self.tick_angle = number('Açı (°)',-360.,360.,90.,tip='Çentik açısı (Öğeye göre işaretliyse öğenin doğrultusuna göre).')
        self.tick_relative = check('Öğeye göre',True,'Çentik açısı öğenin doğrultusuna göredir.')
        self.slice_split = check('Böl',False,'Öğeyi çentik noktalarından ayrı parçalara böler.')
        circle_start_label,self.circle_start = number('Başlangıç (°)',-360.,360.,0.)
        join_first_label,self.join_first = combo(JOIN_EDGES,'1. çizgi')
        join_second_label,self.join_second = combo(JOIN_EDGES,'2. çizgi')
        dup_x_label,self.dup_dx = number('ΔX (mm)',-100000.,100000.,0.)
        dup_y_label,self.dup_dy = number('ΔY (mm)',-100000.,100000.,0.)
        self.freehand_trace = []
        self.extra_option_widgets = {
            'star':(star_outer_label,self.star_outer,star_inner_label,self.star_inner,self.star_symmetric),
            'rect':(rect_width_label,self.rect_width,rect_height_label,self.rect_height,rect_anchor_label,self.rect_anchor,
                    rect_corner_label,self.rect_corners),
            'rect_more':(rect_edges_label,self.rect_edges),
            'rect_round':(self.rect_inner,self.rect_shift),
            'shape_angle':(shape_angle_label,self.shape_angle),
            'p2l':(p2l_mode_label,self.p2l_mode,p2l_angle_label,self.p2l_angle),
            'part_snap':(part_snap_label,self.part_snap),
            'end_offset':(end_offset_label,self.end_offset),
            'point_edges':(point_edges_label,self.point_edges),
            'step':(step_label,self.step_distance),
            'within':(self.fit_within,),
            'cross':(cross_mode_label,self.cross_mode,cross_x_label,self.cross_x,cross_y_label,self.cross_y),
            'break':(break_label,self.break_mode),
            'tick':(tick_length_label,self.tick_length,tick_angle_label,self.tick_angle,self.tick_relative,self.slice_split),
            'circle_start':(circle_start_label,self.circle_start),
            'dup':(dup_x_label,self.dup_dx,dup_y_label,self.dup_dy),
            'join':(join_first_label,self.join_first,join_second_label,self.join_second),
        }

    def extra_options(self):
        key,method = self.active_tool,self.method
        if (key,method)==('polygon','star'):
            return {'sides','star'}
        if (key,method)==('rectangle','one_point'):
            corner = self.rect_corners.currentData()
            return {'rect','shape_angle',*({'radius','rect_round'} if corner=='round' else {'bevel'} if corner=='bevel'
                                           else {'rect_more'})}
        if (key,method)==('line','point_to_line'):
            return {'p2l','part_snap','length'} if self.p2l_mode.currentData()=='length' else {'p2l','end_offset'}
        if (key,method)==('point','line_points'):
            return {'count','point_edges','step',*({'within'} if self.step_distance.value()>0 else ())}
        if (key,method)==('point','cross'):
            return {'cross','shape_angle'}
        if (key,method)==('divide','break'):
            return {'break'}
        if (key,method)==('divide','slice'):
            return {'count','tick','part_snap','end_offset','point_edges','step'}
        if (key,method)==('divide','slice_circle'):
            return {'count','tick','part_snap','end_offset','circle_start'}
        if (key,method)==('transform','duplicate'):
            return {'dup'}
        if (key,method)==('trim','join'):
            return {'join'}
        if (key,method) in self.EXTRA_STEPS:
            return set()
        return None

    def extra_steps(self):
        return self.EXTRA_STEPS.get((self.active_tool,self.method),())

    def extra_kind(self):
        steps = self.extra_steps()
        if not steps:
            return None
        return steps[min(len(self.pending)+len(self.circle_picks),len(steps)-1)]

    def extra_hit(self,point,kind):
        tolerance = 7/self.view.transform().m11()
        if kind=='note':
            notes = [(i,item) for i,item in enumerate(self.annotations) if isinstance(item,Note)]
            index = nearest_annotation([item for _,item in notes],point,tolerance)
            return None if index is None else notes[index][0]
        kinds = {'line':(Line,),'round':(Circle,Arc,Curve),'cut':(Line,Arc,Circle),'open':(Line,Arc),'circle':(Circle,)}.get(kind)
        hidden = self.hidden_indices()|{index for index,_ in self.circle_picks}
        candidates = ((distance_to_entity(entity,point),i) for i,entity in enumerate(self.entities)
                      if i not in hidden and (kinds is None or isinstance(entity,kinds))
                      and not (kind=='round' and isinstance(entity,Curve) and entity.kind!='ellipse'))
        gap,index = min(candidates,default=(float('inf'),None))
        return index if gap<=tolerance else None

    def extra_result(self,picks,points):
        """(entities, annotations or None) of the active LibreCAD extra tool for these inputs."""
        method = self.method
        entities,annotations = self.entities,None
        picked = [] if method=='explode' else [self.entities[index] for index,_ in picks]
        if method=='star':
            entities = [*entities,*star(*points,self.sides.value(),symmetric=self.star_symmetric.isChecked(),
                                        outer_radius=self.star_outer.value(),inner_radius=self.star_inner.value())]
        elif method=='one_point':
            entities = [*entities,*rectangle_at(points[0],self.rect_width.value(),self.rect_height.value(),
                                                angle=self.shape_angle.value(),anchor=self.rect_anchor.currentData(),
                                                corners=self.rect_corners.currentData(),radius=self.radius.value(),
                                                bevel=(self.bevel_first.value(),self.bevel_second.value()),
                                                inner=self.rect_inner.isChecked(),shift=self.rect_shift.isChecked(),
                                                edges=self.rect_edges.currentData())]
        elif method=='point_to_line':
            fixed = self.p2l_mode.currentData()=='length'
            entities = [*entities,point_to_line(points[0],picked[0],angle=self.p2l_angle.value(),
                                                length=self.line_length.value() if fixed else None,
                                                offset=self.end_offset.value(),snap=self.part_snap.currentData())]
        elif method=='freehand':
            entities = [*entities,*freehand([points[0],*self.freehand_trace,points[-1]],2/self.view.transform().m11())]
        elif method=='parabola4':
            candidates = parabolas_through(points[:4])
            if len(points)==5:
                curve = nearest_parabola(candidates,points[4])
            elif len(candidates)==1:
                curve = candidates[0][0]
            else:
                raise LookupError(candidates)
            entities = [*entities,curve]
        elif method=='parabola_focus':
            entities = [*entities,parabola_focus(points[0],picked[0],points[1],points[2])]
        elif method=='line_points':
            marks = line_points(*points,self.bisector_count.value(),edges=self.point_edges.currentData(),
                                fixed=self.step_distance.value() or None,within=self.fit_within.isChecked())
            annotations = [*self.annotations,*(Mark(point) for point in marks)]
        elif method=='cross':
            segments = cross(picked[0],self.cross_mode.currentData(),self.cross_x.value(),self.cross_y.value(),
                             self.shape_angle.value())
            annotations = [*self.annotations,*(Segment(*segment) for segment in segments)]
        elif method=='break':
            index,pick = picks[0]
            mode = self.break_mode.currentData()
            entities = break_divide(entities,index,pick,remove=mode!='divide',remove_selected=mode=='gap')
        elif method in ('slice','slice_circle'):
            index,_pick = picks[0]
            circle = method=='slice_circle'                # SLC: no ends, no fixed step (LibreCAD line/circle variants)
            ticks,pieces = slice_divide(picked[0],self.bisector_count.value(),length=self.tick_length.value(),
                                        angle=self.tick_angle.value(),relative=self.tick_relative.isChecked(),
                                        snap=self.part_snap.currentData(),offset=self.end_offset.value(),
                                        edges='both' if circle else self.point_edges.currentData(),
                                        fixed=None if circle else self.step_distance.value() or None,
                                        start_angle=self.circle_start.value() if circle else 0.,
                                        divide=self.slice_split.isChecked())
            if pieces is not None:
                entities = [*entities[:index],*pieces,*entities[index+1:]]
            if ticks:
                annotations = [*self.annotations,*(Segment(*tick) for tick in ticks)]
        elif method=='join':
            (first,first_pick),(second,second_pick) = picks
            entities = line_join(entities,first,first_pick,second,second_pick,first_edge=self.join_first.currentData(),
                                 second_edge=self.join_second.currentData())
        elif method=='duplicate':
            entities,_made = duplicated(entities,[picks[0][0]],self.dup_dx.value(),self.dup_dy.value())
        elif method=='explode':
            index = picks[0][0]
            note = self.annotations[index]
            font = QFont(self.font())
            family = FONTS.get(note.font,FONTS['standard'])[3]
            if family:
                font.setFamily(family)
            font.setPointSizeF(100.)
            metrics = QFontMetricsF(font)
            advance = lambda text:metrics.horizontalAdvance(text)/metrics.capHeight()*note.height if text else 0.
            annotations = [*self.annotations[:index],*letters(note,advance),*self.annotations[index+1:]]
        return entities,annotations

    def accept_extra(self,point):
        steps = self.extra_steps()
        kind = self.extra_kind()
        picks,points = list(self.circle_picks),list(self.pending)
        if kind in self.EXTRA_PICKS:
            hit = self.extra_hit(point,kind)
            if hit is None:
                raise ValueError(self.EXTRA_PICKS[kind])
            picks.append((hit,point))
        else:
            if points and distance(points[-1],point)<=1e-7:
                raise ValueError('Bir önceki noktadan farklı bir nokta seçin.')
            points.append(point)
        if len(picks)+len(points)==len(steps) or (self.method=='parabola4' and len(points)==4):
            try:
                entities,annotations = self.extra_result(picks,points)
            except LookupError:
                self.pending = points                      # two parabolas: the next click picks the axis
                self.update_tools()
                return
            if self.method=='freehand':
                self.freehand_trace = []
            self.finish_construction(entities,annotations=annotations)
            if self.method in ('break','slice','slice_circle','cross','duplicate'):
                self.note.setText(self.note.text() or METHODS[self.active_tool][self.method].steps[0])
            return
        self.circle_picks,self.pending = picks,points
        if self.method=='freehand':
            self.freehand_trace = []
        if self.method!='explode':
            self.view.set_selection(tuple(self.entities[i] for i,_ in picks),())
        self.update_tools()

    def extra_preview(self,point):
        kind = self.extra_kind()
        picks,points = list(self.circle_picks),list(self.pending)
        if kind in self.EXTRA_PICKS:
            hit = self.extra_hit(point,kind)
            if hit is None:
                return (),(),None
            if kind=='note':
                return (),(),'Yazı harflere ayrılır'
            picks.append((hit,point))
        else:
            if self.method=='freehand' and points and (not self.freehand_trace or
                                                       distance(self.freehand_trace[-1],point)>=2/self.view.transform().m11()):
                self.freehand_trace.append(point)
            points.append(point)
        steps = self.extra_steps()
        if self.method=='parabola_focus' and len(points)==2:
            return (),(),None
        if len(picks)+len(points)<len(steps) and not (self.method=='parabola4' and len(points)==4):
            if picks and kind not in self.EXTRA_PICKS:
                return (),tuple(self.entities[i] for i,_ in picks),None
            if picks:
                return (),(self.entities[picks[-1][0]],),None
            return (),(),None
        try:
            entities,annotations = self.extra_result(picks,points)
        except LookupError as error:
            curves = [candidate[0] for candidate in error.args[0]]
            return tuple(curves),(),'İki parabol: ekseni seçin'
        if annotations is not None:
            self.annotation_draft = tuple(item for item in annotations if item not in self.annotations)
        changed = [entity for i,entity in enumerate(entities) if i>=len(self.entities) or entity!=self.entities[i]]
        if len(entities)<len(self.entities) and not changed:
            return (),tuple(self.entities[i] for i,_ in picks),'Parça silinir'
        return tuple(changed),(),self.geometry_measure(changed) if changed else None

    def edits_nodes(self):
        return self.active_tool=='divide' and self.method in ('node_delete','node_between')

    def node_at(self,point):
        """The segment end nearest the click (LibreCAD picks polyline nodes, not free points)."""
        nodes = [end for entity in self.entities if isinstance(entity,(Line,Arc)) for end in (entity.start,entity.end)]
        node = min(nodes,key=lambda end:distance(end,point),default=None)
        if node is None or distance(node,point)>7/self.view.transform().m11():
            raise ValueError('Bir düğümü (parça ucunu) tıklayın.')
        return node

    def node_edit(self,points):
        if self.method=='node_delete':
            return delete_node(self.entities,points[0])
        return delete_between(self.entities,*points)

    def circle_picking(self):
        return (self.active_tool=='circle' and self.method in self.CIRCLE_PICKS
                or (self.active_tool,self.method)==('curve','ellipse_lines'))

    def circle_hit(self,point):
        """Nearest line/arc/circle (only arcs for Yaydan daire) not picked yet."""
        picked = {index for index,_ in self.circle_picks}
        kinds = (Arc,) if self.method=='by_arc' else (Line,) if self.method=='ellipse_lines' else (Line,Arc,Circle)
        picked |= self.hidden_indices()
        candidates = ((distance_to_entity(entity,point),i) for i,entity in enumerate(self.entities)
                      if i not in picked and isinstance(entity,kinds))
        gap,index = min(candidates,default=(float('inf'),None))
        return index if gap<=7/self.view.transform().m11() else None

    def circle_result(self,picks,points):
        if self.method=='ellipse_lines':
            return [*self.entities,ellipse_inscribed([self.entities[i] for i,_ in picks])]
        if self.method=='by_arc':
            index,_ = picks[0]
            entities = list(self.entities)
            entities[index] = circle_by_arc(entities[index])
            return entities
        circle = tangent_circle_through([self.entities[i] for i,_ in picks],[p for _,p in picks],points)
        return [*self.entities,circle]

    def accept_circle_pick(self,point):
        wanted,points = self.CIRCLE_PICKS[self.method]
        if len(self.circle_picks)<wanted:
            hit = self.circle_hit(point)
            if hit is None:
                raise ValueError('Yay seçin.' if self.method=='by_arc' else 'Çizgi seçin.' if self.method=='ellipse_lines'
                                 else 'Çizgi, yay veya daire seçin.')
            picks = [*self.circle_picks,(hit,point)]
        else:
            if self.pending and distance(self.pending[-1],point)<=1e-7:
                raise ValueError('Bir önceki noktadan farklı bir nokta seçin.')
            picks = self.circle_picks
            self.pending = [*self.pending,point]
        if len(picks)==wanted and len(self.pending)==points:
            self.finish_construction(self.circle_result(picks,self.pending))
            return
        self.circle_picks = picks
        self.view.set_selection(tuple(self.entities[i] for i,_ in picks),())
        self.update_tools()

    def circle_pick_preview(self,point):
        wanted,points = self.CIRCLE_PICKS[self.method]
        picks,chosen = self.circle_picks,list(self.pending)
        if len(picks)<wanted:
            hit = self.circle_hit(point)
            if hit is None:
                return (),(),None
            picks = [*picks,(hit,point)]
            if len(picks)<wanted or points:
                return (),(self.entities[hit],),None
        else:
            chosen.append(point)
            if len(chosen)<points:
                return (),(),None
        result = self.circle_result(picks,chosen)
        circle = result[-1] if self.method!='by_arc' else result[picks[0][0]]
        return (circle,),(),self.geometry_measure([circle])

    def collects_points(self):
        """Splines take any number of points; Enter (or the first point again) finishes them."""
        return self.active_tool=='curve' and self.method.startswith('spline')

    def add_spline_point(self,point):
        if self.pending and distance(self.pending[-1],point)<=1e-7:
            raise ValueError('Bir önceki noktadan farklı bir nokta seçin.')
        if len(self.pending)>=2 and distance(self.pending[0],point)<=1e-7:
            self.finish_construction([*self.entities,*self.build([*self.pending,point])])
            return
        self.pending = [*self.pending,point]
        self.update_tools()

    def set_relative_zero(self,point,locked=None):
        """LibreCAD relative zero: @X,Y and @d<a start here; it follows each point unless locked."""
        if locked is not None:
            self.relative_locked = locked
        self.last_point = point
        self.view.relative_zero = (point,self.relative_locked)
        self.view.viewport().update()

    def extend_line(self,point):
        if distance(self.pending[-1],point)<=1e-7:
            raise ValueError('Çizgi için farklı bir bitiş noktası seçin.')
        edge = self.chain_segment(point)
        if self.snake_axis is not None:
            self.snake_axis = 1-self.snake_axis
        if point==self.pending[0]:
            if self.line_steps<2:
                raise ValueError('Kapalı kontur için en az üç kenar çizin.')
            self.finish_construction([*self.entities,edge])
        else:
            self.line_steps += 1
            self.pending = [self.pending[0],point]
            self.commit([*self.entities,edge])

    def chain_segment(self,point):
        if not self.arc_segment():
            return Line(self.pending[-1],point)
        if not self.line_steps:
            raise ValueError('İlk parça çizgi olmalı; yay önceki parçaya teğet devam eder.')
        return tangent_arc(self.entities[-1],self.pending[-1],point)

    def accept_info(self,point):
        """Bilgi: measure and report in the status line; the drawing does not change."""
        method = self.method
        if method=='point_entity':
            if self.first_target is not None:
                return self.report(entity_distance(self.entities[self.first_target[0]],point)[0])
            hit = self.target_at(point)
            if hit is None:
                raise ValueError('Ölçülecek öğeyi tıklayın.')
            self.first_target = hit,point
            self.view.set_selection((self.entities[hit],),())
            return self.update_tools()
        if method in self.INFO_TARGETS:
            hit = self.target_at(point)
            if hit is None:
                raise ValueError('Ölçülecek öğeyi tıklayın.')
            if method=='length':
                return self.report(entity_length(self.entities[hit]))
            if self.first_target is None:
                if not isinstance(self.entities[hit],Line):
                    raise ValueError('Açı için çizgi seçin.')
                self.first_target = hit,point
                self.view.set_selection((self.entities[hit],),())
                return self.update_tools()
            return self.report(line_angle(self.entities[self.first_target[0]],self.entities[hit]))
        if self.pending and distance(self.pending[-1],point)<=1e-7:
            raise ValueError('Bir önceki noktadan farklı bir nokta seçin.')
        if method=='distance':
            if not self.pending:
                self.pending = [point]
                return self.update_tools()
            return self.report(point_distance(self.pending[0],point))
        if len(self.pending)>=3 and distance(self.pending[0],point)<=1e-7:
            return self.report(polygon_area(self.pending))
        self.pending = [*self.pending,point]
        self.update_tools()

    def report(self,text):
        self.cancel_points()
        self.note.setText(text+' · Yeni ölçüm için tıklayın.')

    def info_preview(self,point):
        method = self.method
        if method=='point_entity':
            if self.first_target is None:
                hit = self.target_at(point)
                return (),(() if hit is None else (self.entities[hit],)),None
            entity = self.entities[self.first_target[0]]
            detail,near = entity_distance(entity,point)
            return (),((entity,Line(near,point)) if distance(near,point)>1e-7 else (entity,)),detail
        if method in self.INFO_TARGETS:
            hit = self.target_at(point)
            if hit is None:
                return (),(),None
            entity = self.entities[hit]
            if method=='length':
                return (),(entity,),entity_length(entity)
            if self.first_target is None:
                return (),(entity,),None
            first = self.entities[self.first_target[0]]
            try:
                return (),(first,entity),line_angle(first,entity)
            except ValueError:
                return (),(first,),None
        if not self.pending or distance(self.pending[-1],point)<=1e-7:
            return (),(),None
        if method=='distance':
            return (),(Line(self.pending[0],point),),point_distance(self.pending[0],point)
        corners = [*self.pending,point]
        guide = tuple(Line(a,b) for a,b in zip(corners,corners[1:]+corners[:1]) if distance(a,b)>1e-7)
        try:
            detail = polygon_area(corners)
        except ValueError:
            detail = None
        return (),guide,detail

    def picks_objects(self):
        if self.edits_nodes() or self.extra_steps():
            return False
        if self.active_tool=='offset' and self.method=='through' and self.first_target is not None:
            return False
        if self.active_tool=='info':
            return self.method in self.INFO_TARGETS or (self.method=='point_entity' and self.first_target is None)
        if self.active_tool=='arc' and self.method=='tangential':
            return self.first_target is None
        if self.active_tool=='line':
            return {'orthogonal':self.first_target is None,'relative':self.first_target is None,'bisector':True,
                    'tangent_point':bool(self.pending),'tangent_circles':True,'orth_tangent':True}.get(self.method,False)
        return (self.method in ('two_lines','tangent','bevel') or self.active_tool in self.TARGET_TOOLS
                or self.gathering())

    def gathering(self):
        """Transform tools first collect entities (LibreCAD "Select to modify")."""
        return self.active_tool=='transform' and self.method not in ('stretch','duplicate') and not self.modify_ready

    def target_count(self):
        single = (self.measures_length() or (self.active_tool=='divide' and self.method!='segments')
                  or self.method=='tangent_point' or (self.active_tool,self.method) in (('offset','side'),('offset','chain')))
        return 1 if single else 2

    def keeps_limit(self):
        """LibreCAD keeps the limit after a trim or extend so several entities can follow it."""
        return (self.active_tool,self.method) in (('trim','single'),('extend','boundary'))

    def target_at(self,point):
        excluded = self.first_target[0] if self.first_target is not None else None
        hidden = self.hidden_indices()
        any_kind = (self.method in ('tangent','length','tangential','point_entity') or self.active_tool in self.TARGET_TOOLS
                    or (self.active_tool,self.method)==('fillet','two_lines')
                    or self.gathering())
        radial = ((self.active_tool=='dimension' and self.method!='angular')
                  or self.method in ('tangent_point','tangent_circles')
                  or (self.method=='orth_tangent' and self.first_target is not None))
        # Ellipses and splines are only selected, used as a trim/extend boundary or measured.
        curves = (self.gathering() or self.method in ('length','point_entity')
                  or (self.keeps_limit() and self.first_target is None))
        candidates = ((distance_to_entity(entity,point),i) for i,entity in enumerate(self.entities)
                      if i!=excluded and i not in hidden and (curves if isinstance(entity,Curve) else
                                          not isinstance(entity,Line) if radial else
                                          any_kind or isinstance(entity,Line)))
        gap,index = min(candidates,default=(float('inf'),None))
        return index if gap<=7/self.view.transform().m11() else None

    def accept_target(self,point):
        hit = self.target_at(point)
        if hit is None:
            raise ValueError('Konturun üzerinde geçerli bir nesne seçin.')
        if self.gathering():
            self.modify_indices ^= {hit}
            self.show_modify()
            self.update_tools()
            return
        if self.first_target is None and self.target_count()==2:
            self.first_target = hit,point
            self.view.set_selection((self.entities[hit],),())
            self.update_tools()
        elif self.keeps_limit() or (self.target_count()==1 and not self.pending):
            self.commit(self.construct_from_targets(hit,point),sources=(hit,) if self.active_tool=='offset' else ())
            self.view.show_creation_preview((),())
            limit = (self.entities[self.first_target[0]],) if self.first_target is not None else ()
            self.view.set_selection(limit,())
        else:
            self.finish_construction(self.construct_from_targets(hit,point))

    def construct_from_targets(self,hit,point):
        key,method = self.active_tool,self.method
        if key=='extend' and method in ('amount','total'):
            return lengthen(self.entities,hit,point,self.amount.value(),total=method=='total')
        if key=='divide' and method=='segments':
            return trim_segments(self.entities,self.first_target[0],hit)
        if key=='divide':
            return divide(self.entities,hit,point)
        if method=='orth_tangent':
            return [*self.entities,orthogonal_tangent(self.entities[self.first_target[0]],self.entities[hit],point)]
        if method=='tangent_circles':
            first,first_pick = self.first_target
            return [*self.entities,tangent_between(self.entities[first],first_pick,self.entities[hit],point)]
        if method=='tangent_point':
            return [*self.entities,tangent_from_point(self.pending[0],self.entities[hit],point)]
        if key=='offset':
            number = self.copies.value()
            if method=='side':
                return offset(self.entities,hit,self.offset_distance.value(),point,number=number)[0]
            if method=='chain':
                return offset_chain(self.entities,hit,self.offset_distance.value(),point,number=number)[0]
            index = self.first_target[0]
            gap = distance_to_support(self.entities[index],point)
            return offset(self.entities,index,gap,point,number=number)[0]
        first,first_pick = self.first_target
        if method=='bisector':
            edges = bisector_lines(self.entities[first],first_pick,self.entities[hit],point,self.line_length.value(),
                                   self.bisector_count.value())
            return [*self.entities,*edges]
        if method=='bevel':
            return bevel(self.entities,first,first_pick,hit,point,self.bevel_first.value(),
                         self.bevel_second.value(),trim=self.bevel_trim.isChecked())
        if key=='trim':
            if method=='single':
                return trim(self.entities,first,hit,point)
            return trim_two(self.entities,first,first_pick,hit,point)
        if key=='extend':
            return extend(self.entities,first,hit,point)
        if method=='two_lines':
            return fillet_pair(self.entities,first,first_pick,hit,point,self.radius.value(),
                               trim=self.bevel_trim.isChecked())
        circle = tangent_circle(self.entities[first],first_pick,self.entities[hit],point,self.radius.value())
        return [*self.entities,circle]

    def transform_points(self,points):
        """(entities, result indices) of the transform tools from picked points."""
        method = self.method
        if method=='stretch':
            corner1,corner2,base,target = points
            return stretch(self.entities,corner1,corner2,(target[0]-base[0],target[1]-base[1])),[]
        options = dict(keep=self.keep_original.isChecked())
        if method=='mirror':
            return mirror_copy(self.entities,self.modify_indices,*points,**options)
        options['number'] = self.copies.value()
        if method=='move':
            base,target = points
            return move_copy(self.entities,self.modify_indices,(target[0]-base[0],target[1]-base[1]),**options)
        if method=='rotate_two':
            return rotate_two_copy(self.entities,self.modify_indices,*points,self.line_angle.value(),
                                   self.second_angle.value(),**options)
        if method=='move_rotate':
            return move_rotate_copy(self.entities,self.modify_indices,*points,self.line_angle.value(),**options)
        center,reference,target = points
        if method=='rotate':
            angle = degrees(atan2(target[1]-center[1],target[0]-center[0])-atan2(reference[1]-center[1],
                                                                                 reference[0]-center[0]))
            return rotate_copy(self.entities,self.modify_indices,center,angle,**options)
        size = distance(center,reference)
        if size<=1e-7:
            raise ValueError('Referans noktası merkezden farklı olmalı.')
        return scale_copy(self.entities,self.modify_indices,center,scale_factor(center,reference,target),**options)

    def transform_value(self,value,value_y=None):
        center = self.pending[0]
        options = dict(keep=self.keep_original.isChecked(),number=self.copies.value())
        if self.method=='rotate':
            return rotate_copy(self.entities,self.modify_indices,center,value,**options)
        return scale_copy(self.entities,self.modify_indices,center,value,value_y,**options)

    def show_modify(self):
        self.view.set_selection(tuple(self.entities[i] for i in sorted(self.modify_indices)),())

    def confirm_key(self):
        try:
            self.confirm()
        except ValueError as error:
            self.note.setText(str(error))

    def confirm(self):
        """Enter: finish collecting entities, or end the line chain."""
        if self.gathering():
            if not self.modify_indices:
                raise ValueError('Önce düzenlenecek öğeleri tıklayın.')
            self.modify_ready = True
            self.update_tools()
        elif self.line_steps:
            self.cancel_points()
        elif (self.active_tool,self.method)==('text','leader') and self.pending:
            item = leader(self.pending,self.note_text.text(),self.text_height.value())
            self.finish_construction(self.entities,annotations=[*self.annotations,item])
        elif self.active_tool=='info' and self.method=='area' and self.pending:
            self.report(polygon_area(self.pending))
        elif self.collects_points() and self.pending:
            self.finish_construction([*self.entities,*self.build(self.pending)])

    def selection_command(self,name):
        if name=='crossing':
            # LibreCAD "Select intersected entities": two points of a line; whatever it crosses is added.
            kept = set(self.selection.indices) if self.active_tool=='select' else set()
            self.activate_tool('select')
            self.selection.select(kept)
            self.crossing_points = []
            self.note.setText('Kesişim çizgisinin ilk noktasını tıklayın veya X,Y girin.')
            return
        if name=='none':
            self.activate_tool('select')
            self.selection.select(set())
            return
        if name in ('all','invert'):
            # LibreCAD sa / is: (invert) select every entity, then edit it with the Seç tool.
            current = set(self.selection.indices) if self.active_tool=='select' else set()
            self.activate_tool('select')
            everything = set(range(len(self.entities)))
            self.selection.select(everything if name=='all' else everything-current)
            return
        indices = sorted(self.selection.indices) if self.active_tool=='select' else []
        if not indices:
            raise ValueError('Önce Seç aracıyla öğeleri seçin.')
        if name=='delete':
            self.selection.delete()
            return
        if name=='properties':
            if len(indices)!=1:
                raise ValueError('Özellikler için tek bir öğe seçin.')
            self.edit_properties(indices[0])
            return
        if name=='attributes':
            self.edit_attributes(indices)
            return
        if name=='explode':
            pens = self.aligned_pens()
            linked = [i for i in indices if pens[i].insert is not None]
            if not linked:
                raise ValueError('Seçimde blok eki yok; patlatılacak bir şey bulunmadı.')
            self.commit(self.entities,indices,pens=exploded(pens,set(indices)))
            self.note.setText(f'{len(linked)} öğe blok ekinden ayrıldı; artık blok düzenlemesini izlemez.')
            return
        if name=='join':
            entities,made = join(self.entities,indices)
            self.commit(entities,made)
            self.note.setText(f'{len(indices)} öğe {len(made)} öğeye birleştirildi.')
            return
        entities = list(self.entities)
        for i in indices:
            entities[i] = reversed_entity(entities[i])
        self.commit(entities,indices)

    def properties_dialog(self,index):
        """LibreCAD Properties (mp): the numbers of one line, arc or circle."""
        dialog = QDialog(self)
        dialog.setWindowTitle('Özellikler')
        form = QFormLayout(dialog)
        dialog.fields = {}
        for key,title,value in properties(self.entities[index]):
            control = QDoubleSpinBox()
            control.setDecimals(3)
            angular = key in ('angle','sweep','turn','start','end')
            control.setRange(-360. if angular else -100000.,360. if angular else 100000.)
            control.setValue(value)
            control.setAccessibleName(title)
            form.addRow(title,control)
            dialog.fields[key] = control
        dialog.pen_fields = self.pen_rows(form,self.aligned_pens()[index])
        buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('Uygula')
        buttons.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        return dialog

    def edit_properties(self,index):
        dialog = self.properties_dialog(index)
        if dialog.exec()!=QDialog.Accepted:
            return False
        values = {key:control.value() for key,control in dialog.fields.items()}
        entities = list(self.entities)
        entities[index] = with_properties(entities[index],values)
        pens = with_pen(self.aligned_pens(),{index},**self.pen_changes(dialog.pen_fields))
        self.commit(entities,[index],pens=pens)
        return True

    def pen_rows(self,form,pen=None):
        """Katman / Renk / Çizgi tipi / Kalınlık rows; without ``pen`` (several entities) each starts at "Değiştirme"."""
        keep = [('Değiştirme',KEEP)] if pen is None else []
        choices = {'layer':('Katman',[(self.layer_title(name),name) for name in ('0',*self.user_layers)]),
                   'color':('Renk',[('Katmandan',None),*((title,number) for number,title in ACI_COLORS)]),
                   'linetype':('Çizgi tipi',[('Katmandan',None),*((title,name) for name,title in LINETYPES)]),
                   'width':('Kalınlık (mm)',[('Katmandan',None),*((f'{width:.2f}'.replace('.',','),width) for width in LINEWEIGHTS)])}
        fields = {}
        for key,(title,options) in choices.items():
            control = QComboBox()
            control.setAccessibleName(title)
            for text,value in [*keep,*options]:
                control.addItem(text,value)
            if pen is not None:
                value = getattr(pen,key)
                values = [value for _text,value in options]
                if value not in values:                 # e.g. an ACI colour or weight from an opened DXF
                    control.addItem(color_title(value) if key=='color' else str(value),value)
                    values.append(value)
                control.setCurrentIndex(values.index(value))
            form.addRow(title,control)
            fields[key] = control
        return fields

    @staticmethod
    def pen_changes(fields):
        return {key:control.currentData() for key,control in fields.items() if control.currentData()!=KEEP}

    def attributes_dialog(self,count):
        """LibreCAD Attributes (ma): layer and pen of every selected entity at once."""
        dialog = QDialog(self)
        dialog.setWindowTitle(f'Nitelikler · {count} öğe')
        form = QFormLayout(dialog)
        dialog.pen_fields = self.pen_rows(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('Uygula')
        buttons.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        return dialog

    def edit_attributes(self,indices):
        dialog = self.attributes_dialog(len(indices))
        if dialog.exec()!=QDialog.Accepted:
            return False
        changes = self.pen_changes(dialog.pen_fields)
        if changes:
            self.commit(self.entities,indices,pens=with_pen(self.aligned_pens(),set(indices),**changes))
            self.note.setText(f'{len(indices)} öğenin nitelikleri değiştirildi.')
        return True

    def finish_construction(self,entities,annotations=None,pens=None):
        self.pending.clear()
        self.circle_picks = []
        self.first_target = None
        sources = sorted(self.modify_indices) if self.active_tool=='transform' else ()
        if self.active_tool=='transform':
            self.modify_indices, self.modify_ready = set(), False
        self.line_steps = 0
        self.diameter_override = None
        self.pointer = None
        self.view.set_readout(None)
        self.clear_snap()
        self.commit(entities,annotations=annotations,pens=pens,sources=sources)

    def close_contour(self):
        if self.line_steps>=2:
            self.accept_point(*self.pending[0])

    def cancel_points(self):
        self.pending.clear(); self.line_steps = 0
        if self.circle_picks:
            self.circle_picks = []
            self.view.set_selection((),())
        self.dimension_lines = []
        if self.active_tool=='dimension':
            self.view.set_selection((),())
        if self.first_target is not None:
            self.first_target = None
            self.view.set_selection((),())
        if self.active_tool=='transform':
            self.show_modify()
        self.diameter_override = None
        self.pointer = None
        self.view.set_readout(None)
        self.clear_snap()
        self.view.show_creation_preview((),())
        self.view.show_annotation_preview(())
        self.update_tools()

    def accept_crossing(self,point):
        points = [*self.crossing_points,point]
        if len(points)<2:
            self.crossing_points = points
            self.note.setText('Kesişim çizgisinin ikinci noktasını tıklayın veya X,Y girin.')
            return True
        crossed = crossed_by(self.entities,*points)
        self.crossing_points = None
        self.view.clear_edit_preview()
        self.selection.select(set(self.selection.indices)|crossed)
        self.note.setText(f'Çizgiyi kesen {len(crossed)} öğe seçime eklendi. '+self.selection.note())
        return True

    def escape(self):
        if self.view_pick is not None:
            self.view_pick = None
            self.update_tools()
            return
        if self.crossing_points is not None:
            self.crossing_points = None
            self.view.clear_edit_preview()
            self.update_tools()
            return
        if self.active_tool=='select':
            if not self.selection.cancel():
                self.selection.select(())
        elif self.pending or self.first_target is not None or self.circle_picks:
            self.cancel_points()
        elif self.active_tool=='transform' and self.modify_indices:
            self.modify_indices, self.modify_ready = set(), False
            self.cancel_points()
        else:
            self.tool_buttons['select'].click()

    def restore(self, history, other):
        if history:
            self.selection.cancel()
            other.append((self.entities,frozenset(self.selection.indices),self.annotations,self.aligned_pens()))
            self.entities,indices,self.annotations,self.pens = history.pop()
            self.view.set_annotations(self.annotations)
            self.modify_indices, self.modify_ready = set(), False
            self.keep_pen_layers()
            self.draw_entities()
            self.selection.sync(indices if self.active_tool=='select' else ())
            self.cancel_points()

    def undo(self):
        self.restore(self.past,self.future)

    def redo(self):
        self.restore(self.future,self.past)

    def clear(self):
        self.selection.cancel()
        if self.entities or self.annotations:
            self.commit([],annotations=[])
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
            save_sketch_dxf(self.entities,path,overwrite=path.exists(),annotations=self.annotations,
                            blocks=tuple(self.blocks.values()),hidden_layers=tuple(self.hidden_layers),
                            locked_layers=tuple(sorted(self.locked_layers)),pens=self.aligned_pens(),
                            layers=tuple(self.user_layers.items()))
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
