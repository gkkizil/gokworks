"""Qt 2D view of the common analytic profile and external-pair rigid kinematics."""

from math import degrees, pi, radians, cos, sin, hypot
from PySide6.QtCore import Qt, QPointF, QRectF, Signal, QTimer, QElapsedTimer
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsView, QGraphicsScene, QGraphicsPathItem, QGraphicsEllipseItem, QGraphicsRectItem
from gui_qt.theme import COLORS
from gui_qt.technical import Ink, table_number
from .calculation import calculate_pair
from .geometry import gear_profile, pair_angles


def profile_path(spec):
    profile=gear_profile(spec)
    p=QPainterPath();p.moveTo(*profile.segments[0].point(0))
    for segment in profile.segments:
        if segment.kind=='line':
            p.lineTo(*segment.controls[-1])
        elif segment.kind=='bezier':
            p.cubicTo(*(v for point in segment.controls[1:] for v in point))
        else:
            r=segment.radius
            p.arcTo(QRectF(-r,-r,2*r,2*r),-degrees(segment.start_angle),-degrees(segment.end_angle-segment.start_angle))
    p.closeSubpath()
    if spec.bore_mm:
        r=spec.bore_mm/2;p.addEllipse(QRectF(-r,-r,2*r,2*r))
    p.setFillRule(Qt.OddEvenFill)
    return p


def cosmetic_pen(color,width=1.,style=Qt.SolidLine):
    p=QPen(QColor(color),width,style);p.setCosmetic(True)
    return p


class TechnicalView(QGraphicsView):
    """The profiles and bores belong to the model. Face detail is illustrative."""

    def setup_drawing(self, appearance, kind, rpm, angle=0):
        self.ink = Ink(appearance)
        self.kind, self.rpm, self.pressure = kind, rpm, radians(angle)
        self.wheels = []
        self.setBackgroundBrush(QColor(COLORS[appearance]['canvas']))

    def wheel(self, item, radius, bore, hub=0, ring=False):
        self.wheels.append((item, radius))
        if ring:
            return
        ink = self.ink
        hole = bore / 2
        boss = hub / 2 or max(radius * .32, hole * 1.48)
        if boss >= radius * .83:
            return
        for r, color in ((radius*.78, ink.shade), (radius*.74, ink.face),
                         (radius*.71, ink.steel), (boss, ink.shade), (boss*.93, ink.face)):
            if r <= hole or (r > boss and r < boss * 1.12):
                continue
            disc = QGraphicsEllipseItem(-r, -r, 2*r, 2*r, item)
            disc.setBrush(color)
            disc.setPen(cosmetic_pen(ink.frame, .85))
        if hole:
            slot = QGraphicsRectItem(-hole*.24, .86*hole, hole*.48, hole*.36, item)
            slot.setBrush(self.backgroundBrush())
            slot.setPen(cosmetic_pen(ink.edge))
            cut = QGraphicsEllipseItem(-hole, -hole, bore, bore, item)
            cut.setBrush(self.backgroundBrush())
            cut.setPen(cosmetic_pen(ink.edge))

    def finish_drawing(self, bounds):
        self.bounds = bounds
        self.scene().setSceneRect(bounds)
        self.fit()

    def fit(self):
        self.auto_fit = True
        if not self.scene().items():
            return
        rect = self.sceneRect()
        w, h = self.viewport().width(), self.viewport().height()
        scale = min(max(60, w-100)/rect.width(), max(60, h-110)/rect.height())
        self.resetTransform()
        self.scale(scale, -scale)
        self.centerOn(rect.center())

    def drawForeground(self, painter, rect):
        if not self.scene().items() or not getattr(self, 'wheels', None):
            return
        painter.save()
        transform = painter.worldTransform()
        painter.resetTransform()
        scale = abs(transform.m11())
        wheels = [(transform.map(item.pos()), radius * scale) for item, radius in self.wheels]
        bounds = transform.mapRect(self.bounds)
        guide = self.ink.guide
        edge = self.ink.edge
        zero = QPointF()
        x, y = QPointF(1, 0), QPointF(0, 1)

        def note(center, text, vertical=False):
            painter.save()
            painter.translate(center)
            if vertical:
                painter.rotate(-90)
            box = QRectF(painter.fontMetrics().boundingRect(text)).adjusted(-5,-2,5,2)
            box.moveCenter(zero)
            painter.fillRect(box, self.backgroundBrush())
            painter.setPen(self.ink.text)
            painter.drawText(box, Qt.AlignCenter, text)
            painter.restore()

        def arrow(point, direction, color):
            side = QPointF(-direction.y(), direction.x())
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF([point, point-direction*8+side*3, point-direction*8-side*3]))

        def dimension(a, b, offset, text):
            delta = b-a
            length = hypot(delta.x(), delta.y())
            if length < 2:
                return
            u = delta / length
            painter.setPen(cosmetic_pen(guide, .8))
            for end in (a,b):
                painter.drawLine(end, end+offset)
            a, b = a+offset, b+offset
            short = length < painter.fontMetrics().horizontalAdvance(text)+32
            ext = 12 if short else 0
            painter.drawLine(a-u*ext, b+u*ext)
            arrow(a, u if short else -u, guide)
            arrow(b, -u if short else u, guide)
            vertical = abs(u.y()) > .9
            note((a+b)/2 + ((x*17 if vertical else y*17) if short else zero), text, vertical)

        def spin(center, r, sign, title):
            if r < 20:
                return
            painter.setPen(cosmetic_pen(guide, 1.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(QRectF(center-x*r-y*r, center+x*r+y*r), 58*16, 64*16)
            t = radians(122 if sign > 0 else 58)
            arrow(center+QPointF(cos(t),-sin(t))*r, QPointF(-sin(t),-cos(t))*sign, guide)
            note(center-y*r, title)

        for center, radius in wheels:
            painter.setPen(cosmetic_pen(self.ink.frame, .85, Qt.DashDotLine))
            for unit in (x, y):
                painter.drawLine(center-unit*(radius+8), center+unit*(radius+8))
        kind = self.kind
        first, r1 = wheels[0]
        sign = 1 if self.rpm > 0 else -1
        def mm(symbol, pixels):
            return f'{symbol} = {table_number(pixels/scale)} mm'

        if kind=='planetary':
            planet, rp = wheels[2]
            painter.setPen(cosmetic_pen(edge, 1, Qt.DashDotLine))
            painter.drawLine(first, planet)
            orbit = hypot(*(planet-first).toTuple())
            note(first+y*(bounds.height()/2+24), mm('a',orbit)+'  ·  '+mm('d₁',2*r1)+'  ·  '+mm('d₂',2*rp))
            spin(first, bounds.height()/2+22, sign, 'n₂')
            spin(first, r1*.66, sign, 'n₁')
        elif kind=='cycloidal':
            spin(transform.map(zero), bounds.height()/2+24, sign, 'n₁')
            spin(first, r1*.72, -sign, 'n₂')
        else:
            dimension(first-y*r1, first+y*r1, x*(bounds.left()-23-first.x()), mm('d₁',2*r1))
            if kind=='rack':
                point = first+y*r1
                dimension(first,point,x*(bounds.right()+22-first.x()),mm('H',r1))
                spin(first,r1+30,sign,'n₁')
                tip=point+y*(bounds.bottom()-point.y()+24)
                painter.setPen(cosmetic_pen(guide,1.4))
                painter.drawLine(tip-x*62,tip+x*62)
                arrow(tip+x*62*sign,x*sign,guide)
                note(tip,'v')
            else:
                second, r2 = wheels[1]
                chain = kind=='chain_sprocket'
                internal = kind=='internal'
                dimension(second-y*r2,second+y*r2,x*(bounds.right()+23-second.x()),mm('d₂',2*r2))
                distance=abs(second.x()-first.x())
                dimension(first,second,y*(bounds.bottom()+30-first.y()),mm('C' if chain else 'a',distance))
                spin(first, r1*.65 if internal else r1+29, sign, 'n₁')
                spin(second, bounds.height()/2+24 if internal else r2+29, sign if internal or chain else -sign,'n₂')
                point=first+x*r1
                if chain:
                    pitch=self.spec.driver.chain.pitch_mm*scale
                    mid=(first+second)/2
                    dimension(mid-x*pitch/2,mid+x*pitch/2,y*(bounds.top()-mid.y()-22),mm('p',pitch))
            if kind in ('rack','external_spur','helical','herringbone','internal'):
                direction = QPointF(cos(self.pressure),-sin(self.pressure)) if kind=='rack' else QPointF(sin(self.pressure),cos(self.pressure))
                leg = direction * min(65, r1*.56)
                painter.setPen(cosmetic_pen(self.ink.stop, 1.6, Qt.DashDotLine))
                painter.drawLine(point-leg,point+leg)
        painter.restore()


class GearCanvas(TechnicalView):
    gearSelected=Signal(int)
    runningChanged=Signal(bool)

    def __init__(self,appearance='dark',parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self));self.setMinimumSize(240,220)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setAccessibleName('Evolvent dişli çifti · 2D hareket ve seçim')
        self.setToolTip('Tekerlek: yakınlaştır · Sürükle: kaydır · Dişliye tıkla: seç')
        self.appearance=appearance;self.specification=None;self.gears=[];self.helpers=[]
        self.selected=0;self.input_angle=0.;self.speed_scale=.02;self.auto_fit=True
        self.show_pitch=True;self.show_base=False
        self.timer=QTimer(self);self.timer.setInterval(16);self.timer.timeout.connect(self.tick)
        self.clock=QElapsedTimer()
        self.theme_changed(appearance)

    def set_specification(self,spec):
        self.pause();self.specification=spec;self.input_angle=0.
        self.scene().clear();self.gears=[];self.helpers=[]
        if spec is None:
            return
        result=calculate_pair(spec);colors=COLORS[self.appearance]
        self.setup_drawing(self.appearance,'external_spur',spec.load.input_rpm,spec.pinion.pressure_angle_deg)
        for index,gear in enumerate((spec.pinion,spec.wheel)):
            item=QGraphicsPathItem(profile_path(gear));item.setData(0,index)
            self.scene().addItem(item);self.gears.append(item)
            item.setPos(0 if index==0 else result.center_distance_mm,0)
            for radius,key in ((gear.module_mm*gear.teeth/2,'pitch'),
                               ((result.pinion if index==0 else result.wheel).base_radius_mm,'base')):

                circle=QGraphicsEllipseItem(-radius,-radius,2*radius,2*radius,item)
                circle.setPen(cosmetic_pen(self.ink.edge if key=='pitch' else colors['warning'],1.1,Qt.DashLine))
                circle.setZValue(2);circle.setData(1,key);self.helpers.append(circle)
            self.wheel(item,gear.module_mm*gear.teeth/2,gear.bore_mm)
        self.finish_drawing(self.scene().itemsBoundingRect())
        self.select(self.selected);self.set_helpers(self.show_pitch,self.show_base);self.update_angles();self.fit()

    def select(self,index):
        self.selected=index;c=COLORS[self.appearance]
        for i,item in enumerate(self.gears):
            item.setBrush(self.ink.steel)
            item.setPen(cosmetic_pen(c['accent'] if i==index else self.ink.frame,1.7 if i==index else 1.))

    def theme_changed(self,appearance):
        self.appearance=appearance;self.setBackgroundBrush(QBrush(QColor(COLORS[appearance]['canvas'])))
        if self.specification is not None:
            spec=self.specification;angle=self.input_angle
            self.set_specification(spec);self.input_angle=angle;self.update_angles()

    def set_helpers(self,pitch,base):
        self.show_pitch,self.show_base=pitch,base
        for item in self.helpers:
            item.setVisible(pitch if item.data(1)=='pitch' else base)

    def update_angles(self):
        if self.specification is not None:
            for item,angle in zip(self.gears,pair_angles(self.specification,self.input_angle)):
                item.setRotation(degrees(angle))

    def play(self):
        if self.specification is None:return
        self.clock.start();self.timer.start();self.runningChanged.emit(True)

    def pause(self):
        active=self.timer.isActive();self.timer.stop()
        if active:self.runningChanged.emit(False)

    def reset(self):
        self.pause();self.input_angle=0.;self.update_angles()

    def tick(self):
        elapsed=self.clock.restart()/1000
        self.input_angle+=self.specification.load.input_rpm*2*pi/60*elapsed*self.speed_scale
        self.update_angles()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.auto_fit:self.fit()

    def wheelEvent(self,event):
        if not self.gears:return
        factor=1.15**max(-4,min(4,event.angleDelta().y()/120))
        current=abs(self.transform().m11())
        if .01<=current*factor<=2000:
            self.auto_fit=False;self.scale(factor,factor)
        event.accept()

    def mousePressEvent(self,event):
        self.press_position=event.position();super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if hasattr(self,'press_position') and (event.position()-self.press_position).manhattanLength()<5:
            item=self.itemAt(event.position().toPoint())
            while item is not None and item not in self.gears:item=item.parentItem()
            if item in self.gears:
                self.select(self.gears.index(item));self.gearSelected.emit(self.selected)
        else:self.auto_fit=False
        super().mouseReleaseEvent(event)

    def hideEvent(self,event):
        self.pause();super().hideEvent(event)
