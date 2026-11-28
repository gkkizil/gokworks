"""Plain records for the inventory; lengths and money are Decimal strings, never floats."""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
import math
import re

KINDS = ('Kutu', 'Boru', 'L köşebent', 'U profil', 'Lama', 'Dolu yuvarlak', 'Özel')
SURFACES = ('Ham', 'Galvaniz', 'Boyalı')
PRICE_UNITS = ('kg', 'm')
MIN_UNITS = ('m', 'adet')
IN_STOCK, RESERVED, USED, SCRAPPED = 'Stokta', 'Rezerve', 'Kullanıldı', 'Hurda'
ACTIVE, CUT, CANCELLED = 'Aktif', 'Kesildi', 'İptal'

# Movement kinds (ledger). A correction is always a new row that reverses an operation.
PURCHASE, CUT_OUT, OFFCUT_CREATED, SCRAP, COUNT, TRANSFER, RESERVE, RELEASE, MIGRATED, REVERSAL = (
    'Giriş', 'Çıkış (kesim)', 'Artık oluşumu', 'Hurdaya ayırma', 'Sayım düzeltmesi', 'Transfer',
    'Rezervasyon', 'Rezervasyon iptali', 'Taşınan kayıt', 'Ters kayıt')


def dec(value, name='Değer', *, positive=False, allow_empty=False):
    text = str(value if value is not None else '').strip().replace(',', '.')
    if not text:
        if allow_empty: return None
        raise ValueError(f'{name} girin.')
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ValueError(f'{name} sayı olmalı: {value}') from None
    if not number.is_finite() or number < 0 or (positive and number == 0):
        raise ValueError(f'{name} {"sıfırdan büyük" if positive else "negatif olmayan"} bir sayı olmalı.')
    return number


def text(number):
    return format(Decimal(number).normalize(), 'f') if number is not None else ''


@dataclass
class Profile:
    id: int
    section: str
    material: str
    code: str = ''
    kind: str = 'Özel'
    surface: str = 'Ham'
    standard: str = ''
    kg_per_m: str = ''
    purchase_lengths: tuple = ('6000',)
    price: str = ''
    price_unit: str = 'kg'
    supplier: str = ''
    min_level: str = ''
    min_unit: str = 'm'
    min_offcut: str = ''
    note: str = ''
    active: bool = True

    @property
    def name(self):
        return f'{self.section} {self.material}'.strip()

    @classmethod
    def from_row(cls, row):
        data = dict(row)
        data.pop('match_section', None); data.pop('match_material', None)
        data['purchase_lengths'] = tuple(json.loads(data['purchase_lengths'])) if data['purchase_lengths'].startswith('[') \
            else tuple(x for x in data['purchase_lengths'].split(',') if x)
        data['active'] = bool(data['active'])
        return cls(**data)


@dataclass
class Bar:
    id: int
    profile_id: int
    length: str
    count: int
    location: str = ''
    lot: str = ''
    received: str = ''
    unit_cost: str = ''
    reserved: int = 0

    @property
    def available(self):
        return max(0, self.count - self.reserved)


@dataclass
class Offcut:
    id: int
    number: str
    profile_id: int
    length: str
    location: str = ''
    source_project: str = ''
    source_bar: str = ''
    created: str = ''
    status: str = IN_STOCK


@dataclass
class Movement:
    id: int
    operation: str
    time: str
    user: str
    kind: str
    project: str = ''
    profile_id: int | None = None
    ref_kind: str = ''
    ref_id: int | None = None
    quantity: str = ''
    length: str = ''
    description: str = ''
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)
    signature: str = ''
    reverses: str = ''

    @classmethod
    def from_row(cls, row):
        data = dict(row)
        for key in ('before', 'after'):
            data[key] = json.loads(data[key]) if data[key] else {}
        return cls(**data)


# ---- kg/m from the section text (reuses the Weight module's verified area formulas) -------
_NUM = r'(\d+(?:[.,]\d+)?)'
_SEP = r'\s*[xX×*]\s*'


def guess_kind(section):
    s = str(section).strip().upper().replace('×', 'X')
    if re.fullmatch(r'(Ø|⌀|D)\s*' + _NUM + _SEP + _NUM, s): return 'Boru'
    if re.fullmatch(r'(Ø|⌀|D)\s*' + _NUM, s): return 'Dolu yuvarlak'
    if re.fullmatch(r'L\s*' + _NUM + _SEP + _NUM + '(' + _SEP + _NUM + ')?', s): return 'L köşebent'
    if re.fullmatch(r'(UNP|UPN|U)\s*' + _NUM, s): return 'U profil'
    if re.fullmatch(_NUM + _SEP + _NUM + _SEP + _NUM, s): return 'Kutu'
    if re.fullmatch(_NUM + _SEP + _NUM, s): return 'Lama'
    return 'Özel'


def density(material):
    try:
        from modules.weight.materials import MATERIALS, MATERIAL_ALIASES
    except ImportError:
        return None
    name = str(material).strip()
    name = MATERIAL_ALIASES.get(name, name)
    if name in MATERIALS: return MATERIALS[name]
    upper = name.upper()
    if re.match(r'^(S\d{3}|ST\s?\d|E\d{3}|C\d{2})', upper): return 7850
    if re.match(r'^(AISI\s?)?3\d\d|^1\.4', upper): return 8000
    if re.match(r'^(AL|60\d\d|50\d\d|EN AW)', upper): return 2700
    return None


def estimate_kg_per_m(section, material):
    """Nominal kg/m for common open sections; None when the text is not a recognised form."""
    rho = density(material)
    if rho is None: return None
    try:
        from modules.weight import sections as s
    except ImportError:
        return None
    t = str(section).strip().upper().replace('×', 'X').replace(',', '.')
    n = [float(x) for x in re.findall(r'\d+(?:\.\d+)?', t)]
    kind = guess_kind(section)
    try:
        if kind == 'Kutu' and len(n) == 3: area = s.box(dict(b=n[0], h=n[1], t=n[2]))[0]
        elif kind == 'Boru' and len(n) == 2: area = s.tube(dict(d=n[0], t=n[1]))[0]
        elif kind == 'Dolu yuvarlak' and len(n) == 1: area = s.round_bar(dict(d=n[0]))[0]
        elif kind == 'Lama' and len(n) == 2: area = s.flat_bar(dict(b=n[0], t=n[1]))[0]
        elif kind == 'L köşebent' and len(n) in (2, 3):
            b, h, th = (n[0], n[0], n[1]) if len(n) == 2 else n
            area = s.angle(dict(b=b, h=h, t=th))[0]
        else: return None
    except (ValueError, KeyError):
        return None
    if not math.isfinite(area) or area <= 0: return None
    return Decimal(str(round(area * 1e-6 * rho, 3)))
