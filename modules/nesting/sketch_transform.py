"""Move/copy, rotate, scale, mirror, offset, bevel, divide and stretch (no Qt).

The options follow LibreCAD 2.2.1 ``RS_Modification``:

* Move, rotate, scale and mirror take a copy count and "keep original".
  Copy ``k`` gets the transformation applied ``k`` times (offset × k, angle × k,
  factor ** k), so 3 copies of a 10 mm move land at 10, 20 and 30 mm. Without
  "keep original" the first copy replaces the original in place, which keeps
  the contour order and shared end points.
* Offset (``mo``): the clicked side decides the direction; copy ``k`` lies
  ``k × distance`` away. Lines move along their normal, arcs and circles get
  a concentric radius.
* Bevel (``ch``): two lines, setback lengths along the first and the second
  line from their intersection; the clicked pieces are kept and, with
  ``trim``, the lines end at the bevel (LibreCAD's "Trim" check box).
* Divide (``di``, LibreCAD "Cut"): a line or an arc is split at a point.
  A full circle has no end to split, as in LibreCAD it must first become an arc.
* Stretch (``ss``): end points inside the window move by the offset. A
  circle or an arc wholly inside moves; an arc with one end inside keeps its
  sweep (LibreCAD keeps the bulge) and gets a new center.
"""

from math import atan2, cos, degrees, hypot, pi, radians, sin, tan

from .sketch import Arc, Circle, Curve, EPS, Line, _ellipse_curve, distance, line_projection, mapped_curve, translated

MAX_COPIES = 100


def _arc(center, radius, start_angle, sweep):
    start = center[0]+radius*cos(radians(start_angle)), center[1]+radius*sin(radians(start_angle))
    end_angle = start_angle+sweep
    end = center[0]+radius*cos(radians(end_angle)), center[1]+radius*sin(radians(end_angle))
    return Arc(start, end, center, radius, start_angle % 360, sweep)


def _angle(center, point):
    return degrees(atan2(point[1]-center[1], point[0]-center[0])) % 360


# ---------------------------------------------------------------- single entity transforms
def moved(entity, dx, dy):
    return translated(entity, dx, dy)


def rotated(entity, center, angle):
    c, s = cos(radians(angle)), sin(radians(angle))

    def turn(point):
        x, y = point[0]-center[0], point[1]-center[1]
        return center[0]+x*c-y*s, center[1]+x*s+y*c

    if isinstance(entity, Curve):
        return mapped_curve(entity, turn)
    if isinstance(entity, Line):
        return Line(turn(entity.start), turn(entity.end))
    if isinstance(entity, Circle):
        return Circle(turn(entity.center), entity.radius)
    return _arc(turn(entity.center), entity.radius, entity.angle+angle, entity.sweep)


def scaled(entity, center, factor):
    if not factor > 0:
        raise ValueError('Ölçek çarpanı sıfırdan büyük olmalı.')

    def grow(point):
        return center[0]+(point[0]-center[0])*factor, center[1]+(point[1]-center[1])*factor

    if isinstance(entity, Curve):
        return mapped_curve(entity, grow)
    if isinstance(entity, Line):
        return Line(grow(entity.start), grow(entity.end))
    if isinstance(entity, Circle):
        return Circle(grow(entity.center), entity.radius*factor)
    return _arc(grow(entity.center), entity.radius*factor, entity.angle, entity.sweep)


def scaled_xy(entity, center, factor_x, factor_y):
    """LibreCAD scale without "isotropic": lines stay lines, circles and arcs become ellipses."""
    if not (factor_x > 0 and factor_y > 0):
        raise ValueError('Ölçek çarpanları sıfırdan büyük olmalı.')
    if abs(factor_x-factor_y) <= 1e-12:
        return scaled(entity, center, factor_x)

    def grow(point):
        return center[0]+(point[0]-center[0])*factor_x, center[1]+(point[1]-center[1])*factor_y

    if isinstance(entity, Line):
        return Line(grow(entity.start), grow(entity.end))
    if isinstance(entity, (Circle, Arc)):
        (x, y), r = entity.center, entity.radius
        span = ((0., 2*pi) if isinstance(entity, Circle)
                else (radians(entity.angle), radians(entity.angle+entity.sweep)))
        entity = _ellipse_curve(((x, y), (x+r, y), (x, y+r)), span)
    return mapped_curve(entity, grow)


def mirrored(entity, first, second):
    dx, dy = second[0]-first[0], second[1]-first[1]
    span = dx*dx+dy*dy
    if span <= EPS*EPS:
        raise ValueError('Ayna ekseni için iki farklı nokta seçin.')

    def flip(point):
        t = ((point[0]-first[0])*dx+(point[1]-first[1])*dy)/span
        foot = first[0]+t*dx, first[1]+t*dy
        return 2*foot[0]-point[0], 2*foot[1]-point[1]

    if isinstance(entity, Curve):
        return mapped_curve(entity, flip)
    if isinstance(entity, Line):
        return Line(flip(entity.start), flip(entity.end))
    if isinstance(entity, Circle):
        return Circle(flip(entity.center), entity.radius)
    center = flip(entity.center)
    return _arc(center, entity.radius, _angle(center, flip(entity.start)), -entity.sweep)


# ---------------------------------------------------------------- copies (LibreCAD number / keep original)
def _checked_copies(number):
    if not isinstance(number, int) or not 1 <= number <= MAX_COPIES:
        raise ValueError(f'Kopya sayısı 1 ile {MAX_COPIES} arasında olmalı.')


def copies(entities, indices, step, *, number=1, keep=False):
    """Apply ``step(entity, k)`` for k = 1..number; return (entities, indices of the results)."""
    picked = sorted({i for i in indices if 0 <= i < len(entities)})
    if not picked:
        raise ValueError('Önce düzenlenecek öğeleri seçin.')
    _checked_copies(number)
    result = list(entities)
    made = []
    first = 1
    if not keep:
        for i in picked:
            result[i] = step(entities[i], 1)
        made.extend(picked)
        first = 2
    for k in range(first, number+1):
        for i in picked:
            made.append(len(result))
            result.append(step(entities[i], k))
    return result, made


def move_copy(entities, indices, offset, **options):
    dx, dy = offset
    if hypot(dx, dy) <= EPS:
        raise ValueError('Taşıma için farklı bir hedef nokta seçin.')
    return copies(entities, indices, lambda entity, k: moved(entity, dx*k, dy*k), **options)


def rotate_copy(entities, indices, center, angle, **options):
    if abs(angle % 360) <= 1e-9:
        raise ValueError('Döndürme açısı sıfır olamaz.')
    return copies(entities, indices, lambda entity, k: rotated(entity, center, angle*k), **options)


def move_rotate_copy(entities, indices, base, target, angle, **options):
    """LibreCAD ``mr``: copy k moves by k·(target-base) and turns k·angle about the moved base point."""
    dx, dy = target[0]-base[0], target[1]-base[1]
    if hypot(dx, dy) <= EPS and abs(angle % 360) <= 1e-9:
        raise ValueError('Taşıma veya döndürme olmalı; farklı bir hedef ya da sıfırdan farklı açı girin.')
    return copies(entities, indices, lambda entity, k: rotated(moved(entity, dx*k, dy*k),
                                                               (base[0]+dx*k, base[1]+dy*k), angle*k), **options)


def rotate_two_copy(entities, indices, first_center, second_center, first_angle, second_angle, **options):
    """LibreCAD ``r2``: copy k turns k·first_angle about the first centre, then k·second_angle
    about the second centre carried along by the first turn."""
    if abs(first_angle % 360) <= 1e-9 and abs(second_angle % 360) <= 1e-9:
        raise ValueError('Açılardan en az biri sıfırdan farklı olmalı.')

    def step(entity, k):
        carried = rotated(Line(second_center, first_center), first_center, first_angle*k).start
        return rotated(rotated(entity, first_center, first_angle*k), carried, second_angle*k)
    return copies(entities, indices, step, **options)


def scale_copy(entities, indices, center, factor, factor_y=None, **options):
    """LibreCAD ``sz``; a different ``factor_y`` scales X and Y separately (not isotropic)."""
    factor_y = factor if factor_y is None else factor_y
    if not (factor > 0 and factor_y > 0) or max(abs(factor-1), abs(factor_y-1)) <= 1e-12:
        raise ValueError('Ölçek çarpanı sıfırdan büyük ve 1’den farklı olmalı.')
    return copies(entities, indices, lambda entity, k: scaled_xy(entity, center, factor**k, factor_y**k), **options)


def mirror_copy(entities, indices, first, second, *, keep=False):
    """LibreCAD mirror has no copy count; keep original or replace it."""
    return copies(entities, indices, lambda entity, _k: mirrored(entity, first, second), number=1, keep=keep)


# ---------------------------------------------------------------- offset
def distance_to_support(entity, point):
    """Distance to the infinite line or the full circle (offset through a point)."""
    if isinstance(entity, Line):
        dx, dy = entity.end[0]-entity.start[0], entity.end[1]-entity.start[1]
        return abs(dx*(point[1]-entity.start[1])-dy*(point[0]-entity.start[0]))/hypot(dx, dy)
    return abs(distance(point, entity.center)-entity.radius)


def offset(entities, index, amount, side, *, number=1):
    """Parallel copies on the clicked side (LibreCAD ``mo``); returns (entities, new indices)."""
    if not amount > 0:
        raise ValueError('Öteleme mesafesi sıfırdan büyük olmalı.')
    _checked_copies(number)
    entity = entities[index]
    if isinstance(entity, Curve):
        raise ValueError('Elips ve spline ötelenemez; çizgi, yay veya daire seçin.')
    made = []
    result = list(entities)
    if isinstance(entity, Line):
        dx, dy = entity.end[0]-entity.start[0], entity.end[1]-entity.start[1]
        size = hypot(dx, dy)
        cross = dx*(side[1]-entity.start[1])-dy*(side[0]-entity.start[0])
        if abs(cross) <= EPS*size:
            raise ValueError('Ötelenecek tarafı çizginin dışında bir noktayla gösterin.')
        sign = 1 if cross > 0 else -1
        nx, ny = -dy/size*sign, dx/size*sign
        for k in range(1, number+1):
            made.append(len(result))
            result.append(moved(entity, nx*amount*k, ny*amount*k))
        return result, made
    gap = distance(side, entity.center)-entity.radius
    if abs(gap) <= EPS:
        raise ValueError('Ötelenecek tarafı eğrinin içinde veya dışında bir noktayla gösterin.')
    sign = 1 if gap > 0 else -1
    for k in range(1, number+1):
        radius = entity.radius+sign*amount*k
        if radius <= EPS:
            raise ValueError(f'İçe öteleme en fazla {entity.radius:.3f} mm olabilir.'.replace('.', ','))
        made.append(len(result))
        result.append(Circle(entity.center, radius) if isinstance(entity, Circle)
                      else _arc(entity.center, radius, entity.angle, entity.sweep))
    return result, made


# ---------------------------------------------------------------- bevel (chamfer)
def corner_of(first, second):
    """Intersection of two line supports; ValueError for parallel lines."""
    dx, dy = first.end[0]-first.start[0], first.end[1]-first.start[1]
    ux, uy = second.end[0]-second.start[0], second.end[1]-second.start[1]
    determinant = dx*uy-dy*ux
    if abs(determinant) <= EPS*max(hypot(dx, dy), hypot(ux, uy)):
        raise ValueError('Paralel veya üst üste binen çizgilerin köşesi yok.')
    sx, sy = second.start[0]-first.start[0], second.start[1]-first.start[1]
    t = (sx*uy-sy*ux)/determinant
    return first.start[0]+t*dx, first.start[1]+t*dy


def _kept_end(line, pick, corner):
    """End of ``line`` on the picked side of the corner."""
    projected = line_projection(line, pick, clamp=True)
    return max((line.start, line.end), key=lambda end: (
        sum((end[i]-corner[i])*(projected[i]-corner[i]) for i in range(2)), distance(corner, end)))


def bevel(entities, first, first_pick, second, second_pick, length1, length2, *, trim=True):
    a, b = entities[first], entities[second]
    if first == second or not (isinstance(a, Line) and isinstance(b, Line)):
        raise ValueError('Pah için iki farklı çizgi seçin.')
    if not (length1 > 0 and length2 > 0):
        raise ValueError('Pah uzunlukları sıfırdan büyük olmalı.')
    corner = corner_of(a, b)
    result = list(entities)
    cuts = []
    for index, line, pick, size in ((first, a, first_pick, length1), (second, b, second_pick, length2)):
        far = _kept_end(line, pick, corner)
        reach = distance(corner, far)
        if size >= reach-EPS:
            raise ValueError('Pah uzunluğu seçilen çizgiye sığmıyor.')
        cut = tuple(corner[i]+(far[i]-corner[i])*size/reach for i in range(2))
        cuts.append(cut)
        if trim:
            result[index] = Line(cut, far) if far == line.end else Line(far, cut)
    result.append(Line(*cuts))
    return result


# ---------------------------------------------------------------- divide (LibreCAD "Cut")
def divide(entities, index, point):
    entity = entities[index]
    result = list(entities)
    if isinstance(entity, Circle):
        raise ValueError('Daire bölünemez; önce kırparak yaya çevirin.')
    if isinstance(entity, Curve):
        raise ValueError('Elips ve spline bölünemez.')
    if isinstance(entity, Line):
        at = line_projection(entity, point)
        if at is None or min(distance(at, entity.start), distance(at, entity.end)) <= EPS:
            raise ValueError('Bölme noktasını çizginin uçları arasında seçin.')
        result[index:index+1] = [Line(entity.start, at), Line(at, entity.end)]
        return result
    direction = 1 if entity.sweep > 0 else -1
    turn = ((_angle(entity.center, point)-entity.angle)*direction) % 360
    if not 1e-9 < turn < abs(entity.sweep)-1e-9:
        raise ValueError('Bölme noktasını yayın uçları arasında seçin.')
    turn *= direction
    result[index:index+1] = [_arc(entity.center, entity.radius, entity.angle, turn),
                             _arc(entity.center, entity.radius, entity.angle+turn, entity.sweep-turn)]
    return result


# ---------------------------------------------------------------- stretch
def arc_between(start, end, sweep):
    """Arc from ``start`` to ``end`` with a signed ``sweep`` (LibreCAD keeps the bulge)."""
    chord = distance(start, end)
    if chord <= EPS:
        raise ValueError('Yayın iki ucu çakışıyor.')
    radius = chord/(2*sin(radians(abs(sweep))/2))
    middle = (start[0]+end[0])/2, (start[1]+end[1])/2
    # Center lies on the chord bisector, to the left of start→end for a CCW sweep under 180°.
    height = chord/2/tan(radians(abs(sweep))/2)
    nx, ny = -(end[1]-start[1])/chord, (end[0]-start[0])/chord
    sign = 1 if sweep > 0 else -1
    center = middle[0]+sign*nx*height, middle[1]+sign*ny*height
    return _arc(center, radius, _angle(center, start), sweep)


def stretch(entities, corner1, corner2, offset):
    """Move every end point inside the window by ``offset``; returns the entities."""
    (x1, y1), (x2, y2) = corner1, corner2
    left, right, bottom, top = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    dx, dy = offset

    def inside(point):
        return left-EPS <= point[0] <= right+EPS and bottom-EPS <= point[1] <= top+EPS

    def shift(point):
        return (point[0]+dx, point[1]+dy) if inside(point) else point

    result = []
    for entity in entities:
        if isinstance(entity, Curve):
            result.append(moved(entity, dx, dy) if all(map(inside, entity.points)) else entity)
        elif isinstance(entity, Circle):
            result.append(moved(entity, dx, dy) if inside(entity.center) else entity)
        elif isinstance(entity, Line):
            stretched = Line(shift(entity.start), shift(entity.end))
            if distance(stretched.start, stretched.end) <= EPS:
                raise ValueError('Gerdirme bir çizgiyi sıfır uzunluğa indiriyor.')
            result.append(stretched)
        elif inside(entity.start) and inside(entity.end):
            result.append(moved(entity, dx, dy))
        elif inside(entity.start) or inside(entity.end):
            result.append(arc_between(shift(entity.start), shift(entity.end), entity.sweep))
        else:
            result.append(entity)
    if result == list(entities):
        raise ValueError('Pencerenin içinde gerdirilecek uç yok.')
    return result


def same_shape(a, b, tol=1e-6):
    """Test helper: equal entity kind and coordinates within ``tol``."""
    if type(a) is not type(b):
        return False
    if isinstance(a, Curve):
        return (a.kind, len(a.definition), a.params) == (b.kind, len(b.definition), b.params) and all(
            abs(p-q) <= tol for x, y in zip(a.definition, b.definition) for p, q in zip(x, y))
    names = ('center', 'radius') if isinstance(a, Circle) else ('start', 'end') + (
        ('center', 'radius', 'sweep') if isinstance(a, Arc) else ())
    for name in names:
        x, y = getattr(a, name), getattr(b, name)
        pairs = zip(x, y) if isinstance(x, tuple) else ((x, y),)
        if any(abs(p-q) > tol for p, q in pairs):
            return False
    return True


__all__ = ['MAX_COPIES', 'arc_between', 'bevel', 'copies', 'corner_of', 'distance_to_support', 'divide', 'mirror_copy', 'mirrored',
           'move_copy', 'moved', 'offset', 'rotate_copy', 'rotated', 'same_shape', 'scale_copy',
           'scaled', 'stretch']
