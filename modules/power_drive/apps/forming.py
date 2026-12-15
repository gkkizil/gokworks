"""Cold wire drawing and cold strip rolling."""

from math import exp, log, pi, radians, sin, sqrt, tan

from ..materials import OWN, TENSILE
from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

MATERIALS = tuple(TENSILE) + (OWN,)
MATERIAL = choice('material', 'Malzeme', MATERIALS, help='Malzeme listede yoksa Kendi değerim seçeneğini kullanın.')
STRENGTH = number('strength', 'Çekme dayanımı · kgf/mm²', 37,
           'Kendi değerim seçiliyse malzeme belgesindeki kopma öncesi en yüksek gerilmeyi kgf/mm² olarak girin.')


def flow_stress(v, strain):
    """Mean flow stress σf · N/mm² from tensile strength and true strain."""
    rm = v['strength'] if v['material'] == OWN else TENSILE[v['material']]
    return rm * strain ** .3 / 1.3 * 9.81, rm


WIRE_FIELDS = (
    MATERIAL, STRENGTH,
    number('d0', 'Giriş çapı · mm', 5, 'Telin kalıba girmeden önceki çapını ölçün.'),
    number('d1', 'Çıkış çapı · mm', 4.2, 'Telin kalıptan çıktıktan sonraki çapını girin.'),
    number('speed', 'Tel çıkış hızı · m/s', 2, 'Kalıptan çıkan telin saniyede aldığı yolu girin.'),
    number('die_angle', 'Kalıp yarım açısı · °', 8,
           'Kalıbın daralan yüzeyi ile tel ekseni arasındaki açıyı girin.', maximum=45),
    number('drum_d', 'Sarım tamburu çapı · mm', 600, 'Telin sarıldığı yüzeyin çapını ölçün.'),
    RATIO, SAFETY, efficiency(),
)


def wire_compute(v):
    d0, d1 = v['d0'], v['d1']
    if d1 >= d0:
        raise ValueError('Çıkış çapı giriş çapından küçük olmalı.')
    a0, a1 = pi * d0 ** 2 / 4, pi * d1 ** 2 / 4
    strain = log(a0 / a1)
    sigma, rm = flow_stress(v, strain)
    al = radians(v['die_angle'])
    contact = (d0 - d1) / 2 / sin(al)
    shape = .88 + .12 * (d0 + d1) / 2 / contact
    work = (1 + .05 / tan(al)) * shape * strain
    force = sigma * work * a1
    power = force * v['speed'] / 1000 * v['safety'] / v['efficiency']
    warnings = []
    if 1 - a1 / a0 > .35:
        warnings.append(f'Kesit daralması %{(1 - a1 / a0) * 100:.0f}; tek pasoda %35 üstü daralma kopmaya yol açabilir.')
    rows = (('Kesit daralması · %', (1 - a1 / a0) * 100), ('Gerçek şekil değiştirme φ', strain),
            ('Ortalama akma gerilmesi σf · N/mm²', sigma), ('Matris temas boyu · mm', contact),
            ('Çekme kuvveti F · N', force), ('Teldeki çekme gerilmesi · N/mm²', force / a1),
            ('Malzeme çekme dayanımı · N/mm²', rm * 9.81))
    n_out = v['speed'] * 60 / (pi * v['drum_d'] / 1000) * v['ratio']
    return Output(power, n_out, rows, tuple(warnings), efficiency=v['efficiency'])


WIRE = App('wire_drawing', 'Soğuk tel çekme', 'Kalıpla tel inceltme',
           WIRE_FIELDS, wire_compute,
           'Şekil değiştirme: <b>φ = ln(A0/A1)</b>, akma: <b>σf = Rm·φ^0,3/1,3·g</b><br>'
           'Temas boyu: <b>L = (d0−d1)/(2·sin α)</b>, <b>Q = 0,88 + 0,12·h/L</b><br>'
           '<b>F = σf·(1 + 0,05/tan α)·Q·φ·A1</b>, <b>P = F·v·S/η</b>',
           'Sürtünme katsayısı yağlı matris için 0,05 alınır. Teldeki gerilme çekme dayanımını '
           'aşıyorsa paso daralmasını küçültün.')

ROLL_FIELDS = (
    MATERIAL, STRENGTH,
    number('h0', 'Giriş kalınlığı · mm', 3, 'Merdaneye girmeden önce sacı ölçün.'),
    number('h1', 'Çıkış kalınlığı · mm', 2.5, 'Tek geçişten sonra istenen sac kalınlığını girin.'),
    number('width', 'Sac genişliği · mm', 200, 'Sacın hareket yönüne dik olan enini ölçün.'),
    number('speed', 'Sac çıkış hızı · m/s', '0,5', 'Merdaneden çıkan sacın bir saniyede aldığı yolu girin.'),
    number('roll_d', 'Merdane çapı · mm', 300, 'Sacın temas ettiği merdanenin dış çapını girin.'),
    RATIO, SAFETY, efficiency(),
)


def roll_compute(v):
    h0, h1, d = v['h0'], v['h1'], v['roll_d']
    if h1 >= h0:
        raise ValueError('Çıkış kalınlığı giriş kalınlığından küçük olmalı.')
    contact = sqrt(d / 2 * (h0 - h1))
    mean = (h0 + h1) / 2
    ratio = mean / contact
    if ratio >= 1:
        shape = .3 * ratio + .7
    else:
        shape = mean / (.08 * contact) * (exp(.08 * contact / mean) - 1)
    strain = log(h0 / h1)
    sigma, _ = flow_stress(v, strain)
    force = 1.15 * contact * v['width'] * shape * sigma
    torque = force * contact / 1000
    power = force * contact * (2 * v['speed'] / d) / 1000 * v['safety'] / v['efficiency']
    rows = (('Ezme oranı · %', (1 - h1 / h0) * 100), ('Temas boyu L · mm', contact),
            ('Biçim katsayısı Q', shape), ('Ortalama akma gerilmesi σf · N/mm²', sigma),
            ('Merdane kuvveti F · kN', force / 1000), ('İki merdane momenti · Nm', torque))
    n_out = v['speed'] * 60 / (pi * d / 1000) * v['ratio']
    return Output(power, n_out, rows, efficiency=v['efficiency'])


ROLL = App('cold_rolling', 'Soğuk haddeleme', 'Sac ezme kuvveti',
           ROLL_FIELDS, roll_compute,
           'Temas boyu: <b>L = √(D/2·(h0−h1))</b>, <b>h = (h0+h1)/2</b><br>'
           'h/L ≥ 1: <b>Q = 0,3·h/L + 0,7</b>; değilse <b>Q = h/(0,08·L)·(e^(0,08·L/h) − 1)</b><br>'
           '<b>F = 1,15·L·b·Q·σf</b>, <b>P = F·L·2v/D·S/η</b>',
           'Sürtünme katsayısı 0,08 alınır. Güç iki merdanenin toplamıdır.')
