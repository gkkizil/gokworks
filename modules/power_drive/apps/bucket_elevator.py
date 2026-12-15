"""Bucket elevator: lifting, scooping and friction power."""

from math import pi

from ..materials import BULK_NAMES, bulk
from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

TYPES = ('Kayışlı', 'Tek zincirli', 'Çift zincirli')
BUCKETS = ('Derin kepçe', 'Sığ kepçe', 'V kepçe')
SOURCES = ('Kapasiteyi gir', 'Kepçeden hesapla')
# metre-mass estimate factor by (type, V-bucket)
MASS_FACTOR = {('Kayışlı', False): 1, ('Kayışlı', True): 1.4, ('Tek zincirli', False): 1.1,
               ('Tek zincirli', True): 1.7, ('Çift zincirli', False): 1.7, ('Çift zincirli', True): 2.5}

# filling factor k by 0.244·a/(L·v)
FILL_STEPS = ((.05, .05), (.1, .18), (.15, .26), (.2, .36), (.25, .4), (.3, .45), (.35, .5), (.4, .53),
              (.45, .56), (.5, .6), (.55, .62), (.6, .63), (.65, .64), (.7, .65), (.75, .68), (.8, .69),
              (.85, .7), (.9, .71), (.95, .72), (1, .73), (1.1, .75), (1.3, .77), (1.5, .78))
# scooping resistance by material class: speed steps and linear extension beyond the last step
SCOOP = {
    1: (((.6, 10), (.8, 13), (1, 16), (1.2, 20), (1.4, 30), (1.6, 40), (1.7, 55), (1.8, 70), (1.9, 80),
         (2, 95), (2.1, 120), (2.2, 140), (2.3, 170), (2.4, 200)), 300),
    2: (((.6, 13), (.8, 15), (1, 20), (1.2, 25), (1.4, 40), (1.6, 60), (1.7, 70), (1.8, 85), (1.9, 105),
         (2, 120), (2.1, 150), (2.2, 165), (2.3, 195), (2.4, 220)), 250),
    # 2.2 m/s: 195 (a source table carries 295, out of line with 175 and 220 beside it)
    3: (((.6, 20), (.8, 30), (1, 40), (1.2, 50), (1.4, 65), (1.6, 85), (1.7, 100), (1.8, 115), (1.9, 130),
         (2, 150), (2.1, 175), (2.2, 195), (2.3, 220), (2.4, 240)), 225),
    4: (((.3, 20), (.4, 25), (.5, 30), (.6, 35), (.8, 45), (1, 60), (1.2, 80), (1.4, 110), (1.6, 145),
         (1.7, 165), (1.8, 185), (1.9, 210), (2, 230), (2.1, 260), (2.2, 280), (2.3, 320), (2.4, 340)), 250),
    5: (((.3, 30), (.4, 40), (.5, 45), (.6, 60), (.8, 80), (1, 105), (1.2, 135), (1.4, 180), (1.6, 240),
         (1.7, 270), (1.8, 320), (1.9, 360)), 400),
}

FIELDS = (
    choice('type', 'Kova bağlantısı', TYPES, help='Kovaları taşıyan kayış veya zincir düzenini seçin.'),
    choice('bucket', 'Kova biçimi', BUCKETS, help='Kullandığınız kepçenin şeklini seçin.'),
    choice('material', 'Taşınan malzeme', BULK_NAMES,
           help='Kovanın dolarken karşılaştığı direnç malzemeye göre değişir.'),
    choice('source', 'Kapasite hesabı', SOURCES,
           help='Saatlik ton miktarını biliyorsanız doğrudan girin. Aksi halde kepçeden hesaplayın.'),
    number('capacity', 'Saatlik yük · t/h', 60,
           'Kapasiteyi kendiniz giriyorsanız saatte kaç ton taşınacağını yazın.'),
    number('bucket_v', 'Bir kovanın hacmi · L', 4,
           'Kepçeden hesapta tek kovanın tam dolu hacmini litre olarak girin.'),
    number('bucket_fill', 'Kova doluluk oranı', '0,7', 'Kepçeden hesapta örneğin %70 doluluk için 0,7 girin.',
           maximum=1),
    number('spacing', 'Kova aralığı · m', '0,25',
           'Ardışık iki kovanın aynı bağlantı noktaları arasını ölçün.'),
    number('mouth', 'Kova ağzı boyu · m', '0,25',
           'Doldurma hesabı için kepçe çizimindeki ağız uzunluğunu girin.'),
    number('speed', 'Kova hızı · m/s', '1,2', 'Kayışın veya zincirin saniyede aldığı yolu girin.'),
    number('height', 'Kaldırma yüksekliği · m', 20,
           'Malzemenin alındığı ve boşaltıldığı yerler arasındaki düşey mesafeyi girin.'),
    number('mass_m', 'Kovalı kayış veya zincir · kg/m', 20,
           'Tek koldaki bir metre kayışın ya da zincirin boş kovalarla toplam ağırlığını girin.'),
    number('tension', 'İlk gergi kuvveti · N', 1000,
           'Çalışmaya başlamadan önce her kola uygulanan gergi kuvvetini girin.', positive=False,
           minimum=0),
    number('drum_d', 'Tambur veya dişli çapı · mm', 500,
           'Kayışta çekici tamburun çapını, zincirde dişlinin bölüm çapını girin.'),
    RATIO, SAFETY, efficiency(),
)

FORMULAS = ('Kepçeden kapasite: <b>Q = m·φ·v/a·3,6</b> (m = kepçedeki malzeme kütlesi)<br>'
            'Doldurma gücü: <b>Pd = k·K·Q/3,6</b> W (k: a/(L·v), K: malzeme sınıfı ve hız)<br>'
            'Sürtünme gücü: <b>Ps = h·g·0,07·(Q/3,6 + (2w + 2Fg/(h·g))·v)</b> W<br>'
            'Kaldırma gücü: <b>Pk = Q/3,6·g·h</b> W<br>'
            '<b>P = (Pd + Ps + Pk)·S/(1000·η)</b>, kalkış için ≈ <b>1,5·P</b>')


def fill_factor(ratio):
    return next((k for limit, k in FILL_STEPS if ratio <= limit), .8)


def scoop_resistance(cls, speed):
    steps, slope = SCOOP[cls]
    for limit, value in steps:
        if speed <= limit:
            return value
    last_v, last = steps[-1]
    return last + (speed - last_v) * slope


def compute(v):
    material = bulk(v['material'])
    speed, height = v['speed'], v['height']
    rows, warnings = [], []
    if v['source'] == SOURCES[1]:
        mass = v['bucket_v'] / 1000 * material['gamma'] * 1000 / 9.81
        q = mass * v['bucket_fill'] * speed / v['spacing'] * 3.6
        rows.append(('Kepçedeki malzeme · kg', mass))
    else:
        q = v['capacity']
    limit = 2.5 if v['type'] == TYPES[0] else 1.2
    if speed > limit:
        warnings.append(f'{v["type"]} elevatörde {limit:g} m/s üstü hız önerilmez.')
    ratio = .244 * v['spacing'] / v['mouth'] / speed
    k = fill_factor(ratio)
    resistance = scoop_resistance(material['cls'], speed)
    p_scoop = k * resistance * q / 3.6
    p_friction = height * 9.81 * .07 * (q / 3.6 + (2 * v['mass_m'] + 2 * v['tension'] / height / 9.81) * speed)
    p_lift = q / 3.6 * 9.81 * height
    power = (p_scoop + p_friction + p_lift) * v['safety'] / 1000 / v['efficiency']
    factor = MASS_FACTOR[(v['type'], v['bucket'] == BUCKETS[2])]
    rows += [('Kapasite Q · t/h', q), ('Doldurma katsayısı k', k), ('Doldurma direnci K', resistance),
             ('Doldurma gücü · kW', p_scoop / 1000), ('Sürtünme gücü · kW', p_friction / 1000),
             ('Kaldırma gücü · kW', p_lift / 1000), ('Kalkış gücü ≈ 1,5·P · kW', 1.5 * power),
             ('Önerilen gergi kuvveti · N', max(300, p_scoop / speed / 3)),
             ('Tahmini kol kütlesi · kg/m', max(15, round(factor * ((q - 60) / 290 * 5 + 17))))]
    n_out = 60000 * speed / (pi * v['drum_d']) * v['ratio']
    return Output(power, n_out, tuple(rows), tuple(warnings), efficiency=v['efficiency'], velocity=speed)


APP = App('bucket_elevator', 'Kovalı elevatör', 'Kovayla dik taşıma',
          FIELDS, compute, FORMULAS,
          'Doldurma direnci malzeme sınıfına ve hıza göre tablodan alınır; tablo sonunda doğrusal uzatılır. '
          'Kalkışta motor yaklaşık 1,5 kat güç ister.')
