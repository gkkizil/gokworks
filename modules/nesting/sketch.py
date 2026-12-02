"""Millimetre sketch primitives and exact DXF output for drawn parts."""

from dataclasses import dataclass, replace
from math import acos, atan2, degrees, hypot, sin, tan
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf

from modules.tolerance_stack.storage import atomic_write
from .dxf_import import read_dxf


Point = tuple[float, float]
EPS = 1e-7


def distance(a, b):
    return hypot(a[0]-b[0],a[1]-b[1])


@dataclass(frozen=True)
class Line:
    start: Point
    end: Point


@dataclass(frozen=True)
class Arc:
    start: Point
    end: Point
    center: Point
    radius: float
    angle: float
    sweep: float


@dataclass(frozen=True)
class Circle:
    center: Point
    radius: float


def arc_through(start, middle, end):
    x,y = start
    u,v = middle[0]-x,middle[1]-y
    w,z = end[0]-x,end[1]-y
    cross = u*z-v*w
    scale = max(hypot(u,v),hypot(w,z))
    if scale<=EPS or abs(cross)<=EPS*scale:
        raise ValueError('Yay için aynı doğru üzerinde olmayan üç nokta seçin.')
    center = (x+((u*u+v*v)*z-(w*w+z*z)*v)/(2*cross),
              y+(u*(w*w+z*z)-w*(u*u+v*v))/(2*cross))
    def angle(point):
        return degrees(atan2(point[1]-center[1],point[0]-center[0]))%360
    initial = angle(start)
    sweep = (angle(end)-initial)%360
    if (angle(middle)-initial)%360>sweep:
        sweep -= 360
    return Arc(start,end,center,distance(start,center),initial,sweep)


def rectangle(start, end):
    x,y = start; tx,ty = end
    if min(abs(tx-x),abs(ty-y))<=EPS:
        raise ValueError('Dikdörtgenin eni ve boyu pozitif olmalı.')
    boundary = (start,(tx,y),end,(x,ty),start)
    return [Line(a,b) for a,b in zip(boundary,boundary[1:])]


def fillet(entities, corner, radius):
    attached = [(i,line) for i,line in enumerate(entities) if isinstance(line,Line)
                and corner in (line.start,line.end)]
    if len(attached)!=2 or any(isinstance(entity,Arc) and corner in (entity.start,entity.end) for entity in entities):
        raise ValueError('Radyüs için iki çizginin ortak köşesini seçin.')
    (first,a),(second,b) = attached
    ends = (a.end if a.start==corner else a.start,b.end if b.start==corner else b.start)
    lengths = [distance(corner,point) for point in ends]
    if min(lengths)<=EPS or radius<=0.:
        raise ValueError('Köşe ve radyüs ölçüsü geçersiz.')
    u,v = (tuple((point[k]-corner[k])/length for k in range(2)) for point,length in zip(ends,lengths))
    theta = acos(max(-1.,min(1.,sum(x*y for x,y in zip(u,v)))))
    half = theta/2
    if sin(theta)<=EPS:
        raise ValueError('Düz veya üst üste binen çizgilere köşe radyüsü eklenemez.')
    setback = radius/tan(half)
    if setback>=min(lengths)-EPS:
        raise ValueError('Radyüs, seçilen köşenin çizgilerine sığmıyor.')
    tangent_a = tuple(corner[k]+setback*u[k] for k in range(2))
    tangent_b = tuple(corner[k]+setback*v[k] for k in range(2))
    bisector = (u[0]+v[0],u[1]+v[1])
    factor = (radius/sin(half)-radius)/hypot(*bisector)
    middle = tuple(corner[k]+factor*bisector[k] for k in range(2))
    result = list(entities)
    result[first] = Line(tangent_a,a.end) if a.start==corner else Line(a.start,tangent_a)
    result[second] = Line(tangent_b,b.end) if b.start==corner else Line(b.start,tangent_b)
    result.append(arc_through(tangent_a,middle,tangent_b))
    return result


def sketch_document(entities):
    if not entities:
        raise ValueError('Önce bir çizim öğesi oluşturun.')
    document = ezdxf.new('R2018'); document.units = ezdxf.units.MM
    space = document.modelspace()
    for entity in entities:
        if isinstance(entity,Line):
            if distance(entity.start,entity.end)<=EPS:
                raise ValueError('Çizgi iki farklı noktadan oluşmalı.')
            space.add_line(entity.start,entity.end)
        elif isinstance(entity,Circle):
            space.add_circle(entity.center,entity.radius)
        else:
            initial,final = entity.angle,(entity.angle+entity.sweep)%360
            if entity.sweep<0.:
                initial,final = final,initial
            space.add_arc(entity.center,entity.radius,initial,final)
    return document


def save_sketch_dxf(entities, path, *, overwrite=False):
    return atomic_write(path,sketch_document(entities).saveas,overwrite=overwrite)


def drawn_part(entities, code, material, thickness, quantity):
    document = sketch_document(entities)
    with TemporaryDirectory(prefix='gokworks-sketch-') as directory:
        path = Path(directory)/'Parca.dxf'
        document.saveas(path)
        parts = read_dxf(path,material=material,thickness=thickness,quantity=quantity)
    if len(parts)!=1:
        raise ValueError('Bir parça için tek dış kontur ve varsa onun içindeki delikleri çizin.')
    return replace(parts[0],code=code,source='Nesting çizim editörü')
