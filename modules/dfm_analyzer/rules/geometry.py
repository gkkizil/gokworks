"""DFM-GEO: geometry hygiene. Facts about the drawing, independent of the machine."""

from .base import rule, Mark, NotEvaluated, ERROR, WARNING, INFO


def _fmt(value):
    return f'{value:.3f}'.rstrip('0').rstrip('.').replace('.', ',')


@rule('DFM-GEO-001', 'Kapanmayan kesim hattı', 'geometry', severity=ERROR, needs_limit=False,
      description='Bir kesim hattının uçları birleşmiyor.', uses='Açık çizgi ve yayların uçları',
      assumptions='Birleştirme sınırının dışındaki açık uçlar işaretlenir.', inputs=('join', 'closure'))
def open_contour(ctx, r, limit):
    found = []
    for point, gap, handle in ctx.topology.open_ends:
        text = f' En yakın açık uç {_fmt(gap)} mm uzakta.' if gap is not None else ''
        found.append(ctx.finding(r, f'Kesim hattının ucu açık.{text}',
                                 'Çizimde uçları birleştirin. Yardımcı bir çizgiyse katmanını kontrolden çıkarın.',
                                 measured=gap, marks=[Mark('point', [point], 'açık uç')], entities=[handle]))
    for handles, points in ctx.topology.open_paths:
        if any(f.entities and f.entities[0] in handles for f in found):
            continue
        found.append(ctx.finding(r, 'Kesim hattı kapanmıyor.', 'Çizimde açık kalan uçları birleştirin.',
                                 marks=[Mark('path', points)], entities=handles))
    return found


@rule('DFM-GEO-002', 'Çizgi uçları arasında boşluk', 'geometry', severity=WARNING, needs_limit=False,
      description='Birbirine çok yakın çizgi uçları kontrol sırasında birleşik sayılır.', uses='Birbirine yakın çizgi uçları',
      assumptions='Yalnız karşılıklı en yakın iki uç birleştirilir. Birleştirme sadece kontrol sırasında yapılır.',
      inputs=('join', 'closure'))
def bridged_gaps(ctx, r, limit):
    tolerance = ctx.profile.closure_tolerance
    return [ctx.finding(r, f'Çizgi uçları arasında {_fmt(gap)} mm boşluk var. Kontrolde uçlar birleşik sayıldı.',
                        'Kesimden önce çizimde açık uçları birleştirin veya kesim yazılımınızda bağlantıyı doğrulayın.',
                        measured=gap, limit=tolerance, marks=[Mark('line', [a, b], f'{_fmt(gap)} mm')], entities=handles)
            for a, b, gap, handles in ctx.topology.bridged]


@rule('DFM-GEO-003', 'Aynı uçta birleşen çizgiler', 'geometry', severity=ERROR, needs_limit=False,
      description='Bir noktada ikiden fazla kesim çizgisi birleşiyor.', uses='Kesim hattının uç noktaları',
      assumptions='Kopya çizgi veya kesim hattına değen yardımcı çizgi olabilir.', inputs=('join',))
def branches(ctx, r, limit):
    return [ctx.finding(r, f'{len(handles)} kesim çizgisi aynı noktada birleşiyor.',
                        'Fazla çizgiyi silin. Yardımcı çizgiyse onu ayrı bir katmana alıp kontrolden çıkarın.',
                        marks=[Mark('point', [p], 'dallanma')], entities=handles)
            for p, handles in ctx.topology.branches]


@rule('DFM-GEO-004', 'Sıfıra yakın çizgi boyu', 'geometry', severity=WARNING, needs_limit=False,
      description='Kontrol, 0,001 mm’den kısa öğeleri kesim hattına katmaz.', uses='Tüm kesim çizgileri',
      inputs=('join',))
def zero_length(ctx, r, limit):
    return [ctx.finding(r, 'Çok kısa bir çizim öğesi kontrole alınmadı.', 'Gereksizse çizimden silin.',
                        marks=[Mark('point', [p])], entities=[h]) for h, p in ctx.topology.zero_length]


@rule('DFM-GEO-005', 'Kopya çizgiler', 'geometry', severity=WARNING, needs_limit=False,
      description='Aynı konumdaki kopyalar kontrol sırasında bir kez sayılır.', uses='Tüm kesim çizgileri',
      assumptions='Aynı nokta dizisine yuvarlanan çizgiler kopya sayılır.', inputs=('join',))
def duplicates(ctx, r, limit):
    return [ctx.finding(r, 'Aynı kesim hattı iki kez çizilmiş.',
                        'Makinenin aynı yeri iki kez kesmemesi için çizimdeki kopyayı silin.',
                        marks=[Mark('path', points)], entities=[h, of])
            for h, of, points in ctx.topology.duplicates]


@rule('DFM-GEO-006', 'Üst üste binen çizgiler', 'geometry', severity=ERROR, needs_limit=False,
      description='İki kesim hattı bir bölümde aynı yolu izliyor.', uses='Kesim hatlarının üst üste binen bölümleri',
      inputs=('accuracy',))
def overlaps(ctx, r, limit):
    return [ctx.finding(r, f'Kesim çizgileri {_fmt(length)} mm boyunca üst üste biniyor.',
                        'Fazla çizgiyi silin. Ortak hat kesimi yapacaksanız kesim yazılımınızda tanımlayın.',
                        measured=length, marks=[Mark('path', p) for p in pieces], entities=handles)
            for handles, pieces, length in ctx.topology.overlaps]


@rule('DFM-GEO-007', 'Kendine değen kesim hattı', 'geometry', severity=ERROR, needs_limit=False,
      description='Bir kesim hattı kendi üzerinden geçiyor veya kendine değiyor.', uses='Kapalı ve açık kesim hatları',
      inputs=('accuracy',))
def self_intersections(ctx, r, limit):
    return [ctx.finding(r, 'Kesim hattı kendi üzerinden geçiyor veya kendine değiyor.',
                        'Çizimde hattın çakışan bölümlerini düzeltin.',
                        marks=[Mark('point', [p], 'kesişim') for p in points[:10]], entities=[h])
            for h, points in ctx.topology.self_intersections]


@rule('DFM-GEO-008', 'Birbirine değen kesim hatları', 'geometry', severity=ERROR, needs_limit=False,
      description='İki ayrı kesim hattı kesişiyor veya birbirine değiyor.', uses='Ayrı kesim hatları', inputs=('accuracy',))
def crossings(ctx, r, limit):
    return [ctx.finding(r, f'İki kesim hattı {len(points)} noktada kesişiyor veya değiyor.',
                        'Kesim hatlarını ayırın. Dış kenara açılan bir çentikse onu dış hatta birleştirin.',
                        marks=[Mark('point', [p], 'kesişim') for p in points[:10]], entities=handles)
            for handles, points in ctx.topology.crossings]


@rule('DFM-GEO-009', 'Kesimde ayrılan iç parça', 'geometry', severity=WARNING, needs_limit=False,
      description='Bir boşluğun içindeki parça kesimden sonra serbest kalır.', uses='Birbirinin içine yerleştirilmiş kesim hatları',
      assumptions='Ayrı parça olarak bilinçli yerleştirilmiş olabilir.', requires_parts=True)
def islands(ctx, r, limit):
    return [ctx.finding(r, f'{p.name} kesimden sonra boşluğun içinde serbest kalır.',
                        'Yerinde kalması gerekiyorsa küçük bir bağlantı bırakın. Ayrı kesilecekse yerleşimi doğrulayın.',
                        marks=[Mark('area', list(p.outline.polygon.exterior.coords))], entities=p.outline.handles,
                        part=p.name)
            for p in ctx.topology.parts if p.island]


@rule('DFM-GEO-010', 'Çok kısa çizgi parçaları', 'geometry', severity=INFO, needs_limit=False,
      description='Çizimde sınırdan kısa düz çizgileri arar. Eğrilerden üretilen çizgileri saymaz.',
      uses='Çizimdeki düz çizgi parçaları', inputs=('join', 'short'))
def short_segments(ctx, r, limit):
    items = ctx.topology.short_segments
    if not items:
        return []
    limit_mm = ctx.profile.short_segment
    shortest = min(items, key=lambda s: s[3])
    return [ctx.finding(r, f'{len(items)} çizgi parçası {_fmt(limit_mm)} mm’den kısa. En kısa ölçü {_fmt(shortest[3])} mm.',
                        'Gereksiz kısa çizgileri birleştirin. Tasarım gereği kısaysa kesim ayarlarınızda değerlendirin.',
                        measured=shortest[3], limit=limit_mm,
                        marks=[Mark('line', [a, b]) for _, a, b, _ in items[:50]], entities=sorted({s[0] for s in items}))]


@rule('DFM-GEO-011', 'DXF nesnelerinin okunması', 'geometry', severity=INFO, needs_limit=False,
      description='Desteklenmeyen veya okunamayan DXF nesneleri.', uses='Tüm DXF nesneleri')
def unsupported(ctx, r, limit):
    if ctx.drawing.unsupported:
        details = ' · '.join(f'{n} {k} ({layer or "katman yok"}): {reason}' for k, layer, reason, n in ctx.drawing.unsupported)
        raise NotEvaluated('Çizimde okunamayan veya desteklenmeyen öğeler var. ' + details)
    return []


@rule('DFM-GEO-012', 'Olağan dışı parça boyu', 'geometry', severity=INFO, needs_limit=False,
      description='İsteğe bağlı birim gözden geçirmesi için çok küçük veya çok büyük parçaları işaretler.',
      uses='Parçanın çizim eksenlerindeki en büyük dış ölçüsü',
      reference='Genel boyut kontrolü için seçilmiş eşikler.',
      assumptions='En büyük dış ölçü 0,5 mm’den küçük veya 20 m’den büyükse işaretlenir.',
      inputs=('units',), requires_parts=True)
def units(ctx, r, limit):
    found = []
    for p in ctx.topology.parts:
        minx, miny, maxx, maxy = p.outline.polygon.bounds
        size = max(maxx - minx, maxy - miny)
        if size < .5 or size > 20000:
            found.append(ctx.finding(r, f'{p.name} en büyük ölçüsü {_fmt(size)} mm.',
                                     'Çizimi kaydederken doğru ölçü birimini kullandığınızı kontrol edin.', measured=size, part=p.name,
                                     marks=[Mark('area', list(p.outline.polygon.exterior.coords))]))
    return found


@rule('DFM-GEO-013', 'Kapalı parça hattı', 'geometry', severity=ERROR, needs_limit=False,
      description='Bir parçayı kontrol etmek için kapalı bir dış hat gerekir.', uses='Parçaların kapalı dış hatları')
def no_parts(ctx, r, limit):
    if ctx.topology.parts:
        return []
    return [ctx.finding(r, 'Kapalı parça hattı bulunamadı. Parça ölçüleri kontrol edilemedi.',
                        'Önce açık uçları ve kesişen çizgileri düzeltin.')]
