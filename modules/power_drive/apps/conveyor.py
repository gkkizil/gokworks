"""Belt and chain conveyors for unit loads and bulk material."""

from math import cos, floor, pi, radians, sin, sqrt, tan

from ..materials import BULK_NAMES, bulk
from ..motor import linear_jn2
from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

LOADS = ('Parça yük', 'Dökme yük')
# conveyor type -> rolling lever arm f (mm, roller conveyor) or sliding friction μ
TYPES = {
    'Lastik bantlı, taşıyıcı makaralı': 7,
    'Sac üzerinde kayan plastik bant': .25,
    'Çelik üzerinde çelik zincir': .1,
    'Çelik üzerinde tahta palet zincir': .5,
    'Çelik üzerinde plastik zincir': .25,
}
TYPE_NAMES = tuple(TYPES)
BEARINGS = {'Bilyalı / masuralı': .005, 'Kaymalı yatak': .1, 'Kuru sürtünme': .2}
SITES = {'Temiz': 1.2, 'Çok temiz': 1, 'Tozlu': 2}
TROUGHS = ('Düz bant', 'İki makaralı oluk', 'Üç makaralı oluk')

FIELDS = (
    choice('load', 'Yük türü', LOADS,
           help='Kutu gibi tek tek taşınan yükler için parça, kum gibi malzemeler için dökme yük seçin.'),
    choice('type', 'Bant veya zincir tipi', TYPE_NAMES,
           help='Bandın ya da zincirin neyin üzerinde yürüdüğünü seçin. Dökme yükte makaralı lastik bant kullanılır.'),
    number('angle', 'Bant eğimi · °', 0,
           'Yatay bant için 0 girin. Yukarı çıkan bantta yatayla yaptığı açıyı girin.', positive=False,
           minimum=0, maximum=60),
    number('speed', 'Bant hızı · m/s', .5, 'Bandın bir saniyede aldığı yolu metre olarak girin.'),
    number('length', 'Hat uzunluğu · m', 10, 'İki uç tamburun merkezleri arasındaki mesafeyi girin.'),
    number('belt_mass', 'Bant veya zincir ağırlığı · kg/m', 5,
           'Bir metre boş bant ya da zincirin kaç kilo geldiğini girin.'),
    number('part_mass', 'Bir parçanın ağırlığı · kg', 20,
           'Parça yükte ambalajıyla birlikte tek parçayı tartın.'),
    number('spacing', 'En kısa parça aralığı · m', 1,
           'Arka arkaya gelen iki parçanın ön kenarları arasındaki en kısa mesafeyi girin.'),
    number('capacity', 'Saatlik yük · t/h', 50, 'Dökme yükte bir saatte taşınacak ton miktarını girin.'),
    number('roller_d', 'Makara dış çapı · mm', 89, 'Bandı taşıyan makaranın dışından ölçün.'),
    number('roller_bearing_d', 'Makara rulman/burç çapı · mm', 20,
           'Makaranın mile oturduğu yerdeki çapı girin.'),
    choice('bearing', 'Makara yatağı', tuple(BEARINGS),
           help='Makaranın rulmanla mı yoksa mil üzerinde kayarak mı döndüğünü seçin.'),
    choice('site', 'Ortam temizliği', tuple(SITES),
           help='Kir ve toz hareketi zorlaştırır. Hattın çalıştığı ortamı seçin.'),
    number('drum_d', 'Tambur veya dişli çapı · mm', 300,
           'Bandı çeken tamburun dış çapını ya da zincir dişlisinin bölüm çapını girin.'),
    RATIO, SAFETY, efficiency('0,8'),
    number('rollers', 'Makara sayısı', 20, 'Kalkışta dönmeye başlayan tüm taşıyıcı makaraları sayın.',
           positive=False, minimum=0),
    number('roller_m', 'Bir makaranın ağırlığı · kg', 3,
           'Kalkış hesabı için tek makaranın dönen kısmını tartın.', positive=False, minimum=0),
    number('drums', 'Tambur sayısı', 2, 'Kalkışta birlikte dönen tamburları sayın.', positive=False,
           minimum=0),
    number('drum_m', 'Bir tamburun ağırlığı · kg', 40, 'Kalkış hesabı için tek tamburun ağırlığını girin.',
           positive=False, minimum=0),
    choice('material', 'Dökme malzeme', BULK_NAMES,
           help='Bandın ne kadar taşıyabildiğini görmek için malzemeyi seçin.'),
    number('belt_w', 'Bant genişliği · mm', 800, 'Bandı düz açıp bir kenardan diğerine ölçün (500–3 000 mm).',
           minimum=500, maximum=3000),
    choice('trough', 'Makara düzeni', TROUGHS,
           help='Bandın düz mü yoksa iki veya üç makarayla oluk şeklinde mi taşındığını seçin.'),
    number('middle_l', 'Orta makara boyu · mm', 315,
           'Üç makaralı düzende ortadaki düz makaranın boyunu girin.', positive=False, minimum=0),
    number('trough_angle', 'Yan makara açısı · °', 30,
           'Bandı çukur yapan yan makaraların yatayla yaptığı açıyı girin.', maximum=85),
    number('fill', 'Yükleme düzeni', '0,9',
           'Düzensiz beslemede 0,5’e, düzenli ve kesintisiz beslemede 1’e yakın bir değer girin.',
           minimum=.5, maximum=1),
)

FORMULAS = ('Yük kütlesi: parça <b>m′ = mp/L·⌊L/a + 1⌋</b>, dökme <b>m′ = Q·1000/(3600·V)</b> kg/m<br>'
            'Makaralı: <b>F = c·(2mb + m′)·L·g·cos α·2/dm·(μ·dy/2 + f) + m′·g·L·sin α</b><br>'
            'Kayan bant: <b>F = c·(2mb + m′)·L·g·cos α·μ + m′·g·L·sin α</b><br>'
            'Zincir: <b>F = c·m′·L·g·cos α·μ + m′·g·L·sin α</b><br>'
            '<b>P = F·V/1000·S/η</b>, <b>n = 60 000·V/(π·D)·i</b><br>'
            'Kapasite: <b>A = ¼(lm + (b−lm)cos λ)²·tan β + ½(lm + ½(b−lm)cos λ)(b−lm)sin λ</b>, '
            '<b>Q = φ·k·V·A·γ·360</b>')


def bulk_capacity(v, material):
    """Theoretical belt capacity t/h for the trough cross-section."""
    bb = v['belt_w']
    b = .9 * bb - 50 if bb < 2000 else bb - 250
    trough = v['trough']
    lm = v['middle_l'] if trough == TROUGHS[2] else 0
    lam = 0 if trough == TROUGHS[0] else radians(v['trough_angle'])
    if lm > b:
        raise ValueError('Orta makara boyu yüklü bant genişliğinden büyük olamaz.')
    beta = radians(material['repose'])
    a1 = .25 * (lm + (b - lm) * cos(lam)) ** 2 * tan(beta)
    a2 = .5 * (lm + .5 * (b - lm) * cos(lam)) * (b - lm) * sin(lam)
    area = a1 + a2
    al = radians(v['angle'])
    if cos(al) < cos(beta):
        if a2 == 0:
            raise ValueError('Eğim malzemenin yığılma açısından büyük; malzeme düz bantta geri kayar.')
        k = 1 - a1 / area
    else:
        k = 1 - a1 / area * (1 - sqrt((cos(al) ** 2 - cos(beta) ** 2) / (1 - cos(beta) ** 2)))
    volume = v['fill'] * k * v['speed'] * area / 1e6
    return volume * material['gamma'] * 360, area


def compute(v):
    bulk_load = v['load'] == LOADS[1]
    kind = TYPE_NAMES[0] if bulk_load else v['type']
    coeff = TYPES[kind]
    speed, length, al = v['speed'], v['length'], radians(v['angle'])
    warnings, rows = [], []
    if bulk_load:
        load_per_m = v['capacity'] * 1000 / 3600 / speed
        material = bulk(v['material'])
        capacity, area = bulk_capacity(v, material)
        rows += [('Kesit alanı · mm²', area), ('Bant kapasitesi · t/h', capacity)]
        if capacity < v['capacity']:
            warnings.append(f'İstenen {v["capacity"]:g} t/h, bandın taşıyabileceği ≈ {capacity:.1f} t/h '
                            'değerinden büyük. Bant genişliğini ya da hızı artırın.')
    else:
        if v['spacing'] > length:
            raise ValueError('Parça aralığı konveyör boyundan büyük olamaz.')
        load_per_m = v['part_mass'] / length * floor(length / v['spacing'] + 1)
    site, mb = SITES[v['site']], v['belt_mass']
    lift = load_per_m * 9.81 * length * sin(al)
    if kind == TYPE_NAMES[0]:
        force = site * ((2 * mb + load_per_m) * cos(al) * length * 9.81 * 2 / v['roller_d']
                        * (BEARINGS[v['bearing']] * v['roller_bearing_d'] / 2 + coeff)) + lift
    elif kind == TYPE_NAMES[1]:
        force = site * ((2 * mb + load_per_m) * cos(al) * length * 9.81 * coeff) + lift
    else:
        force = site * (load_per_m * cos(al) * length * 9.81 * coeff) + lift
    power = force * speed / 1000 * v['safety'] / v['efficiency']
    n_out = 60000 * speed / (pi * v['drum_d']) * v['ratio']
    moving = (2 * mb + load_per_m) * length
    if kind == TYPE_NAMES[0]:
        moving += .5 * v['rollers'] * v['roller_m']
    moving += .5 * v['drums'] * v['drum_m']
    rows = [('Hattaki yük · kg/m', load_per_m), ('Çekme kuvveti F · N', force),
            ('Tambur momenti · Nm', force * v['drum_d'] / 2000)] + rows
    return Output(power, n_out, tuple(rows), tuple(warnings), jn2=linear_jn2(moving, speed),
                  efficiency=v['efficiency'], velocity=speed)


APP = App('conveyor', 'Konveyör', 'Bant ve zincirle taşıma',
          FIELDS, compute, FORMULAS,
          'Yük bant boyunca düzgün dağılmış kabul edilir. Tamburların ve makaraların ataleti yalnız kalkış '
          'süresine girer. Dökme yük kapasitesi eğimde malzeme kaymasıyla azaltılır.', 'start')
