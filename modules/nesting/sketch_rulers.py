"""Screen-space coordinate rulers and drafting readouts for the sketch canvas."""

from math import ceil, floor, log10

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget


RULER_WIDTH = 51
RULER_HEIGHT = 23


def measurement(value, places=3):
    if abs(value)<.5*10**-places:
        value = 0.
    return f'{value:.{places}f}'.rstrip('0').rstrip('.').replace('.',',') if places else f'{value:.0f}'


def ruler_spacing(scale):
    target = 58/scale
    unit = 10**floor(log10(target))
    return next(factor*unit for factor in (1,2,5,10) if factor*unit>=target)


class CoordinateRuler(QWidget):
    def __init__(self, view, horizontal):
        super().__init__(view)
        self.view = view
        self.horizontal = horizontal
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAccessibleName('X koordinat cetveli (mm)' if horizontal else 'Y koordinat cetveli (mm)')

    def paintEvent(self,event):
        view = self.view
        colors = view.colors
        painter = QPainter(self)
        painter.fillRect(self.rect(),QColor(colors['panel']))
        small = painter.font()
        small.setPixelSize(12)
        painter.setFont(small)
        painter.setPen(QColor(colors['border_strong']))
        if self.horizontal:
            painter.drawLine(0,self.height()-1,self.width(),self.height()-1)
        else:
            painter.drawLine(self.width()-1,0,self.width()-1,self.height())

        scale = view.transform().m11()
        if scale<=0.:
            return
        step = ruler_spacing(scale)
        visible = view.mapToScene(view.viewport().rect()).boundingRect()
        start,end = (visible.left(),visible.right()) if self.horizontal else (-visible.bottom(),-visible.top())
        places = max(0,-floor(log10(step)))
        axis_color = QColor(colors['danger' if self.horizontal else 'success'])
        if self.horizontal:
            painter.setPen(axis_color)
            painter.drawText(QRect(0,0,RULER_WIDTH,self.height()),Qt.AlignCenter,'X / Y')
        for i in range(ceil(start/step),floor(end/step)+1):
            value = i*step
            painter.setPen(axis_color if i==0 else QColor(colors['muted']))
            if self.horizontal:
                x = view.viewport().x()+view.mapFromScene(QPointF(value,0.)).x()
                if x < RULER_WIDTH+13:
                    continue
                painter.drawLine(x,self.height()-7,x,self.height()-1)
                painter.setPen(axis_color if i==0 else QColor(colors['text']))
                painter.drawText(QRect(x-33,0,66,self.height()-6),Qt.AlignCenter,measurement(value,places))
            else:
                y = view.mapFromScene(QPointF(0.,-value)).y()
                painter.drawLine(self.width()-7,y,self.width()-1,y)
                painter.setPen(axis_color if i==0 else QColor(colors['text']))
                painter.drawText(QRect(0,y-8,self.width()-9,16),Qt.AlignRight|Qt.AlignVCenter,measurement(value,places))


def _datum(painter, point, colors):
    x,y = point.x(),point.y()
    for horizontal,key,axis in ((True,'danger','X'),(False,'success','Y')):
        color = QColor(colors[key])
        painter.setPen(QPen(color,1.5))
        painter.setBrush(color)
        if horizontal:
            painter.drawLine(x,y,x+24,y)
            painter.drawPolygon(QPolygonF([QPointF(x+24,y),QPointF(x+19,y-3),QPointF(x+19,y+3)]))
            painter.drawText(x+29,y+4,axis)
        else:
            painter.drawLine(x,y,x,y-24)
            painter.drawPolygon(QPolygonF([QPointF(x,y-24),QPointF(x-3,y-19),QPointF(x+3,y-19)]))
            painter.drawText(x-4,y-28,axis)


def draw_coordinates(view):
    painter = QPainter(view.viewport())
    painter.setRenderHint(QPainter.Antialiasing)
    font = painter.font()
    font.setPixelSize(11)
    painter.setFont(font)
    colors = view.colors
    frame = view.viewport().rect()
    origin = view.mapFromScene(QPointF())
    if frame.adjusted(6,32,-44,-17).contains(origin):
        _datum(painter,origin,colors)
        painter.setPen(QColor(colors['text']))
        painter.drawText(origin.x()+6,origin.y()+15,'0,0')
    else:
        _datum(painter,QPoint(14,frame.bottom()-14),colors)
    if view.readout is None:
        return
    cursor,lines = view.readout
    pos = view.mapFromScene(QPointF(cursor[0],-cursor[1]))
    if not frame.contains(pos):
        return
    metrics = painter.fontMetrics()
    width = max(map(metrics.horizontalAdvance,lines))+16
    height = len(lines)*16+10
    x = pos.x()+15 if pos.x()+15+width<=frame.right() else max(0,pos.x()-width-12)
    y = pos.y()+14 if pos.y()+14+height<=frame.bottom() else max(0,pos.y()-height-11)
    painter.setBrush(QColor(colors['panel']))
    painter.setPen(QPen(QColor(colors['border_strong']),1))
    painter.drawRoundedRect(QRectF(x,y,width,height),4,4)
    painter.setPen(QColor(colors['text']))
    for index,line in enumerate(lines):
        painter.drawText(x+8,y+16+16*index,line)
