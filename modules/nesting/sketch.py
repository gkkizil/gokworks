"""Millimetre sketch primitives and exact DXF output for drawn parts."""

from dataclasses import dataclass, replace
from math import acos, atan2, cos, degrees, hypot, pi, radians, sin, tan
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf
from ezdxf.math import BSpline, global_bspline_interpolation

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


CURVE_SEGMENTS = 96


@dataclass(frozen=True)
class Curve:
    """Ellipse, elliptical arc or spline (LibreCAD ``ea``/``ae``/``ei``/``spl``/``sp``).

    ``definition`` holds points that any similarity transform maps exactly:
    ellipse ``(center, major end, minor end)`` with ``params`` (t0, t1), where
    p(t) = c + cos t·(M-c) + sin t·(N-c); spline its B-spline control points.
    ``points`` is the drawn polyline used for display, picking and snapping;
    the DXF gets the exact ELLIPSE or SPLINE.
    """
    kind: str
    definition: tuple
    params: tuple = ()
    points: tuple = ()

    @property
    def start(self):
        return self.points[0]

    @property
    def end(self):
        return self.points[-1]

    @property
    def closed(self):
        return distance(self.points[0], self.points[-1]) <= EPS


def ellipse(center, major, minor, params=(0., 2*pi)):
    """Ellipse through the end of its major half axis ``major`` and the point ``minor`` on its minor axis."""
    (cx, cy), (mx, my) = center, major
    ax, ay = mx-cx, my-cy
    size = hypot(ax, ay)
    if size <= EPS:
        raise ValueError('Elipsin ana ekseni sıfırdan büyük olmalı.')
    side = (-(minor[0]-cx)*ay+(minor[1]-cy)*ax)/size          # signed distance of ``minor`` from the axis
    if abs(side) <= EPS:
        raise ValueError('İkinci eksen için ana eksenin dışında bir nokta seçin.')
    side = abs(side)
    nx, ny = -ay/size*side, ax/size*side
    t0, t1 = params
    if abs(t1-t0) <= 1e-9:
        raise ValueError('Eliptik yayın başlangıç ve bitişi farklı olmalı.')
    return _ellipse_curve(((cx, cy), (mx, my), (cx+nx, cy+ny)), (t0, t1))


def _principal(definition, params):
    """The same ellipse on its perpendicular axes, the major one first (DXF needs ratio ≤ 1).

    Any pair of conjugate half axes A, B works for p(t) = c + cos t·A + sin t·B; an
    affine map (X/Y scale) keeps them conjugate but not perpendicular.
    """
    (cx, cy), (mx, my), (nx, ny) = definition
    ax, ay, bx, by = mx-cx, my-cy, nx-cx, ny-cy
    t0, t1 = params
    turn = atan2(2*(ax*bx+ay*by), ax*ax+ay*ay-bx*bx-by*by)/2
    if abs(turn) > 1e-12:
        c, s = cos(turn), sin(turn)
        ax, ay, bx, by = ax*c+bx*s, ay*c+by*s, -ax*s+bx*c, -ay*s+by*c
        t0, t1 = t0-turn, t1-turn
    if hypot(bx, by) > hypot(ax, ay)+EPS:
        ax, ay, bx, by = bx, by, -ax, -ay
        t0, t1 = t0-pi/2, t1-pi/2
    return ((cx, cy), (cx+ax, cy+ay), (cx+bx, cy+by)), (t0, t1)


def _ellipse_curve(definition, params):
    definition, params = _principal(definition, params)
    (cx, cy), (mx, my), (nx, ny) = definition
    t0, t1 = params
    count = max(8, int(CURVE_SEGMENTS*abs(t1-t0)/(2*pi)))
    points = tuple((cx+cos(t)*(mx-cx)+sin(t)*(nx-cx), cy+cos(t)*(my-cy)+sin(t)*(ny-cy))
                   for t in (t0+(t1-t0)*k/count for k in range(count+1)))
    if abs(abs(t1-t0)-2*pi) <= 1e-9:
        points = (*points[:-1], points[0])
    return Curve('ellipse', tuple(definition), (t0, t1), points)


def spline_through(fit_points, *, control=False):
    """Cubic B-spline through ``fit_points`` (LibreCAD ``stp``) or on control points (``spl``)."""
    points = [tuple(map(float, p)) for p in fit_points]
    if len(points) < (4 if control else 2) or any(distance(a, b) <= EPS for a, b in zip(points, points[1:])):
        raise ValueError('Spline için en az ' + ('dört' if control else 'iki') + ' farklı ardışık nokta gerekir.')
    if control:
        return _spline_curve(tuple(points))
    degree = min(3, len(points)-1)
    curve = global_bspline_interpolation(points, degree=degree)
    if degree < 3:
        curve = BSpline(curve.control_points, order=degree+1)
    return _spline_curve(tuple((p.x, p.y) for p in curve.control_points), degree)


def _spline_curve(control, degree=3):
    curve = BSpline(control, order=degree+1)
    points = tuple((p.x, p.y) for p in curve.approximate(CURVE_SEGMENTS))
    return Curve('spline', tuple(control), (degree,), points)


def mapped_curve(curve, function):
    """The curve with every definition point mapped by a similarity transform ``function``."""
    definition = tuple(function(point) for point in curve.definition)
    if curve.kind == 'ellipse':
        return _ellipse_curve(definition, curve.params)
    return _spline_curve(definition, curve.params[0])


def curve_lines(curve):
    """The drawn polyline of a curve as short lines (snaps, centroids, approximate intersections)."""
    return tuple(Line(a, b) for a, b in zip(curve.points, curve.points[1:]) if distance(a, b) > EPS)


def curve_param_range(curve):
    t0, t1 = curve.params
    return (t0, t1) if t0 <= t1 else (t1, t0)


def ellipse_param(curve, point):
    """Parameter t of ``point`` on the ellipse frame, normalised into its parameter range when possible."""
    (cx, cy), (mx, my), (nx, ny) = curve.definition
    ax, ay, bx, by = mx-cx, my-cy, nx-cx, ny-cy
    det = ax*by-ay*bx
    u = ((point[0]-cx)*by-(point[1]-cy)*bx)/det
    v = (ax*(point[1]-cy)-ay*(point[0]-cx))/det
    t = atan2(v, u)
    low, _high = curve_param_range(curve)
    return low+(t-low) % (2*pi)


def polyline_nearest(points, point):
    best = None
    for a, b in zip(points, points[1:]):
        foot = line_projection(Line(a, b), point, clamp=True)
        if best is None or distance(foot, point) < distance(best, point):
            best = foot
    return best


def endpoints(entity):
    if isinstance(entity, Circle) or (isinstance(entity, Curve) and entity.closed):
        return ()
    return entity.start, entity.end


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
    if isinstance(entity, Curve):
        return polyline_nearest(entity.points, point)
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
    if isinstance(entity, Curve):
        return ()                                       # edit curves with Dönüştür, not by grips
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

    if isinstance(entity, Curve):
        return mapped_curve(entity, move)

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
            if not ends or isinstance(segment, Curve):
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


def write_curve(space, curve):
    if curve.kind == 'spline':
        degree = curve.params[0]
        spline = space.add_spline(degree=degree)
        spline.apply_construction_tool(BSpline(curve.definition, order=degree+1))
        return
    (cx, cy), (mx, my), (nx, ny) = curve.definition
    ax, ay, bx, by = mx-cx, my-cy, nx-cx, ny-cy
    t0, t1 = curve.params
    if ax*by-ay*bx < 0:                                   # mirrored: DXF ellipses run counter-clockwise
        t0, t1 = -t1, -t0
    if t1 < t0:
        t0, t1 = t1, t0
    if t1-t0 >= 2*pi-1e-9:
        t0, t1 = 0., 2*pi
    space.add_ellipse((cx, cy), (ax, ay), hypot(bx, by)/hypot(ax, ay), t0, t1)


def pen_attributes(pen):
    """DXF attributes of a LibreCAD pen (layer, colour, line type, line weight); ByLayer values are left out."""
    if pen is None:
        return {}
    attributes = {'layer':pen.layer}
    if pen.color is not None:
        attributes['color'] = pen.color
    if pen.linetype is not None:
        attributes['linetype'] = 'Continuous' if pen.linetype=='CONTINUOUS' else pen.linetype
    if pen.width is not None:
        attributes['lineweight'] = round(pen.width*100)
    return attributes


def write_entity(space, entity, pen=None):
    """One exact LINE / CIRCLE / ARC / ELLIPSE / SPLINE in a modelspace or block (with its pen, if given)."""
    if isinstance(entity,Line):
        if distance(entity.start,entity.end)<=EPS:
            raise ValueError('Çizgi iki farklı noktadan oluşmalı.')
        space.add_line(entity.start,entity.end)
    elif isinstance(entity,Circle):
        space.add_circle(entity.center,entity.radius)
    elif isinstance(entity,Curve):
        write_curve(space,entity)
    else:
        initial,final = entity.angle,(entity.angle+entity.sweep)%360
        if entity.sweep<0.:
            initial,final = final,initial
        space.add_arc(entity.center,entity.radius,initial,final)
    if pen is not None:
        written = space[-1]                     # each shape above is one DXF entity
        for key,value in pen_attributes(pen).items():
            written.dxf.set(key,value)


def sketch_document(entities, annotations=(), *, blocks=(), hidden_layers=(), locked_layers=(), pens=None, layers=()):
    """Cutting geometry on layer 0; dimensions and text (if any) on their own layers.

    ``blocks`` are stored as block definitions only; ``hidden_layers`` are written switched off,
    ``locked_layers`` locked. ``pens`` (aligned with ``entities``) put each entity on its layer with its
    colour / line type / line weight; ``layers`` are the user layers as (name, ACI colour). Every layer
    holds cutting geometry for the Nesting reader, which tells annotations apart by entity type.
    """
    if not entities:
        raise ValueError('Önce bir çizim öğesi oluşturun.')
    document = ezdxf.new('R2018',setup=['linetypes'] if pens else False); document.units = ezdxf.units.MM
    for name,color in layers:
        document.layers.add(name,color=color)
    for pen in pens or ():
        if pen.layer not in document.layers:
            document.layers.add(pen.layer)
    space = document.modelspace()
    for i,entity in enumerate(entities):
        write_entity(space,entity,pens[i] if pens is not None and i<len(pens) else None)
    if annotations:
        from .sketch_annotation import write_annotations
        write_annotations(space,annotations)
    if blocks:
        from .sketch_blocks import write_blocks
        write_blocks(document,blocks,write_entity)
    for name in hidden_layers:
        if name in document.layers and name!='0':
            document.layers.get(name).off()
    for name in locked_layers:
        if name not in document.layers:
            document.layers.add(name)
        document.layers.get(name).lock()
    return document


def save_sketch_dxf(entities, path, *, overwrite=False, annotations=(), blocks=(), hidden_layers=(), locked_layers=(),
                    pens=None, layers=()):
    document = sketch_document(entities,annotations,blocks=blocks,hidden_layers=hidden_layers,locked_layers=locked_layers,
                               pens=pens,layers=layers)
    return atomic_write(path,document.saveas,overwrite=overwrite)


def drawn_part(entities, code, material, thickness, quantity):
    document = sketch_document(entities)
    with TemporaryDirectory(prefix='gokworks-sketch-') as directory:
        path = Path(directory)/'Parca.dxf'
        document.saveas(path)
        parts = read_dxf(path,material=material,thickness=thickness,quantity=quantity)
    if len(parts)!=1:
        raise ValueError('Bir parça için tek dış kontur ve varsa onun içindeki delikleri çizin.')
    return replace(parts[0],code=code,source='Nesting çizim editörü')
