"""Milimetre cinsinden montaj görünüşleri. Uzun hatlar kısaltılır.
Hızlar gösterim için yavaşlatılır. Aynı mekanizmadaki tüm parçalar tek
bir yol veya mil açısından türetilir. Y ekseni aşağı, pozitif dönüş saat yönünde.
"""

import math
from functools import lru_cache
from math import sin, cos, radians, degrees, pi, tau

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF

from gui_qt.theme import COLORS
from .apps import BY_KEY
from .apps.lifting import REEVING


class Ink:
    def __init__(self, appearance):
        light = appearance == "light"
        self.text = QColor(COLORS["light" if light else "dark"]["text"])
        self.edge = QColor("#263139" if light else "#101418")
        self.frame = QColor("#48535b" if light else "#68747d")
        self.steel = QColor("#b9c3c8" if light else "#c6cfd3")
        self.shade = QColor("#84939b" if light else "#96a5ae")
        self.face = QColor("#e1e6e7")
        self.blue = QColor("#2565a4" if light else "#377ec1")
        self.rubber = QColor("#262b30" if light else "#383f46")
        self.guide = QColor("#52616d" if light else "#bac8d0")
        self.material = QColor("#bf9455" if light else "#d5ac6c")
        self.fluid = QColor("#c3dbe3" if light else "#355264")
        self.stop = QColor("#d65339")


@lru_cache(2)
def _ink(appearance):
    return Ink(appearance)


@lru_cache(16)
def _defaults(key):
    return BY_KEY[key].parse({})


def limit(x, low, high):
    return max(low, min(x, high))


def stroke(t):
    """İvme rampası, sabit hız, frenleme ve 0,4 s bekleme."""
    leg, u = divmod(t, 3)
    ramp, end = 0.45, 2.6
    if u < ramp:
        s = u * u / (2 * ramp)
    elif u < end - ramp:
        s = u - ramp / 2
    else:
        s = end - ramp - max(0, end - u) ** 2 / (2 * ramp)
    pos = s / (end - ramp)
    closed = limit((u - end + ramp) / 0.14, 0, 1) + max(0, 1 - u / 0.14)
    return (1 - pos if leg % 2 else pos), closed, (-1 if leg % 2 else 1)


@lru_cache(8)
def cog(teeth):
    path = QPainterPath()
    for i in range(teeth):
        for phase, r in ((0, 0.89), (0.18, 1), (0.51, 1), (0.69, 0.89)):
            a = tau * (i + phase) / teeth
            point = QPointF(r * cos(a), r * sin(a))
            if path.isEmpty() and i == 0 and phase == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
    path.closeSubpath()
    return path


class Drawing:
    """Konturlar ekran pikseliyle, parçalar yerel makine ölçüleriyle çizilir."""

    def __init__(self, p, area, ink, small):
        self.p, self.area, self.i, self.small = p, area, ink, small

    def fit(self, x, y, w, h, angle=0):
        a = radians(angle)
        width, height = abs(w * cos(a)) + abs(h * sin(a)), abs(w * sin(a)) + abs(h * cos(a))
        scale = min(self.area.width() / width, self.area.height() / height)
        self.p.translate(self.area.center())
        self.p.scale(scale, scale)
        self.p.rotate(-angle)
        self.p.translate(-x - w / 2, -y - h / 2)

    def pen(self, c=None, width=0.9):
        pen = QPen(c or self.i.edge, width if not self.small else 0.65)
        pen.setCosmetic(True)
        self.p.setPen(pen)

    def line(self, x, y, X, Y, c=None, width=0.9):
        self.pen(c, width)
        self.p.drawLine(QPointF(x, y), QPointF(X, Y))

    def bar(self, x, y, X, Y, w, c):
        pen = QPen(c, w)
        pen.setCapStyle(Qt.FlatCap)
        self.p.setPen(pen)
        self.p.drawLine(QPointF(x, y), QPointF(X, Y))

    def rect(self, x, y, w, h, c):
        self.pen()
        self.p.setBrush(c)
        self.p.drawRect(QRectF(x, y, w, h))

    def poly(self, c, *pts):
        self.pen()
        self.p.setBrush(c)
        self.p.drawPolygon(QPolygonF([QPointF(*pt) for pt in pts]))

    def disc(self, x, y, r, c, ry=None):
        self.pen()
        self.p.setBrush(c)
        self.p.drawEllipse(QPointF(x, y), r, r if ry is None else ry)

    def arrow(self, x, y, X, Y):
        if self.small:
            return
        p = self.p
        p.save()
        p.translate(X, Y)
        p.rotate(degrees(math.atan2(Y - y, X - x)))
        size = 8 / math.hypot(p.worldTransform().m11(), p.worldTransform().m12())
        self.line(-math.hypot(X - x, Y - y), 0, 0, 0, self.i.guide, 1.1)
        p.setPen(Qt.NoPen)
        p.setBrush(self.i.guide)
        p.drawPolygon(QPolygonF([QPointF(), QPointF(-size, -size * 0.26), QPointF(-size, size * 0.26)]))
        p.restore()

    def diameter(self, x, y, r, offset):
        if self.small:
            return
        for sign in (-1, 1):
            self.line(x, y + sign * r, x + 1.07 * offset, y + sign * r, self.i.guide, 0.75)
            self.arrow(x + offset, y, x + offset, y + sign * r)

    def beam(self, x, y, w, h):
        i = self.i
        self.rect(x, y, w, h, i.frame)
        self.bar(x, y + h * 0.1, x + w, y + h * 0.1, h * 0.12, i.shade)
        if not self.small:
            self.line(x, y + h * 0.84, x + w, y + h * 0.84)

    def wheel(self, x, y, r, a, teeth=0):
        i, p = self.i, self.p
        p.save()
        p.translate(x, y)
        p.rotate(degrees(a % tau))
        p.scale(r, r)
        if teeth and not self.small:
            self.pen()
            p.setBrush(i.steel)
            p.drawPath(cog(teeth))
        else:
            self.disc(0, 0, 1, i.steel)
        self.disc(0, 0, 0.81, i.frame)
        if not self.small:
            self.disc(0, 0, 0.66, i.shade)
            for k in range(6):
                b = k * tau / 6
                self.disc(0.52 * cos(b), 0.52 * sin(b), 0.056, i.edge)
        self.bar(0.27, 0, 0.81, 0, 0.105, i.face)
        self.disc(0, 0, 0.28, i.steel)
        if not self.small:
            self.rect(0.1, -0.055, 0.17, 0.11, i.edge)
        p.restore()

    def bearing(self, x, y, r):
        i = self.i
        self.poly(
            i.frame,
            (x - 1.6 * r, y + r),
            (x - 0.83 * r, y - 0.52 * r),
            (x + 0.83 * r, y - 0.52 * r),
            (x + 1.6 * r, y + r),
        )
        self.rect(x - 1.9 * r, y + r, 3.8 * r, 0.32 * r, i.shade)
        self.disc(x, y, r, i.frame)
        self.disc(x, y, 0.71 * r, i.steel)
        self.disc(x, y, 0.43 * r, i.rubber)
        if not self.small:
            for sign in (-1, 1):
                self.rect(x + sign * 1.55 * r - 0.12 * r, y + 0.8 * r, 0.24 * r, 0.2 * r, i.steel)

    def drive(self, x, y, scale=1, angle=0, reverse=False):
        """Çıkış milinden konumlandırılan konik redüktör ve IEC motor."""
        p, i = self.p, self.i
        p.save()
        p.translate(x, y)
        p.rotate(angle)
        p.scale(-scale if reverse else scale, scale)
        self.rect(-196, -25, 115, 50, i.steel)
        self.rect(-172, -48, 40, 96, i.frame)
        self.rect(-395, 64, 165, 21, i.blue)
        self.rect(-412, -69, 217, 138, i.blue)
        self.poly(i.blue, (-467, -54), (-447, -74), (-399, -74), (-399, 74), (-447, 74), (-467, 54))
        self.rect(-221, -75, 18, 150, i.shade)
        self.rect(-354, -101, 79, 34, i.blue)
        self.rect(-360, -109, 91, 9, i.frame)
        self.poly(
            i.frame,
            (-129, -71),
            (-64, -109),
            (63, -109),
            (105, -62),
            (105, 70),
            (58, 112),
            (-78, 112),
            (-129, 74),
        )
        self.disc(0, 0, 81, i.shade)
        self.disc(0, 0, 54, i.frame)
        self.disc(0, 0, 31, i.steel)
        if not self.small:
            for yy in range(-54, 60, 18):
                self.line(-387, yy, -231, yy, i.edge, 0.85)
            for xx in (-454, -441, -428):
                self.line(xx, -42, xx, 42)
            for xx in (-70, 67):
                for yy in (-80, 84):
                    self.disc(xx, yy, 7, i.face)
            self.line(-162, -44, -162, 44, i.steel, 2)
            self.line(-387, -63, -231, -63, i.steel)
        p.restore()

    def brake(self, x, y, r, closed):
        i = self.i
        for sign in (-1, 1):
            xx = x + sign * (r + (0.25 * (1 - closed) + 0.1) * r)
            self.rect(xx - 0.1 * r, y - 0.44 * r, 0.2 * r, 0.88 * r, i.stop if closed > 0.9 else i.shade)
            self.bar(xx + sign * 0.1 * r, y, xx + sign * 0.33 * r, y, 0.28 * r, i.frame)

    def crate(self, x, y, w, h):
        i = self.i
        self.poly(i.steel, (x - w * 0.5, y - h), (x + w * 0.5, y - h), (x + w * 0.46, y), (x - w * 0.46, y))
        self.rect(x - w * 0.52, y - h, w * 1.04, h * 0.12, i.shade)
        if not self.small:
            for k in (-0.35, -0.12, 0.12, 0.35):
                self.bar(x + w * k, y - h * 0.78, x + w * k, y - h * 0.13, w * 0.034, i.shade)
            self.rect(x - w * 0.09, y - h * 0.78, w * 0.18, h * 0.19, i.frame)


def conveyor(d, t, v):
    p, i = d.p, d.i
    r = limit(v["drum_d"] / 2, 100, 240)
    rr = limit(v["roller_d"] / 2, 22, r * 0.43)
    length = limit(v["length"] * 1000, 1600, 3100)
    run = t * limit(v["speed"] * 410, 60, 380)
    bulk = v["load"] == "Dökme yük"
    chain = not bulk and "zincir" in v["type"]
    angle = v["angle"]
    a = radians(angle)
    # Yatay temel, düşey ayaklar. Bant ve yük kendi eğik koordinatlarında.
    x0 = -r - 210
    x1 = length + r + 90
    top = -r - 320
    bottom = 630
    d.fit(
        x0 * cos(a) + top * sin(a),
        top * cos(a) - x1 * sin(a),
        (x1 - x0) * cos(a) + (bottom - top) * sin(a),
        bottom - top * cos(a) + x1 * sin(a),
    )
    for x in (230, length - 230):
        direction = 1 if x < length / 2 else -1
        foot = x * cos(a) + 45 * sin(a)
        y = 45 * cos(a) - x * sin(a)
        end = x + direction * 490
        d.bar(foot, 505, end * cos(a) + 55 * sin(a), 55 * cos(a) - end * sin(a), 35, i.frame)
        d.beam(foot - 35, y, 70, 550 - y)
        d.rect(foot - 87, 550, 174, 18, i.shade)
    d.line(45 * cos(a) - 90, 570, length * cos(a) + 90, 570, i.guide)
    p.rotate(-angle)
    d.diameter(0, 0, r, -r - 127)
    if bulk or "makaralı" in v["type"]:
        for k in range(1, 7):
            x = k * length / 7
            d.bar(x, -r + rr, x, 0, 24, i.shade)
            d.wheel(x, -r + rr, rr, run / rr)
    else:
        d.beam(0, -r + 5, length, 35)
    for x in (0, length):
        d.wheel(x, 0, r, run / r, 20 if chain else 0)
    for sign in (-1, 1):
        y = sign * (r + 6)
        d.bar(0, y, length, y, 13, i.rubber)
        d.line(0, y + sign * 7, length, y + sign * 7, i.guide)
        if not d.small:
            step = tau * r / 20 if chain else 360
            x = (-sign * run) % step
            while x < length:
                d.bar(x, y, min(length, x + step * (0.8 if chain else 0.13)), y, 7, i.steel)
                x += step
    d.beam(0, 0, length, 89)
    d.bearing(0, 0, 62)
    d.bar(length - 60, 94, length - 330, 118, 24, i.steel)
    d.disc(length - 330, 109, 19, i.shade)
    d.drive(length, 0)
    p.save()
    if bulk:
        p.setClipRect(QRectF(0, -r - 200, length, 190))
    spacing = limit(v["spacing"] * 1000, 460, length * 0.65)
    for k in range(-1, math.ceil(length / spacing) + 1):
        x = run % spacing + k * spacing
        if bulk:
            d.poly(
                i.material,
                (x, -r - 12),
                (x + 0.28 * spacing, -r - 107),
                (x + 0.64 * spacing, -r - 124),
                (x + spacing, -r - 12),
            )
        else:
            if 0 < x < length:
                p.setOpacity(min(1, x / 190, (length - x) / 190))
                d.crate(x, -r - 13, 392, 148)
    p.restore()
    d.arrow(length * 0.34, -r - 237, length * 0.66, -r - 237)


def bucket_elevator(d, t, v):
    p, i = d.p, d.i
    r = limit(v["drum_d"] / 2, 155, 340)
    h = limit(v["height"] * 1000, 800, 1540)
    run = t * limit(v["speed"] * 240, 65, 355)
    loop = 2 * h + tau * r
    count = round(limit(loop / (1000 * v["spacing"]), 6, 26))
    pitch = loop / count
    d.fit(-r - 480, -r - 260, 2 * r + 1080, h + 2 * r + 520)
    for side in (-1, 1):
        x = side * (r + 194)
        d.beam(x - 18, -r - 138, 36, h + 2 * r + 276)
        d.bar(side * r, 0, side * r, h, 14, i.guide)
        for y in (h * 0.3, h * 0.72):
            d.rect(x - 42, y, 84, 29, i.steel)
    d.beam(-r - 235, h + r + 148, 2 * r + 470, 50)
    d.beam(-r - 225, -r - 177, 2 * r + 450, 39)
    d.poly(i.shade, (r + 180, -96), (r + 554, 137), (r + 501, 221), (r + 180, 35))
    for y in (0, h):
        d.wheel(0, y, r, run / r, 22 if "zincir" in v["type"] else 0)
    for k in range(count):
        s = (run + k * pitch) % loop
        if s < h:
            x, y, a = -r, h - s, 0
        elif s < h + pi * r:
            a = (s - h) / r
            x, y = -r * cos(a), -r * sin(a)
        elif s < 2 * h + pi * r:
            x, y, a = r, s - h - pi * r, pi
        else:
            a = pi + (s - 2 * h - pi * r) / r
            x, y = -r * cos(a), h - r * sin(a)
        p.save()
        p.translate(x, y)
        p.rotate(degrees(a))
        p.scale(min(1, pitch / 195), min(1, pitch / 195))
        d.pen()
        p.setBrush(i.steel)
        p.drawPath(bucket())
        if not d.small:
            d.bar(-156, -64, -134, -64, 9, i.shade)
        if s < h + 1.42 * r:
            d.poly(i.material, (-150, -64), (-78, -92), (0, -64))
        p.restore()
    d.drive(0, 0, 0.8)
    d.bearing(0, h, 77)
    d.arrow(-r - 315, h * 0.78, -r - 315, h * 0.22)
    if not d.small:
        for k in range(10):
            u = ((run - h - 1.42 * r) / pitch - k * 0.035) % 1
            d.disc(-45 + (r + 580) * u, -r - 115 + (r + 288) * u * u, 12, i.material)


@lru_cache(1)
def bucket():
    """Side view of a deep elevator bucket: flat back on the belt, rounded bottom, raked front lip."""
    path = QPainterPath(QPointF(0, -64))
    path.lineTo(0, 56)
    path.cubicTo(-26, 84, -104, 82, -134, 36)
    path.lineTo(-156, -64)
    path.closeSubpath()
    return path


@lru_cache(1)
def flight():
    path = QPainterPath(QPointF(0, -1))
    path.cubicTo(0.24, -1, 0.26, 1, 0.5, 1)
    path.lineTo(0.56, 1)
    path.cubicTo(0.32, 1, 0.3, -1, 0.06, -1)
    path.closeSubpath()
    return path


def screw_conveyor(d, t, v):
    i, p = d.i, d.p
    r = limit(v["diameter"] / 2, 75, 300)
    pitch = limit(v["pitch"], r * 0.68, r * 3)
    length = limit(v["length"] * 1000, 1200, 2400)
    turns = t * limit(v.get("rpm", v["screw_n"]) / 110, 0.1, 0.95)
    d.fit(-150, -r - 385, length + 770, 2 * r + 710, v["angle"])
    d.poly(i.steel, (8, -r - 270), (516, -r - 270), (353, -r), (140, -r))
    d.beam(0, -r - 291, 530, 26)
    d.rect(length - 280, r, 225, 158, i.shade)
    d.beam(0, -r - 31, length, 30)
    d.beam(0, r, length, 37)
    for x in (0, length):
        d.rect(x - 14, -r - 42, 28, 2 * r + 90, i.shade)
    d.beam(-89, 81, 100, max(8, r - 45))
    d.rect(-70, -r * 0.17, length + 200, r * 0.34, i.shade)
    p.save()
    p.setClipRect(QRectF(0, -r, length, 2 * r))
    p.translate((turns % 1 - 1) * pitch, 0)
    p.scale(pitch, r)
    for k in range(math.ceil(length / pitch) + 1):
        d.pen()
        p.setBrush(i.frame)
        p.drawPath(flight())
        p.translate(0.5, 0)
        p.scale(1, -1)
        p.setBrush(i.steel)
        p.drawPath(flight())
        p.scale(1, -1)
        p.translate(0.5, 0)
    p.restore()
    d.bearing(0, 0, 62)
    d.drive(length + 90, 0, 1, reverse=True)
    for k in range(32):
        x = (pitch * turns + length * k / 32) % length
        d.disc(x, r * (0.68 + 0.09 * (k % 3)), r * 0.062, i.material)
    d.arrow(length * 0.45, -r - 145, length * 0.8, -r - 145)
    if not d.small:
        for k in range(6):
            u = (turns * 2 + k / 6) % 1
            d.disc(length - 183 + 24 * (k % 3), r + 177 + 114 * u * u, 8, i.material)


def rotary_table(d, t, v):
    i = d.i
    r = limit(v["table_d"] / 2, 420, 1250)
    load = r * limit(v["load_d"] / v["table_d"], 0.12, 0.94)
    a = t * limit(v["table_n"] * tau / 60, 0.13, 0.82)
    d.fit(-r - 110, -0.78 * r, 2 * r + 220, 1.36 * r + 450)
    d.beam(-r * 0.88, 370 + 0.29 * r, r * 1.76, 62)
    d.rect(-142, 0, 284, 378 + 0.29 * r, i.frame)
    d.drive(0, 283 + 0.29 * r, 0.8, reverse=True)
    if v["support"] == "Destek tekerleri":
        for sign in (-1, 1):
            x = sign * r * limit(v["wheel_track_d"] / v["table_d"], 0.32, 0.92)
            rr = limit(v["wheel_d"] / 2, 45, 125)
            d.rect(x - 56, 80 + rr, 112, 290 - rr + 0.29 * r, i.frame)
            d.wheel(x, 80 + rr, rr, -a * x / rr)
    d.disc(0, 80, r, i.frame, r * 0.29)
    d.rect(-r, 0, r * 2, 80, i.frame)
    for k in range(24):
        b = a + tau * k / 24
        if sin(b) > 0:
            x, y = r * cos(b), r * 0.29 * sin(b)
            d.line(x, y, x, y + 80, i.face if k == 0 else i.shade, 2 if k == 0 else 0.8)
    d.disc(0, 0, r, i.steel, r * 0.29)
    for k in range(12):
        b = a + tau * k / 12
        d.disc(0.87 * r * cos(b), 0.25 * r * sin(b), r * 0.022, i.edge, 0.009 * r)
    # İş parçası, içi boş işlenmiş bir flanş.
    offset = 0 if v["load_pos"] == "Yük merkezde" else r - load
    x, y = offset * cos(a), offset * 0.29 * sin(a)
    h = 0.35 * r
    d.disc(x, y, load, i.shade, 0.29 * load)
    d.rect(x - load, y - h, 2 * load, h, i.shade)
    d.disc(x, y - h, load, i.face, 0.29 * load)
    d.disc(x, y - h, 0.56 * load, i.frame, 0.162 * load)
    for k in range(8):
        b = a + k * tau / 8
        d.disc(x + load * 0.78 * cos(b), y - h + 0.226 * load * sin(b), 0.055 * load, i.rubber, 0.021 * load)
    d.bar(
        x + 0.58 * load * cos(a),
        y - h + 0.168 * load * sin(a),
        x + load * cos(a),
        y - h + 0.29 * load * sin(a),
        0.032 * r,
        i.blue,
    )


@lru_cache(1)
def circle():
    path = QPainterPath()
    path.addEllipse(QPointF(), 1, 1)
    return path


def drum(d, t, v):
    i, p = d.i, d.p
    r = limit(v["drum_d"] / 2, 420, 1400)
    rr = limit(v["wheel_d"] / 2, r * 0.09, r * 0.33)
    b = radians(v["support_angle"] / 2)
    x, y = (r + rr) * sin(b), (r + rr) * cos(b)
    a = t * limit(v["drum_n"] * tau / 100, 0.18, 0.88)
    base = max(y + rr, r) + 62
    width = max(r + 195, x + 530)
    d.fit(-width, -r - 48, width * 2, base + r + 160)
    d.beam(-width + 40, base, width * 2 - 80, 75)
    for xx in (-x, x):
        d.rect(xx - rr * 0.62, y, rr * 1.24, base - y, i.frame)
        d.wheel(xx, y, rr, -a * r / rr)
    d.disc(0, 0, r, i.steel)
    d.disc(0, 0, r * 0.95, i.frame)
    p.save()
    p.scale(0.86 * r, 0.86 * r)
    d.disc(0, 0, 1, i.shade)
    if "boru" in v["wall"]:
        p.setClipPath(circle())
        p.rotate(24)
        # Daire kesitinde 1/8 … 8/8 doluluğun normalize yüzey yüksekliği.
        levels = (0.635, 0.404, 0.198, 0, -0.198, -0.404, -0.635, -1)
        level = levels[int(v["fill"][0]) - 1] if "/" in v["fill"] else -1
        d.rect(-1, level, 2, 2, i.material)
    p.restore()
    for k in range(16):
        b = a + tau * k / 16
        d.disc(0.905 * r * cos(b), 0.905 * r * sin(b), 0.019 * r, i.steel)
        if k % 4 == 0:
            d.bar(
                0.74 * r * cos(b), 0.74 * r * sin(b), 0.95 * r * cos(b), 0.95 * r * sin(b), 0.046 * r, i.face
            )
    d.diameter(0, 0, r, -r - 135)
    if v["drive"].startswith("Destek"):
        d.drive(x, y, 0.83, reverse=True)
    else:
        d.drive(0, 0)


@lru_cache(1)
def hook():
    path = QPainterPath(QPointF(0, 0))
    path.lineTo(0, 31)
    path.cubicTo(-67, 76, 46, 115, 38, 48)
    return path


def hoist(d, t, v):
    i, p = d.i, d.p
    pos, closed, direction = stroke(t)
    k = REEVING[v["reeving"]][0]
    r = limit(v["drum_d"] / 2, 95, 245)
    lift = limit(v["speed"] * 2000, 240, 520)
    rise = lift * pos
    y = r + 210 + lift - rise
    d.fit(-980, -r - 135, 1950, 2 * r + lift + 860)
    d.beam(-887, -r - 99, 1774, 68)
    d.rect(-560, -r - 31, 920, 65, i.shade)
    # Tamburun yandan görülen sarımları ve sağ alın yüzü.
    d.rect(-453, -r, 445, 2 * r, i.shade)
    if not d.small:
        for j in range(23):
            xx = -442 + 18 * j
            d.line(xx, -r, xx + 13, r, i.edge)
            d.line(xx + 4, -r, xx + 17, r, i.face)
    d.rect(-480, -r - 14, 28, 2 * r + 28, i.steel)
    d.drive(-495, 0, 0.85)
    d.wheel(0, 0, r, -rise * k / r)
    p.save()
    p.rotate(90)
    d.brake(0, 0, r, closed)
    p.restore()
    cx = r + 60 * (k - 1)
    for j in range(k):
        xx = r + j * 120
        d.bar(xx, 0, xx, y, 12, i.guide)
        if j and j % 2 == 0:
            d.wheel(xx - 60, 0, 60, -rise * (k - j) / 60)
        if j % 2:
            d.wheel(xx - 60, y, 60, rise * (k - j) / 60)
    if k > 1:
        d.rect(r + 120 * (k - 1) - 15, -r - 32, 30, r + 34, i.frame)
    else:
        d.rect(cx - 19, y - 89, 38, 90, i.steel)
    w = max(95, (k - 1) * 120 + 40)
    d.poly(i.frame, (cx - w / 2, y), (cx + w / 2, y), (cx + 35, y + 86), (cx - 35, y + 86))
    d.disc(cx, y + 22, 18, i.steel)
    p.save()
    p.translate(cx, y + 85)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(i.guide, 18))
    p.drawPath(hook())
    p.restore()
    for sign in (-1, 1):
        d.line(cx, y + 160, cx + sign * 248, y + 269, i.guide, 1.6)
    d.crate(cx, y + 434, 610, 165)
    if closed < 1:
        d.arrow(780, y + 211 + direction * 124, 780, y + 211 - direction * 124)


def travel(d, t, v):
    i, p = d.i, d.p
    pos, closed, direction = stroke(t)
    r = limit(v["wheel_d"] / 2, 95, 225)
    path = limit(v["speed"] * 4800, 810, 1760)
    x = path * (pos - 0.5)
    length = path + 2100
    d.fit(-length / 2, -r - 780, length, r + 1050, v["angle"])
    d.beam(-length / 2, 16, length, 109)
    d.rect(-length / 2, 0, length, 24, i.steel)
    d.rect(-length / 2, 121, length, 28, i.shade)
    for k in range(9):
        d.rect((k - 4) * length / 9 - 45, 150, 90, 27, i.frame)
    p.save()
    p.translate(x, -r)
    d.beam(-854, -160, 1708, 180)
    d.crate(0, -161, 1120, 339)
    for side in (-1, 1):
        xx = side * 601
        d.disc(xx, 0, r + 19, i.frame)
        d.wheel(xx, 0, r, path * pos / r)
    d.drive(-601, 0, 0.88, reverse=True)
    d.brake(601, 0, r, closed)
    if closed < 1:
        d.arrow(-direction * 342, -610, direction * 342, -610)
    p.restore()


def screw_jack(d, t, v):
    i, p = d.i, d.p
    r = limit(v["pitch_d"] / 2, 10, 42)
    pitch = limit(v["pitch"], 3, 20)
    lead = pitch * v["starts"]
    # Kısa strokta dahi çok ağızlı vidanın turu, ilerleme / hatvedir.
    travel = limit(v["speed"] * 32, 22, 80)
    turns = travel * stroke(t)[0] / lead
    rise = turns * lead
    y = -74 - rise
    d.fit(-180, -travel - 163, 476, travel + 257)
    d.beam(-146, 56, 407, 17)
    for x in (-108, 108):
        d.rect(x - 6, -travel - 143, 12, travel + 199, i.steel)
        d.rect(x - 13, 39, 26, 17, i.frame)
        d.rect(x - 13, y - 6, 26, 39, i.shade)
    d.beam(-135, -travel - 148, 270, 13)
    d.rect(-r, -travel - 135, r * 2, 135 + travel, i.shade)
    p.save()
    p.setClipRect(QRectF(-r - 8, -travel - 135, 2 * r + 16, 135 + travel))
    flank = 0.13 if "Trapez" in v["thread"] else 0
    for j in range(-2, math.ceil((travel + 135) / pitch) + 2):
        yy = -(j + rise % pitch / pitch) * pitch
        if d.small:
            d.line(-r, yy, r, yy - pitch * 0.5)
        else:
            d.poly(
                i.steel,
                (-r - 2, yy),
                (-r, yy - pitch * flank),
                (r, yy - pitch * (0.5 + flank)),
                (r + 2, yy - pitch * 0.5),
                (r, yy),
                (-r, yy + pitch * 0.5),
            )
    p.restore()
    d.rect(-r - 10, y, 2 * r + 20, 36, i.material)
    d.beam(-132, y, 264, 18)
    d.crate(0, y, 158, 46)
    d.rect(-57, -6, 114, 62, i.frame)
    d.drive(25, 23, 0.34, reverse=True)
    d.wheel(-22, 24, 22, turns * tau)
    _, closed, direction = stroke(t)
    if closed < 1:
        d.arrow(-154, y + direction * 31, -154, y - direction * 31)


@lru_cache(1)
def vessel():
    path = QPainterPath(QPointF(-0.5, 0))
    path.lineTo(-0.5, 0.84)
    path.cubicTo(-0.5, 1.04, 0.5, 1.04, 0.5, 0.84)
    path.lineTo(0.5, 0)
    return path


def mixer(d, t, v):
    i, p = d.i, d.p
    w = limit(v["tank_d"], 650, 2000)
    r = 0.5 * w * limit(v["impeller_d"] / v["tank_d"], 0.12, 0.94)
    a = t * limit(v["mixer_n"] * tau / 380, 0.5, 2.5)
    d.fit(-w * 0.65, -515, w * 1.3, w * 1.13 + 515)
    for side in (-1, 1):
        d.beam(side * 0.41 * w - 18, 0.87 * w, 36, 0.2 * w)
        d.rect(side * 0.41 * w - 60, 1.07 * w, 120, 17, i.shade)
    p.save()
    p.scale(w, w)
    p.setClipPath(vessel())
    p.fillRect(QRectF(-0.5, 0.17, 1, 0.85), i.fluid)
    d.line(-0.5, 0.17, 0.5, 0.17, i.guide)
    p.restore()
    p.save()
    p.scale(w, w)
    d.pen(i.guide, 3)
    p.setBrush(Qt.NoBrush)
    p.drawPath(vessel())
    p.restore()
    for sign in (-1, 1):
        x = sign * w * 0.45
        d.rect(x - 16, w * 0.11, 32, w * 0.69, i.steel)
        for f in (0.22, 0.74):
            d.bar(x, w * f, sign * w * 0.5, w * f, 13, i.shade)
    d.beam(-w * 0.55, -24, w * 1.1, 32)
    d.rect(-15, 0, 30, 0.71 * w, i.steel)
    d.drive(0, -72, 0.86, 90)
    d.rect(-44, 0, 88, 51, i.frame)
    y = 0.69 * w
    count = 3 if v["impeller"].startswith("Pervane") else 6
    for b in sorted((a + tau * j / count for j in range(count)), key=sin):
        x = r * cos(b)
        dy = 0.15 * r * sin(b)
        d.poly(
            i.steel if dy > 0 else i.shade,
            (0, y),
            (x * 0.78, y + dy - r * 0.19),
            (x, y + dy - r * 0.1),
            (x * 0.94, y + dy + r * 0.11),
            (0, y + r * 0.06),
        )
    d.rect(-32, y - 37, 64, 74, i.frame)
    d.arrow(0, 0.85 * w, r, 0.85 * w)
    d.arrow(0, 0.85 * w, -r, 0.85 * w)


def flow(d, x0, x1, length, pitch, h):
    if d.small:
        return
    x = x0 + length % pitch
    while x < x1:
        d.line(x, -h, x, h, d.i.edge, 1.4)
        x += pitch


def wire_drawing(d, t, v):
    i = d.i
    r = limit(v["drum_d"] / 2, 180, 410)
    velocity = t * limit(v["speed"] * 150, 70, 420)
    ratio = (v["d0"] / v["d1"]) ** 2
    span = r + 546
    base = 2 * r + 120
    d.fit(-span - r - 116, -318, 2 * (span + r + 116), base + 460)
    d.beam(-span - r - 45, base, 2 * (span + r + 45), 84)
    for x, rr, s in ((-span, 0.8 * r, velocity / ratio), (span, r, velocity)):
        d.rect(x - 91, rr, 182, base - rr, i.frame)
        d.disc(x, rr, rr + 36, i.shade)
        d.wheel(x, rr, rr, s / rr)
        if x < 0:
            d.bearing(x, rr, rr * 0.23)
    d.drive(span, r, 0.85)
    d.rect(-101, 105, 202, base - 105, i.frame)
    d.rect(-195, -166, 390, 332, i.shade)
    for sign in (-1, 1):
        d.poly(
            i.face,
            (-193, sign * 122),
            (-193, sign * 86),
            (23, sign * 10),
            (101, sign * 10),
            (193, sign * 49),
            (193, sign * 122),
        )
    for x0, x1, s, step, h in (
        (-span, 25, velocity / ratio, 139, 12),
        (25, span, velocity, 139 * ratio, 12 * v["d1"] / v["d0"]),
    ):
        d.bar(x0, 0, x1, 0, 2 * h, i.material)
        flow(d, x0, x1, s, step, h)
    d.arrow(240, -122, span - 65, -122)
    d.diameter(span, r, r, r + 76)


def cold_rolling(d, t, v):
    i = d.i
    r = limit(v["roll_d"] / 2, 100, 240)
    # Real strip thickness is invisible at this scale: draw it thicker and exaggerate the reduction
    # so the strip clearly leaves the rolls thinner than it came in.
    h = limit(v["h1"] * 3, 9, 19)
    h0 = limit(h * (1 + 3 * (v["h0"] / v["h1"] - 1)), h * 1.35, h * 2.6)
    run = t * limit(v["speed"] * 360, 50, 340)
    ratio = v["h0"] / v["h1"]
    base = 2 * r + 105
    d.fit(-840, -base - 94, 1680, 2 * base + 188)
    for sign in (-1, 1):
        d.beam(sign * (r + 63) - 36, -base, 72, 2 * base)
        d.beam(-r - 142, sign * base - 24, 2 * r + 284, 48)
        d.rect(-71, sign * (base - 58) - 34, 142, 68, i.shade)
    d.poly(
        i.material,
        (-790, -h0),
        (-r * 0.42, -h0),
        (0, -h),
        (790, -h),
        (790, h),
        (0, h),
        (-r * 0.42, h0),
        (-790, h0),
    )
    flow(d, -790, -r * 0.42, run / ratio, 127, h0)
    flow(d, 0, 790, run, 127 * ratio, h)
    for sign in (-1, 1):
        y = sign * (r + h)
        d.wheel(0, y, r, sign * run / r)
        d.bearing(0, y, r * 0.31)
        d.arrow(0, sign * (base + 72), 0, sign * (base + 27))
        for k in range(3):
            x = sign * (r + 194 + 110 * k)
            d.wheel(x, (h0 if sign < 0 else h) + 43, 43, run / (ratio if sign < 0 else 1) / 43)
        d.beam(sign * (r + 304) - 162, 90, 324, 32)
    d.arrow(358, -95, 715, -95)


SKETCHES = {
    fn.__name__: fn
    for fn in (
        conveyor,
        bucket_elevator,
        screw_conveyor,
        rotary_table,
        drum,
        hoist,
        travel,
        screw_jack,
        mixer,
        wire_drawing,
        cold_rolling,
    )
}


def _dimensions(key, v):
    def f(name):
        return f"{v[name]:.6g}".replace(".", ",")

    speed = f"V  {f('speed')} m/s" if "speed" in v else ""
    angle = f"α  {f('angle')}°" if "angle" in v else ""
    if key == "screw_conveyor":
        return [f"D  {f('diameter')} mm", f"S  {f('pitch')} mm", f"β  {f('angle')}°"]
    if key == "rotary_table":
        return [f"d₁  {f('table_d')} mm", f"n  {f('table_n')} 1/min"]
    if key == "drum":
        return [f"D  {f('drum_d')} mm", f"n  {f('drum_n')} 1/min", f"β  {f('support_angle')}°"]
    if key == "mixer":
        return [f"Da  {f('impeller_d')} mm", f"n  {f('mixer_n')} 1/min"]
    if key == "screw_jack":
        return [f"V  {f('speed')} m/min", f"s  {f('pitch')} mm", f"z  {f('starts')}"]
    if key == "wire_drawing":
        return [speed, f"Ø {f('d0')} → {f('d1')} mm"]
    if key == "cold_rolling":
        return [speed, f"h  {f('h0')} → {f('h1')} mm"]
    if key == "travel":
        return [speed, f"Dt  {f('wheel_d')} mm", angle]
    extra = {
        "conveyor": angle,
        "hoist": v.get("reeving"),
        "bucket_elevator": f"h  {v.get('height', 0):g} m".replace(".", ","),
    }
    return [speed, f"D  {f('drum_d')} mm", extra[key]]


def annotations(key, v):
    labels = _dimensions(key, v)
    if "force_label" in v:
        labels.append(v["force_label"])
    return labels


def paint(p, rect, key, t, appearance, values=None):
    v = values if values is not None else _defaults(key)
    ink = _ink(appearance)
    small = rect.height() < 120
    p.save()
    try:
        p.setClipRect(rect, Qt.IntersectClip)
        p.setRenderHint(QPainter.Antialiasing)
        area = QRectF(rect)
        if not small:
            font = QFont(p.font())
            font.setPixelSize(13)
            font.setWeight(QFont.DemiBold)
            p.setFont(font)
            p.setPen(ink.text)
            text = "      ".join(annotations(key, v))
            flags = Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap
            bounds = p.boundingRect(rect, flags, text)
            p.drawText(rect, flags, text)
            area.adjust(0, bounds.height() + 10, 0, 0)
        SKETCHES[key](Drawing(p, area, ink, small), t, v)
    finally:
        p.restore()
