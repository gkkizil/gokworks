"""Rotating drum (kiln, dryer, mixer drum) on support rollers."""

from math import cos, radians, sqrt

from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

DRIVES = ('Silindir merkezinden', 'Destek tekerinden')
BEARINGS = {'Bilyalı / makaralı yatak': .005, 'Kaymalı yatak': .1}
WHEEL_PAIRS = {'Çelik / çelik': .5, 'Lastik / çelik': 7, 'Plastik / çelik': 2}
SURFACES = {'İdeal': 0, 'Pürüzsüz': .5, 'Kumlu': 1, 'Deformasyonlu ve kumlu': 2}
# fill -> (load lever factor c, inertia factor ck); a full drum carries no free load
FILLS = {'1/8': (5.25, .755), '2/8': (4.5, .67), '3/8': (3.75, .585), '4/8': (3, .5),
         '5/8': (2.2, .475), '6/8': (1.6, .45), '7/8': (1, .425), 'Tamamen dolu (yük gövdeyle döner)': (0, 0)}
WALLS = ('İnce cidarlı (boru)', 'Dolu silindir')

FIELDS = (
    choice('drive', 'Döndürme noktası', DRIVES,
           help='Motorun silindiri merkez milinden mi yoksa destek tekerinden mi çevirdiğini seçin.'),
    number('drum_d', 'Silindir dış çapı · mm', 1500, 'Tekerin bastığı yüzeyin dış çapını ölçün.'),
    number('drum_n', 'Silindir devri · 1/min', 10, 'Silindirin dakikada kaç tur atacağını girin.'),
    number('drum_m', 'Boş silindir ağırlığı · kg', 2000, 'İçine malzeme koymadan önceki ağırlığı girin.'),
    choice('wall', 'Gövde biçimi', WALLS, help='Kalkış yükü için boru şeklinde veya içi dolu gövdeyi seçin.'),
    number('load_m', 'İçindeki yük · kg', 1500, 'Tek seferde dönen malzemenin kaç kilo olduğunu girin.',
           positive=False, minimum=0),
    choice('fill', 'Doluluk', tuple(FILLS), '3/8',
           help='Malzemenin kapladığı hacmi seçin. Yarı dolu için 4/8 seçin.'),
    number('wheel_d', 'Destek tekeri çapı · mm', 300, 'Silindiri taşıyan tekerin dış çapını ölçün.'),
    number('support_angle', 'Tekerler arası açı · °', 60,
           'Silindir merkezinden iki tekerin merkezlerine çizilen doğrular arasındaki açıyı girin.',
           maximum=90),
    number('bearing_d', 'Teker yatak çapı · mm', 60,
           'Teker rulmanının veya burcunun oturduğu mil çapını girin.'),
    choice('bearing', 'Teker yatağı', tuple(BEARINGS),
           help='Tekerin rulmanlı mı yoksa kaymalı yataklı mı olduğunu seçin.'),
    choice('wheel_pair', 'Teker ve silindir', tuple(WHEEL_PAIRS),
           help='Tekerden döndürmede temas eden iki yüzeyin malzemesini seçin.'),
    choice('surface', 'Temas yüzeyi', tuple(SURFACES),
           help='Tekerden döndürmede tekerin bastığı yüzeyin durumunu seçin.'),
    RATIO, SAFETY, efficiency(),
)

FORMULAS = ('Yuvarlanma: <b>M1 = (mc+ml)·g/cos(β/2)·(f + ff)/1000</b> (yalnız tekerden tahrik)<br>'
            'Yatak: <b>M2 = (mc+ml)·g/cos(β/2)·μ·d2/2000</b><br>'
            'Yük devrilme momenti: <b>M3 = ml·D/2000·c</b> (tekerden tahrikte ×d1/D)<br>'
            '<b>P = (M1+M2+M3)·n1/9550·S/η</b>, n1 = n·D/d1 (tekerden) ya da n')


def compute(v):
    wheel = v['drive'] == DRIVES[1]
    mc, ml, d, d1 = v['drum_m'], v['load_m'], v['drum_d'], v['wheel_d']
    c, ck = FILLS[v['fill']]
    if c == 0:
        ml_free, mc_total = 0, mc + ml
    else:
        ml_free, mc_total = ml, mc
    weight = (mc + ml) * 9.81 / cos(radians(v['support_angle'] / 2))
    if wheel:
        r, grain = d1 / 2, SURFACES[v['surface']] / 2
        ff = sqrt(r ** 2 - r * (r - grain) ** 2 / (r + grain))
        m1 = weight * (WHEEL_PAIRS[v['wheel_pair']] + ff) / 1000
    else:
        ff, m1 = 0, 0
    m2 = weight * BEARINGS[v['bearing']] * v['bearing_d'] / 2000
    m3 = ml_free * d / 2000 * c * (d1 / d if wheel else 1)
    n1 = v['drum_n'] * d / d1 if wheel else v['drum_n']
    power = (m1 + m2 + m3) * n1 / 9550 / v['efficiency'] * v['safety']
    shell = mc_total * (d / 2000) ** 2 * (.5 if v['wall'] == WALLS[1] else 1)
    j = shell + ml_free * (d / 2000) ** 2 * ck
    rows = (('Yuvarlanma momenti M1 · Nm', m1), ('Yatak momenti M2 · Nm', m2), ('Yük momenti M3 · Nm', m3),
            ('Tahrik mili devri n1 · 1/min', n1), ('Silindir ve yük ataleti · kg·m²', j))
    return Output(power, n1 * v['ratio'], rows, jn2=j * v['drum_n'] ** 2, efficiency=v['efficiency'])


APP = App('drum', 'Döner silindir', 'Tambur ve fırın tahriki',
          FIELDS, compute, FORMULAS,
          'Kısmi dolu silindirde yükün kayma açısı doluluk tablosundaki katsayıyla alınır. '
          'Pürüzlü yüzeyde tanelerin üzerinden geçme direnci teker çapına göre eklenir.', 'start')
