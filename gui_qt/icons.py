"""Local Qt vector icons and stable Windows application identity."""

import os
from functools import lru_cache
from math import cos, radians, sin
from pathlib import Path
from .theme import ICON_NEUTRAL
from PySide6.QtCore import Qt, QRectF, QPointF, QSize
from PySide6.QtGui import QIcon, QImageReader, QPixmap, QPainter, QColor, QPen, QPainterPath
from PySide6.QtWidgets import QWidget

ASSETS = Path(__file__).resolve().parents[1] / 'assets'


def set_application_identity():
    if os.name == 'nt':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('GOKWORKS.Desktop')


def _dashed(painter, x1, y1, x2, y2):
    """A removed or added piece of a sketch icon."""
    painter.save()
    pen = painter.pen()
    pen.setStyle(Qt.DashLine)
    pen.setWidthF(pen.widthF()*.7)
    painter.setPen(pen)
    painter.drawLine(QPointF(x1,y1),QPointF(x2,y2))
    painter.restore()


def _dimension_icon(painter, method):
    def arrow(x, y, dx, dy):
        painter.drawLine(QPointF(x,y),QPointF(x+5*dx-3*dy,y+5*dy+3*dx))
        painter.drawLine(QPointF(x,y),QPointF(x+5*dx+3*dy,y+5*dy-3*dx))
    if method in ('radius','diameter'):
        painter.drawEllipse(8,8,32,32)
        if method=='radius':
            painter.drawLine(24,24,35,13); arrow(35,13,-.7,.7)
        else:
            painter.drawLine(13,35,35,13); arrow(35,13,-.7,.7); arrow(13,35,.7,-.7)
        return
    if method=='angular':
        painter.drawLine(6,40,42,40); painter.drawLine(6,40,34,10)
        painter.drawArc(QRectF(-18,16,48,48),0,47*16)
        arrow(30,40,0,-1)
        return
    if method=='vertical':
        painter.drawLine(34,8,34,40); painter.drawLine(10,8,38,8); painter.drawLine(10,40,38,40)
        arrow(34,8,0,1); arrow(34,40,0,-1)
    elif method=='aligned':
        painter.drawLine(8,30,30,8); painter.drawLine(14,40,40,14)
        arrow(8,30,.7,-.7); arrow(30,8,-.7,.7)
    else:
        painter.drawLine(8,14,40,14); painter.drawLine(8,10,8,38); painter.drawLine(40,10,40,38)
        arrow(8,14,1,0); arrow(40,14,-1,0)


def _info_icon(painter, method, markers):
    if method=='distance':
        _dashed(painter,8,36,40,12)
        markers((8,36),(40,12))
    elif method=='point_entity':
        painter.drawLine(6,40,42,40)
        _dashed(painter,24,12,24,40)
        markers((24,12))
    elif method=='length':
        painter.drawLine(8,34,40,34)
        painter.drawLine(8,28,8,40); painter.drawLine(40,28,40,40)
        painter.drawLine(12,18,36,18)
    elif method=='angle':
        painter.drawLine(8,40,42,40); painter.drawLine(8,40,34,10)
        painter.drawArc(QRectF(-8,24,32,32),0,49*16)
    else:
        painter.drawPolygon([QPointF(8,38),QPointF(18,10),QPointF(40,16),QPointF(36,40)])
        markers((8,38),(18,10),(40,16),(36,40))


def _hexagon():
    from math import cos, radians, sin
    return [QPointF(24+18*cos(radians(60*k)),24+18*sin(radians(60*k))) for k in range(6)]


def _transform_icon(painter, method, markers):
    if method=='move':
        _dashed(painter,6,30,20,30); _dashed(painter,6,30,6,16)
        painter.drawRect(22,8,18,18)
        painter.drawLine(10,38,24,24)
        painter.drawPolyline([QPointF(17,24),QPointF(24,24),QPointF(24,31)])
    elif method=='rotate_two':
        painter.drawEllipse(QRectF(6,34,6,6)); painter.drawEllipse(QRectF(34,34,6,6))
        painter.drawArc(QRectF(9,9,30,52),0,180*16)
        painter.drawPolyline([QPointF(5,30),QPointF(9,36),QPointF(14,30)])
    elif method=='move_rotate':
        _dashed(painter,6,40,6,24); _dashed(painter,6,40,22,40)
        painter.drawPolygon([QPointF(30,6),QPointF(42,18),QPointF(30,30),QPointF(18,18)])
        painter.drawLine(12,34,22,24)
        painter.drawPolyline([QPointF(15,24),QPointF(22,24),QPointF(22,31)])
    elif method=='rotate':
        painter.drawLine(10,38,40,38)
        painter.drawLine(10,38,31,17)
        painter.drawArc(QRectF(-6,22,32,32),0,45*16)
        markers((10,38))
    elif method=='scale':
        _dashed(painter,8,40,8,26); _dashed(painter,8,26,22,26); _dashed(painter,22,26,22,40)
        painter.drawRect(8,8,32,32)
        markers((8,40))
    elif method=='mirror':
        _dashed(painter,24,4,24,44)
        painter.drawPolygon([QPointF(20,10),QPointF(20,36),QPointF(6,36)])
        painter.drawPolygon([QPointF(28,10),QPointF(28,36),QPointF(42,36)])
    else:
        painter.drawPolyline([QPointF(6,36),QPointF(6,12),QPointF(20,12)])
        painter.drawPolyline([QPointF(6,36),QPointF(42,36),QPointF(42,12),QPointF(32,12)])
        _dashed(painter,20,12,32,12)
        painter.drawPolyline([QPointF(35,8),QPointF(40,12),QPointF(35,16)])


def _draft_method_icon(painter, name):
    tool,_,method = name.partition('_')

    def markers(*positions):
        painter.save()
        pen = painter.pen()
        pen.setWidthF(6.5)
        painter.setPen(pen)
        for x,y in positions:
            painter.drawPoint(x,y)
        painter.restore()

    if name=='polygon_star':
        points = [QPointF(24+19*cos(radians(90+36*k))*(1 if k%2==0 else .45),
                          24-19*sin(radians(90+36*k))*(1 if k%2==0 else .45)) for k in range(10)]
        painter.drawPolygon(points)
        return
    if name=='rectangle_one_point':
        painter.drawRect(8,12,32,24)
        markers((24,24))
        return
    if name=='line_point_to_line':
        painter.drawLine(4,40,44,40)
        painter.drawLine(14,8,28,40)
        markers((14,8))
        return
    if name=='line_freehand':
        path = QPainterPath(QPointF(5,34))
        path.cubicTo(QPointF(12,6),QPointF(22,44),QPointF(30,16))
        path.cubicTo(QPointF(34,6),QPointF(40,22),QPointF(44,12))
        painter.drawPath(path)
        return
    if name in ('curve_parabola4','curve_parabola_focus'):
        path = QPainterPath(QPointF(6,8))
        path.quadTo(QPointF(24,58),QPointF(42,8))
        painter.drawPath(path)
        if name=='curve_parabola_focus':
            painter.drawLine(4,44,44,44)
            markers((24,22))
        else:
            markers((8,13),(16,26),(32,26),(40,13))
        return
    if name=='point_line_points':
        painter.drawLine(6,34,42,14)
        markers((6,34),(18,27),(30,21),(42,14))
        return
    if name=='point_cross':
        painter.drawEllipse(12,12,24,24)
        painter.drawLine(4,24,44,24)
        painter.drawLine(24,4,24,44)
        return
    if name=='divide_break':
        painter.drawLine(4,24,18,24)
        painter.drawLine(30,24,44,24)
        painter.drawLine(18,10,18,38)
        painter.drawLine(30,10,30,38)
        return
    if name=='divide_slice':
        painter.drawLine(4,30,44,30)
        for x in (4,17,30,44):
            painter.drawLine(x,22,x,38)
        return
    if name=='divide_slice_circle':
        painter.drawEllipse(10,10,28,28)
        for x1,y1,x2,y2 in ((24,4,24,16),(24,32,24,44),(4,24,16,24),(32,24,44,24)):
            painter.drawLine(x1,y1,x2,y2)
        return
    if name=='transform_duplicate':
        painter.drawRect(6,16,22,22)
        painter.drawRect(18,6,22,22)
        return
    if name=='text_explode':
        font = painter.font()
        font.setPixelSize(20)
        painter.setFont(font)
        painter.drawText(QRectF(2,10,22,26),Qt.AlignCenter,'A')
        painter.drawText(QRectF(24,10,22,26),Qt.AlignCenter,'B')
        return
    if name=='trim_join':
        painter.drawLine(6,36,24,36)
        painter.drawLine(36,6,36,24)
        painter.setPen(QPen(painter.pen().color(),3,Qt.DashLine))
        painter.drawLine(24,36,36,36)
        painter.drawLine(36,24,36,36)
        return
    if tool=='circle':
        if method=='two_points_radius':
            painter.drawEllipse(9,13,30,30)
            painter.drawLine(24,28,39,28)
            markers((9,28),(39,28),(24,28))
            return
        if method=='tangent_two_points':
            painter.drawEllipse(9,5,30,30)
            painter.drawLine(4,35,44,35)
            markers((24,35),(10,16),(38,16))
            return
        if method=='tangent_two_point':
            painter.drawEllipse(12,12,24,24)
            painter.drawLine(4,36,44,36); painter.drawLine(36,4,36,44)
            markers((24,36),(36,24),(16,15))
            return
        if method=='tangent_three':
            painter.drawEllipse(12,14,22,22)
            painter.drawLine(4,36,44,36); painter.drawLine(12,4,12,44); painter.drawLine(20,6,44,30)
            markers((23,36),(12,25),(31,17))
            return
        if method=='by_arc':
            _dashed(painter,24,7,41,24)
            painter.drawArc(7,7,34,34,90*16,270*16)
            markers((24,7),(41,24))
            return
        if method=='tangent':
            painter.drawEllipse(11,5,32,32)
            painter.drawLine(11,5,11,43)
            painter.drawLine(5,37,43,37)
            markers((11,21),(27,37))
            return
        painter.drawEllipse(7,7,34,34)
        if method=='center_point':
            painter.drawLine(24,24,41,24)
            markers((24,24),(41,24))
        elif method=='center_diameter':
            painter.drawLine(7,24,41,24)
            for x,dx in ((7,1),(41,-1)):
                painter.drawPolyline([QPointF(x+6*dx,20),QPointF(x,24),QPointF(x+6*dx,28)])
        elif method=='fixed_radius':
            painter.drawLine(24,24,32,9)
            painter.drawLine(28,8,36,12)
            markers((24,24))
        elif method=='diameter_points':
            painter.drawLine(12,36,36,12)
            markers((12,36),(36,12))
        else:
            markers((24,7),(39,32),(9,32))
    elif tool=='arc':
        if method=='through_points':
            painter.drawArc(6,10,36,34,0,180*16)
            markers((6,27),(24,10),(42,27))
        elif method=='tangential':
            painter.drawLine(4,40,24,40)
            painter.drawArc(QRectF(8,8,32,32),270*16,180*16)
            markers((24,40),(24,8))
        else:
            painter.drawArc(6,8,36,36,0,90*16)
            painter.drawPolyline([QPointF(24,8),QPointF(24,26),QPointF(42,26)])
            markers((24,26))
            if method=='center_cw':
                painter.drawPolyline([QPointF(38,20),QPointF(42,26),QPointF(45,20)])
            else:
                painter.drawPolyline([QPointF(31,5),QPointF(24,8),QPointF(30,13)])
    elif tool=='curve':
        if method=='ellipse_axes':
            painter.drawEllipse(QRectF(4,12,40,24))
            painter.drawLine(24,24,44,24); painter.drawLine(24,24,24,12)
            markers((24,24),(44,24),(24,12))
        elif method=='ellipse_arc':
            painter.drawArc(QRectF(4,12,40,24),0,200*16)
            _dashed(painter,24,24,44,24)
            markers((44,24),(5,28))
        elif method=='ellipse_foci':
            painter.drawEllipse(QRectF(4,12,40,24))
            markers((14,24),(34,24),(24,12))
        elif method=='ellipse_center3':
            painter.drawEllipse(QRectF(4,12,40,24))
            markers((24,24),(4,24),(24,36),(40,17))
        elif method=='ellipse_points4':
            painter.drawEllipse(QRectF(4,12,40,24))
            markers((4,24),(44,24),(24,12),(24,36))
        elif method=='ellipse_lines':
            painter.drawPolygon([QPointF(2,40),QPointF(46,40),QPointF(38,6),QPointF(8,10)])
            painter.drawEllipse(QRectF(7,12,34,27))
        elif method=='ellipse_box':
            _dashed(painter,4,12,44,12); _dashed(painter,44,12,44,36)
            _dashed(painter,44,36,4,36); _dashed(painter,4,36,4,12)
            painter.drawEllipse(QRectF(4,12,40,24))
            markers((4,36),(44,12))
        else:
            path = QPainterPath(QPointF(5,36))
            path.cubicTo(QPointF(14,4),QPointF(30,44),QPointF(43,12))
            painter.drawPath(path)
            if method=='spline_control':
                for a,b in (((5,36),(14,4)),((14,4),(30,44)),((30,44),(43,12))):
                    _dashed(painter,*a,*b)
                markers((5,36),(14,4),(30,44),(43,12))
            else:
                markers((5,36),(19,24),(30,27),(43,12))
    elif tool=='rectangle':
        if method=='corners':
            painter.drawRect(7,11,34,26)
            markers((7,37),(41,11))
        else:
            painter.drawPolygon([QPointF(5,27),QPointF(31,7),QPointF(43,22),QPointF(17,42)])
            markers((5,27),(31,7),(43,22))
    elif tool=='trim':
        if method=='single':
            painter.drawLine(30,5,30,43)
            painter.drawLine(6,24,30,24)
            _dashed(painter,30,24,43,24)
            markers((14,24))
        else:
            painter.drawPolyline([QPointF(8,12),QPointF(32,12),QPointF(32,40)])
            _dashed(painter,32,12,43,12)
            _dashed(painter,32,12,32,4)
            markers((14,12),(32,33))
    elif tool=='extend':
        if method=='boundary':
            painter.drawLine(40,5,40,43)
            painter.drawLine(6,24,24,24)
            _dashed(painter,24,24,38,24)
            markers((20,24))
        elif method=='amount':
            painter.drawLine(6,28,26,28)
            _dashed(painter,26,28,42,28)
            painter.drawLine(26,14,42,14)
            for x,dx in ((26,1),(42,-1)):
                painter.drawPolyline([QPointF(x+5*dx,10),QPointF(x,14),QPointF(x+5*dx,18)])
        else:
            painter.drawLine(6,30,42,30)
            painter.drawLine(6,10,42,10)
            for x,dx in ((6,1),(42,-1)):
                painter.drawPolyline([QPointF(x+5*dx,6),QPointF(x,10),QPointF(x+5*dx,14)])
                painter.drawLine(x,16,x,26)
    elif tool=='line':
        if method=='chain':
            painter.drawPolyline([QPointF(6,38),QPointF(20,12),QPointF(42,30)])
            markers((6,38),(20,12),(42,30))
        elif method=='angle':
            painter.drawLine(6,40,40,12); painter.drawLine(6,40,42,40)
            painter.drawArc(QRectF(-10,24,32,32),0,40*16)
        elif method=='horizontal':
            painter.drawLine(6,24,42,24); markers((6,24))
        elif method=='vertical':
            painter.drawLine(24,6,24,42); markers((24,42))
        elif method=='orthogonal':
            painter.drawLine(6,40,42,40); painter.drawLine(24,40,24,8)
            painter.drawPolyline([QPointF(24,32),QPointF(32,32),QPointF(32,40)])
        elif method=='construction':
            _dashed(painter,2,44,46,4)
            markers((16,31),(32,17))
        elif method=='relative':
            painter.drawLine(4,40,44,28); painter.drawLine(22,35,30,8)
            painter.drawArc(QRectF(12,25,20,20),16*20,16*50)
        elif method=='bisector':
            painter.drawLine(6,40,42,40); painter.drawLine(6,40,30,8)
            _dashed(painter,6,40,42,22)
        elif method=='polyline':
            painter.drawPolyline([QPointF(6,40),QPointF(6,18),QPointF(22,18)])
            painter.drawArc(QRectF(14,18,16,16),90*16,-180*16)
            painter.drawLine(22,34,42,34)
            markers((6,40),(42,34))
        elif method=='orth_tangent':
            painter.drawLine(4,40,44,40); painter.drawEllipse(18,6,20,20)
            painter.drawLine(QPointF(38,16),QPointF(38,40))
            markers((38,16))
        elif method=='tangent_circles':
            painter.drawEllipse(4,24,16,16); painter.drawEllipse(24,8,20,20)
            painter.drawLine(QPointF(9,24.5),QPointF(31,8.5))
        else:
            painter.drawEllipse(22,16,22,22); painter.drawLine(4,8,33,16)
            markers((4,8))
    elif tool=='polygon':
        painter.drawPolygon(_hexagon())
        if method=='center_corner':
            painter.drawLine(24,24,42,24)
            markers((24,24),(42,24))
        elif method=='center_side':
            painter.drawLine(24,24,24,40)
            markers((24,24),(24,40))
        else:
            markers((15,40),(33,40))
    elif tool=='dimension':
        _dimension_icon(painter,method)
    elif tool=='text' and method=='hatch':
        painter.drawRect(6,6,36,36)
        for k in range(1,5):
            painter.drawLine(6,6+8*k,6+8*k,6)
            painter.drawLine(6+8*k,42,42,6+8*k)
    elif tool=='text':
        painter.drawLine(10,10,38,10); painter.drawLine(24,10,24,38)
        if method=='leader':
            painter.drawLine(6,42,20,28); painter.drawLine(20,28,30,28)
            painter.drawPolyline([QPointF(6,35),QPointF(6,42),QPointF(13,42)])
        if method=='erase':
            painter.drawLine(30,30,42,42); painter.drawLine(42,30,30,42)
    elif tool=='info':
        _info_icon(painter,method,markers)
    elif tool=='transform':
        _transform_icon(painter,method,markers)
    elif tool=='offset' and method=='chain':
        painter.drawPolyline([QPointF(6,40),QPointF(6,22),QPointF(24,22),QPointF(24,8),QPointF(42,8)])
        _dashed(painter,14,40,14,30); _dashed(painter,14,30,32,30); _dashed(painter,32,30,32,16)
        _dashed(painter,32,16,42,16)
    elif tool=='divide':
        if method=='node_delete':
            _dashed(painter,6,36,24,10); _dashed(painter,24,10,42,36)
            painter.drawLine(6,36,42,36)
            painter.drawLine(20,6,28,14); painter.drawLine(28,6,20,14)
            markers((6,36),(42,36))
        elif method=='node_between':
            painter.drawPolyline([QPointF(4,36),QPointF(12,36)])
            _dashed(painter,12,36,20,12); _dashed(painter,20,12,30,30); _dashed(painter,30,30,36,36)
            painter.drawLine(12,36,36,36); painter.drawLine(36,36,44,36)
            markers((12,36),(36,36))
        elif method=='segments':
            painter.drawLine(6,40,24,8); painter.drawLine(24,8,42,40)
            _dashed(painter,14,26,34,26)
            markers((24,8))
        else:
            painter.drawLine(6,30,20,30); painter.drawLine(28,30,42,30)
            markers((24,30))
            painter.drawLine(24,10,24,22)
    elif tool=='offset':
        painter.drawLine(6,34,42,14)
        _dashed(painter,6,24,30,11)
        if method=='side':
            painter.drawPolyline([QPointF(24,31),QPointF(20,24),QPointF(28,22)])
        else:
            markers((36,9))
    elif tool=='fillet' and method=='bevel':
        painter.drawPolyline([QPointF(9,7),QPointF(9,26),QPointF(20,37),QPointF(42,37)])
        markers((9,12),(36,37))
    else:
        path = QPainterPath(QPointF(9,7))
        path.lineTo(9,23)
        path.arcTo(QRectF(9,9,28,28),180,90)
        path.lineTo(42,37)
        painter.drawPath(path)
        if method=='two_lines':
            markers((9,12),(36,37))
        else:
            painter.drawLine(9,37,20,26)
            markers((9,37))


@lru_cache(maxsize=128)
def icon(name, color=ICON_NEUTRAL):
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    if name in ('pdf', 'dxf_dwg', 'automatic_drawing'):
        painter.drawRoundedRect(QRectF(11, 5, 27, 36), 3, 3)
        for y in (18, 25, 32):
            painter.drawLine(17, y, 31, y)
    elif name == 'cad_converter':
        painter.drawPolygon([QPointF(10, 14), QPointF(24, 6), QPointF(38, 14), QPointF(24, 22)])
        painter.drawLine(10, 14, 10, 32); painter.drawLine(10, 32, 24, 41)
        painter.drawLine(24, 22, 24, 41); painter.drawLine(24, 41, 38, 32)
        painter.drawLine(38, 14, 38, 32)
    elif name in ('bom', 'naming'):
        painter.drawRect(5, 6, 13, 11)
        painter.drawLine(12, 17, 12, 37)
        for y in (23, 36):
            painter.drawLine(12, y, 27, y)
            painter.drawRoundedRect(QRectF(27, y - 5, 15, 10), 2, 2)
    elif name in ('bolt', 'bolt_torque'):
        path = QPainterPath()
        for i, (x, y) in enumerate(((11, 7), (31, 7), (37, 13), (31, 20), (11, 20), (5, 13))):
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawRect(16, 20, 10, 21)
        for y in (25, 30, 35):
            painter.drawLine(16, y, 26, y - 3)
    elif name == 'smart_splitting':
        painter.drawEllipse(5,5,38,38)
        painter.drawLine(24,5,24,43); painter.drawLine(5,24,43,24)
        painter.drawEllipse(18,18,12,12)
    elif name == 'nesting':
        painter.drawRect(5, 6, 38, 35)
        painter.drawRect(10, 11, 14, 12)
        painter.drawRect(28, 11, 10, 24)
        painter.drawRect(10, 27, 14, 8)
    elif name == 'profile_cutting':
        for y in (10, 24, 38):
            painter.drawRect(5, y-4, 38, 8)
        for x in (18, 31): painter.drawLine(x, 6, x, 14)
        painter.drawLine(26, 20, 26, 28)
        painter.drawLine(14, 34, 14, 42)
    elif name == 'shaft_generator':
        painter.drawPolyline([QPointF(5,18),QPointF(14,18),QPointF(14,11),QPointF(31,11),
                              QPointF(31,16),QPointF(42,16),QPointF(42,32),QPointF(31,32),
                              QPointF(31,37),QPointF(14,37),QPointF(14,30),QPointF(5,30),QPointF(5,18)])
        painter.drawLine(3,24,45,24)
    elif name == 'hydraulic_unit':
        painter.drawRect(QRectF(5, 18, 26, 12))                       # cylinder barrel
        painter.drawLine(QPointF(31, 24), QPointF(44, 24))             # rod
        painter.drawLine(QPointF(14, 18), QPointF(14, 30))             # piston
        painter.drawLine(QPointF(9, 18), QPointF(9, 10)); painter.drawLine(QPointF(9, 10), QPointF(26, 10))
        painter.drawLine(QPointF(26, 10), QPointF(26, 18))             # supply / return lines
    elif name == 'press_brake':
        painter.drawLine(8, 5, 40, 5)
        painter.drawPolygon([QPointF(16, 8), QPointF(32, 8), QPointF(24, 23)])
        painter.drawPolyline([QPointF(7, 26), QPointF(24, 35), QPointF(41, 26)])
        painter.drawPolyline([QPointF(7, 39), QPointF(17, 39), QPointF(24, 46), QPointF(31, 39), QPointF(41, 39)])
    elif name == 'sheet_unfolding':
        painter.drawPolygon([QPointF(8, 34), QPointF(18, 12), QPointF(30, 12), QPointF(40, 34)])
        painter.drawLine(QPointF(18, 12), QPointF(14, 34)); painter.drawLine(QPointF(30, 12), QPointF(34, 34))
        painter.drawLine(QPointF(24, 12), QPointF(24, 34))
    elif name == 'belt_drive':
        painter.drawEllipse(QPointF(14, 26), 8, 8)
        painter.drawEllipse(QPointF(34, 22), 11, 11)
        painter.drawLine(QPointF(13, 18), QPointF(32, 11.2))
        painter.drawLine(QPointF(15, 34), QPointF(36, 32.8))
    elif name == 'power_drive':
        painter.drawRect(QRectF(4, 16, 18, 14))                          # motor
        painter.drawLine(QPointF(9, 16), QPointF(9, 30)); painter.drawLine(QPointF(14, 16), QPointF(14, 30))
        painter.drawRect(QRectF(22, 13, 10, 20))                         # reducer
        painter.drawLine(QPointF(32, 23), QPointF(38, 23))               # output shaft
        painter.drawEllipse(QPointF(41, 23), 4, 4)
        painter.drawLine(QPointF(4, 38), QPointF(44, 38))
    elif name == 'dfm_analyzer':
        painter.drawRect(6, 8, 30, 26)
        painter.drawEllipse(QPointF(16, 21), 4, 4)
        painter.drawEllipse(QPointF(35, 33), 8, 8)
        painter.drawLine(41, 39, 45, 43)
    elif name == 'weight':
        painter.drawRect(8, 15, 31, 26)
        painter.drawArc(16, 4, 15, 20, 0, 180 * 16)
        painter.drawLine(24, 23, 24, 33)
    elif name == 'tolerance_stack':
        for y in (11,24,37):
            painter.drawLine(7,y,41,y)
            painter.drawLine(10,y-4,10,y+4)
            painter.drawLine(37,y-4,37,y+4)
        painter.drawLine(13,8,18,11)
        painter.drawLine(18,11,13,14)
        painter.drawLine(35,21,30,24)
        painter.drawLine(30,24,35,27)
    elif name == 'iso_fits':
        painter.drawEllipse(6, 6, 35, 35)
        painter.drawEllipse(14, 14, 19, 19)
        painter.drawLine(3, 24, 44, 24)
    elif name == 'geometric_tolerances':
        painter.drawRect(6, 13, 36, 22)
        painter.drawLine(20, 13, 20, 35)
        painter.drawEllipse(10, 20, 7, 7)
        painter.drawLine(27, 19, 35, 29)
    elif name == 'search':
        painter.drawEllipse(8,7,24,24); painter.drawLine(29,28,41,41)
    elif name == 'copy':
        painter.drawRect(16,15,22,27);painter.drawLine(10,33,7,33);painter.drawLine(7,33,7,6);painter.drawLine(7,6,29,6)
    elif name == 'play':
        painter.drawPolygon([QPointF(16,8),QPointF(39,24),QPointF(16,40)])
    elif name == 'stop':
        painter.drawRect(11,11,26,26)
    elif name == 'folder':
        painter.drawPolyline([QPointF(5,38),QPointF(5,12),QPointF(19,12),QPointF(23,17),QPointF(42,17),QPointF(42,38),QPointF(5,38)])
    elif name == 'export':
        painter.drawPolyline([QPointF(8,29),QPointF(8,41),QPointF(40,41),QPointF(40,29)])
        painter.drawLine(24,6,24,30);painter.drawLine(24,6,16,14);painter.drawLine(24,6,32,14)
    elif name == 'info':
        painter.drawEllipse(5,5,38,38);painter.drawLine(24,22,24,34);painter.drawPoint(24,13)
    elif name == 'inspector':
        painter.drawRect(5,7,38,34);painter.drawLine(29,7,29,41)
        painter.drawLine(34,16,39,16);painter.drawLine(34,23,39,23)
    elif name == 'sketch':
        painter.drawPolyline([QPointF(29,7), QPointF(8,7), QPointF(8,39), QPointF(39,39), QPointF(39,25)])
        painter.drawPolygon([QPointF(18,30), QPointF(21,21), QPointF(37,5), QPointF(43,11),
                             QPointF(27,27)])
    elif name == 'sketch_line':
        painter.drawLine(8,39,40,9)
        for x,y in ((8,39),(40,9)):
            painter.drawRect(x-2,y-2,4,4)
    elif name == 'sketch_circle':
        painter.drawEllipse(6,6,36,36)
        painter.drawLine(20,24,28,24)
        painter.drawLine(24,20,24,28)
    elif name == 'sketch_arc':
        painter.drawArc(6,7,36,42,0,180*16)
        for x,y in ((6,28),(24,7),(42,28)):
            painter.drawRect(x-2,y-2,4,4)
    elif name == 'sketch_rectangle':
        painter.drawRect(6,11,36,26)
        painter.drawRect(4,9,4,4)
        painter.drawRect(40,35,4,4)
    elif name == 'sketch_fillet':
        path = QPainterPath(QPointF(9,8))
        path.lineTo(9,23)
        path.arcTo(QRectF(9,9,28,28),180,90)
        path.lineTo(41,37)
        painter.drawPath(path)
        painter.drawLine(11,34,20,25)
    elif name == 'sketch_trim':
        painter.drawLine(30,5,30,43)
        painter.drawLine(6,24,30,24)
        _dashed(painter,30,24,43,24)
        painter.drawLine(36,30,42,36)
        painter.drawLine(42,30,36,36)
    elif name == 'sketch_extend':
        painter.drawLine(40,5,40,43)
        painter.drawLine(6,24,22,24)
        _dashed(painter,22,24,38,24)
        painter.drawPolyline([QPointF(32,19),QPointF(38,24),QPointF(32,29)])
    elif name == 'sketch_dimension':
        _dimension_icon(painter,'horizontal')
        painter.drawLine(16,26,32,26)
    elif name == 'sketch_text':
        painter.drawLine(10,10,38,10); painter.drawLine(24,10,24,38); painter.drawLine(18,38,30,38)
    elif name == 'sketch_polygon':
        painter.drawPolygon(_hexagon())
        painter.drawPoint(24,24)
    elif name == 'sketch_transform':
        _dashed(painter,6,20,22,20); _dashed(painter,6,20,6,40); _dashed(painter,6,40,22,40); _dashed(painter,22,20,22,40)
        painter.drawRect(26,8,16,16)
        painter.drawLine(14,30,32,16)
        painter.drawPolyline([QPointF(25,16),QPointF(32,16),QPointF(32,23)])
    elif name == 'sketch_offset':
        painter.drawArc(QRectF(8,8,40,40),90*16,90*16)
        _dashed(painter,6,42,6,28)
        painter.drawArc(QRectF(18,18,22,22),90*16,90*16)
        painter.drawLine(28,18,42,18)
        painter.drawLine(28,8,42,8)
    elif name == 'sketch_layers':
        painter.drawPolygon([QPointF(24,8),QPointF(42,17),QPointF(24,26),QPointF(6,17)])
        painter.drawPolyline([QPointF(6,25),QPointF(24,34),QPointF(42,25)])
        painter.drawPolyline([QPointF(6,33),QPointF(24,42),QPointF(42,33)])
    elif name == 'sketch_block':
        painter.drawRect(6,14,22,22)
        painter.drawEllipse(QRectF(20,6,22,22))
        painter.drawPoint(6,36)
    elif name == 'sketch_curve':
        painter.drawEllipse(QRectF(4,14,26,18))
        path = QPainterPath(QPointF(18,40))
        path.cubicTo(QPointF(26,22),QPointF(38,44),QPointF(44,8))
        painter.drawPath(path)
    elif name == 'sketch_point':
        painter.drawLine(14,24,34,24); painter.drawLine(24,14,24,34)
        painter.drawEllipse(QRectF(20,20,8,8))
    elif name == 'sketch_info':
        painter.drawEllipse(8,8,32,32)
        painter.drawLine(24,21,24,33)
        painter.drawPoint(24,15)
    elif name == 'sketch_divide':
        painter.drawLine(6,30,20,30)
        painter.drawLine(28,30,42,30)
        painter.drawLine(24,10,24,22)
        painter.drawPolyline([QPointF(20,18),QPointF(24,22),QPointF(28,18)])
        for x in (6,42):
            painter.drawRect(x-2,28,4,4)
    elif name.startswith('sketch_method_'):
        _draft_method_icon(painter,name.removeprefix('sketch_method_'))
    elif name == 'sketch_close':
        painter.drawPolyline([QPointF(12,27), QPointF(24,8), QPointF(40,37), QPointF(7,37)])
        painter.drawLine(7,37,12,27)
        painter.drawLine(12,27,5,29)
        painter.drawLine(12,27,14,34)
    elif name in ('sketch_undo','sketch_redo'):
        if name == 'sketch_redo':
            painter.translate(48,0)
            painter.scale(-1,1)
        path = QPainterPath(QPointF(7,18))
        path.lineTo(27,18)
        path.cubicTo(46,18,46,37,27,37)
        painter.drawPath(path)
        painter.drawPolyline([QPointF(16,9), QPointF(7,18), QPointF(16,27)])
    elif name == 'sketch_snap':
        painter.drawRect(18,18,12,12)
        painter.drawLine(24,5,24,13)
        painter.drawLine(24,35,24,43)
        painter.drawLine(5,24,13,24)
        painter.drawLine(35,24,43,24)
    elif name == 'sketch_snap_marker':
        painter.drawPolygon([QPointF(24,10),QPointF(38,24),QPointF(24,38),QPointF(10,24)])
        painter.drawLine(18,24,30,24)
        painter.drawLine(24,18,24,30)
    elif name == 'sketch_snap_distance':
        painter.drawRect(5,16,38,16)
        for x in (13,21,29,37):
            painter.drawLine(x,16,x,24)
    elif name in ('sketch_snap_distance_6','sketch_snap_distance_9','sketch_snap_distance_14'):
        radius = int(name.rsplit('_',1)[1])
        half_width = 2 + radius
        left, right = 24 - half_width, 24 + half_width
        painter.drawLine(left,24,right,24)
        for x in (left,right):
            painter.drawLine(x,16,x,32)
        painter.drawEllipse(QPointF(24,24),2,2)
    elif name.startswith('sketch_osnap_'):
        mode = name.removeprefix('sketch_osnap_')
        if mode == 'endpoint':
            painter.drawRect(11,11,26,26)
        elif mode == 'midpoint':
            painter.drawPolygon([QPointF(24,8),QPointF(41,38),QPointF(7,38)])
        elif mode == 'center':
            painter.drawEllipse(9,9,30,30)
        elif mode == 'centroid':
            painter.drawEllipse(9,9,30,30)
            painter.drawLine(19,24,29,24)
            painter.drawLine(24,19,24,29)
        elif mode == 'quadrant':
            painter.drawPolygon([QPointF(24,7),QPointF(41,24),QPointF(24,41),QPointF(7,24)])
        elif mode == 'intersection':
            painter.drawLine(10,10,38,38)
            painter.drawLine(10,38,38,10)
        elif mode == 'perpendicular':
            painter.drawPolyline([QPointF(10,8),QPointF(10,38),QPointF(40,38)])
            painter.drawRect(10,27,11,11)
        elif mode == 'tangent':
            painter.drawEllipse(13,14,24,24)
            painter.drawLine(8,14,42,14)
        elif mode == 'nearest':
            painter.drawPolyline([QPointF(9,12),QPointF(39,12),QPointF(9,36),QPointF(39,36),QPointF(9,12)])
        elif mode == 'grid':
            for k in (12,24,36):
                painter.drawLine(k,8,k,40)
                painter.drawLine(8,k,40,k)
        elif mode == 'distance':
            painter.drawLine(6,34,42,34)
            painter.drawLine(6,26,6,42)
            painter.drawLine(26,26,26,42)
            painter.drawLine(10,18,22,18)
    elif name == 'sketch_ortho':
        painter.drawPolyline([QPointF(10,7), QPointF(10,38), QPointF(41,38)])
        painter.drawRect(10,27,11,11)
    elif name == 'sketch_select':
        painter.drawPolygon([QPointF(10,6), QPointF(36,26), QPointF(23,28), QPointF(17,41)])
    elif name == 'sketch_delete':
        painter.drawPolyline([QPointF(13,14), QPointF(16,40), QPointF(32,40), QPointF(35,14)])
        painter.drawLine(8,14,40,14)
        painter.drawLine(19,8,29,8)
        painter.drawLine(21,21,21,34)
        painter.drawLine(27,21,27,34)
    elif name == 'sketch_fit':
        painter.drawRect(16,16,16,16)
        for x,y,dx,dy in ((6,6,1,1),(42,6,-1,1),(6,42,1,-1),(42,42,-1,-1)):
            painter.drawPolyline([QPointF(x+8*dx,y),QPointF(x,y),QPointF(x,y+8*dy)])
    else:
        painter.drawLine(8, 37, 8, 12)
        painter.drawLine(8, 37, 39, 37)
        painter.drawArc(8, 16, 22, 22, 0, 90 * 16)
    painter.end()
    return QIcon(pixmap)


@lru_cache(maxsize=12)
def _brand_logo(appearance, width):
    reader = QImageReader(str(ASSETS / f'GOK_logo_{appearance}_UI_1024.png'))
    size = reader.size()
    if not size.isEmpty():
        height = max(1, round(size.height() * width / size.width()))
        reader.setScaledSize(QSize(width, height))
    return QPixmap.fromImage(reader.read())


class BrandLogo(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.appearance = 'light'
        self.setFixedHeight(64)
        self.setMinimumWidth(120)

    def set_appearance(self, appearance):
        if appearance != self.appearance:
            self.appearance = appearance
            self.update()

    def paintEvent(self, event):
        width = min(self.width() - 18, 164)
        if width <= 0:
            return
        image = _brand_logo(self.appearance, max(1, round(width * self.devicePixelRatioF())))
        if image.isNull():
            return
        height = width * image.height() / image.width()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(QRectF(8, (self.height() - height) / 2, width, height), image, QRectF(image.rect()))
