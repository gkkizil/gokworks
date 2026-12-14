"""DFM-BUK: sheet-metal bending checks on the flat pattern's bend lines (D1).

Bend lines come from BEND/BÜKÜM layers (shared rule ``shared.dxf_layers``).
Without any bend line the rules are NOT_EVALUATED: nothing is invented.
Limits are max(min_mm, factor_t × thickness) from the profile; a value exactly
at the limit passes. The sample profile marks these limits as unverified.
"""

from shapely.geometry import LineString, Point
from shapely.ops import nearest_points, split

from .base import rule, Mark, NotEvaluated, WARNING

NO_BENDS = 'DXF’te tanınan bir büküm çizgisi (BEND/BÜKÜM katmanı) yok.'
PROFILE_LIMIT = 'Mesafe sınırı seçilen ayarlardan alınır. Kalıp V açıklığı, iç yarıçap ve büküm açısı DXF düz açınımından hesaplanmaz.'
EPS = 1e-6


def _fmt(value):
    return f'{value:.3f}'.rstrip('0').rstrip('.').replace('.', ',')


def _part_bends(ctx):
    if not ctx.drawing.bend_lines:
        raise NotEvaluated(NO_BENDS)
    for bend in ctx.drawing.bend_lines:
        ctx.checkpoint()
        points = bend['points']
        if len(points) < 2 or Point(points[0]).distance(Point(points[-1])) <= EPS:
            raise NotEvaluated('Geçerli bir ekseni olmayan büküm çizgisi var.')
        drawn = LineString(points)
        axis = LineString([points[0], points[-1]])
        if drawn.hausdorff_distance(axis) > ctx.accuracy:
            raise NotEvaluated('Büküm katmanında eğri bir çizgi var. Düz büküm eksenini kontrol edin.')
        matched = []
        for part in ctx.topology.parts:
            if part.island:
                continue
            outline = part.outline.polygon
            inside = outline.intersection(axis).length - outline.boundary.intersection(axis).length
            if inside > EPS:
                matched.append(part)
        if len(matched) != 1:
            raise NotEvaluated('Bir büküm çizgisi tek bir parçanın içinden geçmiyor. Çizginin konumunu kontrol edin.')
        yield bend, axis, matched[0]


def _flange_extent(coords, line):
    (x0, y0), (x1, y1) = line.coords
    ux, uy = (x1 - x0) / line.length, (y1 - y0) / line.length

    def offset(point):
        return abs(ux * (point[1] - y0) - uy * (point[0] - x0))

    far = max(coords, key=offset)
    along = (far[0] - x0) * ux + (far[1] - y0) * uy
    return offset(far), far, (x0 + along * ux, y0 + along * uy)


@rule('DFM-BUK-001', 'Delikle büküm çizgisi arasındaki mesafe', 'bending', severity=WARNING,
      description='Düz açınımda deliğin büküm çizgisine en yakın noktası ölçülür.',
      uses='Delikler ve büküm çizgileri', reference=PROFILE_LIMIT,
      assumptions='En kısa düzlem mesafesi ölçülür. Çizgi deliğe değiyor veya içinden geçiyorsa mesafe sıfırdır.',
      inputs=('bends', 'accuracy'), requires_parts=True)
def hole_to_bend(ctx, r, limit):
    found = []
    for bend, line, part in _part_bends(ctx):
        for hole in part.holes:
            ctx.checkpoint()
            distance = hole.polygon.distance(line)
            if distance <= EPS or distance + ctx.accuracy < limit:
                a, b = nearest_points(hole.polygon, line)
                mark = (Mark('point', [a.coords[0]], 'Temas') if distance <= EPS
                        else Mark('line', [a.coords[0], b.coords[0]], f'{_fmt(distance)} mm'))
                message = ('Büküm çizgisi deliğe değiyor veya içinden geçiyor.' if distance <= EPS
                           else f'Delik büküm çizgisine {_fmt(distance)} mm uzaklıkta.')
                found.append(ctx.finding(
                    r, message, 'Deliğin konumunu veya büküm sonrası delme seçeneğini değerlendirin.',
                    measured=distance, limit=limit,
                    marks=[mark, Mark('path', list(hole.polygon.exterior.coords), 'Delik')],
                    entities=[bend['handle'], *hole.handles], part=part.name))
    return found


@rule('DFM-BUK-002', 'Kısa flanş', 'bending', severity=WARNING,
      description='Büküm çizgisinin iki yanında dış kenara kadar uzanan flanş boylarına bakılır.',
      uses='Kapalı dış hat ve iki ucu dış kenara ulaşan büküm çizgileri', reference=PROFILE_LIMIT,
      assumptions='Büküm ekseninin ayırdığı bölgelerde eksenden en uzak noktaya olan dik mesafe ölçülür. '
                  'Bu değer düz açınımdaki flanş boyudur. Yerel daralmalar ve kalıp desteği ayrıca değerlendirilir.',
      inputs=('bends', 'accuracy'), requires_parts=True)
def short_flange(ctx, r, limit):
    found = []
    for bend, line, part in _part_bends(ctx):
        polygon = part.outline.polygon
        if any(polygon.exterior.distance(Point(end)) > ctx.accuracy for end in line.coords):
            raise NotEvaluated('Büküm çizgisinin iki ucu dış kenara ulaşmadığı için flanş boyu çıkarılamadı.')
        # Only extend by the tolerance, to cover small endpoint snap errors.
        (x0, y0), (x1, y1) = line.coords
        dx = (x1 - x0) * ctx.accuracy / line.length
        dy = (y1 - y0) * ctx.accuracy / line.length
        axis = LineString([(x0-dx, y0-dy), (x1+dx, y1+dy)])
        pieces = [piece for piece in split(polygon, axis).geoms if piece.area > EPS]
        if len(pieces) < 2:
            raise NotEvaluated('Büküm çizgisi dış hattı iki bölgeye ayırmadı. Flanş boyu çıkarılamadı.')
        for piece in pieces:
            flange, far, foot = _flange_extent(piece.exterior.coords, line)
            if flange + ctx.accuracy < limit:
                found.append(ctx.finding(
                    r, f'Düz açınımda flanş boyu {_fmt(flange)} mm.',
                    'Kalıbın destekleyebildiği en küçük flanş boyunu kontrol edin.',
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


@rule('DFM-BUK-003', 'Büküm ucuna yakın içbükey kenar', 'bending', severity=WARNING,
      description='Dış kenarda biten büküm çizgisi, içe dönen bir kenara yakınsa incelenmesi için işaretlenir.',
      uses='Büküm çizgisi uçları ve düzleştirilmiş dış hattın içbükey dönüşleri', reference=PROFILE_LIMIT,
      assumptions='Dış kenarda biten büküm ucundan en yakın içbükey dönüş noktasına mesafe ölçülür. '
                  'Rahatlatma kesiğinin boyu ve şekli ayrı değerlendirilir.',
      inputs=('bends', 'accuracy'), requires_parts=True)
def bend_relief(ctx, r, limit):
    found = []
    for bend, line, part in _part_bends(ctx):
        outline = part.outline.polygon
        corners = _concave_vertices(outline)
        for end in line.coords:
            ctx.checkpoint()
            point = Point(end)
            if not corners or outline.exterior.distance(point) > ctx.accuracy:
                continue
            distance, corner = min((Point(c).distance(point), c) for c in corners)
            if distance <= EPS or distance + ctx.accuracy < limit:
                found.append(ctx.finding(
                    r, f'Büküm ucu içbükey kenara {_fmt(distance)} mm uzaklıkta.',
                    'Bu noktada büküm rahatlatması gerekip gerekmediğini takım ve malzeme ile değerlendirin.',
                    measured=distance, limit=limit,
                    marks=[Mark('point', [end], 'Büküm ucu'), Mark('line', [end, corner], f'{_fmt(distance)} mm')],
                    entities=[bend['handle']], part=part.name))
    return found
