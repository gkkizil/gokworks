"""2D belt route view: draws the analytic BeltPath (lines + arcs), nothing fitted.

Drawing coordinates are millimetres with +Y up; the widget flips Y. The optional
animation is nominal kinematics only: belt speed v, ω₁ = v/R₁, ω₂ = v/R₂, both
pulleys turning in the same direction (open belt), driven by wall-clock time.
"""

import math
import time
from functools import lru_cache

from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont, QPolygonF
from PySide6.QtWidgets import QWidget

from gui_qt.theme import COLORS
from gui_qt.technical import Drawing, Ink, table_number as fmt
from .catalog.profiles import get_profile


class BeltCanvas(QWidget):
    """Read-only route preview. ``set_drive`` takes a BeltDriveResult or None."""
    animationChanged = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.appearance = 'dark'
        self.result = None
        self.message = 'Geçerli bir tasarım yok.'
        self.animating = False
        self._started = 0.
        self.visual_scale = 1.
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)
        self.setMinimumSize(260, 220)
        self.setAccessibleName('Kayış güzergâhı 2B görünümü')
        self.setToolTip('Gerçek teğet çizgi ve yay geometrisi; ölçek otomatik sığdırılır.')

    # ---- state ------------------------------------------------------------------------
    def set_appearance(self, appearance):
        self.appearance = appearance if appearance in COLORS else 'dark'
        self.update()

    def set_drive(self, result, message=''):
        self.result = result
        self.message = message or 'Geçerli bir tasarım yok.'
        if result is None:
            self.set_animating(False)
        else:
            # Slow the nominal motion so a marker needs ≥ ~6 s per lap; the scale is shown.
            speed_mm_s = result.speed_m_s * 1000.
            self.visual_scale = min(1., result.geometry.length_mm / 6. / speed_mm_s)
        self.update()

    def set_animating(self, on):
        on = bool(on) and self.result is not None
        if on == self.animating:
            return
        self.animating = on
        if on:
            self._started = time.monotonic(); self.timer.start()
        else:
            self.timer.stop()
        self.animationChanged.emit(on)
        self.update()

    def _tick(self):
        # Hidden (other tab/page): stop repainting; wall-clock time keeps the motion consistent on return.
        if not self.isVisible():
            self.timer.stop(); return
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self.animating and not self.timer.isActive():
            self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def elapsed(self):
        return time.monotonic() - self._started if self.animating else 0.

    def kinematic_state(self, seconds):
        """(route distance mm, driver angle rad, driven angle rad) at ``seconds``.

        Positive route distance is clockwise; a CCW driver moves the belt backwards.
        Both pulleys share the belt surface speed, so ω₂/ω₁ = R₁/R₂ = 1/i.
        """
        result = self.result
        sign = 1. if result.specification.rotation == 'ccw' else -1.
        travel = result.speed_m_s * 1000. * self.visual_scale * seconds
        path = result.geometry
        return (-sign * travel, sign * travel / path.driver_radius_mm, sign * travel / path.driven_radius_mm)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            colors = COLORS[self.appearance]
            p.fillRect(self.rect(), QColor(colors['canvas']))
            if self.result is None:
                p.setPen(QColor(colors['text']))
                p.drawText(self.rect().adjusted(12, 12, -12, -12), Qt.AlignCenter | Qt.TextWordWrap, self.message)
                return
            seconds = self.elapsed()
            scene = Assembly(p, self, seconds)
            scene.paint(*self.kinematic_state(seconds))


# Temsili üst genişlik ve yükseklik (mm). İmalat veya kanal uygunluğu hesabında kullanılmaz.
SECTIONS = {
    'Z': (10, 6), 'A': (13, 8), 'B': (17, 11), 'C': (22, 14), 'D': (32, 19),
    'SPZ': (10, 8), 'SPA': (13, 10), 'SPB': (16, 13), 'SPC': (22, 18),
}


@lru_cache(32)
def toothed_rim(z, rounded):
    # Birim yarıçap. İlk diş boşluğu +X ekseninde, her adım 2π/z.
    step = math.tau / z
    path = QPainterPath()
    def point(phase, depth):
        a = step * phase
        r = max(.45, 1 - depth * step)
        return QPointF(r * math.cos(a), r * math.sin(a))
    path.moveTo(point(-.26, 0))
    for k in range(z):
        if rounded:
            path.cubicTo(point(k-.25, .46), point(k+.25, .46), point(k+.26, 0))
        else:
            path.lineTo(point(k-.16, .32))
            path.lineTo(point(k+.16, .32))
            path.lineTo(point(k+.26, 0))
        path.lineTo(point(k+.74, 0))
    path.closeSubpath()
    return path


class Assembly(Drawing):
    def __init__(self, p, canvas, seconds):
        super().__init__(p, QRectF(canvas.rect()), Ink(canvas.appearance), canvas.width() < 390)
        self.w, self.h = canvas.width(), canvas.height()
        self.r = canvas.result
        self.path = self.r.geometry
        self.spec = self.r.specification
        self.belt = self.spec.belt
        self.profile = get_profile(self.belt.profile)
        self.pitch = self.profile.pitch_mm
        self.section = SECTIONS.get(self.belt.profile)
        self.motion = canvas.visual_scale if canvas.animating else None
        self.tight = 0 if self.spec.rotation == 'ccw' else 2
        self.colors = COLORS[canvas.appearance]
        self.bg = QColor(self.colors['canvas'])
        self.accent = QColor(self.colors['accent'])
        self.full = self.h >= 350 and self.w >= 370
        self.footer = 105 if self.full else 26
        a, b = self.path.driver_center, self.path.driven_center
        r1, r2 = self.path.driver_radius_mm, self.path.driven_radius_mm
        # Fit the motor, slide and bearing pedestal as well as the pitch circles.
        self.motor = min(max(r1 * 1.38, r2 * .72), self.r.center_mm * .47)
        m = self.motor
        x0 = min(a.x-max(r1, 1.52*m), b.x-1.12*r2)
        x1 = max(a.x+max(r1, 1.25*m), b.x+1.12*r2)
        y0 = min(a.y-max(r1, 1.48*m), b.y-r2*1.29)
        y1 = max(a.y+max(r1, 1.34*m), b.y+r2)
        top = 54 if self.full else 34
        height = self.h - top - self.footer - 42
        self.scale = min((self.w-86)/(x1-x0), height/(y1-y0))
        self.origin = QPointF(self.w/2-(x0+x1)*self.scale/2, top+height/2+(y0+y1)*self.scale/2)
        self.a, self.b = self.at(a), self.at(b)
        self.r1, self.r2 = r1*self.scale, r2*self.scale
        self.step = (self.pitch or 0)*self.scale
        self.thick = max(2.4, self.step*.36) if self.pitch else max(4, self.section[1]*self.scale)
        self.thick = min(self.thick, max(4, min(self.r1, self.r2)*.45))
        self.sag = min(2.4, self.w*.003)*(1+.14*math.sin(seconds*8)) if self.motion else 0
        font = QFont(canvas.font())
        font.setPixelSize(13 if self.full else 12)
        p.setFont(font)

    def at(self, pt):
        return self.origin + QPointF(pt.x, -pt.y)*self.scale

    def text(self, pt, value, color=None, backing=False):
        box = QRectF(0, 0, self.p.fontMetrics().horizontalAdvance(value)+8, 20)
        box.moveCenter(pt)
        if backing:
            self.p.fillRect(box, self.bg)
        self.p.setPen(color or self.i.text)
        self.p.drawText(box, Qt.AlignCenter, value)

    def support(self, center, radius, motor):
        p, i = self.p, self.i
        p.save()
        p.translate(center)
        p.scale(radius/100, radius/100)
        if motor:
            self.rect(-124, 122, 248, 13, i.shade)
            self.rect(-124, 135, 248, 6, i.steel)
            self.rect(-120, 102, 9, 20, i.frame)
            self.rect(-148, 109, 69, 5, i.steel)
            self.rect(-149, 105, 7, 13, i.frame)
            for x in range(-140, -122, 3):
                self.line(x, 109, x+2, 114)
            self.disc(0, 0, 98, i.frame)
            self.disc(0, 0, 93, i.shade)
            # Fan cover slots, end shield and terminal box seen along the shaft.
            for _ in range(12):
                self.line(0, -91, 13, -90, i.edge, 1.4)
                p.rotate(30)
            self.rect(-34, -127, 68, 40, i.shade)
            self.rect(-36, -131, 72, 7, i.steel)
            self.rect(34, -117, 10, 14, i.frame)
            self.disc(0, 0, 84, i.steel)
            self.disc(0, 0, 77, i.shade)
            for _ in range(4):
                self.disc(56, 56, 4.5, i.frame)
                p.rotate(90)
            for sign in (-1, 1):
                p.save()
                p.scale(sign, 1)
                self.poly(i.shade, (40, 79), (69, 65), (81, 114), (44, 114))
                self.rect(42, 113, 54, 9, i.steel)
                self.rect(83, 106, 10, 7, i.frame)
                p.restore()
        else:
            self.poly(i.frame, (-98, 111), (-54, 0), (54, 0), (98, 111))
            self.disc(0, 0, 56, i.shade)
            self.disc(0, 0, 41, i.steel)
            self.rect(-111, 111, 222, 15, i.shade)
            for x in (-102, 89):
                self.rect(x, 102, 13, 9, i.steel)
        p.restore()
        y = center.y()+radius*(1.41 if motor else 1.26)
        self.line(center.x()-radius*1.38, y+2, center.x()+radius*1.38, y+2, i.frame)

    def wheel(self, c, radius, angle, teeth, phase):
        p, i = self.p, self.i
        if radius < 2:
            return
        p.save()
        p.translate(c)
        p.rotate(math.degrees(phase-angle))
        rim = radius if teeth else radius+min(radius*.12, self.thick*.34)
        self.disc(0, 0, rim, i.shade)
        if teeth:
            # Rear flange remains visible just beyond the tooth tips.
            self.disc(0, 0, rim+min(self.step*.25, rim*.08), i.frame)
        if teeth and self.step >= 2.5:
            p.save()
            p.scale(radius, radius)
            self.pen(i.edge, .7)
            p.setBrush(i.steel)
            p.drawPath(toothed_rim(teeth, self.profile.series == 'HTD'))
            p.restore()
        else:
            self.disc(0, 0, rim*.96, i.steel)
        p.scale(radius/100, radius/100)
        if not teeth:
            # The groove stack runs along the shaft. Show its exposed lip on
            # the free rim and the full transverse section in the inset.
            for k in range(min(6, self.belt.count)):
                self.pen(i.frame, .7)
                p.setBrush(Qt.NoBrush)
                rad = 97-k*1.7
                p.drawEllipse(QPointF(), rad, rad)
        if teeth:
            self.disc(0, 0, 88, i.frame)
        self.disc(0, 0, 86, i.face)
        self.disc(0, 0, 82, i.shade)
        self.disc(0, 0, 76, i.steel)
        if radius >= 32 and radius > min(self.r1, self.r2)*1.15:
            for _ in range(6):
                self.disc(55, 0, 17, i.face)
                self.disc(55, 0, 15, i.frame)
                self.disc(54, 0, 13, self.bg)
                p.rotate(60)
        hub = min(1.55, max(.91, 62/radius))
        p.scale(hub, hub)
        self.disc(0, 0, 36, i.shade)
        self.disc(0, 0, 32, i.face)
        self.disc(0, 0, 29, i.frame)
        self.line(0, 15, 0, 30, i.edge, 1.5)
        for _ in range(3):
            self.disc(22, 0, 4.7, i.edge)
            self.disc(22, 0, 3.3, i.steel)
            self.disc(22, 0, 1.7, i.edge)
            p.rotate(120)
        self.disc(0, 0, 15, i.steel)
        self.rect(-4, -19, 8, 8, i.shade)
        p.restore()

    def route(self, travel):
        p, i = self.p, self.i
        path = QPainterPath()
        # Keep the inner face of a timing belt on the pitch path so the
        # tooth tips remain visible even when the backing is only 2 px.
        lift = self.thick/2 if self.pitch else 0
        marks = QPainterPath()
        teeth = QPainterPath()
        length = self.path.length_mm
        interval = length / 10
        offset = 0
        for index, seg in enumerate(self.path.segments):
            start, end = self.at(seg.start), self.at(seg.end)
            sag = QPointF(0, self.sag if index == 2-self.tight else 0)
            if seg.kind == 'line':
                along = (end-start)/(seg.length_mm*self.scale)
                outward = QPointF(along.y(), -along.x())*lift
                start += outward
                end += outward
                if index == 0:
                    path.moveTo(start)
                path.cubicTo(start+(end-start)/3+sag, end-(end-start)/3+sag, end)
            else:
                c = self.at(seg.center)
                r = seg.radius_mm*self.scale+lift
                path.arcTo(QRectF(c.x()-r, c.y()-r, 2*r, 2*r),
                           math.degrees(seg.start_rad), math.degrees(seg.sweep_rad))
            segment_length = seg.length_mm
            # Anchor pitch on the top tangent. With a fractional theoretical tooth
            # count the seam is at the lower driver tangent, never spread over a wheel.
            for is_tooth in (True, False):
                if is_tooth and self.step < 2.5:
                    continue
                spacing = self.pitch if is_tooth else interval
                d = (travel-offset+(length if index == 3 else 0)) % spacing
                while d < segment_length:
                    t = d/segment_length
                    if seg.kind == 'line':
                        pt = start+(end-start)*t+sag*(3*t*(1-t))
                    else:
                        phi = seg.start_rad+t*seg.sweep_rad
                        along = QPointF(math.sin(phi), math.cos(phi))
                        pt = c+QPointF(along.y(), -along.x())*r
                    inward = QPointF(-along.y(), along.x())
                    if is_tooth:
                        pt += inward*lift
                        a, n = along*self.step, inward*self.step
                        teeth.moveTo(pt-a*.26)
                        if self.profile.series == 'HTD':
                            teeth.cubicTo(pt-a*.25+n*.46, pt+a*.25+n*.46, pt+a*.26)
                        else:
                            teeth.lineTo(pt-a*.16+n*.32)
                            teeth.lineTo(pt+a*.16+n*.32)
                            teeth.lineTo(pt+a*.26)
                        teeth.closeSubpath()
                    else:
                        for x, w in ((-3, 1.5), (0, 4)):
                            marks.moveTo(pt+along*x)
                            marks.lineTo(pt+along*(x+w))
                    d += spacing
            offset += seg.length_mm
        path.closeSubpath()
        p.fillPath(teeth, i.rubber)
        p.setBrush(Qt.NoBrush)
        for color, width in ((i.shade, self.thick+1.5), (i.edge, self.thick+.6), (i.rubber, self.thick-1)):
            p.setPen(QPen(color, width))
            p.drawPath(path)
        p.setPen(QPen(i.material, min(3, self.thick*.6), Qt.SolidLine, Qt.FlatCap))
        p.drawPath(marks)

    def arrow_line(self, a, b, both=True):
        p = self.p
        p.save()
        p.translate(a)
        p.rotate(math.degrees(math.atan2(b.y()-a.y(), b.x()-a.x())))
        w = math.hypot(b.x()-a.x(), b.y()-a.y())
        self.line(0, 0, w, 0, self.i.guide)
        p.setPen(Qt.NoPen)
        p.setBrush(self.i.guide)
        for x, dx in ([(0, 6), (w, -6)] if both else [(w, -6)]):
            p.drawPolygon(QPolygonF([QPointF(x, 0), QPointF(x+dx, 2.2), QPointF(x+dx, -2.2)]))
        p.restore()

    def dimensions(self):
        p, i, r = self.p, self.i, self.r
        y = min(self.h-self.footer-17, max(self.a.y()+self.motor*self.scale*1.45, self.b.y()+self.r2*1.29)+36)
        horizontal = abs(self.a.y()-self.b.y()) < .5
        for c, radius, name, diameter, side in (
            (self.a, self.r1, 'D₁', r.driver_reference_diameter_mm, -1),
            (self.b, self.r2, 'D₂', r.driven_reference_diameter_mm, 1)):
            x = 34 if side < 0 else self.w-34
            if horizontal:
                for h in (c.y()-radius, c.y()+radius):
                    self.line(c.x(), h, x+side*4, h, i.guide, .7)
                self.arrow_line(QPointF(x, c.y()-radius), QPointF(x, c.y()+radius))
                self.pen(i.guide, .7)
                pen = p.pen()
                pen.setStyle(Qt.DashDotLine)
                p.setPen(pen)
                p.drawLine(c+QPointF(0, 5), QPointF(c.x(), y+5))
            p.save()
            p.translate(x+side*17, max(84, min(c.y(), self.h-85)))
            p.rotate(-90)
            self.text(QPointF(), f'{name}  {fmt(diameter)} mm')
            p.restore()
        if horizontal:
            self.arrow_line(QPointF(self.a.x(), y), QPointF(self.b.x(), y))
        self.text(QPointF((self.a.x()+self.b.x())/2 if horizontal else self.w/2, y),
                  f'C  {fmt(r.center_mm)} mm', backing=True)
        arc = self.path.segments[3 if self.r1 <= self.r2 else 1]
        center = self.at(arc.center)
        rad = arc.radius_mm*self.scale+self.thick/2+6
        p.setBrush(Qt.NoBrush)
        self.pen(self.accent, 1.6)
        p.drawArc(QRectF(center.x()-rad, center.y()-rad, rad*2, rad*2),
                  round(math.degrees(arc.start_rad)*16), round(math.degrees(arc.sweep_rad)*16))
        head = max(17, min(self.a.y()-1.35*self.motor*self.scale, self.a.y()-self.r1, self.b.y()-self.r2)-50)
        self.text(QPointF(64, head), f'β₁  {fmt(min(r.driver_wrap_deg,r.driven_wrap_deg))}°', self.accent)
        sign = -1 if self.tight == 0 else 1
        mid = self.w/2
        if self.w > 300:
            upper = self.path.segments[0].tangent()
            vector = QPointF(upper.x, -upper.y) * (22*sign)
            at = QPointF(mid, max(head, 26))
            self.arrow_line(at-vector, at+vector, False)
        self.text(QPointF(self.w-68, head), f'v  {fmt(r.speed_m_s)} m/s')
        if self.w > 400 and self.h > 270:
            for k in (0, 2):
                seg = self.path.segments[k]
                pt = self.at(seg.point(.5))
                t = seg.tangent()
                pt -= QPointF(t.y, t.x)*(self.thick/2+16)
                tight = k == self.tight
                title = 'F₁  gergin' if tight else 'F₂  gevşek'
                if r.shaft_forces:
                    force = r.shaft_forces.tight_per_belt_n if tight else r.shaft_forces.slack_per_belt_n
                    title += f' · {fmt(force)} N'
                if abs(self.a.x()-self.b.x()) < 140:
                    pt = QPointF(self.w/2, self.h-self.footer-37-20*(k//2))
                self.text(pt, title, backing=True)

    def inset(self):
        p, i = self.p, self.i
        p.save()
        p.translate(14, self.h-94)
        self.rect(0, 0, 146, 82, QColor(self.colors['panel']))
        self.text(QPointF(73, 14), self.profile.key.replace('_', ' ')+'  ·  kesit')
        p.translate(73, 36)
        if self.pitch:
            step = min(40, 5*self.pitch)
            self.rect(-60, 0, 120, 24, i.steel)
            self.rect(-60, -9, 120, 10, i.rubber)
            p.setClipRect(QRectF(-60, 0, 120, 23))
            for n in range(-4, 5):
                x = n*step
                if self.profile.series == 'HTD':
                    self.disc(x, 0, step*.26, i.rubber, step*.36)
                else:
                    self.poly(i.rubber, (x-step*.27, 0), (x+step*.27, 0),
                              (x+step*.16, step*.32), (x-step*.16, step*.32))
            p.setClipping(False)
            title = f'Adım  {fmt(self.pitch)} mm'
        else:
            width, height = self.section
            count = min(6, self.belt.count)
            scale = min(3, 24/height, 110/(count*width*1.35))
            w, h = width*scale/2, height*scale
            self.rect(-60, 0, 120, 24, i.steel)
            for k in range(count):
                x = (k-(count-1)/2)*w*2.7
                base = w-h*math.tan(math.radians(18))
                self.poly(i.frame, (x-w, 0), (x+w, 0), (x+base, h), (x-base, h))
                self.poly(i.rubber, (x-w, -4), (x+w, -4), (x+base, h-4), (x-base, h-4))
                self.line(x-w*.8, -1, x+w*.8, -1, i.material, 1.5)
            title = f'{self.belt.count} kanal · ≈36°'
        self.text(QPointF(0, 35), title)
        p.restore()

    def paint(self, travel, a1, a2):
        self.support(self.a, self.motor*self.scale, True)
        self.support(self.b, self.r2, False)
        upper, driven, _, driver = self.path.segments
        self.wheel(self.a, self.r1, a1, self.spec.driver.teeth, -driver.start_rad-driver.sweep_rad)
        self.wheel(self.b, self.r2, a2, self.spec.driven.teeth,
                   -driven.start_rad-upper.length_mm/driven.radius_mm)
        self.route(travel)
        self.dimensions()
        note = f'Görsel hız ×{self.motion:.3g}'.replace('.', ',') if self.motion else (
            'Kaymasız aktarım' if self.spec.belt.family == 'timing' else 'İdeal oran (kayma hariç)')
        if self.full:
            self.inset()
            x = (self.w+160)/2
            self.text(QPointF(x, self.h-66), f'Kayış  {fmt(self.r.length_exact_mm)} mm')
            self.text(QPointF(x, self.h-42), note, self.i.guide)
        else:
            self.text(QPointF(self.w/2, self.h-13), note, self.i.guide)
