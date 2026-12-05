"""ISO 281:2007 basic rating life and a1 reliability factor, without aISO.

NSK Technical Insight TI/E/0102, basic life and a1 table:
https://www.nsk.com/content/dam/nsk/eu/en_gb/documents/bearings-europe/P_TI-0102_EN.pdf
NSK Rolling Bearings for Industrial Machinery, §4.6, 6208 examples:
https://www.nsk.com/content/dam/nsk/common/catalogs/ctrgPdf/bearings/e1103c_parta.pdf#page=28

The selector uses the SKF table in catalog.py and the SKF catalogue equivalent
load rules per bearing type (SKF Rolling bearings, PUB BU/P1 17000 EN):
https://www.skf.com/group/products/rolling-bearings
"""

from dataclasses import dataclass
from math import isfinite

from shared.numbers import parse, parse_range
from . import catalog


KINDS = tuple(catalog.TYPES)
# 'Bilyalı' and 'Makaralı' are the earlier general choices; saved values still calculate.
EXPONENTS = {'Bilyalı': 3, 'Makaralı': 10/3, **{kind: p for kind, (p, _, _) in catalog.TYPES.items()}}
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


def is_roller(kind):
    return EXPONENTS.get(kind, 3) != 3


# Deep groove ball bearings, normal clearance (ISO 281 Table 3, SKF catalogue):
# f0·Fa/C0 → e and Y; above e, X = 0.56. Values between rows are interpolated linearly.
DEEP_GROOVE = ((.172, .19, 2.30), (.345, .22, 1.99), (.689, .26, 1.71), (1.03, .28, 1.55),
               (1.38, .30, 1.45), (2.07, .34, 1.31), (3.45, .38, 1.15), (5.17, .42, 1.04),
               (6.89, .44, 1.00))
SELECT_ALL = 'Tümü'
SELECT_KINDS = (SELECT_ALL, *KINDS)
DEFAULT_REQUIRED_HOURS = 20000
SELECT_SCOPE = ('Seçici SKF standart serilerinde (delik 10-100 mm) aynı delik çapındaki rulmanları '
                'temel ömre ve sınır devre göre sıralar. Statik güvenlik, yağlama, sıcaklık ve '
                'karşı rulmandan gelen eksenel kuvvet ayrıca denetlenmelidir.')
EQUIVALENT_RULES = {
    'Sabit bilyalı': 'Fa/Fr ≤ e: P = Fr · Fa/Fr > e: P = 0,56·Fr + Y·Fa (e ve Y, f₀·Fa/C₀ tablosundan)',
    'Eğik bilyalı · 40°': 'Fa/Fr ≤ e: P = Fr · Fa/Fr > e: P = X·Fr + Y₂·Fa (tek rulman)',
    'Oynak bilyalı': 'Fa/Fr ≤ e: P = Fr + Y₁·Fa · Fa/Fr > e: P = 0,65·Fr + Y₂·Fa',
    'Silindirik makaralı · NU': 'P = Fr (NU tipi eksenel yük almaz)',
    'Konik makaralı': 'Fa/Fr ≤ e: P = Fr · Fa/Fr > e: P = 0,4·Fr + Y·Fa (tek rulman)',
    'Oynak makaralı': 'Fa/Fr ≤ e: P = Fr + Y₁·Fa · Fa/Fr > e: P = 0,67·Fr + Y₂·Fa',
    'Eksenel bilyalı': 'P = Fa (radyal yük almaz)',
}


def _interpolate(value):
    rows = DEEP_GROOVE
    if value <= rows[0][0]:
        return rows[0][1:]
    for (x0, e0, y0), (x1, e1, y1) in zip(rows, rows[1:]):
        if value <= x1:
            t = (value-x0)/(x1-x0)
            return e0+t*(e1-e0), y0+t*(y1-y0)
    return rows[-1][1:]


def equivalent_factors(bearing, radial, axial):
    """X and Y for one catalogue bearing under Fr / Fa, or ValueError naming why it cannot carry them."""
    ratio = axial/radial if radial > 0 else float('inf')
    kind = bearing.kind
    if kind == 'Eksenel bilyalı':
        if radial > 0:
            raise ValueError('Eksenel rulman radyal yük taşımaz.')
        if axial <= 0:
            raise ValueError('Eksenel rulman için eksenel yük gerekir.')
        return 0., 1.
    if radial <= 0:
        raise ValueError('Bu rulman türü için radyal yük gerekir.')
    if kind == 'Silindirik makaralı · NU':
        if axial > 0:
            raise ValueError('NU tipi silindirik makaralı rulman eksenel yük taşımaz.')
        return 1., 0.
    if axial <= 0:
        return 1., 0.
    if kind == 'Sabit bilyalı':
        e, y = _interpolate(bearing.f0*axial/(bearing.C0*1000))
        return (1., 0.) if ratio <= e else (.56, y)
    if kind == 'Eğik bilyalı · 40°':
        return (1., 0.) if ratio <= bearing.e else (bearing.X, bearing.Y2)
    if kind == 'Oynak bilyalı':
        return (1., bearing.Y1) if ratio <= bearing.e else (.65, bearing.Y2)
    if kind == 'Konik makaralı':
        return (1., 0.) if ratio <= bearing.e else (.4, bearing.Y)
    if kind == 'Oynak makaralı':
        return (1., bearing.Y1) if ratio <= bearing.e else (.67, bearing.Y2)
    raise ValueError(f'{kind} için eşdeğer yük kuralı yok.')


@dataclass(frozen=True)
class Candidate:
    bearing: catalog.Bearing
    x: float | None
    y: float | None
    equivalent_load_n: float | None
    basic_hours: float | None
    reliability_hours: float | None
    reasons: tuple

    @property
    def ok(self):
        return not self.reasons


@dataclass(frozen=True)
class Selection:
    bore_mm: float
    kind: str
    radial_n: float
    axial_n: float
    rpm: float
    required_hours: float
    reliability_percent: float
    a1: float
    candidates: tuple

    @property
    def suitable(self):
        return tuple(item for item in self.candidates if item.ok)


def available_bores(kind=SELECT_ALL):
    return sorted({b.d for b in catalog.BEARINGS if kind == SELECT_ALL or b.kind == kind})


def select(*, bore, kind=SELECT_ALL, radial, axial, rpm, required_hours=DEFAULT_REQUIRED_HOURS,
           reliability=DEFAULT_RELIABILITY):
    """Catalogue bearings with the given bore, suitable ones first, smallest first."""
    if kind not in SELECT_KINDS:
        raise ValueError('Rulman çeşidini listeden seçin.')
    bore = parse_range(bore, 'Mil çapı d', positive=True)
    radial = parse_range(radial, 'Radyal yük Fr', minimum=0)
    axial = parse_range(axial, 'Eksenel yük Fa', minimum=0)
    speed = parse_range(rpm, 'Devir n', positive=True)
    required = parse_range(required_hours, 'İstenen ömür', positive=True)
    reliability = parse(reliability, 'Güvenilirlik')
    if reliability not in RELIABILITY:
        raise ValueError('Güvenilirlik için tablodaki yüzdelerden birini seçin.')
    if radial <= 0 and axial <= 0:
        raise ValueError('Rulman seçimi için radyal veya eksenel yük girin.')
    a1 = RELIABILITY[reliability]
    rows = [b for b in catalog.BEARINGS if b.d == bore and (kind == SELECT_ALL or b.kind == kind)]
    if not rows:
        bores = ', '.join(f'{value:g}' for value in available_bores(kind))
        raise ValueError(f'Katalogda {bore:g} mm delikli {"" if kind == SELECT_ALL else kind.lower()+" "}'
                         f'rulman yok. Kullanılabilir delik çapları: {bores} mm.')
    candidates = []
    for bearing in rows:
        try:
            x, y = equivalent_factors(bearing, radial, axial)
        except ValueError as error:
            candidates.append(Candidate(bearing, None, None, None, None, None, (str(error),)))
            continue
        load = x*radial+y*axial
        basic = (1e6/60)/speed*(bearing.C*1000/load)**EXPONENTS[bearing.kind]
        reasons = []
        if a1*basic < required:
            reasons.append('Ömür yetersiz.')
        if speed > bearing.limiting_speed:
            reasons.append(f'Devir sınır devri ({bearing.limiting_speed:,.0f} dev/dk) aşıyor.'.replace(',', '.'))
        candidates.append(Candidate(bearing, x, y, load, basic, a1*basic, tuple(reasons)))
    candidates.sort(key=lambda c: (not c.ok, c.reliability_hours is None,
                                   (c.bearing.D, c.bearing.B, c.bearing.C) if c.ok else -(c.reliability_hours or 0)))
    return Selection(bore, kind, radial, axial, speed, required, reliability, a1, tuple(candidates))
