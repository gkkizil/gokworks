"""Makine şemaları ve mühendislik tablolarında ortak gösterim."""
from math import cos, radians, sin

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF

from .theme import COLORS


def table_number(value):
    """Readable table value: whole numbers bare, otherwise fewer decimals as the value grows."""
    if isinstance(value, str):
        return value
    if value and (abs(value) < .0005 or abs(value) >= 1e10):
        return num(value)
    size = abs(value)
    if float(value).is_integer():
        return num(value, 0)
    text = num(value, 0 if size >= 1000 else 1 if size >= 100 else 2 if size >= 1 else 3)
    return text.rstrip('0').rstrip(',') if ',' in text else text


def num(value, digits=None):
    if isinstance(value, str):
        return value
    if value and (abs(value) < .0005 or abs(value) >= 1e10):
        return f'{value:.3e}'.replace('.', ',')
    if digits is None:
        digits = 3 if abs(value) < 1 else 2
    return f'{value:,.{digits}f}'.replace(',', ' ').replace('.', ',')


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
