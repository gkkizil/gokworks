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
    choice('load', 'Yük tipi', LOADS),
    choice('type', 'Konveyör tipi', TYPE_NAMES, help='Dökme yükte lastik bantlı makaralı konveyör alınır.'),
    number('angle', 'Eğim açısı · °', 0, positive=False, minimum=0, maximum=60),
    number('speed', 'Bant hızı V · m/s', .5),
    number('length', 'Konveyör boyu L · m', 10),
    number('belt_mass', 'Bant / zincir kütlesi · kg/m', 5, 'Metre başına bant ya da zincir kütlesi.'),
    number('part_mass', 'Tek parça kütlesi · kg', 20, 'Parça yük.'),
    number('spacing', 'Parçalar arası en kısa aralık · m', 1, 'Parça yük. Hat üzerindeki parça sayısını verir.'),
    number('capacity', 'Kapasite · t/h', 50, 'Dökme yük.'),
    number('roller_d', 'Taşıyıcı makara çapı · mm', 89, 'Makaralı konveyör.'),
    number('roller_bearing_d', 'Makara yatak çapı · mm', 20, 'Makaralı konveyör.'),
    choice('bearing', 'Makara yataklaması', tuple(BEARINGS)),
    choice('site', 'Ortam', tuple(SITES), help='Kir ve toz direnç katsayısını büyütür.'),
    number('drum_d', 'Tahrik tamburu / dişlisi çapı D · mm', 300),
    RATIO, SAFETY, efficiency('0,8'),
    number('rollers', 'Makara sayısı (kalkış)', 20, 'Kalkış süresi için; makaralı konveyör.',
           positive=False, minimum=0),
    number('roller_m', 'Bir makaranın kütlesi · kg', 3, 'Kalkış süresi için.', positive=False, minimum=0),
    number('drums', 'Tambur sayısı (kalkış)', 2, positive=False, minimum=0),
    number('drum_m', 'Bir tamburun kütlesi · kg', 40, positive=False, minimum=0),
    choice('material', 'Dökme malzeme', BULK_NAMES, help='Kapasite denetimi için; dökme yük.'),
    number('belt_w', 'Bant genişliği · mm', 800, 'Kapasite denetimi (500–3000 mm).', minimum=500, maximum=3000),
    choice('trough', 'Oluk biçimi', TROUGHS),
    number('middle_l', 'Orta makara boyu · mm', 315, 'Üç makaralı oluk.', positive=False, minimum=0),
    number('trough_angle', 'Oluk açısı λ · °', 30, 'İki ya da üç makaralı oluk.', maximum=85),
    number('fill', 'Yükleme–boşaltma verimi', '0,9', 'Bandın ne kadar düzgün yüklendiği (0,5–1).',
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


APP = App('conveyor', 'Konveyör', 'Bantlı ya da zincirli konveyörün parça ve dökme yük için tahrik gücü.',
          FIELDS, compute, FORMULAS,
          'Yük bant boyunca düzgün dağılmış kabul edilir. Tamburların ve makaraların ataleti yalnız kalkış '
          'süresine girer. Dökme yük kapasitesi eğimde malzeme kaymasıyla azaltılır.', 'start')
