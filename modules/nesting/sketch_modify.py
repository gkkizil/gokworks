"""Trim, Trim Two, Extend and Lengthen for sketch lines, arcs and circles (no Qt).

Behaviour follows LibreCAD 2.2.1 (``RS_Modification::trim`` / ``trimAmount``,
``RS_Line::getTrimPoint`` / ``prepareTrim``, ``RS_Arc::getTrimPoint``):

* Intersections use the supporting lines and full circles of *both* entities
  (``getIntersection(..., onEntity=false)``), so the limit acts through its
  extension and an intersection beyond the trimmed entity's end lengthens it.
* Line: the piece that contains the click is kept (the other end moves to the
  intersection). With several intersections the one nearest the click is used;
  when the click is nearer to an end than to every intersection, the nearest
  intersection lying from the click towards that end is used.
* Circle: becomes the arc between two intersections that contains the click.
* Arc: the end nearer the click (by angle) moves to the intersection nearest
  the click, so the clicked side of a crossing is removed.
* An intersection exactly on a line's end changes nothing and is ignored.
* Trim Two trims both entities at their common intersection.
* Lengthen moves the end nearer the click by the amount along the entity:
  positive lengthens, negative shortens; ``total=True`` sets the full length.
* Extend (GOKWORKS command for the extending case of Trim) only lengthens: the
  nearer end goes to the first intersection beyond it.
"""

from dataclasses import replace
from math import atan2, cos, degrees, hypot, radians, sin, sqrt

from .sketch import Arc, Circle, Curve, Line, arc_midpoint, curve_lines, curve_param_range, distance, ellipse_param

TOL = 1e-7


def _support(entity):
    if isinstance(entity, Line):
        return 'line', entity.start, (entity.end[0]-entity.start[0], entity.end[1]-entity.start[1])
    return 'circle', entity.center, entity.radius


def _line_line(p, d, q, e):
    cross = d[0]*e[1]-d[1]*e[0]
    if abs(cross) <= TOL*hypot(*d)*hypot(*e):
        return []
    t = ((q[0]-p[0])*e[1]-(q[1]-p[1])*e[0])/cross
    return [(p[0]+t*d[0], p[1]+t*d[1])]


def _line_circle(p, d, c, r):
    length = hypot(*d)
    ux, uy = d[0]/length, d[1]/length
    t0 = (c[0]-p[0])*ux+(c[1]-p[1])*uy
    foot = (p[0]+t0*ux, p[1]+t0*uy)
    gap = distance(foot, c)
    if gap > r+TOL:
        return []
    if abs(gap-r) <= TOL:
        return [foot]
    h = sqrt(max(0., r*r-gap*gap))
    return [(foot[0]-h*ux, foot[1]-h*uy), (foot[0]+h*ux, foot[1]+h*uy)]


def _circle_circle(c1, r1, c2, r2):
    d = distance(c1, c2)
    if d <= TOL or d > r1+r2+TOL or d < abs(r1-r2)-TOL:
        return []
    a = (r1*r1-r2*r2+d*d)/(2*d)
    h = sqrt(max(0., r1*r1-a*a))
    ux, uy = (c2[0]-c1[0])/d, (c2[1]-c1[1])/d
    base = (c1[0]+a*ux, c1[1]+a*uy)
    if h <= TOL:
        return [base]
    return [(base[0]-h*uy, base[1]+h*ux), (base[0]+h*uy, base[1]-h*ux)]


def _curve_intersections(curve, other):
    """Points where ``other``'s support crosses the curve (a curve is only ever a boundary).

    Line × ellipse is exact (the ellipse frame turns it into line × unit circle);
    anything else uses the drawn polyline, within its chord error.
    """
    if isinstance(other, Curve):
        raise ValueError('İki elips/spline arasında kesişim aranmaz; çizgi, yay veya daire seçin.')
    if curve.kind == 'ellipse' and isinstance(other, Line):
        (cx, cy), (mx, my), (nx, ny) = curve.definition
        ax, ay, bx, by = mx-cx, my-cy, nx-cx, ny-cy
        det = ax*by-ay*bx

        def local(point):
            return (((point[0]-cx)*by-(point[1]-cy)*bx)/det, (ax*(point[1]-cy)-ay*(point[0]-cx))/det)
        p, q = local(other.start), local(other.end)
        low, high = curve_param_range(curve)
        found = []
        for u, v in _line_circle(p, (q[0]-p[0], q[1]-p[1]), (0., 0.), 1.):
            point = (cx+u*ax+v*bx, cy+u*ay+v*by)
            if ellipse_param(curve, point) <= high+1e-9:
                found.append(point)
        return found
    kind, *support = _support(other)
    found = []
    for piece in curve_lines(curve):
        d = (piece.end[0]-piece.start[0], piece.end[1]-piece.start[1])
        points = (_line_line(piece.start, d, support[0], support[1]) if kind == 'line'
                  else _line_circle(piece.start, d, support[0], support[1]))
        span = d[0]*d[0]+d[1]*d[1]
        for point in points:
            t = ((point[0]-piece.start[0])*d[0]+(point[1]-piece.start[1])*d[1])/span
            if -1e-9 <= t <= 1+1e-9 and all(distance(point, seen) > 1e-6 for seen in found):
                found.append(point)
    return found


def intersections(first, second):
    """Intersections of the two supports (infinite line / full circle)."""
    if isinstance(first, Curve):
        return _curve_intersections(first, second)
    if isinstance(second, Curve):
        return _curve_intersections(second, first)
    a, b = _support(first), _support(second)
    if a[0] == 'line' and b[0] == 'line':
        return _line_line(a[1], a[2], b[1], b[2])
    if a[0] == 'line':
        return _line_circle(a[1], a[2], b[1], b[2])
    if b[0] == 'line':
        return _line_circle(b[1], b[2], a[1], a[2])
    return _circle_circle(a[1], a[2], b[1], b[2])


def _angle(center, point):
    return degrees(atan2(point[1]-center[1], point[0]-center[0])) % 360


def _gap(a, b):
    """Smallest angle between two directions (degrees)."""
    value = abs(a-b) % 360
    return min(value, 360-value)


def _on_point(center, radius, angle):
    return center[0]+radius*cos(radians(angle)), center[1]+radius*sin(radians(angle))


def _arc(center, radius, start_angle, sweep):
    if abs(sweep) <= 1e-9 or abs(sweep) >= 360-1e-9:
        raise ValueError('Sonuç yayının açısı 0° ile 360° arasında olmalı.')
    start = _on_point(center, radius, start_angle)
    end = _on_point(center, radius, start_angle+sweep)
    return Arc(start, end, center, radius, start_angle % 360, sweep)


def _line_point(line, click, points):
    """RS_Line::prepareTrim: the intersection used for a line."""
    points = [p for p in points if distance(p, line.start) > TOL and distance(p, line.end) > TOL]
    if not points:
        return None
    if len(points) == 1:
        return points[0]
    nearest = min(points, key=lambda p: distance(p, click))
    gap = distance(nearest, click)
    if gap < distance(click, line.start) and gap < distance(click, line.end):
        return nearest
    end = min((line.start, line.end), key=lambda p: distance(p, click))
    towards = (end[0]-click[0], end[1]-click[1])
    ahead = [p for p in points if (p[0]-click[0])*towards[0]+(p[1]-click[1])*towards[1] > TOL]
    return min(ahead, key=lambda p: distance(p, click)) if ahead else nearest


def _trim_line(line, click, point):
    """RS_Line::getTrimPoint: keep the piece containing the click."""
    keep_start = ((line.start[0]-click[0])*(point[0]-click[0])+(line.start[1]-click[1])*(point[1]-click[1])) < 0
    result = Line(line.start, point) if keep_start else Line(point, line.end)
    if distance(result.start, result.end) <= TOL:
        raise ValueError('Kırpma sonucu sıfır boyda bir çizgi kalır.')
    return result


def _arc_point(arc, click, points):
    if not points:
        return None
    target = _angle(arc.center, click)
    return min(points, key=lambda p: _gap(_angle(arc.center, p), target))


def _arc_end_moved(arc, click):
    """RS_Arc::getTrimPoint: the end nearer the click angle moves ('start' or 'end')."""
    target = _angle(arc.center, click)
    end_angle = (arc.angle+arc.sweep) % 360
    return 'start' if _gap(target, arc.angle) < _gap(target, end_angle) else 'end'


def _move_arc_end(arc, which, angle):
    direction = 1 if arc.sweep > 0 else -1
    end_angle = arc.angle+arc.sweep
    if which == 'start':
        sweep = ((end_angle-angle)*direction) % 360*direction
        return _arc(arc.center, arc.radius, angle, sweep)
    sweep = ((angle-arc.angle)*direction) % 360*direction
    return _arc(arc.center, arc.radius, arc.angle, sweep)


def _trim_circle(circle, click, points):
    if len(points) < 2:
        raise ValueError('Daireyi kırpmak için sınır öğesi onu iki noktada kesmeli.')
    angles = sorted(_angle(circle.center, p) for p in points)
    target = _angle(circle.center, click)
    for first, second in zip(angles, angles[1:]+[angles[0]+360]):
        if (target-first) % 360 <= (second-first)+1e-9:
            return _arc(circle.center, circle.radius, first, second-first)
    raise ValueError('Kırpılacak daire parçası bulunamadı.')


def trim_entity(entity, click, points):
    """Trim/extend one entity with the given support intersections."""
    if isinstance(entity, Curve):
        raise ValueError('Elips ve spline kırpılamaz; onları yalnız sınır olarak kullanın.')
    if isinstance(entity, Line):
        point = _line_point(entity, click, points)
        if point is None:
            raise ValueError('Sınır öğesi bu öğeyi kesmiyor; kırpılacak bir şey yok.')
        return _trim_line(entity, click, point)
    if isinstance(entity, Circle):
        return _trim_circle(entity, click, points)
    point = _arc_point(entity, click, points)
    if point is None:
        raise ValueError('Sınır öğesi bu yayı kesmiyor; kırpılacak bir şey yok.')
    return _move_arc_end(entity, _arc_end_moved(entity, click), _angle(entity.center, point))


def trim(entities, limit, trim_index, click):
    """Trim (LibreCAD ``tm``): limit index, then the entity to trim and its click point."""
    if limit == trim_index:
        raise ValueError('Sınır öğesinden farklı bir öğe seçin.')
    points = intersections(entities[trim_index], entities[limit])
    if not points:
        raise ValueError('Sınır öğesi bu öğeyi kesmiyor; kırpılacak bir şey yok.')
    result = list(entities)
    result[trim_index] = trim_entity(entities[trim_index], click, points)
    return result


def trim_two(entities, first, first_click, second, second_click):
    """Trim Two (LibreCAD ``t2``): both entities end at their common intersection."""
    if first == second:
        raise ValueError('İki farklı öğe seçin.')
    points = intersections(entities[first], entities[second])
    if not points:
        raise ValueError('Bu iki öğe kesişmiyor.')
    result = list(entities)
    result[first] = trim_entity(entities[first], first_click, points)
    result[second] = trim_entity(entities[second], second_click, points)
    return result


def _nearer_end(entity, click):
    return 'start' if distance(click, entity.start) <= distance(click, entity.end) else 'end'


def length(entity):
    if isinstance(entity, Line):
        return distance(entity.start, entity.end)
    if isinstance(entity, Arc):
        return abs(radians(entity.sweep))*entity.radius
    if isinstance(entity, Curve):
        return sum(distance(a, b) for a, b in zip(entity.points, entity.points[1:]))
    raise ValueError('Dairenin ucu yok; boyu değiştirilemez.')


def lengthen(entities, index, click, amount, *, total=False):
    """Lengthen (LibreCAD ``le``): the end nearer the click moves by ``amount`` mm."""
    entity = entities[index]
    if isinstance(entity, Curve):
        raise ValueError('Elips ve spline uzatılamaz.')
    current = length(entity)
    delta = abs(amount)-current if total else amount
    if current+delta <= TOL:
        raise ValueError(f'Öğe en fazla {current:.3f} mm kısaltılabilir.'.replace('.', ','))
    which = _nearer_end(entity, click)
    result = list(entities)
    if isinstance(entity, Line):
        dx, dy = entity.end[0]-entity.start[0], entity.end[1]-entity.start[1]
        ux, uy = dx/current, dy/current
        if which == 'start':
            result[index] = Line((entity.start[0]-delta*ux, entity.start[1]-delta*uy), entity.end)
        else:
            result[index] = Line(entity.start, (entity.end[0]+delta*ux, entity.end[1]+delta*uy))
        return result
    turn = degrees(delta/entity.radius)*(1 if entity.sweep > 0 else -1)
    if abs(entity.sweep+turn) >= 360-1e-9:
        raise ValueError('Yay tam daireyi aşacak kadar uzatılamaz.')
    if which == 'start':
        result[index] = _arc(entity.center, entity.radius, entity.angle-turn, entity.sweep+turn)
    else:
        result[index] = _arc(entity.center, entity.radius, entity.angle, entity.sweep+turn)
    return result


def extend(entities, limit, index, click):
    """Extend to a boundary: the nearer end goes to the first intersection beyond it."""
    if limit == index:
        raise ValueError('Sınır öğesinden farklı bir öğe seçin.')
    entity = entities[index]
    if isinstance(entity, (Circle, Curve)):
        raise ValueError('Yalnız çizgi veya yay uzatılabilir.')
    points = intersections(entity, entities[limit])
    which = _nearer_end(entity, click)
    result = list(entities)
    if isinstance(entity, Line):
        end, other = (entity.start, entity.end) if which == 'start' else (entity.end, entity.start)
        span = distance(other, end)
        ux, uy = (end[0]-other[0])/span, (end[1]-other[1])/span
        beyond = [((p[0]-end[0])*ux+(p[1]-end[1])*uy, p) for p in points]
        beyond = [(t, p) for t, p in beyond if t > TOL]
        if not beyond:
            raise ValueError('Sınır öğesi bu ucun ilerisinde değil; uzatılamaz.')
        point = min(beyond)[1]
        result[index] = Line(point, entity.end) if which == 'start' else Line(entity.start, point)
        return result
    direction = 1 if entity.sweep > 0 else -1
    end_angle = entity.angle if which == 'start' else entity.angle+entity.sweep
    outward = -direction if which == 'start' else direction
    beyond = [(((_angle(entity.center, p)-end_angle)*outward) % 360, p) for p in points]
    beyond = [(t, p) for t, p in beyond if 1e-9 < t < 360-abs(entity.sweep)-1e-9]
    if not beyond:
        raise ValueError('Sınır öğesi bu yay ucunun ilerisinde değil; uzatılamaz.')
    turn = min(beyond)[0]
    if which == 'start':
        result[index] = _arc(entity.center, entity.radius, entity.angle-turn*direction, entity.sweep+turn*direction)
    else:
        result[index] = _arc(entity.center, entity.radius, entity.angle, entity.sweep+turn*direction)
    return result


def reversed_entity(entity):
    """Revert direction (LibreCAD ``md``)."""
    if isinstance(entity, Line):
        return Line(entity.end, entity.start)
    if isinstance(entity, Arc):
        return replace(entity, start=entity.end, end=entity.start,
                       angle=(entity.angle+entity.sweep) % 360, sweep=-entity.sweep)
    if isinstance(entity, Curve) and entity.kind == 'spline':
        return _reversed_spline(entity)
    return entity


def _reversed_spline(curve):
    from .sketch import _spline_curve
    return _spline_curve(curve.definition[::-1], curve.params[0])


__all__ = ['intersections', 'trim', 'trim_two', 'trim_entity', 'lengthen', 'extend', 'length',
           'reversed_entity', 'arc_midpoint']


def crossed_by(entities, start, end, tolerance=1e-6):
    """LibreCAD "Select intersected entities": indices of the entities the segment start→end crosses."""
    from .sketch import distance_to_entity
    if distance(start, end) <= tolerance:
        raise ValueError('Kesişim çizgisi için iki farklı nokta seçin.')
    cut = Line(start, end)
    crossed = set()
    for index, entity in enumerate(entities):
        try:
            points = intersections(cut, entity)
        except ValueError:
            points = []
        if any(distance_to_entity(cut, point) <= tolerance and distance_to_entity(entity, point) <= tolerance
               for point in points):
            crossed.add(index)
    return crossed


__all__ += ['crossed_by']
