"""Animated schematic sketches of the drive applications.

Each sketch draws in a 200 × 120 unit box (+Y down) at time t seconds. The
motion is illustrative: it shows what moves and in which direction, not the
computed speed. `paint` fits a sketch into any rectangle.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF

from gui_qt.theme import CATEGORY_COLORS, COLORS

W, H = 200., 120.
TAU = 2 * math.pi


class Ink:
    """Theme colours for one paint pass."""

    def __init__(self, appearance):
        c = COLORS.get(appearance, COLORS['dark'])
        self.line = QColor(c['muted'])
        self.text = QColor(c['text'])
        self.move = QColor(c['accent'])
        self.load = QColor(c['warning'])
        self.fill = QColor(c['panel'])
        self.ground = QColor(c['border_strong'])
        self.material = QColor(CATEGORY_COLORS[5])
        self.liquid = QColor(c['accent'])
        self.liquid.setAlpha(55)


def _pen(p, color, width=1.2, style=Qt.SolidLine):
    pen = QPen(color, width, style)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)


def _wheel(p, ink, x, y, r, angle, spokes=3):
    _pen(p, ink.line, 1.3)
    p.setBrush(ink.fill)
    p.drawEllipse(QPointF(x, y), r, r)
    _pen(p, ink.move, 1.4)
    for k in range(spokes):
        a = angle + k * TAU / spokes
        p.drawLine(QPointF(x, y), QPointF(x + r * .82 * math.cos(a), y + r * .82 * math.sin(a)))
    p.setBrush(ink.line)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(x, y), max(r * .16, 1.2), max(r * .16, 1.2))


def _motor(p, ink, x, y, vertical=False):
    """Gear motor: finned motor body and gearbox, top-left at (x, y)."""
    _pen(p, ink.line, 1.1)
    p.setBrush(ink.fill)
    if vertical:
        p.drawRoundedRect(QRectF(x, y, 14, 18), 2, 2)
        p.drawRect(QRectF(x - 2, y + 18, 18, 8))
        for k in range(3):
            p.drawLine(QPointF(x + 3 + 4 * k, y + 3), QPointF(x + 3 + 4 * k, y + 15))
        return
    p.drawRoundedRect(QRectF(x, y, 20, 12), 2, 2)
    p.drawRect(QRectF(x + 20, y - 2, 9, 16))
    for k in range(4):
        p.drawLine(QPointF(x + 4 + 4 * k, y + 2), QPointF(x + 4 + 4 * k, y + 10))


def _box(p, ink, rect, color=None):
    _pen(p, ink.line, 1)
    p.setBrush(color or ink.load)
    p.drawRoundedRect(rect, 1.5, 1.5)


def _ground(p, ink, y, x0=6, x1=194):
    _pen(p, ink.ground, 1.2)
    p.drawLine(QPointF(x0, y), QPointF(x1, y))
    _pen(p, ink.ground, .8)
    for x in range(int(x0) + 4, int(x1), 8):
        p.drawLine(QPointF(x, y), QPointF(x - 4, y + 4))


def _arrow(p, color, x0, y0, x1, y1, head=4):
    _pen(p, color, 1.2)
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
    a = math.atan2(y1 - y0, x1 - x0)
    p.setBrush(color)
    p.setPen(Qt.NoPen)
    p.drawPolygon(QPolygonF([QPointF(x1, y1),
                             QPointF(x1 - head * math.cos(a - .45), y1 - head * math.sin(a - .45)),
                             QPointF(x1 - head * math.cos(a + .45), y1 - head * math.sin(a + .45))]))


# ------------------------------------------------------------------ sketches
def conveyor(p, ink, t):
    _ground(p, ink, 104)
    _pen(p, ink.line, 1)
    for x in (30, 100, 170):
        p.drawLine(QPointF(x, 74), QPointF(x, 104))
    _pen(p, ink.line, 1.6)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(20, 56, 160, 20), 10, 10)
    _pen(p, ink.move, 1.4)
    for k in range(8):
        s = (k * 20 + t * 18) % 140
        p.drawLine(QPointF(30 + s, 56), QPointF(33 + s, 56))
        p.drawLine(QPointF(170 - s, 76), QPointF(167 - s, 76))
    for x in (30, 170):
        _wheel(p, ink, x, 66, 8, t * 2.2)
    for x in (65, 100, 135):
        _pen(p, ink.line, 1)
        p.setBrush(ink.fill)
        p.drawEllipse(QPointF(x, 60), 3, 3)
    for k in range(3):
        x = 22 + (k * 52 + t * 18) % 156
        if 24 < x < 160:
            _box(p, ink, QRectF(x, 43, 15, 12))
    _motor(p, ink, 150, 84)


def bucket_elevator(p, ink, t):
    _ground(p, ink, 112)
    _pen(p, ink.ground, 1, Qt.DashLine)
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(78, 4, 44, 106))
    top, bottom, r = 20., 94., 12.
    straight = bottom - top
    loop = 2 * straight + 2 * math.pi * r
    _pen(p, ink.line, 1.3)
    p.drawLine(QPointF(100 - r, top), QPointF(100 - r, bottom))
    p.drawLine(QPointF(100 + r, top), QPointF(100 + r, bottom))
    for k in range(9):
        s = (k * loop / 9 + t * 22) % loop
        if s < straight:                                   # up on the right, full
            x, y, nx, ny, full = 100 + r, bottom - s, 1, 0, True
        elif s < straight + math.pi * r:                   # over the head pulley
            a = (s - straight) / r
            x, y, nx, ny, full = 100 + r * math.cos(a), top - r * math.sin(a), math.cos(a), -math.sin(a), a < 1.2
        elif s < 2 * straight + math.pi * r:               # down on the left, empty
            x, y, nx, ny, full = 100 - r, top + s - straight - math.pi * r, -1, 0, False
        else:
            a = (s - 2 * straight - math.pi * r) / r
            x, y, nx, ny, full = 100 - r * math.cos(a), bottom + r * math.sin(a), -math.cos(a), math.sin(a), False
        cx, cy = x + nx * 5, y + ny * 5
        _box(p, ink, QRectF(cx - 4, cy - 3, 8, 6), ink.material if full else ink.fill)
    _wheel(p, ink, 100, top, r - 3, -t * 1.8)
    _wheel(p, ink, 100, bottom, r - 3, -t * 1.8)
    _pen(p, ink.line, 1.2)
    p.drawLine(QPointF(122, 22), QPointF(150, 40))
    p.drawLine(QPointF(122, 30), QPointF(146, 46))
    p.setPen(Qt.NoPen)
    p.setBrush(ink.material)
    for k in range(4):
        u = (k * .25 + t * .6) % 1
        p.drawEllipse(QPointF(126 + 24 * u, 25 + 18 * u + 8 * u * u), 1.6, 1.6)
    path = QPainterPath(QPointF(122, 108))
    path.quadTo(QPointF(140, 84), QPointF(170, 108))
    p.drawPath(path)
    _motor(p, ink, 128, 2)


def screw_conveyor(p, ink, t):
    _ground(p, ink, 108)
    _pen(p, ink.line, 1.6)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(14, 48, 152, 34), 4, 4)
    _pen(p, ink.line, 1.2)
    p.drawLine(QPointF(10, 65), QPointF(170, 65))
    p.setPen(Qt.NoPen)
    p.setBrush(ink.material)
    for k in range(18):
        x = 18 + (k * 8.4 + t * 9) % 148
        p.drawEllipse(QPointF(x, 74 + (k % 3) * 2), 1.8, 1.8)
    for k in range(10):
        x = 16 + (k * 16 + t * 16) % 150
        _pen(p, ink.line, .9)
        p.drawLine(QPointF(x + 9, 51), QPointF(x, 79))
        _pen(p, ink.move, 1.6)
        p.drawLine(QPointF(x, 51), QPointF(x + 9, 79))
    _pen(p, ink.line, 1.2)
    p.setBrush(ink.fill)
    p.drawPolygon(QPolygonF([QPointF(18, 22), QPointF(50, 22), QPointF(40, 48), QPointF(28, 48)]))
    p.drawRect(QRectF(150, 82, 12, 10))
    p.setPen(Qt.NoPen)
    p.setBrush(ink.material)
    for k in range(3):
        u = (k / 3 + t * .8) % 1
        p.drawEllipse(QPointF(156, 92 + 14 * u), 1.6, 1.6)
        p.drawEllipse(QPointF(34, 26 + 20 * u), 1.6, 1.6)
    _motor(p, ink, 168, 59)


def rotary_table(p, ink, t):
    _ground(p, ink, 108)
    _pen(p, ink.line, 1.2)
    p.setBrush(ink.fill)
    p.drawRect(QRectF(90, 82, 20, 26))
    p.drawRect(QRectF(26, 74, 148, 6))
    p.drawEllipse(QPointF(100, 80), 74, 18)
    p.drawEllipse(QPointF(100, 74), 74, 18)
    a = t * .7
    for k in range(10):
        b = a + k * TAU / 10
        front = math.sin(b) > 0
        _pen(p, ink.move if front else ink.line, 1.6 if front else .8)
        x, y = 100 + 74 * math.cos(b), 74 + 18 * math.sin(b)
        p.drawLine(QPointF(x, y), QPointF(x, y + (6 if front else 0)))
    for k in range(2):
        b = a + k * math.pi
        x, y = 100 + 44 * math.cos(b), 74 + 11 * math.sin(b)
        _box(p, ink, QRectF(x - 10, y - 16, 20, 16))
    _motor(p, ink, 130, 94)


def drum(p, ink, t):
    _ground(p, ink, 108)
    cx, cy, r = 95., 54., 38.
    a = t * .7
    p.save()
    clip = QPainterPath()
    clip.addEllipse(QPointF(cx, cy), r, r)
    p.setClipPath(clip)
    p.setBrush(ink.fill)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(cx, cy), r, r)
    p.translate(cx, cy)
    p.rotate(-28)
    p.setBrush(ink.material)
    p.drawRect(QRectF(-r - 4, 12, 2 * r + 8, r))
    p.restore()
    p.setPen(Qt.NoPen)
    p.setBrush(ink.material)
    for k in range(4):
        u = (k / 4 + t * .5) % 1
        p.drawEllipse(QPointF(cx - 20 + 34 * u, cy + 2 + 18 * u * u), 2, 2)
    _pen(p, ink.line, 2.2)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(cx, cy), r, r)
    _pen(p, ink.move, 1.6)
    for k in range(12):
        b = a + k * TAU / 12
        p.drawLine(QPointF(cx + (r - 4) * math.cos(b), cy + (r - 4) * math.sin(b)),
                   QPointF(cx + r * math.cos(b), cy + r * math.sin(b)))
    for x in (68, 122):
        _wheel(p, ink, x, 96, 9, -a * r / 9)
    _motor(p, ink, 140, 90)


def hoist(p, ink, t):
    _pen(p, ink.ground, 2.4)
    p.drawLine(QPointF(30, 8), QPointF(170, 8))
    _ground(p, ink, 114)
    y = 64 + 18 * math.sin(t * .9)
    angle = y * .35
    _wheel(p, ink, 72, 26, 13, angle)
    _pen(p, ink.line, 1.1)
    p.drawLine(QPointF(72, 8), QPointF(72, 13))
    p.drawLine(QPointF(132, 8), QPointF(132, 14))
    _pen(p, ink.move, 1.3)
    p.drawLine(QPointF(85, 26), QPointF(92, y))
    p.drawLine(QPointF(108, y), QPointF(132, 14))
    _wheel(p, ink, 100, y, 8, -angle * 1.6, 2)
    _pen(p, ink.line, 1.3)
    p.drawLine(QPointF(100, y + 8), QPointF(100, y + 14))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(96, y + 12, 8, 8), 0, -180 * 16)
    _pen(p, ink.line, .9)
    p.drawLine(QPointF(100, y + 18), QPointF(86, y + 26))
    p.drawLine(QPointF(100, y + 18), QPointF(114, y + 26))
    _box(p, ink, QRectF(80, y + 26, 40, 18))
    _motor(p, ink, 28, 20)


def travel(p, ink, t):
    _pen(p, ink.ground, 2.2)
    p.drawLine(QPointF(6, 92), QPointF(194, 92))
    _pen(p, ink.ground, 1)
    for x in range(10, 194, 14):
        p.drawLine(QPointF(x, 94), QPointF(x + 6, 94))
    x = 100 + 52 * math.sin(t * .6)
    direction = math.cos(t * .6)
    _pen(p, ink.line, 1.3)
    p.setBrush(ink.fill)
    p.drawRoundedRect(QRectF(x - 32, 60, 64, 22), 2, 2)
    _box(p, ink, QRectF(x - 6, 40, 30, 20))
    for dx in (-20, 20):
        _wheel(p, ink, x + dx, 84, 7, x / 7)
    _motor(p, ink, x - 30, 46)
    if abs(direction) > .2:
        s = 1 if direction > 0 else -1
        _arrow(p, ink.move, x + s * 38, 71, x + s * 50, 71)


def screw_jack(p, ink, t):
    _ground(p, ink, 108)
    _pen(p, ink.line, 1.2)
    p.setBrush(ink.fill)
    p.drawRect(QRectF(82, 88, 36, 20))
    _motor(p, ink, 120, 92)
    for x in (62, 138):
        p.drawLine(QPointF(x, 10), QPointF(x, 88))
    y = 48 + 20 * math.sin(t * .55)
    _pen(p, ink.line, 1.2)
    p.drawLine(QPointF(96, 12), QPointF(96, 88))
    p.drawLine(QPointF(104, 12), QPointF(104, 88))
    _pen(p, ink.move, 1.3)
    for k in range(13):
        yy = 14 + (k * 6 + y) % 74
        p.drawLine(QPointF(96, yy), QPointF(104, yy - 3))
    _pen(p, ink.line, 1.2)
    p.setBrush(ink.fill)
    p.drawRect(QRectF(60, y, 80, 8))
    _box(p, ink, QRectF(76, y - 22, 48, 22))


def mixer(p, ink, t):
    _ground(p, ink, 112, 40, 160)
    tank = QPainterPath(QPointF(50, 22))
    tank.lineTo(50, 94)
    tank.quadTo(50, 106, 62, 106)
    tank.lineTo(138, 106)
    tank.quadTo(150, 106, 150, 94)
    tank.lineTo(150, 22)
    inside = QPainterPath(tank)
    inside.closeSubpath()
    p.save()
    p.setClipPath(inside)
    surface = QPainterPath(QPointF(50, 40))
    for k in range(21):
        x = 50 + k * 5
        surface.lineTo(x, 40 + 1.6 * math.sin(x / 9 + t * 3))
    surface.lineTo(150, 110)
    surface.lineTo(50, 110)
    surface.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(ink.liquid)
    p.drawPath(surface)
    p.restore()
    p.setBrush(ink.line)
    p.drawRect(QRectF(52, 32, 3, 66))
    p.drawRect(QRectF(145, 32, 3, 66))
    for k in range(6):
        b = t * 1.5 + k * TAU / 6
        alpha = QColor(ink.move)
        alpha.setAlpha(90 if math.sin(b) < 0 else 220)
        p.setBrush(alpha)
        p.drawEllipse(QPointF(100 + 36 * math.cos(b), 58 + (k % 3) * 10 + 4 * math.sin(b)), 1.8, 1.8)
    _pen(p, ink.line, 1.8)
    p.setBrush(Qt.NoBrush)
    p.drawPath(tank)
    _pen(p, ink.line, 1.6)
    p.drawLine(QPointF(100, 26), QPointF(100, 84))
    for k in range(3):
        b = t * 4 + k * math.pi / 3
        w = 20 * math.cos(b)
        _pen(p, ink.move if math.sin(b) >= 0 else ink.line, 1)
        p.setBrush(ink.move if math.sin(b) >= 0 else ink.fill)
        p.drawRect(QRectF(min(100, 100 + w), 80, abs(w), 8))
        p.drawRect(QRectF(min(100, 100 - w), 80, abs(w), 8))
    _motor(p, ink, 93, 2, vertical=True)


def wire_drawing(p, ink, t):
    _ground(p, ink, 110)
    _wheel(p, ink, 26, 62, 17, t * .35, 4)
    _pen(p, ink.line, 1.2)
    p.setBrush(ink.fill)
    p.drawRect(QRectF(80, 42, 26, 36))
    p.setBrush(ink.line)
    p.drawPolygon(QPolygonF([QPointF(86, 46), QPointF(100, 58.5), QPointF(100, 61.5), QPointF(86, 74),
                             QPointF(86, 64), QPointF(94, 61), QPointF(94, 59), QPointF(86, 56)]))
    _pen(p, ink.text, 3)
    p.drawLine(QPointF(26, 45), QPointF(92, 60))
    _pen(p, ink.text, 1.4)
    p.drawLine(QPointF(94, 60), QPointF(160, 50))
    _pen(p, ink.move, 1.5)
    for k in range(4):
        u = (k / 4 + t * .12) % 1
        x0, y0 = 26 + 64 * u, 45 + 15 * u
        p.drawLine(QPointF(x0, y0 - 3), QPointF(x0, y0 + 3))
    for k in range(5):
        u = (k / 5 + t * .25) % 1
        x0, y0 = 96 + 62 * u, 60 - 10 * u
        p.drawLine(QPointF(x0, y0 - 2.5), QPointF(x0, y0 + 2.5))
    _wheel(p, ink, 160, 66, 16, t * 1.6, 4)
    _motor(p, ink, 146, 90)


def cold_rolling(p, ink, t):
    _ground(p, ink, 114)
    strip = QPolygonF([QPointF(8, 54), QPointF(86, 54), QPointF(100, 57), QPointF(192, 57),
                       QPointF(192, 63), QPointF(100, 63), QPointF(86, 66), QPointF(8, 66)])
    _pen(p, ink.line, 1)
    p.setBrush(ink.load)
    p.drawPolygon(strip)
    _pen(p, ink.text, 1.2)
    for k in range(4):
        x = 8 + (k * 20 + t * 9) % 78
        p.drawLine(QPointF(x, 54), QPointF(x, 66))
    for k in range(5):
        x = 100 + (k * 18.4 + t * 18) % 92
        p.drawLine(QPointF(x, 57), QPointF(x, 63))
    w = t * 1.1
    _wheel(p, ink, 100, 33, 23, -w, 4)
    _wheel(p, ink, 100, 87, 23, w, 4)
    _pen(p, ink.line, 1.4)
    p.drawLine(QPointF(123, 33), QPointF(146, 26))
    _motor(p, ink, 146, 16)


SKETCHES = dict(conveyor=conveyor, bucket_elevator=bucket_elevator, screw_conveyor=screw_conveyor,
                rotary_table=rotary_table, drum=drum, hoist=hoist, travel=travel, screw_jack=screw_jack,
                mixer=mixer, wire_drawing=wire_drawing, cold_rolling=cold_rolling)


def paint(p, rect, key, t, appearance):
    """Fit sketch `key` into `rect` and draw it at time t."""
    scale = min(rect.width() / W, rect.height() / H)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(rect.x() + (rect.width() - W * scale) / 2, rect.y() + (rect.height() - H * scale) / 2)
    p.scale(scale, scale)
    SKETCHES[key](p, Ink(appearance), t)
    p.restore()
