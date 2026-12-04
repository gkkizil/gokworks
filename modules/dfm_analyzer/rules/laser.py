"""DFM-LAS: laser-cutting checks against the selected machine/material profile.

Limits are max(min_mm, factor_t × thickness) from the profile. A value exactly
at the limit passes. Widths are measured on the flattened contour, so they
carry the flattening accuracy (default 0.01 mm), recorded in each rule.
"""

from shapely.geometry import Polygon
from shapely.strtree import STRtree
from shapely import maximum_inscribed_circle

from .base import rule, Mark, NotEvaluated, ERROR, WARNING
from ..geometry.topology import hole_width, closest

EPS = 1e-6
PROFILE_LIMIT = 'Sınır, seçilen kontrol ayarlarından alınır.'


def _fmt(value):
    return f'{value:.3f}'.rstrip('0').rstrip('.').replace('.', ',')


def _ring(polygon):
    return list(polygon.exterior.coords)


def _thin_regions(polygon, width, keep_away=None, accuracy=.01):
    """Regions of ``polygon`` narrower than ``width`` (morphological opening).

    Convex corners leave a residue of area ≤ r²(cot(θ/2) − (π−θ)/2) for a
    corner of angle θ; requiring area > r² keeps corners of about 50° and
    wider out of the result. Sharper tips are genuinely narrow and are kept.
    """
    r = width / 2 - EPS
    if r <= 0:
        return []
    opened = polygon.buffer(-r, quad_segs=16).buffer(r, quad_segs=16)
    residue = polygon.difference(opened)
    regions = []
    for g in getattr(residue, 'geoms', [residue]):
        if g.is_empty or g.geom_type != 'Polygon' or g.area <= r * r:
            continue
        if keep_away is not None and g.distance(keep_away) <= accuracy:
            continue
        radius = maximum_inscribed_circle(g, accuracy).length
        regions.append((g, 2 * radius))
    return regions


@rule('DFM-LAS-001', 'Yuvarlak delik çapı', 'laser', severity=ERROR,
      description='Yuvarlak delik çapı seçilen alt sınırla karşılaştırılır.',
      uses='Yuvarlak delikler (CIRCLE veya yuvarlak kapalı kontur)',
      reference=PROFILE_LIMIT, assumptions='DXF dairesinin çapı veya dairesel konturdan elde edilen çap kullanılır.',
      inputs=('accuracy',), requires_parts=True)
def hole_diameter(ctx, r, limit):
    found = []
    for part in ctx.topology.parts:
        for hole in part.holes:
            ctx.checkpoint()
            if not hole.round:
                continue
            d, line = hole_width(hole)
            if d < limit - EPS:
                found.append(ctx.finding(r, f'Ø{_fmt(d)} mm delik, sınır Ø{_fmt(limit)} mm.',
                                         f'Deliği en az Ø{_fmt(limit)} mm yapın; daha küçük delik gerekiyorsa delme/zımbalama '
                                         'gibi ayrı bir işlem planlayın veya makine için doğrulayın.',
                                         measured=d, limit=limit, part=part.name, entities=hole.handles,
                                         marks=[Mark('area', _ring(hole.polygon)), Mark('line', line, f'Ø{_fmt(d)}')]))
    return found


@rule('DFM-LAS-002', 'İç boşluk genişliği ve dar geçit', 'laser', severity=ERROR,
      description='İç boşluğa sınır çapında daire sığıyor mu ve geniş bölgeler arasında dar geçit var mı?',
      uses='Yuvarlak olmayan iç boşluklar', reference=PROFILE_LIMIT,
      assumptions='Boşluğa sığan en büyük dairenin çapı ölçülür. Sınıra yakın çapta bir daireyle geçilemeyen '
                  'iç boğazlar ayrıca işaretlenir.',
      inputs=('accuracy',), requires_parts=True)
def cutout_width(ctx, r, limit):
    found = []
    for part in ctx.topology.parts:
        for hole in part.holes:
            ctx.checkpoint()
            if hole.round:
                continue
            w, line = hole_width(hole, ctx.accuracy)
            if w + ctx.accuracy < limit:
                found.append(ctx.finding(r, f'Boşluğa sığan en büyük daire yaklaşık Ø{_fmt(w)} mm.',
                                         f'Bu boşluğu {_fmt(limit)} mm sınırına göre inceleyin.',
                                         measured=w, limit=limit, part=part.name, entities=hole.handles,
                                         marks=[Mark('area', _ring(hole.polygon)), Mark('line', line, f'{_fmt(w)} mm')]))
                continue
            radius = limit / 2 - ctx.accuracy
            if radius <= EPS:
                continue
            inset = hole.polygon.buffer(-radius, quad_segs=16)
            if inset.geom_type == 'MultiPolygon' and sum(p.area > ctx.accuracy ** 2 for p in inset.geoms) > 1:
                found.append(ctx.finding(
                    r, f'İç boşlukta {_fmt(limit)} mm sınırına takılan bir dar geçit var.',
                    'İşaretli boşluğun geniş bölgelerini bağlayan boğazı ölçün ve gerekirse genişletin.',
                    limit=limit, part=part.name, entities=hole.handles, marks=[Mark('area', _ring(hole.polygon))]))
    return found


@rule('DFM-LAS-003', 'Delikle dış kenar arasındaki mesafe', 'laser', severity=WARNING,
      description='Bir delik/boşluk ile parçanın dış kenarı arasındaki malzeme profil sınırından ince.',
      uses='İç boşluklar ve dış hat', reference=PROFILE_LIMIT,
      assumptions='İki hattın en yakın noktaları arasındaki mesafe ölçülür.',
      inputs=('accuracy',), requires_parts=True)
def edge_distance(ctx, r, limit):
    found = []
    for part in ctx.topology.parts:
        edge = part.outline.polygon.exterior
        for hole in part.holes:
            ctx.checkpoint()
            d, line = closest(hole.polygon.exterior, edge)
            if d < limit - EPS:
                found.append(ctx.finding(r, f'Delik ile dış kenar arası {_fmt(d)} mm.',
                                         'Deliği dış kenardan uzaklaştırın veya bu makine/malzeme için minimum malzeme '
                                         'mesafesini doğrulayın; ince et ısıyla şekil bozabilir.',
                                         measured=d, limit=limit, part=part.name, entities=hole.handles,
                                         marks=[Mark('area', _ring(hole.polygon)), Mark('line', line, f'{_fmt(d)} mm')]))
    return found


@rule('DFM-LAS-004', 'Delikler arası malzeme köprüsü', 'laser', severity=WARNING,
      description='İki delik/boşluk arasındaki malzeme profil sınırından ince.',
      uses='İç boşluk çiftleri', reference=PROFILE_LIMIT,
      assumptions='İki deliğin en yakın noktaları arasındaki malzeme mesafesi ölçülür.',
      inputs=('accuracy',), requires_parts=True)
def web_width(ctx, r, limit):
    found = []
    for part in ctx.topology.parts:
        rings = [h.polygon.exterior for h in part.holes]
        if len(rings) < 2:
            continue
        tree = STRtree(rings)
        for i, ring in enumerate(rings):
            ctx.checkpoint()
            for j in tree.query(ring, predicate='dwithin', distance=limit):
                j = int(j)
                if j <= i:
                    continue
                d, line = closest(ring, rings[j])
                if d < limit - EPS:
                    a, b = part.holes[i], part.holes[j]
                    found.append(ctx.finding(r, f'İki delik arası köprü {_fmt(d)} mm, sınır {_fmt(limit)} mm.',
                                             'Delikleri birbirinden uzaklaştırın, birleştirip tek boşluk yapın veya '
                                             'makine için minimum köprüyü doğrulayın.',
                                             measured=d, limit=limit, part=part.name, entities=a.handles + b.handles,
                                             marks=[Mark('area', _ring(a.polygon)), Mark('area', _ring(b.polygon)),
                                                    Mark('line', line, f'{_fmt(d)} mm')]))
    return found


@rule('DFM-LAS-005', 'İnce çıkıntı ve malzeme şeridi', 'laser', severity=WARNING,
      description='Dış hattın oluşturduğu bir dil/parmak profil sınırından ince.',
      uses='Parçanın sac üzerinde kalan bölgeleri', reference=PROFILE_LIMIT,
      assumptions='Dış hattın içe ve tekrar dışa ötelenmesiyle kaybolan ince bölgeler aranır. '
                  'İşaretlenen bölgenin genişliği yaklaşıktır.',
      inputs=('accuracy',), requires_parts=True)
def feature_width(ctx, r, limit):
    found = []
    for part in ctx.topology.parts:
        ctx.checkpoint()
        holes = None
        if part.holes:
            from shapely import union_all
            holes = union_all([h.polygon.exterior for h in part.holes])
        for region, width in _thin_regions(part.material, limit, holes, ctx.accuracy):
            found.append(ctx.finding(r, f'Yaklaşık {_fmt(width)} mm genişliğinde ince malzeme, sınır {_fmt(limit)} mm.',
                                     'Dili/parmağı genişletin veya kısaltın; ince bölge kesimde ısıyla eğilebilir.',
                                     measured=width, limit=limit, part=part.name, entities=part.outline.handles,
                                     marks=[Mark('area', _ring(region), f'≈{_fmt(width)} mm')]))
    return found


@rule('DFM-LAS-006', 'Dar kenar çentiği', 'laser', severity=WARNING,
      description='Dış hattaki bir çentik/kanal profil sınırından dar.',
      uses='Dış hat', reference=PROFILE_LIMIT,
      assumptions='Dış hattın dışa ve tekrar içe ötelenmesiyle kapanan dar çentikler aranır. '
                  'İşaretlenen bölgenin genişliği yaklaşıktır.',
      inputs=('accuracy',), requires_parts=True)
def notch_width(ctx, r, limit):
    found = []
    radius = limit / 2 - EPS
    for part in ctx.topology.parts:
        ctx.checkpoint()
        outline = Polygon(part.outline.polygon.exterior)
        closed = outline.buffer(radius, quad_segs=16).buffer(-radius, quad_segs=16)
        residue = closed.difference(outline)
        for g in getattr(residue, 'geoms', [residue]):
            if g.is_empty or g.geom_type != 'Polygon' or g.area <= radius * radius:
                continue
            width = 2 * maximum_inscribed_circle(g, ctx.accuracy).length
            found.append(ctx.finding(r, f'Yaklaşık {_fmt(width)} mm genişliğinde kenar çentiği, sınır {_fmt(limit)} mm.',
                                     f'Çentiği en az {_fmt(limit)} mm genişletin veya makine için doğrulayın.',
                                     measured=width, limit=limit, part=part.name, entities=part.outline.handles,
                                     marks=[Mark('area', _ring(g), f'≈{_fmt(width)} mm')]))
    return found


@rule('DFM-LAS-007', 'Malzeme ve sac kalınlığı', 'laser', severity=ERROR, needs_limit=False,
      description='Girilen değerler ayarlardaki malzeme listesi ve kalınlık aralığıyla karşılaştırılır.',
      uses='Ayar dosyasında tanımlı malzemeler ve kalınlık aralığı', reference=PROFILE_LIMIT,
      inputs=('thickness', 'range', 'material', 'materials'))
def material_scope(ctx, r, limit):
    if not ctx.profile.thickness_range and not ctx.profile.materials:
        raise NotEvaluated('Kontrol ayarlarında malzeme listesi veya kalınlık aralığı yok.')
    found = []
    missing = []
    if ctx.profile.thickness_range:
        low, high = ctx.profile.thickness_range
        if ctx.thickness is None:
            missing.append('Sac kalınlığı')
        elif not low - EPS <= ctx.thickness <= high + EPS:
            found.append(ctx.finding(r, f'{_fmt(ctx.thickness)} mm, ayarlardaki {_fmt(low)}–{_fmt(high)} mm aralığının dışında.',
                                     'Makine kapasitesini doğrulayın veya uygun kontrol ayarlarını açın.',
                                     measured=ctx.thickness, limit=high if ctx.thickness > high else low))
    if ctx.profile.materials:
        if not ctx.material.strip():
            missing.append('Malzeme')
        elif not ctx.material_in_profile():
            found.append(ctx.finding(r, f'“{ctx.material}” kontrol ayarlarındaki malzeme listesinde bulunamadı.',
                                     'Malzeme adını kontrol edin veya uygun kontrol ayarlarını açın.'))
    if missing and not found:
        raise NotEvaluated('Eksik bilgi: ' + ', '.join(missing) + '.')
    return found


@rule('DFM-LAS-008', 'Parçanın tablaya sığması', 'laser', severity=ERROR, needs_limit=False,
      description='Parça profilin kullanılabilir tabla ölçüsüne (90° döndürülmüş dahil) sığmıyor.',
      uses='Parçanın dıştan dışa eni ve boyu', reference=PROFILE_LIMIT,
      assumptions='Çizimdeki yön ve 90° dönüş kontrol edilir. Serbest açıda yerleşim ve bağlama payı kapsam dışıdır.',
      inputs=('table',), requires_parts=True)
def envelope(ctx, r, limit):
    size = ctx.profile.envelope
    if not size:
        raise NotEvaluated('Profilde tabla ölçüsü tanımlı değil.')
    width, height = sorted(size)
    found = []
    for part in ctx.topology.parts:
        ctx.checkpoint()
        minx, miny, maxx, maxy = part.outline.polygon.bounds
        a, b = sorted((maxx - minx, maxy - miny))
        if a > width + EPS or b > height + EPS:
            found.append(ctx.finding(r, f'{part.name} {_fmt(maxx - minx)} × {_fmt(maxy - miny)} mm; tabla {_fmt(size[0])} × {_fmt(size[1])} mm.',
                                     'Kullanılabilir tabla ölçüsünü ve farklı açıda yerleşimi doğrulayın.', part=part.name,
                                     marks=[Mark('area', _ring(part.outline.polygon))]))
    return found
