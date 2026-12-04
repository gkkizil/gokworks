"""Object snaps for the finite curves supported by the Nesting sketch."""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from math import acos, atan2, cos, radians, sin, sqrt

from .sketch import (
    EPS, Arc, Curve, Line, Point, arc_midpoint, curve_lines, distance, endpoints, line_projection,
    nearest_on_entity, on_curve,
)


SNAP_MODES = {
    'endpoint': 'Uç nokta',
    'midpoint': 'Orta nokta',
    'center': 'Merkez',
    'centroid': 'Geometrik merkez',
    'quadrant': 'Çeyrek nokta',
    'intersection': 'Kesişim',
    'perpendicular': 'Dik',
    'tangent': 'Teğet',
    'nearest': 'En yakın',
    'grid': 'Izgara',                 # LibreCAD sg: nearest grid point when no object snap is near
    'distance': 'Mesafe',             # LibreCAD sd: a set distance from the nearer end along an entity
}
DEFAULT_SNAPS = ('endpoint','midpoint','center','quadrant','intersection')


@dataclass(frozen=True)
class SnapPoint:
    point: Point
    mode: str


def _push(points, mode, coordinates):
    points.extend(SnapPoint(point,mode) for point in coordinates)


def _static_points(entities, modes):
    points = []
    for entity in entities:
        if 'endpoint' in modes:
            _push(points,'endpoint',endpoints(entity))
        if isinstance(entity,Curve):
            if entity.kind=='ellipse':
                center,major,minor = entity.definition
                if 'center' in modes:
                    points.append(SnapPoint(center,'center'))
                if 'quadrant' in modes:
                    ends = (major,minor,(2*center[0]-major[0],2*center[1]-major[1]),
                            (2*center[0]-minor[0],2*center[1]-minor[1]))
                    _push(points,'quadrant',(p for p in ends if distance(nearest_on_entity(entity,p),p)<=1e-6))
            continue
        if isinstance(entity,Line):
            if 'midpoint' in modes:
                middle = tuple((a+b)/2 for a,b in zip(entity.start,entity.end))
                points.append(SnapPoint(middle,'midpoint'))
            continue
        if 'midpoint' in modes and isinstance(entity,Arc):
            points.append(SnapPoint(arc_midpoint(entity),'midpoint'))
        if 'center' in modes:
            points.append(SnapPoint(entity.center,'center'))
        if 'quadrant' in modes:
            x,y = entity.center
            r = entity.radius
            _push(points,'quadrant',(point for point in ((x+r,y),(x,y+r),(x-r,y),(x,y-r))
                                      if on_curve(entity,point)))
    return points


def _segment_intersection(first, second):
    x,y = first.start
    dx,dy = first.end[0]-x,first.end[1]-y
    sx,sy = second.end[0]-second.start[0],second.end[1]-second.start[1]
    determinant = dx*sy-dy*sx
    if abs(determinant) <= EPS*max(distance(*endpoints(first)),distance(*endpoints(second))):
        return ()
    a,b = second.start[0]-x,second.start[1]-y
    along_first = (a*sy-b*sx)/determinant
    along_second = (a*dy-b*dx)/determinant
    if 0. <= along_first <= 1. and 0. <= along_second <= 1.:
        return ((x+dx*along_first,y+dy*along_first),)
    return ()


def _segment_circle(segment, circle):
    length = distance(segment.start,segment.end)
    if length <= EPS:
        return ()
    x,y = segment.start
    dx,dy = (segment.end[0]-x)/length,(segment.end[1]-y)/length
    cx,cy = circle.center[0]-x,circle.center[1]-y
    along = cx*dx+cy*dy
    perpendicular = abs(cx*dy-cy*dx)
    if perpendicular > circle.radius+EPS:
        return ()
    offset = sqrt(max(0.,(circle.radius-perpendicular)*(circle.radius+perpendicular)))
    return tuple((x+dx*t,y+dy*t) for t in (along-offset,along+offset) if -EPS <= t <= length+EPS)


def _circle_intersections(first, second):
    origin = first.center
    dx,dy = second.center[0]-origin[0],second.center[1]-origin[1]
    separation = distance(origin,second.center)
    r1,r2 = first.radius,second.radius
    if separation <= EPS or separation > r1+r2+EPS or separation < abs(r1-r2)-EPS:
        return ()
    along = ((r1-r2)*(r1+r2)+separation**2)/(2*separation)
    height = sqrt(max(0.,(r1-along)*(r1+along)))
    ux,uy = dx/separation,dy/separation
    x,y = origin[0]+along*ux,origin[1]+along*uy
    return ((x-height*uy,y+height*ux),(x+height*uy,y-height*ux))


def intersections(first, second):
    if isinstance(first,Curve) or isinstance(second,Curve):
        firsts = curve_lines(first) if isinstance(first,Curve) else (first,)
        seconds = curve_lines(second) if isinstance(second,Curve) else (second,)
        return tuple(point for a in firsts for b in seconds for point in intersections(a,b))
    if isinstance(first,Line) and isinstance(second,Line):
        return _segment_intersection(first,second)
    if isinstance(first,Line):
        raw = _segment_circle(first,second)
    elif isinstance(second,Line):
        raw = _segment_circle(second,first)
    else:
        raw = _circle_intersections(first,second)
    return tuple(point for point in raw if on_curve(first,point) and on_curve(second,point))


def _relative_points(entities, modes, reference):
    points = []
    for entity in entities:
        if isinstance(entity,Curve):
            continue
        if isinstance(entity,Line):
            foot = line_projection(entity,reference) if 'perpendicular' in modes else None
            if foot is not None:
                points.append(SnapPoint(foot,'perpendicular'))
            continue
        x,y = entity.center
        dx,dy = reference[0]-x,reference[1]-y
        separation = distance(reference,entity.center)
        if separation <= EPS:
            continue
        angle = atan2(dy,dx)
        if 'perpendicular' in modes:
            scale = entity.radius/separation
            candidates = ((x+dx*factor,y+dy*factor) for factor in (scale,-scale))
            _push(points,'perpendicular',(point for point in candidates if on_curve(entity,point)))
        if 'tangent' in modes and separation > entity.radius+EPS:
            offset = acos(entity.radius/separation)
            candidates = ((x+entity.radius*cos(theta),y+entity.radius*sin(theta))
                          for theta in (angle-offset,angle+offset))
            _push(points,'tangent',(point for point in candidates if on_curve(entity,point)))
    return points


def _integrals(entity, origin, reverse):
    """Signed area and first moments of one segment, using local coordinates."""
    if isinstance(entity,Curve):
        parts = [_integrals(line,origin,False) for line in curve_lines(entity)]
        total = tuple(sum(values) for values in zip(*parts))
        return tuple(-value for value in total) if reverse else total
    if isinstance(entity,Line):
        start,end = (entity.end,entity.start) if reverse else (entity.start,entity.end)
        x,y = start[0]-origin[0],start[1]-origin[1]
        u,v = end[0]-origin[0],end[1]-origin[1]
        return ((x*v-y*u)/2,(v-y)*(x*x+x*u+u*u)/6,-(u-x)*(y*y+y*v+v*v)/6)
    a,b = radians(entity.angle),radians(entity.angle+entity.sweep)
    if reverse:
        a,b = b,a
    r = entity.radius
    x,y = entity.center[0]-origin[0],entity.center[1]-origin[1]
    sa,sb,ca,cb = sin(a),sin(b),cos(a),cos(b)
    ic,is_ = sb-sa,ca-cb
    wave = (sin(2*b)-sin(2*a))/4
    area = (r*r*(b-a)+r*(x*ic+y*is_))/2
    moment_x = r*(x*x*ic+2*x*r*((b-a)/2+wave)+r*r*(ic-(sb**3-sa**3)/3))/2
    moment_y = r*(y*y*is_+2*y*r*((b-a)/2-wave)+r*r*(is_+(cb**3-ca**3)/3))/2
    return area,moment_x,moment_y


@lru_cache(maxsize=1)
def _contour_centers(entities):
    links = defaultdict(set)
    remaining = set()
    for index, entity in enumerate(entities):
        for point in endpoints(entity):
            links[point].add(index)
            remaining.add(index)
    centers = []
    for seed in range(len(entities)):
        if seed not in remaining:
            continue
        origin = endpoints(entities[seed])[0]
        point,index = origin,seed
        area,moment_x,moment_y = 0.,0.,0.
        while index in remaining:
            remaining.remove(index)
            entity = entities[index]
            start,end = endpoints(entity)
            reverse = point!=start
            a,x,y = _integrals(entity,origin,reverse)
            area += a
            moment_x += x
            moment_y += y
            point = start if reverse else end
            if len(links[point])!=2:
                break
            if point==origin and abs(area)>EPS:
                centers.append((origin[0]+moment_x/area,origin[1]+moment_y/area))
                break
            index = next(iter(links[point]-{index}))
    return centers


def snap_point(cursor, entities, modes, tolerance, *, reference=None, axis=None,
               pending=(), excluded=()):
    """Prefer discrete object snaps over the continuous nearest-point mode."""
    points = _static_points(entities,modes)
    if 'endpoint' in modes:
        _push(points,'endpoint',pending)
    if 'centroid' in modes:
        _push(points,'centroid',_contour_centers(tuple(entities)))
    if reference is not None and modes.intersection({'perpendicular','tangent'}):
        points.extend(_relative_points(entities,modes,reference))
    nearby = [
        (entity,point) for entity in entities
        for point in (nearest_on_entity(entity,cursor),)
        if distance(point,cursor) <= tolerance
    ] if modes.intersection({'intersection','nearest'}) else []
    if 'intersection' in modes:
        for (first,_),(second,_) in combinations(nearby,2):
            _push(points,'intersection',intersections(first,second))

    def best(candidates):
        eligible = (candidate for candidate in candidates
                    if (axis is None or abs(candidate.point[axis]-cursor[axis])<=EPS)
                    and all(distance(candidate.point,point)>EPS for point in excluded))
        closest = min(eligible,key=lambda candidate:distance(candidate.point,cursor),default=None)
        if closest is not None and distance(closest.point,cursor)<=tolerance:
            return closest
        return None

    found = best(points)
    if found is None and 'nearest' in modes:
        found = best(SnapPoint(point,'nearest') for _,point in nearby)
    if found is not None and axis is not None:
        point = list(found.point)
        point[axis] = cursor[axis]
        return SnapPoint(tuple(point),found.mode)
    return found


def distance_point(cursor, entities, length, tolerance):
    """LibreCAD Snap distance (``sd``): the point ``length`` from the nearer end of the nearest line or arc."""
    from math import degrees
    best = None
    for entity in entities:
        if not isinstance(entity, (Line, Arc)):
            continue
        near = nearest_on_entity(entity, cursor)
        gap = distance(near, cursor)
        if gap > tolerance or (best is not None and gap >= best[0]):
            continue
        if isinstance(entity, Line):
            size = distance(entity.start, entity.end)
            if length > size:
                continue
            ux, uy = (entity.end[0]-entity.start[0])/size, (entity.end[1]-entity.start[1])/size
            options = [(entity.start[0]+ux*length, entity.start[1]+uy*length),
                       (entity.end[0]-ux*length, entity.end[1]-uy*length)]
        else:
            turn = degrees(length/entity.radius)
            if turn > abs(entity.sweep):
                continue
            sign = 1 if entity.sweep > 0 else -1
            options = [(entity.center[0]+entity.radius*cos(radians(entity.angle+sign*turn)),
                        entity.center[1]+entity.radius*sin(radians(entity.angle+sign*turn))),
                       (entity.center[0]+entity.radius*cos(radians(entity.angle+entity.sweep-sign*turn)),
                        entity.center[1]+entity.radius*sin(radians(entity.angle+entity.sweep-sign*turn)))]
        point = min(options, key=lambda option: distance(option, cursor))
        best = (gap, SnapPoint(point, 'distance'))
    return None if best is None else best[1]


def grid_point(cursor, step, origin=(0., 0.)):
    """LibreCAD Snap grid (``sg``): the nearest grid node."""
    return SnapPoint(tuple(origin[k]+round((cursor[k]-origin[k])/step)*step for k in range(2)), 'grid')
