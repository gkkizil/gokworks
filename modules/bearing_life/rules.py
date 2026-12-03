"""ISO 281:2007 basic rating life and a1 reliability factor, without aISO.

NSK Technical Insight TI/E/0102, basic life and a1 table:
https://www.nsk.com/content/dam/nsk/eu/en_gb/documents/bearings-europe/P_TI-0102_EN.pdf
NSK Rolling Bearings for Industrial Machinery, §4.6, 6208 examples:
https://www.nsk.com/content/dam/nsk/common/catalogs/ctrgPdf/bearings/e1103c_parta.pdf#page=28
"""

from dataclasses import dataclass
from math import isfinite

from shared.numbers import parse, parse_range


EXPONENTS = {'Bilyalı': 3, 'Makaralı': 10/3}
RELIABILITY = {90: 1., 95: .64, 96: .55, 97: .47, 98: .37, 99: .25}
DEFAULT_RELIABILITY = 90  # Varsayılan, kullanıcı onayı bekliyor.
SOURCE = 'https://www.nsk.com/content/dam/nsk/eu/en_gb/documents/bearings-europe/P_TI-0102_EN.pdf'
SCOPE = ('Ön boyutlandırma · ISO 281:2007 temel nominal yorulma ömrü. '
         'Standart bütünüyle uygulanmaz. aISO, yağlama, kirlilik ve statik yük denetimi kapsam dışıdır.')
ASSUMPTIONS = ('Yükler ve devir sabittir. X ve Y değerlerini rulman üreticisinin '
               'yük tablosundan alın. Başlangıçtaki X = 1 ve Y = 0 radyal yük örneğine aittir. '
               'Seçilen güvenilirliğin ömrü a1 × L₁₀ ile verilir.')


@dataclass(frozen=True)
class Result:
    kind: str
    dynamic_rating_n: float
    radial_n: float
    axial_n: float
    x: float
    y: float
    rpm: float
    p: float
    equivalent_load_n: float
    reliability_percent: float
    a1: float
    basic_million_revs: float
    basic_hours: float
    reliability_million_revs: float
    reliability_hours: float


def calculate(*, kind, dynamic_rating, radial, axial, x, y, rpm, reliability=DEFAULT_RELIABILITY):
    if kind not in EXPONENTS:
        raise ValueError('Bilyalı veya makaralı rulman seçin.')
    p = EXPONENTS[kind]
    rating = parse_range(dynamic_rating, 'Temel dinamik yük C', positive=True)
    radial = parse_range(radial, 'Radyal yük Fr', minimum=0)
    axial = parse_range(axial, 'Eksenel yük Fa', minimum=0)
    x = parse_range(x, 'X katsayısı', minimum=0)
    y = parse_range(y, 'Y katsayısı', minimum=0)
    speed = parse_range(rpm, 'Devir n', positive=True)
    reliability = parse(reliability, 'Güvenilirlik')
    if reliability not in RELIABILITY:
        raise ValueError('Güvenilirlik için tablodaki yüzdelerden birini seçin.')
    a1 = RELIABILITY[reliability]
    load = x*radial + y*axial
    if not isfinite(load):
        raise ValueError('Eşdeğer yük P hesaplama aralığını aşıyor.')
    if load <= 0:
        raise ValueError('Eşdeğer yük P sıfırdan büyük olmalı. Yükleri ve X/Y katsayılarını kontrol edin.')
    try:
        life = (rating/load)**p
        hours = (1e6/60)/speed*life
    except OverflowError:
        raise ValueError('Rulman ömrü hesaplama aralığını aşıyor.') from None
    if not all(isfinite(value) and value > 0 for value in (life, hours, a1*life, a1*hours)):
        raise ValueError('Rulman ömrü hesaplama aralığını aşıyor.')
    return Result(kind, rating, radial, axial, x, y, speed, p, load, reliability, a1,
                  life, hours, a1*life, a1*hours)
