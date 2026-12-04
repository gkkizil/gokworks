"""Polyline editing (LibreCAD ``pd`` / ``pr`` / ``pt`` / ``pe``) on chains of lines and arcs, without Qt.

The drawing keeps a polyline as LINE / ARC segments that share end points; the
Nesting reader joins them into one contour. These functions walk such a chain:

* ``delete_node`` (``pd``): the two segments meeting at a node become one line.
* ``delete_between`` (``pr``): the segments between two nodes become one line.
* ``trim_segments`` (``pt``): two line segments of a chain meet at their
  intersection; the segments between them are removed.
* ``offset_chain`` (``pe``, "equidistant"): a parallel copy of the whole chain,
  corners joined at the intersections of the offset segments.
"""

from math import atan2, degrees

from .sketch import EPS, Arc, Circle, Curve, Line, distance, endpoints, nearest_on_entity
from .sketch_modify import intersections
from .sketch_transform import MAX_COPIES, _arc

TOLERANCE = 1e-6


def _same(a, b):
    return distance(a, b) <= TOLERANCE


def chain(entities, index):
    """[(segment index, start, end)] along the chain through ``index``, and whether it is closed."""
    if not isinstance(entities[index], (Line, Arc)):
        raise ValueError('Çoklu çizgi işlemleri için çizgi veya yay seçin.')

    def neighbours(point, seen):
        return [i for i, entity in enumerate(entities) if i not in seen and isinstance(entity, (Line, Arc))
                and any(_same(point, end) for end in endpoints(entity))]

    start, end = endpoints(entities[index])
    walk = [(index, start, end)]
    seen = {index}
    for forward in (True, False):
        point = walk[-1][2] if forward else walk[0][1]
        while True:
            options = neighbours(point, seen)
            if len(options) != 1:
                break
            i = options[0]
            a, b = endpoints(entities[i])
            if forward:
                step = (i, a, b) if _same(a, point) else (i, b, a)
                walk.append(step)
                point = step[2]
            else:
                step = (i, a, b) if _same(b, point) else (i, b, a)
                walk.insert(0, step)
                point = step[1]
            seen.add(i)
    closed = len(walk) > 2 and _same(walk[0][1], walk[-1][2])
    return walk, closed


def _segments_at(entities, point):
    return [i for i, entity in enumerate(entities)
            if isinstance(entity, (Line, Arc)) and any(_same(point, end) for end in endpoints(entity))]


def _replace(entities, removed, addition):
    kept = [entity for i, entity in enumerate(entities) if i not in removed]
    return [*kept, addition]


def delete_node(entities, point):
    """LibreCAD ``pd``: the two segments at a node are replaced by one straight segment."""
    touching = _segments_at(entities, point)
    if len(touching) != 2:
        raise ValueError('İki parçanın birleştiği bir düğüm tıklayın.')
    first, second = touching
    ends = [end for i in touching for end in endpoints(entities[i]) if not _same(end, point)]
    if len(ends) != 2 or _same(*ends):
        raise ValueError('Düğüm silinirse kontur kaybolur; en az üç parçalı bir zincir gerekir.')
    return _replace(entities, {first, second}, Line(*ends))


def _path(entities, first, second):
    """Chain steps between two nodes (the shorter way round on a closed chain)."""
    owners = _segments_at(entities, first)
    if not owners or not _segments_at(entities, second):
        raise ValueError('İki düğümü (parça uçlarını) tıklayın.')
    walk, closed = chain(entities, owners[0])
    nodes = [walk[0][1], *(step[2] for step in walk)]
    try:
        a = next(k for k, node in enumerate(nodes) if _same(node, first))
        b = next(k for k, node in enumerate(nodes) if _same(node, second))
    except StopIteration:
        raise ValueError('İki düğüm aynı zincirde olmalı.') from None
    if a == b or (closed and {a, b} == {0, len(nodes)-1}):
        raise ValueError('İki farklı düğüm seçin.')
    low, high = sorted((a, b))
    inner = walk[low:high]
    if closed and len(walk)-len(inner) < len(inner):
        inner = walk[high:]+walk[:low]
    return walk, inner


def delete_between(entities, first, second):
    """LibreCAD ``pr``: the segments between two nodes are replaced by one straight segment."""
    walk, inner = _path(entities, first, second)
    if len(inner) == len(walk):
        raise ValueError('Bütün zincir silinemez.')
    if len(inner) == 1 and isinstance(entities[inner[0][0]], Line):
        raise ValueError('Bu iki düğüm zaten tek doğru parçayla bağlı.')
    return _replace(entities, {step[0] for step in inner}, Line(first, second))


def trim_segments(entities, first, second):
    """LibreCAD ``pt``: two line segments of one chain end at their intersection; those between go."""
    if first == second or not all(isinstance(entities[i], Line) for i in (first, second)):
        raise ValueError('Aynı zincirden iki farklı çizgi parçası seçin.')
    walk, _closed = chain(entities, first)
    order = [step[0] for step in walk]
    if second not in order:
        raise ValueError('İki parça aynı zincirde olmalı.')
    points = intersections(entities[first], entities[second])
    if not points:
        raise ValueError('Parçalar paralel; kesişim yok.')
    corner = points[0]
    a, b = sorted((order.index(first), order.index(second)))
    between = {step[0] for step in walk[a+1:b]}
    head, tail = walk[a], walk[b]
    result = list(entities)
    result[head[0]] = Line(head[1], corner)
    result[tail[0]] = Line(corner, tail[2])
    if any(distance(line.start, line.end) <= EPS for line in (result[head[0]], result[tail[0]])):
        raise ValueError('Kesişim bir parçayı sıfır uzunluğa indiriyor.')
    return [entity for i, entity in enumerate(result) if i not in between]


def _angle(center, point):
    return degrees(atan2(point[1]-center[1], point[0]-center[0]))


def _offset_piece(entity, start, end, amount):
    """``entity`` travelled start→end, moved ``amount`` to its left (negative: right)."""
    if isinstance(entity, Line):
        length = distance(start, end)
        nx, ny = -(end[1]-start[1])/length*amount, (end[0]-start[0])/length*amount
        return Line((start[0]+nx, start[1]+ny), (end[0]+nx, end[1]+ny))
    forward = _same(start, entity.start)
    counter = (entity.sweep > 0) == forward              # travelling counter-clockwise: the centre is on the left
    radius = entity.radius-amount if counter else entity.radius+amount
    if radius <= EPS:
        raise ValueError(f'Bu mesafe R {entity.radius:.3f} yayını yok eder.'.replace('.', ','))
    sweep = entity.sweep if forward else -entity.sweep
    angle = _angle(entity.center, start)
    return _arc(entity.center, radius, angle, sweep)


def _rebuilt(piece, start, end):
    if isinstance(piece, Line):
        return Line(start, end)
    direction = 1 if piece.sweep > 0 else -1
    begin = _angle(piece.center, start)
    sweep = ((_angle(piece.center, end)-begin)*direction) % 360
    if sweep <= 1e-9:
        sweep = 360.
    return _arc(piece.center, piece.radius, begin, sweep*direction)


def _corner(first, second, near):
    try:
        points = intersections(first, second)
    except ValueError:
        points = []
    if not points:
        return None
    return min(points, key=lambda point: distance(point, near))


def offset_chain(entities, index, amount, side, *, number=1):
    """LibreCAD ``pe``: parallel copies of the whole chain on the clicked side; returns (entities, new indices)."""
    if not amount > 0:
        raise ValueError('Öteleme mesafesi sıfırdan büyük olmalı.')
    if not isinstance(number, int) or not 1 <= number <= MAX_COPIES:
        raise ValueError(f'Kopya sayısı 1 ile {MAX_COPIES} arasında olmalı.')
    if isinstance(entities[index], (Circle, Curve)):
        raise ValueError('Daire, elips ve spline için Ötele aracını kullanın.')
    walk, closed = chain(entities, index)
    step = next(step for step in walk if step[0] == index)
    small = min(amount, 1.)
    left, right = (_offset_piece(entities[index], step[1], step[2], s*small) for s in (1, -1))
    sign = 1 if distance(nearest_on_entity(left, side), side) <= distance(nearest_on_entity(right, side), side) else -1
    result = list(entities)
    made = []
    for k in range(1, number+1):
        pieces = [_offset_piece(entities[i], a, b, sign*amount*k) for i, a, b in walk]
        count = len(pieces)
        corners = []
        for j in range(count+1):
            if not closed and j in (0, count):
                corners.append(pieces[0].start if j == 0 else pieces[-1].end)
                continue
            before, after = pieces[(j-1) % count], pieces[j % count]
            vertex = walk[j % count][1]
            meet = _corner(before, after, vertex)
            corners.append(meet if meet is not None else after.start)
        for j, piece in enumerate(pieces):
            made.append(len(result))
            result.append(_rebuilt(piece, corners[j], corners[j+1]))
    return result, made


__all__ = ['chain', 'delete_node', 'delete_between', 'trim_segments', 'offset_chain']


def join(entities, indices):
    """Birleştir (LibreCAD "Join"/``pj``): touching collinear lines and arcs of one circle become one entity.

    Returns (entities, indices of the joined entities). Pieces that cannot merge stay as they are.
    """
    chosen = [i for i in sorted(indices) if isinstance(entities[i], (Line, Arc))]
    if len(chosen) < 2:
        raise ValueError('Birleştirmek için en az iki çizgi veya yay seçin.')
    pieces = {i: entities[i] for i in chosen}
    merged = True
    while merged:
        merged = False
        for a in list(pieces):
            for b in list(pieces):
                if a >= b or a not in pieces or b not in pieces:
                    continue
                joined = _joined(pieces[a], pieces[b])
                if joined is not None:
                    pieces[a] = joined
                    del pieces[b]
                    merged = True
    if len(pieces) == len(chosen):
        raise ValueError('Seçili öğeler birleşemiyor: aynı doğruda veya aynı çemberde uç uca değiller.')
    result, made = [], []
    for i, entity in enumerate(entities):
        if i in pieces:
            made.append(len(result))
            result.append(pieces[i])
        elif i not in chosen:
            result.append(entity)
    return result, made


def _joined(first, second):
    if isinstance(first, Line) and isinstance(second, Line):
        dx, dy = first.end[0]-first.start[0], first.end[1]-first.start[1]
        size = distance(first.start, first.end)
        if any(abs(dx*(p[1]-first.start[1])-dy*(p[0]-first.start[0]))/size > TOLERANCE for p in (second.start, second.end)):
            return None
        along = sorted(((p[0]-first.start[0])*dx+(p[1]-first.start[1])*dy)/size for p in (second.start, second.end))
        if along[0] > size+TOLERANCE or along[1] < -TOLERANCE:
            return None                                     # collinear but apart
        points = [first.start, first.end, second.start, second.end]
        key = [((p[0]-first.start[0])*dx+(p[1]-first.start[1])*dy) for p in points]
        return Line(points[key.index(min(key))], points[key.index(max(key))])
    if isinstance(first, Arc) and isinstance(second, Arc):
        if distance(first.center, second.center) > TOLERANCE or abs(first.radius-second.radius) > TOLERANCE:
            return None
        if second.sweep*first.sweep < 0:
            second = Arc(second.end, second.start, second.center, second.radius,
                         (second.angle+second.sweep) % 360, -second.sweep)
        if _same(first.end, second.start):
            head, tail = first, second
        elif _same(second.end, first.start):
            head, tail = second, first
        else:
            return None
        sweep = head.sweep+tail.sweep
        if abs(sweep) >= 360-1e-9:
            return Circle(head.center, head.radius)
        return _arc(head.center, head.radius, head.angle, sweep)
    return None


__all__ += ['join']
