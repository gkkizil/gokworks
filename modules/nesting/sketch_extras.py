"""LibreCAD 2.2.1.6 extra drawing and modifying tools, without Qt.

* ``star`` (``st``): centre, outer point, inner point; rays, symmetric, rounded tips / valleys.
* ``cross`` (``cx``): centre cross of a circle, arc or ellipse (extension, total length or percent).
* ``break_divide`` (``bd``, ``gl``): the clicked piece between neighbouring intersections is split
  off, kept alone or removed (gap).
* ``slice_divide`` (``sll``, ``slc``): ticks at equal steps along a line, arc or circle, optionally
  dividing the entity at them.
* ``rectangle_at`` (``re1``): a rectangle of given size placed by one point, with straight, round or
  bevelled corners.
* ``line_points`` (``lpoints``): points at equal steps between two points.
* ``point_to_line`` (``p2l``): a line from a point to a line at an angle (or orthogonal).
* ``parabola_focus`` / ``parabolas_through`` (``plfd`` / ``pl4``): exact parabola segments, kept as
  quadratic splines (LibreCAD stores its parabola the same way).
* ``duplicated`` (``dup``), ``freehand`` (``fh``), ``letters`` (``xt``).
"""

from math import atan2, cos, degrees, floor, hypot, pi, radians, sin, sqrt

from .sketch import (EPS, Arc, Circle, Curve, Line, _spline_curve, distance, fillet, nearest_on_entity,
                     translated)
from .sketch_modify import intersections
from .sketch_transform import _angle, _arc, rotated

TOLERANCE = 1e-6


def _polar(origin, length, angle):
    return origin[0]+length*cos(angle), origin[1]+length*sin(angle)


def _closed(points):
    return [Line(a, b) for a, b in zip(points, points[1:]+points[:1])]


# ---------------------------------------------------------------- star
def star(center, outer, inner, rays=5, *, symmetric=True, outer_radius=0., inner_radius=0.):
    """LibreCAD Star: ``rays`` tips through ``outer``, valleys at the distance of ``inner``."""
    if not isinstance(rays, int) or not 3 <= rays <= 99:
        raise ValueError('Kol sayısı 3 ile 99 arasında olmalı.')
    big, small = distance(center, outer), distance(center, inner)
    if big <= EPS or small <= EPS:
        raise ValueError('Dış ve iç nokta merkezden farklı olmalı.')
    step = 2*pi/rays
    first = atan2(outer[1]-center[1], outer[0]-center[0])
    if symmetric:
        between = step/2
    else:
        between = (atan2(inner[1]-center[1], inner[0]-center[0])-first) % (2*pi) % step
        if between <= 1e-9:
            raise ValueError('İç nokta bir kolun doğrultusunda; simetrik yıldızı seçin veya noktayı kaydırın.')
    points = []
    for k in range(rays):
        points.append(_polar(center, big, first+k*step))
        points.append(_polar(center, small, first+k*step+between))
    entities = _closed(points)
    for radius, corners in ((outer_radius, points[0::2]), (inner_radius, points[1::2])):
        if radius > 0:
            for corner in corners:
                try:
                    entities = fillet(entities, corner, radius)
                except ValueError:
                    pass                       # LibreCAD leaves a corner sharp when the rounding does not fit
    return entities


# ---------------------------------------------------------------- cross
CROSS_MODES = {'extend': 'Uzatma', 'length': 'Toplam uzunluk', 'percent': 'Yüzde'}


def cross(entity, mode='extend', x=0., y=0., angle=0.):
    """LibreCAD Cross: two perpendicular centre lines as (start, end) pairs."""
    if isinstance(entity, (Circle, Arc)):
        center, a, b, base = entity.center, entity.radius, entity.radius, 0.
    elif isinstance(entity, Curve) and entity.kind == 'ellipse':
        center, major, minor = entity.definition
        a, b = distance(center, major), distance(center, minor)
        base = degrees(atan2(major[1]-center[1], major[0]-center[0]))
    else:
        raise ValueError('Artı işareti için daire, yay veya elips seçin.')
    y = y if abs(y) > 1e-9 else x
    if mode == 'extend':
        half_x, half_y = a+x, b+y
    elif mode == 'length':
        half_x, half_y = x/2, y/2
        if isinstance(entity, (Circle, Arc)):
            base = 0.
    elif mode == 'percent':
        half_x, half_y = a*x/100, b*y/100
    else:
        raise ValueError('Artı işareti ölçü kipi bilinmiyor.')
    turn = radians(angle+base)
    segments = []
    for half, direction in ((half_x, turn), (half_y, turn+pi/2)):
        if half > EPS:
            segments.append((_polar(center, -half, direction), _polar(center, half, direction)))
    if not segments:
        raise ValueError('Artı işaretinin uzunluğu sıfırdan büyük olmalı.')
    return segments


# ---------------------------------------------------------------- break / divide
def _on(entity, point):
    return distance(nearest_on_entity(entity, point), point) <= TOLERANCE


def _cuts(entities, index):
    entity = entities[index]
    found = []
    for i, other in enumerate(entities):
        if i == index:
            continue
        try:
            points = intersections(entity, other)
        except ValueError:
            continue
        for point in points:
            if _on(entity, point) and _on(other, point) and all(distance(point, seen) > TOLERANCE for seen in found):
                found.append(point)
    return found


def _turn(arc, point):
    direction = 1 if arc.sweep > 0 else -1
    return ((_angle(arc.center, point)-arc.angle)*direction) % 360


def break_divide(entities, index, pick, *, remove=False, remove_selected=False):
    """LibreCAD Break/Divide (``bd``) and Gap (``gl``) on the piece around ``pick``.

    The piece runs between the intersections next to the click. Not removing: the entity is
    divided there. ``remove`` with ``remove_selected``: the clicked piece goes (a gap);
    ``remove`` alone: only the clicked piece stays. Returns the new entities.
    """
    entity = entities[index]
    if not isinstance(entity, (Line, Arc, Circle)):
        raise ValueError('Kır/böl için çizgi, yay veya daire seçin.')
    cuts = _cuts(entities, index)
    if isinstance(entity, Line):
        size = distance(entity.start, entity.end)
        ux, uy = (entity.end[0]-entity.start[0])/size, (entity.end[1]-entity.start[1])/size

        def along(point):
            return (point[0]-entity.start[0])*ux+(point[1]-entity.start[1])*uy
        here = min(max(along(pick), 0.), size)
        stops = sorted(t for t in map(along, cuts) if TOLERANCE < t < size-TOLERANCE)
        low = max((t for t in stops if t < here), default=0.)
        high = min((t for t in stops if t > here), default=size)
        if low == 0. and high == size:
            raise ValueError('Tıklanan çizgiyi kesen başka bir öğe yok.')
        point = lambda t: (entity.start[0]+ux*t, entity.start[1]+uy*t)
        chosen = [Line(point(low), point(high))]
        before = [Line(point(0.), point(low))] if low > TOLERANCE else []
        after = [Line(point(high), point(size))] if high < size-TOLERANCE else []
    elif isinstance(entity, Arc):
        sweep = abs(entity.sweep)
        direction = 1 if entity.sweep > 0 else -1
        here = _turn(entity, pick)
        here = here if here <= sweep else (0. if here-sweep > 360-here else sweep)
        stops = sorted(t for t in (_turn(entity, p) for p in cuts) if TOLERANCE < t < sweep-TOLERANCE)
        low = max((t for t in stops if t < here), default=0.)
        high = min((t for t in stops if t > here), default=sweep)
        if low == 0. and high == sweep:
            raise ValueError('Tıklanan yayı kesen başka bir öğe yok.')
        piece = lambda a, b: _arc(entity.center, entity.radius, entity.angle+direction*a, direction*(b-a))
        chosen = [piece(low, high)]
        before = [piece(0., low)] if low > TOLERANCE else []
        after = [piece(high, sweep)] if high < sweep-TOLERANCE else []
    else:
        angles = sorted({round(_angle(entity.center, p), 9) for p in cuts})
        if len(angles) < 2:
            raise ValueError('Daireyi bölmek için onu en az iki noktada kesen öğeler gerekir.')
        here = _angle(entity.center, pick)
        low = max((a for a in angles if a <= here), default=angles[-1])
        high = min((a for a in angles if a > here), default=angles[0])
        span = (high-low) % 360
        chosen = [_arc(entity.center, entity.radius, low, span)]
        before, after = [], [_arc(entity.center, entity.radius, high, 360-span)]
    if not remove:
        pieces = [*before, *chosen, *after]
    else:
        pieces = [*before, *after] if remove_selected else chosen
    return [*entities[:index], *pieces, *entities[index+1:]]


# ---------------------------------------------------------------- slice / divide
TICK_SNAPS = {'start': 'Başlangıç', 'middle': 'Orta', 'end': 'Bitiş'}
EDGE_MODES = {'none': 'Yok', 'both': 'İki uç', 'start': 'Başlangıç', 'end': 'Bitiş'}


def _tick(point, direction, length, snap, offset):
    base = _polar(point, offset, direction)
    if snap == 'start':
        return base, _polar(base, length, direction)
    if snap == 'end':
        return _polar(base, -length, direction), base
    return _polar(base, -length/2, direction), _polar(base, length/2, direction)


def slice_divide(entity, count=2, *, length=20., angle=90., relative=True, snap='middle', offset=0.,
                 edges='both', fixed=None, start_angle=0., divide=False):
    """LibreCAD Slice/Divide line (``sll``) and circle (``slc``).

    Returns (ticks as (start, end) pairs, the pieces replacing the entity or None). ``fixed``
    is a step length instead of ``count`` (lines only).
    """
    if not isinstance(count, int) or not 1 <= count <= 5000:
        raise ValueError('Bölme sayısı 1 ile 5000 arasında olmalı.')
    marks = []                                     # (point, tangent angle, edge, visible)
    show_start, show_end = edges in ('both', 'start'), edges in ('both', 'end')
    if isinstance(entity, Line):
        size = distance(entity.start, entity.end)
        heading = atan2(entity.end[1]-entity.start[1], entity.end[0]-entity.start[0])
        if fixed:
            if fixed <= EPS:
                raise ValueError('Bölme aralığı sıfırdan büyük olmalı.')
            stops = [fixed*k for k in range(1, int(floor(size/fixed-1e-9))+1)]
        else:
            stops = [size*k/(count+1) for k in range(1, count+1)]
        marks.append((entity.start, heading, True, show_start))
        marks += [(_polar(entity.start, t, heading), heading, False, True) for t in stops if t < size-TOLERANCE]
        marks.append((entity.end, heading, True, show_end))
    elif isinstance(entity, Arc):
        direction = 1 if entity.sweep > 0 else -1
        for k in range(count+2):
            turn = entity.angle+entity.sweep*k/(count+1)
            edge = k in (0, count+1)
            visible = not edge or (show_start if k == 0 else show_end)
            marks.append((_polar(entity.center, entity.radius, radians(turn)), radians(turn+90*direction), edge, visible))
    elif isinstance(entity, Circle):
        for k in range(count+2):
            turn = start_angle+360*k/(count+1)
            marks.append((_polar(entity.center, entity.radius, radians(turn)), radians(turn+90), k in (0, count+1),
                          k < count+1))
    else:
        raise ValueError('Dilimlemek için çizgi, yay veya daire seçin.')
    ticks = []
    if length > EPS:
        for point, tangent, _edge, visible in marks:
            if visible:
                direction = tangent+radians(angle) if relative else radians(angle)
                ticks.append(_tick(point, direction, length, snap, offset))
    pieces = None
    if divide:
        if isinstance(entity, Line):
            points = [mark[0] for mark in marks]
            pieces = [Line(a, b) for a, b in zip(points, points[1:]) if distance(a, b) > TOLERANCE]
        elif isinstance(entity, Arc):
            pieces = [_arc(entity.center, entity.radius, entity.angle+entity.sweep*k/(count+1), entity.sweep/(count+1))
                      for k in range(count+1)]
        else:
            pieces = [_arc(entity.center, entity.radius, start_angle+360*k/(count+1), 360/(count+1))
                      for k in range(count+1)]
    if not ticks and pieces is None:
        raise ValueError('Çentik uzunluğu sıfır; çentik için uzunluk girin veya "Böl"ü işaretleyin.')
    return ticks, pieces


# ---------------------------------------------------------------- rectangle by one point
ANCHORS = {'top_left': ('Sol üst', 0, 1), 'top': ('Üst orta', .5, 1), 'top_right': ('Sağ üst', 1, 1),
           'left': ('Sol orta', 0, .5), 'middle': ('Orta', .5, .5), 'right': ('Sağ orta', 1, .5),
           'bottom_left': ('Sol alt', 0, 0), 'bottom': ('Alt orta', .5, 0), 'bottom_right': ('Sağ alt', 1, 0)}
CORNERS = {'straight': 'Düz', 'round': 'Yuvarlatılmış', 'bevel': 'Pah'}
EDGES = {'both': 'Tüm kenarlar', 'vertical': 'Yalnız dikey', 'horizontal': 'Yalnız yatay'}


def rectangle_at(point, width, height, *, angle=0., anchor='middle', corners='straight', radius=0.,
                 bevel=(0., 0.), inner=False, shift=False, edges='both'):
    """LibreCAD Rectangle 1 point (``re1``): ``anchor`` of the rectangle at ``point``, turned by ``angle``."""
    if width <= EPS or height <= EPS:
        raise ValueError('Dikdörtgenin genişliği ve yüksekliği sıfırdan büyük olmalı.')
    _title, fx, fy = ANCHORS[anchor]
    rounding = radius if corners == 'round' else 0.
    if inner and rounding > 0:
        width, height = width+2*rounding, height+2*rounding
    if corners == 'round' and not 0 < rounding < min(width, height)/2:
        raise ValueError('Köşe yarıçapı kenarların yarısından küçük olmalı.')
    bx, by = bevel
    if corners == 'bevel' and not (0 < bx < width/2 and 0 < by < height/2):
        raise ValueError('Pah ölçüleri kenarların yarısından küçük ve sıfırdan büyük olmalı.')
    left, bottom = point[0]-fx*width, point[1]-fy*height
    if shift and corners == 'round' and anchor != 'middle':      # LibreCAD "Snap shift": the corner arc centre
        left += (1-2*fx)*rounding if fx != .5 else 0.
        bottom += (1-2*fy)*rounding if fy != .5 else 0.
    a, b = (left, bottom), (left+width, bottom)
    c, d = (left+width, bottom+height), (left, bottom+height)
    if corners == 'bevel':
        shapes = [Line((a[0]+bx, a[1]), (b[0]-bx, b[1])), Line((b[0], b[1]+by), (c[0], c[1]-by)),
                  Line((c[0]-bx, c[1]), (d[0]+bx, d[1])), Line((d[0], d[1]-by), (a[0], a[1]+by)),
                  Line((b[0]-bx, b[1]), (b[0], b[1]+by)), Line((c[0], c[1]-by), (c[0]-bx, c[1])),
                  Line((d[0]+bx, d[1]), (d[0], d[1]-by)), Line((a[0], a[1]+by), (a[0]+bx, a[1]))]
    else:
        shapes = _closed([a, b, c, d])
        if corners == 'round':
            for corner in (a, b, c, d):
                shapes = fillet(shapes, corner, rounding)
    if edges != 'both':
        keep = 'vertical' if edges == 'vertical' else 'horizontal'
        shapes = [shape for shape in shapes if not isinstance(shape, Line)
                  or (keep == 'vertical') == (abs(shape.start[0]-shape.end[0]) <= EPS)
                  and (abs(shape.start[0]-shape.end[0]) <= EPS or abs(shape.start[1]-shape.end[1]) <= EPS)]
    if abs(angle) > 1e-12:
        shapes = [rotated(shape, point, angle) for shape in shapes]
    return shapes


# ---------------------------------------------------------------- points along a line
def line_points(start, end, count=1, *, edges='both', fixed=None, within=False):
    """LibreCAD Line of points (``lpoints``): positions of the points from ``start`` towards ``end``."""
    size = distance(start, end)
    if size <= EPS:
        raise ValueError('İki farklı nokta seçin.')
    if not isinstance(count, int) or not 1 <= count <= 1000:
        raise ValueError('Nokta sayısı 1 ile 1000 arasında olmalı.')
    heading = atan2(end[1]-start[1], end[0]-start[0])
    if fixed:
        if fixed <= EPS:
            raise ValueError('Nokta aralığı sıfırdan büyük olmalı.')
        if within:
            steps = [fixed*k for k in range(1, int(floor(size/fixed-1e-9))+1)]
            last = size
        else:
            steps = [fixed*k for k in range(1, count+1)]
            last = fixed*(count+1)
    else:
        steps = [size*k/(count+1) for k in range(1, count+1)]
        last = size
    points = [_polar(start, t, heading) for t in steps]
    if edges in ('both', 'start'):
        points.insert(0, start)
    if edges in ('both', 'end'):
        points.append(_polar(start, last, heading))
    return points


# ---------------------------------------------------------------- line from a point to a line
def point_to_line(point, line, *, angle=90., length=None, offset=0., snap='start', alternative=False):
    """LibreCAD Line from point to line (``p2l``).

    ``length`` None: the line runs from ``point`` at ``angle`` (to the target line) up to it,
    shortened by ``offset``. A ``length``: the line has that length; ``snap`` says which of its
    points (start/middle/end) is at ``point``.
    """
    if not isinstance(line, Line):
        raise ValueError('Hedef olarak bir çizgi seçin.')
    heading = atan2(line.end[1]-line.start[1], line.end[0]-line.start[0])

    def local(p):                                  # target line along +x, ``point`` at the origin
        dx, dy = p[0]-point[0], p[1]-point[1]
        return dx*cos(-heading)-dy*sin(-heading), dx*sin(-heading)+dy*cos(-heading)

    def world(p):
        x, y = p
        return point[0]+x*cos(heading)-y*sin(heading), point[1]+x*sin(heading)+y*cos(heading)
    level = local(line.start)[1]
    if abs(level) <= EPS:
        raise ValueError('Nokta hedef çizginin doğrultusunda; başka bir nokta seçin.')
    turn = radians(-angle if alternative else angle)
    if level > 0:                                   # LibreCAD: the point lies below the target line
        turn = -turn
    ux, uy = cos(turn), sin(turn)
    if length is None:
        if abs(uy) <= 1e-12:
            raise ValueError('Bu açıyla çizilen doğru hedef çizgiyi kesmiyor.')
        t = level/uy
        t = t+offset if alternative else t-offset
        return Line(point, world((ux*t, uy*t)))
    if length <= EPS:
        raise ValueError('Çizgi uzunluğu sıfırdan büyük olmalı.')
    sign = 1 if alternative else -1
    dx, dy = ux*length*sign, uy*length*sign
    if snap == 'start':
        a, b = (0., 0.), (dx, dy)
    elif snap == 'end':
        a, b = (-dx, -dy), (0., 0.)
    else:
        a, b = (-dx/2, -dy/2), (dx/2, dy/2)
    return Line(world(a), world(b))


# ---------------------------------------------------------------- parabolas
def _parabola(start, control, end):
    if any(not all(map(lambda v: abs(v) < 1e9, p)) for p in (start, control, end)):
        raise ValueError('Parabol tanımsız.')
    return _spline_curve((tuple(start), tuple(control), tuple(end)), 2)


def parabola_focus(focus, directrix, start, end):
    """LibreCAD Parabola by focus and directrix (``plfd``): the arc between ``start`` and ``end``."""
    if not isinstance(directrix, Line):
        raise ValueError('Doğrultman olarak bir çizgi seçin.')
    sx, sy = directrix.start
    dx, dy = directrix.end[0]-sx, directrix.end[1]-sy
    size = hypot(dx, dy)
    t = ((focus[0]-sx)*dx+(focus[1]-sy)*dy)/size**2
    foot = sx+t*dx, sy+t*dy
    vertex = (focus[0]+foot[0])/2, (focus[1]+foot[1])/2
    h = distance(focus, vertex)
    if h <= EPS:
        raise ValueError('Odak doğrultmanın üstünde olamaz.')
    ey = (focus[0]-vertex[0])/h, (focus[1]-vertex[1])/h
    ex = ey[1], -ey[0]

    def x_of(point):
        return (point[0]-vertex[0])*ex[0]+(point[1]-vertex[1])*ex[1]

    def at(x, y):
        return vertex[0]+x*ex[0]+y*ey[0], vertex[1]+x*ex[1]+y*ey[1]
    x0, x1 = x_of(start), x_of(end)
    if abs(x1-x0) <= EPS:
        raise ValueError('Başlangıç ve bitiş noktası eksene göre aynı yerde; farklı noktalar seçin.')
    return _parabola(at(x0, x0*x0/(4*h)), at((x0+x1)/2, x0*x1/(4*h)), at(x1, x1*x1/(4*h)))


def _line_through(p, q):
    return p[1]-q[1], q[0]-p[0], p[0]*q[1]-q[0]*p[1]


def _pair(first, second):
    a1, b1, c1 = first
    a2, b2, c2 = second
    return a1*a2, a1*b2+a2*b1, b1*b2


def parabolas_through(points):
    """LibreCAD Parabola by 4 points (``pl4``): [(curve, vertex, axis direction)], at most two."""
    points = [tuple(map(float, p)) for p in points]
    if len(points) != 4 or any(distance(p, q) <= EPS for i, p in enumerate(points) for q in points[i+1:]):
        raise ValueError('Parabol için dört farklı nokta gerekir.')
    p0, p1, p2, p3 = points
    first = _pair(_line_through(p0, p1), _line_through(p2, p3))
    second = _pair(_line_through(p0, p2), _line_through(p1, p3))
    (a1, b1, c1), (a2, b2, c2) = first, second
    qa = b2*b2-4*a2*c2
    qb = 2*b1*b2-4*(a1*c2+a2*c1)
    qc = b1*b1-4*a1*c1
    roots = []
    if abs(qa) <= 1e-12*max(1., abs(qb), abs(qc)):
        if abs(qb) > 1e-12:
            roots.append(-qc/qb)
    else:
        disc = qb*qb-4*qa*qc
        if disc >= -1e-12*max(1., qb*qb):
            root = sqrt(max(disc, 0.))
            roots += [(-qb+root)/(2*qa), (-qb-root)/(2*qa)]
    found = []
    for lam in roots:
        a, b, c = a1+lam*a2, b1+lam*b2, c1+lam*c2
        axis = (-b/2, a) if abs(a) >= abs(c) else (c, -b/2)
        size = hypot(*axis)
        if size <= 1e-12:
            continue
        ey = axis[0]/size, axis[1]/size
        result = _fit(points, ey)
        if result is not None and all(distance(result[1], other[1]) > 1e-6 or
                                      abs(result[2][0]*other[2][1]-result[2][1]*other[2][0]) > 1e-9 for other in found):
            found.append(result)
    if not found:
        raise ValueError('Bu dört noktadan parabol geçmiyor; noktalar dışbükey bir dörtgen oluşturmalı.')
    return found


def _fit(points, ey):
    ex = ey[1], -ey[0]
    origin = points[0]
    local = sorted(((p[0]-origin[0])*ex[0]+(p[1]-origin[1])*ex[1], (p[0]-origin[0])*ey[0]+(p[1]-origin[1])*ey[1])
                   for p in points)
    (x0, y0), (x1, y1), (x2, y2) = local[0], local[1], local[3]
    try:
        a = ((y2-y0)/(x2-x0)-(y1-y0)/(x1-x0))/(x2-x1)
    except ZeroDivisionError:
        return None
    if abs(a) <= 1e-12:
        return None
    if a < 0:                                       # the parabola opens towards +ey
        return _fit(points, (-ey[0], -ey[1]))
    b = (y1-y0)/(x1-x0)-a*(x0+x1)
    c = y0-a*x0*x0-b*x0
    scale = max(1., max(abs(y) for _x, y in local))
    if any(abs(a*x*x+b*x+c-y) > 1e-6*scale for x, y in local):
        return None

    def world(x, y):
        return origin[0]+x*ex[0]+y*ey[0], origin[1]+x*ex[1]+y*ey[1]
    xs, xe = local[0][0], local[-1][0]
    ys, ye = a*xs*xs+b*xs+c, a*xe*xe+b*xe+c
    xm = (xs+xe)/2
    control = xm, ys+(2*a*xs+b)*(xm-xs)
    xv = -b/(2*a)
    vertex = world(xv, a*xv*xv+b*xv+c)
    return _parabola(world(xs, ys), world(*control), world(xe, ye)), vertex, ey


def nearest_parabola(candidates, point):
    """The candidate whose axis passes nearest to ``point`` (LibreCAD: the fifth click picks the axis)."""
    def gap(candidate):
        _curve, (vx, vy), (ux, uy) = candidate
        return abs((point[0]-vx)*uy-(point[1]-vy)*ux)
    return min(candidates, key=gap)[0]


# ---------------------------------------------------------------- duplicate, freehand, letters
def duplicated(entities, indices, dx=0., dy=0.):
    """LibreCAD Duplicate (``dup``): copies of the chosen entities moved by (dx, dy)."""
    chosen = sorted(set(indices))
    if not chosen:
        raise ValueError('Çoğaltılacak öğeyi tıklayın veya önce seçin.')
    copies = [translated(entities[i], dx, dy) for i in chosen]
    return [*entities, *copies], list(range(len(entities), len(entities)+len(copies)))


def freehand(points, tolerance=.5):
    """LibreCAD Freehand line (``fh``): lines through the traced points at least ``tolerance`` apart."""
    kept = []
    for point in points:
        if not kept or distance(kept[-1], point) >= tolerance:
            kept.append(tuple(point))
    if len(points) > 1 and distance(kept[-1], points[-1]) > EPS:
        kept[-1:] = [kept[-1], tuple(points[-1])] if len(kept) == 1 else [tuple(points[-1])]
    lines = [Line(a, b) for a, b in zip(kept, kept[1:]) if distance(a, b) > EPS]
    if not lines:
        raise ValueError('Serbest çizgi için imleci basılıyken sürükleyin.')
    return lines


def letters(note, advance):
    """LibreCAD Explode text into letters (``xt``): one note per character.

    ``advance(text)`` gives the width of a text at the note's height; lines go down by
    1.4 heights (LibreCAD line spacing factor 1).
    """
    from dataclasses import replace
    turn = radians(note.angle)
    result = []
    for row, text in enumerate(note.text.split('\n')):
        for k, character in enumerate(text):
            if character.isspace():
                continue
            x, y = advance(text[:k]), -row*note.height*1.4
            position = (note.position[0]+x*cos(turn)-y*sin(turn), note.position[1]+x*sin(turn)+y*cos(turn))
            result.append(replace(note, position=position, text=character, align='bottom_left'))
    if not result:
        raise ValueError('Yazıda ayrılacak harf yok.')
    return result


# ---------------------------------------------------------------- line join
JOIN_EDGES = {'extend': 'Uzat / kırp', 'segment': 'Ek parça', 'none': 'Dokunma'}


def line_join(entities, first, first_pick, second, second_pick, *, first_edge='extend', second_edge='extend'):
    """LibreCAD Line join (``lj``): two lines meet at their intersection.

    Per line: ``extend`` moves the end to the intersection (the clicked side stays when the
    intersection lies on the line), ``segment`` adds a separate line from the nearer end to an
    intersection outside the line, ``none`` leaves the line. Collinear lines become one line.
    """
    lines = [entities[first], entities[second]]
    if first == second or not all(isinstance(line, Line) for line in lines):
        raise ValueError('Birleştirmek için iki farklı çizgi seçin.')
    a, b = lines
    dx, dy = a.end[0]-a.start[0], a.end[1]-a.start[1]
    ex, ey = b.end[0]-b.start[0], b.end[1]-b.start[1]
    cross_ = dx*ey-dy*ex
    if abs(cross_) <= 1e-12*max(1., hypot(dx, dy)*hypot(ex, ey)):
        size = hypot(dx, dy)
        if any(abs(dx*(p[1]-a.start[1])-dy*(p[0]-a.start[0]))/size > TOLERANCE for p in (b.start, b.end)):
            raise ValueError('Çizgiler paralel; kesişmiyorlar.')
        ends = [a.start, a.end, b.start, b.end]
        key = [(p[0]-a.start[0])*dx+(p[1]-a.start[1])*dy for p in ends]
        joined = Line(ends[key.index(min(key))], ends[key.index(max(key))])
        result = [entity for i, entity in enumerate(entities) if i not in (first, second)]
        return [*result[:min(first, second)], joined, *result[min(first, second):]]
    t = ((b.start[0]-a.start[0])*ey-(b.start[1]-a.start[1])*ex)/cross_
    meet = (a.start[0]+t*dx, a.start[1]+t*dy)
    result = list(entities)
    added = []
    for index, line, pick, edge in ((first, a, first_pick, first_edge), (second, b, second_pick, second_edge)):
        if edge == 'none':
            continue
        size = distance(line.start, line.end)
        ux, uy = (line.end[0]-line.start[0])/size, (line.end[1]-line.start[1])/size
        along = (meet[0]-line.start[0])*ux+(meet[1]-line.start[1])*uy
        inside = TOLERANCE < along < size-TOLERANCE
        near_start = distance(meet, line.start) <= distance(meet, line.end)
        if edge == 'segment':
            if not inside:
                closest = line.start if near_start else line.end
                if distance(closest, meet) > TOLERANCE:
                    added.append(Line(closest, meet))
            continue
        if inside:
            side = (pick[0]-line.start[0])*ux+(pick[1]-line.start[1])*uy
            kept = line.start if side < along else line.end
        else:
            kept = line.end if near_start else line.start
        if distance(kept, meet) <= TOLERANCE:
            raise ValueError('Kesişim çizginin ucunda; çizgi sıfır uzunluğa iner.')
        result[index] = Line(kept, meet) if kept == line.start else Line(meet, kept)
    if result == list(entities) and not added:
        raise ValueError('Çizgiler zaten kesişimde birleşiyor.')
    return [*result, *added]
