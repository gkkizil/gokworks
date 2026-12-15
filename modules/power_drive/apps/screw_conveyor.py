"""Screw (auger) conveyor after DIN 15262 sizes."""

from math import pi, radians, sin

from ..materials import BULK_NAMES, bulk
from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

# DIN 15262 diameter -> pitch, mm
SIZES = {160: 160, 200: 200, 250: 250, 315: 300, 400: 355, 500: 400, 630: 450, 800: 500, 1000: 560}
MODES = ('Devir girilir', 'Kapasite girilir')
# inclination steps (°) -> capacity factor
INCLINE = ((2.5, 1), (7.5, .9), (12.5, .8), (17.5, .7), (25, .65), (35, .6), (45, .55))
# screw diameter upper limits and speed lines (value at 90°, value at 0°): max, mean for heavy | light, min
DIAMETERS = (125, 175, 225, 275, 350, 450, 550)
SPEED_MAX = (((500, 105), (720, 150)), ((280, 100), (430, 150)), ((270, 100), (400, 150)),
             ((270, 85), (380, 120)), ((240, 85), (340, 120)), ((110, 65), (160, 95)),
             ((110, 65), (160, 95)), ((70, 50), (125, 75)))
SPEED_MEAN = (((300, 60), (450, 90)), ((180, 65), (260, 90)), ((170, 65), (240, 90)),
              ((160, 50), (220, 70)), ((140, 50), (200, 70)), ((70, 40), (100, 60)),
              ((70, 40), (100, 60)), ((50, 35), (75, 45)))
SPEED_MIN = ((120, 24), (70, 24), (65, 24), (75, 24), (50, 20), (35, 20), (35, 20), (25, 15))

FIELDS = (
    choice('material', 'Taşınan malzeme', BULK_NAMES,
           help='Malzeme seçimi önerilen doluluğu ve devri belirler.'),
    number('diameter', 'Helezon dış çapı · mm', 315, 'Vida kanatlarının dışından ölçün (en az 80 mm).',
           minimum=80),
    number('pitch', 'Helezon adımı · mm', 300, 'Ardışık iki kanat arasını mil boyunca ölçün.'),
    number('length', 'Taşıma mesafesi · m', 10, 'Girişten çıkışa kadar olan uzunluğu mil boyunca ölçün.'),
    number('angle', 'Helezon eğimi · °', 0, 'Yatay için 0, dik taşıma için 90 girin.', positive=False,
           minimum=0, maximum=90),
    number('fill', 'Doluluk · %', 25,
           'Ağır ve aşındırıcı malzemede %13–25, hafif malzemede %32–40 ile başlayın.', maximum=100),
    choice('mode', 'Bilinen değer', MODES,
           help='Devri biliyorsanız kapasiteyi, kapasiteyi biliyorsanız devri hesaplatın.'),
    number('screw_n', 'Helezon devri · 1/min', 60,
           'Devir girilir seçiliyse vidanın dakikada kaç tur attığını girin.'),
    number('capacity', 'Saatlik yük · t/h', 20,
           'Kapasite girilir seçiliyse saatte kaç ton taşınacağını girin.'),
    RATIO, SAFETY, efficiency(),
)

FORMULAS = ('Kapasite: <b>Q = 60·π·D²/4·S·n·φ·γ·c / g</b> t/h (c: eğim katsayısı)<br>'
            'Güç: <b>P = Q·g·L/3670·(w + sin β)·S/η</b> (w: malzeme hareket direnci)<br>'
            'Önerilen devir eğimle doğrusal: <b>n = (n90 − n0)/90·β + n0</b>')


def incline_factor(angle):
    return next((c for limit, c in INCLINE if angle <= limit), .5)


def speed_band(diameter, angle, heavy):
    index = next((i for i, d in enumerate(DIAMETERS) if diameter < d), len(DIAMETERS))
    line = lambda pair: (pair[0] - pair[1]) / 90 * angle + pair[1]
    side = 0 if heavy else 1
    return line(SPEED_MIN[index]), line(SPEED_MEAN[index][side]), line(SPEED_MAX[index][side])


def suggested_pitch(diameter, heavy):
    if diameter in SIZES:
        return SIZES[diameter]
    return round(.8 * diameter) if diameter >= 300 or heavy else diameter


def compute(v):
    material = bulk(v['material'])
    d, s, angle = v['diameter'] / 1000, v['pitch'] / 1000, v['angle']
    c = incline_factor(angle)
    gamma = material['gamma']
    per_rev = 60 * pi * d ** 2 / 4 * s * v['fill'] / 100 * gamma * c   # kN/h per 1/min
    if v['mode'] == MODES[0]:
        n = v['screw_n']
        q_kn = per_rev * n
    else:
        q_kn = v['capacity'] * 9.81
        n = q_kn / per_rev
    power = q_kn * v['length'] / 3670 * (material['w'] + sin(radians(angle))) * v['safety'] / v['efficiency']
    low, mean, high = speed_band(v['diameter'], angle, material['heavy'])
    warnings = []
    if n > high:
        warnings.append(f'Helezon devri {n:.0f} 1/min, bu çap ve eğim için önerilen en yüksek '
                        f'≈ {high:.0f} 1/min değerini aşıyor.')
    if v['fill'] > material['screw_fill'] * 1.5:
        warnings.append(f'%{v["fill"]:g} doluluk bu malzeme için yüksek; önerilen ≈ %{material["screw_fill"]}.')
    rows = (('Kapasite · t/h', q_kn / 9.81), ('Helezon devri · 1/min', n), ('Eğim katsayısı c', c),
            ('Malzeme hareket direnci w', material['w']),
            ('Önerilen devir aralığı · 1/min', f'{low:.0f} – {mean:.0f} (ortalama) – {high:.0f}'),
            ('DIN 15262 önerilen adım · mm', suggested_pitch(v['diameter'], material['heavy'])),
            ('Önerilen doluluk · %', material['screw_fill']))
    return Output(power, n * v['ratio'], rows, tuple(warnings), efficiency=v['efficiency'])


APP = App('screw_conveyor', 'Helezon götürücü', 'Vidayla malzeme taşıma',
          FIELDS, compute, FORMULAS,
          'Taneler helezon ile gövde arasında sıkışmayacak kadar küçük kabul edilir. Önerilen devir '
          'çapa, eğime ve malzemenin ağırlığına göre tablo değerlerinden okunur.')
