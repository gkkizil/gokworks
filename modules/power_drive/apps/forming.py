"""Cold wire drawing and cold strip rolling."""

from math import exp, log, pi, radians, sin, sqrt, tan

from ..materials import OWN, TENSILE
from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

MATERIALS = tuple(TENSILE) + (OWN,)
MATERIAL = choice('material', 'Malzeme', MATERIALS)
STRENGTH = number('strength', 'Çekme dayanımı Rm · kg/mm²', 37, 'Yalnız kendi değerim.')


def flow_stress(v, strain):
    """Mean flow stress σf · N/mm² from tensile strength and true strain."""
    rm = v['strength'] if v['material'] == OWN else TENSILE[v['material']]
    return rm * strain ** .3 / 1.3 * 9.81, rm


WIRE_FIELDS = (
    MATERIAL, STRENGTH,
    number('d0', 'Giriş çapı d0 · mm', 5),
    number('d1', 'Çıkış çapı d1 · mm', 4.2),
    number('speed', 'Çıkış hızı v · m/s', 2),
    number('die_angle', 'Matris yarım açısı α · °', 8, maximum=45),
    number('drum_d', 'Sarım tamburu çapı D · mm', 600),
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


WIRE = App('wire_drawing', 'Soğuk tel çekme', 'Tek matristen tel çekmede çekme kuvveti ve tambur gücü.',
           WIRE_FIELDS, wire_compute,
           'Şekil değiştirme: <b>φ = ln(A0/A1)</b>, akma: <b>σf = Rm·φ^0,3/1,3·g</b><br>'
           'Temas boyu: <b>L = (d0−d1)/(2·sin α)</b>, <b>Q = 0,88 + 0,12·h/L</b><br>'
           '<b>F = σf·(1 + 0,05/tan α)·Q·φ·A1</b>, <b>P = F·v·S/η</b>',
           'Sürtünme katsayısı yağlı matris için 0,05 alınır. Teldeki gerilme çekme dayanımını '
           'aşıyorsa paso daralmasını küçültün.')

ROLL_FIELDS = (
    MATERIAL, STRENGTH,
    number('h0', 'Giriş kalınlığı h0 · mm', 3),
    number('h1', 'Çıkış kalınlığı h1 · mm', 2.5),
    number('width', 'Sac genişliği b · mm', 200),
    number('speed', 'Çıkış hızı v · m/s', '0,5'),
    number('roll_d', 'Merdane çapı D · mm', 300),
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


ROLL = App('cold_rolling', 'Soğuk haddeleme', 'İki merdaneli soğuk sac haddelemede merdane kuvveti ve güç.',
           ROLL_FIELDS, roll_compute,
           'Temas boyu: <b>L = √(D/2·(h0−h1))</b>, <b>h = (h0+h1)/2</b><br>'
           'h/L ≥ 1: <b>Q = 0,3·h/L + 0,7</b>; değilse <b>Q = h/(0,08·L)·(e^(0,08·L/h) − 1)</b><br>'
           '<b>F = 1,15·L·b·Q·σf</b>, <b>P = F·L·2v/D·S/η</b>',
           'Sürtünme katsayısı 0,08 alınır. Güç iki merdanenin toplamıdır.')
