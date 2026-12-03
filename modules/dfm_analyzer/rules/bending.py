"""DFM-BUK: sheet-metal bending checks on the flat pattern's bend lines (D1).

Bend lines come from BEND/BÜKÜM layers (shared rule ``shared.dxf_layers``).
Without any bend line the rules are NOT_EVALUATED: nothing is invented.
Limits are max(min_mm, factor_t × thickness) from the profile; a value exactly
at the limit passes. The sample profile marks these limits as unverified.
"""

from shapely.geometry import LineString, Point
from shapely.ops import nearest_points, split

from .base import rule, Mark, NotEvaluated, WARNING

NO_BENDS = 'DXF’te büküm çizgisi (BEND/BÜKÜM katmanı) yok; kontrol edilemedi.'
EPS = 1e-6


def _fmt(value):
    return f'{value:.3f}'.rstrip('0').rstrip('.').replace('.', ',')


def _bends(ctx):
    lines = []
    for bend in getattr(ctx.drawing, 'bend_lines', ()):
        points = bend['points']
        if len(points) >= 2 and LineString(points).length > EPS:
            lines.append((bend, LineString(points)))
    if not lines:
        raise NotEvaluated(NO_BENDS)
    return lines


def _parts_with(ctx, line):
    """Parts whose outline the bend line runs across (within the measurement accuracy)."""
    return [part for part in ctx.topology.parts if not part.island
            and part.outline.polygon.buffer(max(ctx.accuracy, EPS)).intersects(line)]


@rule('DFM-BUK-001', 'Delik – büküm mesafesi', 'bending', severity=WARNING,
      description='Delik kenarı büküm çizgisine profil sınırından yakın; büküm deliği bozabilir.',
      uses='İç konturlar (delikler) ve büküm çizgileri',
      reference='Profil değeri; yaygın atölye pratiği, standart değeri değildir.',
      assumptions='Mesafe delik kenarından büküm çizgisine en kısa düzlem mesafesidir; iç R ayrıca eklenmez.')
def hole_to_bend(ctx, r, limit):
    found = []
    for bend, line in _bends(ctx):
        for part in _parts_with(ctx, line):
            for hole in part.holes:
                ctx.checkpoint()
                distance = hole.polygon.exterior.distance(line)
                if distance + ctx.accuracy < limit:
                    a, b = nearest_points(hole.polygon.exterior, line)
                    found.append(ctx.finding(
                        r, f'Delik büküm çizgisine {_fmt(distance)} mm; en az {_fmt(limit)} mm olmalı.',
                        'Deliği bükümden uzaklaştırın veya bükümden sonra delin.', measured=distance, limit=limit,
                        marks=[Mark('line', [a.coords[0], b.coords[0]], f'{_fmt(distance)} mm'),
                               Mark('path', list(hole.polygon.exterior.coords), 'Delik')],
                        entities=[bend['handle']], part=part.name))
    return found


@rule('DFM-BUK-002', 'Kısa flanş', 'bending', severity=WARNING,
      description='Büküm çizgisiyle parça kenarı arasındaki flanş profil sınırından kısa; kalıpta tutmaz.',
      uses='Dış kontur ve büküm çizgileri',
      reference='Profil değeri; yaygın atölye pratiği, standart değeri değildir.',
      assumptions='Flanş boyu, büküm çizgisinin ayırdığı bölgenin çizgiye en uzak noktasının mesafesidir.')
def short_flange(ctx, r, limit):
    found = []
    for bend, line in _bends(ctx):
        for part in _parts_with(ctx, line):
            ctx.checkpoint()
            polygon = part.outline.polygon
            minx, miny, maxx, maxy = polygon.bounds
            span = 4*max(maxx-minx, maxy-miny, 1.)
            (x0, y0), (x1, y1) = line.coords[0], line.coords[-1]
            length = line.length
            dx, dy = (x1-x0)/length, (y1-y0)/length
            # The bend axis runs across the whole flat: extend the segment both ways.
            axis = LineString([(x0-dx*span, y0-dy*span), (x1+dx*span, y1+dy*span)])
            pieces = [g for g in split(polygon, axis).geoms if g.area > EPS]
            if len(pieces) < 2:
                continue
            for piece in pieces:
                flange = max(Point(c).distance(axis) for c in piece.exterior.coords)
                if flange + ctx.accuracy < limit:
                    far = max(piece.exterior.coords, key=lambda c: Point(c).distance(axis))
                    foot = nearest_points(Point(far), axis)[1].coords[0]
                    found.append(ctx.finding(
                        r, f'Flanş boyu {_fmt(flange)} mm; en az {_fmt(limit)} mm olmalı.',
                        'Flanşı uzatın veya bu bükümü kalıp seçimine göre kontrol edin.',
                        measured=flange, limit=limit,
                        marks=[Mark('line', [foot, far], f'{_fmt(flange)} mm'), Mark('area', list(piece.exterior.coords))],
                        entities=[bend['handle']], part=part.name))
    return found


def _concave_vertices(polygon):
    ring = list(polygon.exterior.coords)[:-1]
    orientation = 1 if polygon.exterior.is_ccw else -1
    result = []
    for i, b in enumerate(ring):
        a, c = ring[i-1], ring[(i+1) % len(ring)]
        cross = (b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0])
        if cross*orientation < -EPS:
            result.append(b)
    return result


@rule('DFM-BUK-003', 'Rahatlatma kesiği', 'bending', severity=WARNING,
      description='Büküm çizgisi dış konturun iç köşesinde bitiyor; rahatlatma kesiği yok, köşe yırtılabilir.',
      uses='Büküm çizgisi uçları ve dış konturun iç (konkav) köşeleri',
      reference='Profil değeri; yaygın atölye pratiği, standart değeri değildir.',
      assumptions='Uç, sınırdan daha yakın bir iç köşede bitiyorsa kesik yok veya yetersiz sayılır; kesik biçimi ölçülmez.')
def bend_relief(ctx, r, limit):
    found = []
    for bend, line in _bends(ctx):
        for part in _parts_with(ctx, line):
            corners = _concave_vertices(part.outline.polygon)
            for end in (line.coords[0], line.coords[-1]):
                ctx.checkpoint()
                point = Point(end)
                if part.outline.polygon.exterior.distance(point) > max(ctx.accuracy, .05):
                    continue          # the bend stops inside the flat: no corner to tear
                near = [c for c in corners if Point(c).distance(point) + ctx.accuracy < limit]
                if not near:
                    continue
                corner = min(near, key=lambda c: Point(c).distance(point))
                distance = Point(corner).distance(point)
                found.append(ctx.finding(
                    r, f'Büküm ucu iç köşeye {_fmt(distance)} mm; rahatlatma kesiği en az {_fmt(limit)} mm olmalı.',
                    'Büküm ucuna sac kalınlığı genişliğinde ve büküm bölgesini aşan bir rahatlatma kesiği ekleyin.',
                    measured=distance, limit=limit,
                    marks=[Mark('point', [end], 'Büküm ucu'), Mark('line', [end, corner], f'{_fmt(distance)} mm')],
                    entities=[bend['handle']], part=part.name))
    return found
