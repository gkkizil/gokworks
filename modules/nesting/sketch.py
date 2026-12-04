"""Millimetre sketch primitives and exact DXF output for drawn parts."""

from dataclasses import dataclass, replace
from math import acos, atan2, cos, degrees, hypot, radians, sin, tan
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf

from shared.files import atomic_write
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


def endpoints(entity):
    return () if isinstance(entity, Circle) else (entity.start, entity.end)


def arc_midpoint(arc):
    angle = radians(arc.angle + arc.sweep / 2)
    return arc.center[0] + arc.radius * cos(angle), arc.center[1] + arc.radius * sin(angle)


def line_projection(line, point, *, clamp=False):
    sx, sy = line.start
    dx, dy = line.end[0]-sx, line.end[1]-sy
    length_squared = dx*dx+dy*dy
    if length_squared <= EPS*EPS:
        return line.start
    t = ((point[0]-sx)*dx+(point[1]-sy)*dy)/length_squared
    if clamp:
        t = max(0.,min(1.,t))
    elif not 0. <= t <= 1.:
        return None
    return sx+t*dx, sy+t*dy


def on_curve(entity, point):
    """Check the angular span of an arc for a point on its supporting circle."""
    if not isinstance(entity, Arc):
        return True
    x,y = point
    angle = degrees(atan2(y-entity.center[1],x-entity.center[0]))
    direction = 1 if entity.sweep > 0 else -1
    offset = ((angle-entity.angle)*direction)%360
    return offset <= abs(entity.sweep)+1e-9 or offset >= 360-1e-9


def nearest_on_entity(entity, point):
    if isinstance(entity, Line):
        return line_projection(entity,point,clamp=True)
    cx,cy = entity.center
    dx,dy = point[0]-cx,point[1]-cy
    length = hypot(dx,dy)
    if length <= EPS:
        return entity.start if isinstance(entity,Arc) else (cx+entity.radius,cy)
    projected = cx+entity.radius*dx/length,cy+entity.radius*dy/length
    return projected if on_curve(entity,projected) else min(endpoints(entity),key=lambda end:distance(end,point))


def grip_points(entity):
    if isinstance(entity, Circle):
        x, y = entity.center
        return (('center', entity.center), ('radius', (x + entity.radius, y)))
    ends = (('start', entity.start), ('end', entity.end))
    if isinstance(entity, Arc):
        return (*ends, ('middle', arc_midpoint(entity)), ('center', entity.center))
    return ends


def distance_to_entity(entity, point):
    """Distance to the visible stroke, including the finite ends of an arc or line."""
    return distance(point,nearest_on_entity(entity,point))


def translated(entity, dx, dy):
    def move(point):
        return point[0] + dx, point[1] + dy

    fields = {name: move(getattr(entity, name)) for name in ('start', 'end', 'center')
              if hasattr(entity, name)}
    return replace(entity, **fields)


def move_grip(entities, index, grip, target):
    """Move a handle. A shared endpoint stretches the elements attached to it."""
    entity = entities[index]
    origin = dict(grip_points(entity))[grip]
    if distance(origin, target) <= EPS:
        return entities
    updated = list(entities)
    if grip == 'center':
        updated[index] = translated(entity, target[0] - origin[0], target[1] - origin[1])
    elif grip == 'radius':
        radius = distance(entity.center, target)
        if radius <= EPS:
            raise ValueError('Dairenin radyüsü sıfırdan büyük olmalı.')
        updated[index] = replace(entity, radius=radius)
    elif grip == 'middle':
        updated[index] = arc_through(entity.start, target, entity.end)
    else:
        for i, segment in enumerate(entities):
            ends = endpoints(segment)
            if not ends:
                continue
            start, end = ends
            new_start = target if distance(start, origin) <= EPS else start
            new_end = target if distance(end, origin) <= EPS else end
            if (new_start, new_end) == (start, end):
                continue
            if distance(new_start, new_end) <= EPS:
                raise ValueError('Başlangıç ve bitiş üst üste gelemez.')
            if isinstance(segment, Arc):
                updated[i] = arc_through(new_start, arc_midpoint(segment), new_end)
            else:
                updated[i] = Line(new_start, new_end)
    return updated


def connected_contour(entities, seed):
    """Find all sketch segments joined to the clicked element at shared ends."""
    by_point = {}
    for index, entity in enumerate(entities):
        for point in endpoints(entity):
            by_point.setdefault(point, set()).add(index)
    found = {seed}
    pending = [seed]
    while pending:
        for point in endpoints(entities[pending.pop()]):
            neighbours = by_point.pop(point, set()) - found
            found.update(neighbours)
            pending.extend(neighbours)
    return found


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


def sketch_document(entities, annotations=()):
    """Cutting geometry on layer 0; dimensions and text (if any) on their own layers."""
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
    if annotations:
        from .sketch_annotation import write_annotations
        write_annotations(space,annotations)
    return document


def save_sketch_dxf(entities, path, *, overwrite=False, annotations=()):
    return atomic_write(path,sketch_document(entities,annotations).saveas,overwrite=overwrite)


def drawn_part(entities, code, material, thickness, quantity):
    document = sketch_document(entities)
    with TemporaryDirectory(prefix='gokworks-sketch-') as directory:
        path = Path(directory)/'Parca.dxf'
        document.saveas(path)
        parts = read_dxf(path,material=material,thickness=thickness,quantity=quantity)
    if len(parts)!=1:
        raise ValueError('Bir parça için tek dış kontur ve varsa onun içindeki delikleri çizin.')
    return replace(parts[0],code=code,source='Nesting çizim editörü')
