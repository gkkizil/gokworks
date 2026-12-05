"""Millimetre-only domain model, independent of Qt and SolidWorks."""

from dataclasses import dataclass, field, asdict, replace
from typing import TYPE_CHECKING
import hashlib
import json
import math
import uuid

from shapely import affinity
from shapely.errors import GEOSException
from shapely.geometry import box, shape, mapping

from shared.order_quantity import OrderQuantity
from .core.orientation import ROTATIONS

if TYPE_CHECKING:
    from .production import CamRecord


def uid():
    return uuid.uuid4().hex


def number(value, name='Değer', *, minimum=0, positive=False):
    try:
        value = float(str(value).replace(',', '.'))
    except (ValueError, TypeError):
        raise ValueError(f'{name}: geçerli bir sayı girin.') from None
    if not math.isfinite(value) or value < minimum or (positive and value == 0):
        raise ValueError(f'{name}: sonlu ve {"pozitif" if positive else "negatif olmayan"} bir sayı girin.')
    return value


def integer(value, name, *, minimum=1, maximum=10000):
    n = number(value, name, minimum=minimum)
    if not n.is_integer() or n > maximum:
        raise ValueError(f'{name}: {minimum}–{maximum} arasında tam sayı girin.')
    return int(n)


def _validate_grain_angle(value, title):
    if value is not None and (type(value) not in (int, float) or not 0 <= value < 180):
        raise ValueError(title + ': hadde ekseni 0° ile 180° arasında olmalı (180° hariç).')


@dataclass
class Material:
    id: str
    name: str
    density: float
    source: str = 'Kullanıcı tanımı'


@dataclass
class Marking:
    text: str = '{parca}'
    height: float = 4.0
    clearance: float = 1.0
    angle: float = 0.0
    x: float | None = None
    y: float | None = None


@dataclass
class Part:
    id: str
    code: str
    geometry: dict
    material: str
    thickness: float
    quantity: int = 1
    description: str = ''
    source: str = ''
    source_sha256: str = ''
    source_unit: str = 'mm'
    curve_tolerance: float = 0
    join_tolerance: float = .001
    original_dxf: str = ''
    notes: list[str] = field(default_factory=list)
    grain_locked: bool = False
    endpoint_error: float = 0
    marking: Marking | None = None
    source_marking: dict | None = None
    # Count before sets/spares; None when the project has none (quantity is the count).
    base_quantity: int | None = None
    # Bends per piece (M3), from the DXF/DWG transfer list or typed; None = unknown.
    bend_count: int | None = None
    # An imported production count with no common project-wide order.
    quantity_is_total: bool = False
    priority: int = 0
    rotation_mode: str = 'project'
    allow_mirror: bool = False
    grain_angle: float | None = None

    @property
    def polygon(self):
        return shape(self.geometry)

    @property
    def ordered_from(self):
        """The assembly/demand count the production quantity was derived from."""
        return self.quantity if self.base_quantity is None else self.base_quantity

    @property
    def area(self):
        return self.polygon.area

    @property
    def geometry_error(self):
        return self.curve_tolerance+self.endpoint_error

    @property
    def has_marking(self):
        return self.marking is not None or self.source_marking is not None

    @classmethod
    def create(cls, code, polygon, material='S235JR', thickness=2, **kwargs):
        return cls(uid(), code, mapping(polygon), material, thickness, **kwargs)


@dataclass
class Sheet:
    id: str
    name: str
    width: float = 1250
    height: float = 2500
    thickness: float = 2
    material: str = 'S235JR'
    stock: int = 100
    price_kg: float = 0
    price_sheet: float = 0
    pricing: str = 'kg'
    geometry: dict | None = None
    geometry_error: float = 0.
    grain_angle: float | None = None

    @property
    def polygon(self):
        return box(0,0,self.width,self.height) if self.geometry is None else shape(self.geometry)

    @property
    def area(self):
        return self.width*self.height if self.geometry is None else self.polygon.area

    def with_outline(self, polygon, *, geometry_error=0.):
        if polygon.geom_type!='Polygon' or polygon.is_empty or not polygon.is_valid or polygon.has_z:
            raise ValueError('Artık sac için tek bir kapalı dış kontur ve varsa iç boşluklar gerekli.')
        x0,y0,x1,y1 = polygon.bounds
        normalized = affinity.translate(polygon,-x0,-y0)
        return replace(self,width=x1-x0,height=y1-y0,geometry=mapping(normalized),geometry_error=geometry_error)


@dataclass
class Options:
    gap: float = 3
    margin: float = 10
    kerf: float = .2
    rotation: bool = True
    angles: list[float] | None = field(default_factory=lambda: [0, 90, 180, 270])
    grain_locked: bool = False
    seconds: float | None = None  # Automatic; numeric limits remain readable in older projects.
    quality: str = 'Dengeli'
    seed: int = 42
    engine: str = 'Sparrow + GOKWORKS'


PRICE_KEYS = ('material', 'thickness', 'cut_price_m', 'piercing_price', 'speed_m_min')
# H3: optional seconds per pierce for the time estimate; stored only when entered,
# so tables without it stay readable by earlier version-2 readers.
OPTIONAL_PRICE_KEYS = ('pierce_seconds', 'piercing_seconds')


@dataclass
class Operations:
    cut_price_m: float = 0
    piercing_price: float = 0
    setup: float = 0
    fixed: float = 0
    profit_percent: float = 0
    vat_percent: float = 0
    # Rows use PRICE_KEYS and optionally pierce_seconds (per contour).
    # A part without a row uses the single prices above.
    price_table: list[dict] = field(default_factory=list)
    # M3: TL per bend and press-brake setup TL per part type that has bends.
    bend_price: float = 0
    bend_setup: float = 0

    def price_row(self, material, thickness):
        """Row for a material name/id and thickness (mm), or None."""
        names = {str(m).casefold() for m in (material if isinstance(material, tuple) else (material,))}
        return next((row for row in self.price_table if str(row['material']).casefold() in names
                     and math.isclose(row['thickness'], thickness, rel_tol=0, abs_tol=1e-6)), None)


def price_pierce_seconds(row, default=0.):
    return row.get('pierce_seconds', row.get('piercing_seconds', default))


def validate_price_table(rows):
    """Normalize price rows, keeping absent piercing times out of older project data."""
    if not isinstance(rows, list) or len(rows) > 1000:
        raise ValueError('Kesim fiyat tablosu geçersiz.')
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or not set(PRICE_KEYS) <= set(row) <= {*PRICE_KEYS, *OPTIONAL_PRICE_KEYS}:
            raise ValueError('Kesim fiyat tablosu satırı geçersiz.')
        duration_keys = set(row).intersection(OPTIONAL_PRICE_KEYS)
        if len(duration_keys) > 1:
            raise ValueError('Delme süresi bir satırda yalnız bir kez girilebilir.')
        material = row['material']
        if not isinstance(material, str) or not material.strip():
            raise ValueError('Fiyat tablosunda malzeme adı gerekli.')
        thickness = number(row['thickness'], 'Fiyat tablosu kalınlığı', positive=True)
        key = (material.strip().casefold(), round(thickness, 6))
        if key in seen:
            raise ValueError(f'Fiyat tablosunda {material} · {thickness:g} mm iki kez var.')
        seen.add(key)
        speed = row['speed_m_min']
        if speed in (None, ''):
            speed = None
        else:
            speed = number(speed, 'Kesim hızı m/dk', positive=True)
        record = dict(material=material.strip(), thickness=thickness,
                      cut_price_m=number(row['cut_price_m'], 'Kesim TL/m'),
                      piercing_price=number(row['piercing_price'], 'TL/delme'), speed_m_min=speed)
        seconds = price_pierce_seconds(row, None)
        if seconds not in (None, ''):
            seconds = number(seconds, 'Delme süresi sn')
            if seconds > 600:
                raise ValueError('Delme süresi en fazla 600 sn olabilir.')
            record[duration_keys.pop()] = seconds
        result.append(record)
    return result


@dataclass
class Placement:
    part_id: str
    instance: int
    sheet_id: str
    sheet_number: int
    x: float
    y: float
    angle: float
    mirrored: bool = False


@dataclass
class Result:
    digest: str
    placements: list[Placement]
    unplaced: list[str]
    engine: str
    engine_version: str
    elapsed: float
    iterations: int
    timestamp: str
    stopped: bool = False
    timed_out: bool = False
    production_id: str | None = None
    cam_record: 'CamRecord | None' = None


@dataclass
class Project:
    name: str = 'Yeni nesting projesi'
    materials: list[Material] = field(default_factory=list)
    parts: list[Part] = field(default_factory=list)
    sheets: list[Sheet] = field(default_factory=list)
    options: Options = field(default_factory=Options)
    operations: Operations = field(default_factory=Operations)
    order: OrderQuantity = field(default_factory=OrderQuantity)

    def to_data(self):
        data = asdict(self)
        # Optional records stay out of old projects, keeping their hashes and version.
        if self.order.is_default:
            data.pop('order')
        if not self.operations.price_table:
            data['operations'].pop('price_table')
        for key in ('bend_price', 'bend_setup'):
            if not getattr(self.operations, key):
                data['operations'].pop(key)
        for part in data['parts']:
            for key in ('marking','source_marking','base_quantity','bend_count'):
                if part[key] is None:
                    part.pop(key)
            if not part['quantity_is_total']:
                part.pop('quantity_is_total')
            for key, default in (('priority', 0), ('rotation_mode', 'project'),
                                 ('allow_mirror', False), ('grain_angle', None)):
                if part[key] == default:
                    part.pop(key)
        for sheet in data['sheets']:
            if sheet['geometry'] is None:
                sheet.pop('geometry')
            if not sheet['geometry_error']:
                sheet.pop('geometry_error')
            if sheet['grain_angle'] is None:
                sheet.pop('grain_angle')
        return data

    def fingerprint(self):
        data = self.to_data()
        # Preserve hashes of existing version-1 projects and their verified results.
        if self.options.engine == 'GOKWORKS NFP': data['options'].pop('engine')
        return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                         allow_nan=False).encode()).hexdigest()

    def placement_fingerprint(self):
        """Costs, labels and densities do not change where contours may be placed."""
        data = self.to_data()
        if self.options.engine == 'GOKWORKS NFP': data['options'].pop('engine')
        data.pop('name'); data.pop('operations'); data['materials'] = [m.id for m in self.materials]
        for part in data['parts']:
            for key in ('code','description','notes','source','source_sha256','source_unit','marking','source_marking'):
                part.pop(key,None)
        for sheet in data['sheets']:
            for key in ('name','price_kg','price_sheet','pricing'):
                sheet.pop(key,None)
        return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()

    def uses_extended_schema(self):
        """Records an older GOKWORKS cannot read: saved as format version 2."""
        return (not self.order.is_default or any(p.base_quantity is not None for p in self.parts)
                or bool(self.operations.price_table) or bool(self.operations.bend_price or self.operations.bend_setup)
                or any(p.bend_count is not None for p in self.parts))

    def ordered(self, part, base):
        """Part with a new demand count under the project's sets and spares."""
        base = integer(base, 'Adet')
        if self.order.is_default or part.quantity_is_total:
            return replace(part, quantity=base, base_quantity=None)
        return replace(part, quantity=self.order.total(base), base_quantity=base)

    def apply_order(self, order):
        """Change sets/spares; every part keeps its demand count, totals follow."""
        if not isinstance(order, OrderQuantity):
            raise ValueError('Takım/yedek ayarı geçersiz.')
        parts = []
        for part in self.parts:
            if part.quantity_is_total:
                parts.append(part)
                continue
            base = part.ordered_from
            total = order.total(base)
            parts.append(replace(part, quantity=total, base_quantity=None if order.is_default else base))
        if sum(p.quantity for p in parts) > 10000:
            raise ValueError('Bir projede en fazla 10000 parça örneği desteklenir.')
        self.order, self.parts = order, parts

    def material(self, key):
        return next(m for m in self.materials if m.id == key)

    def part(self, key):
        return next(p for p in self.parts if p.id == key)

    def sheet(self, key):
        return next(s for s in self.sheets if s.id == key)

    def validate(self, *, require_work=True):
        if require_work and (not self.parts or not self.sheets):
            raise ValueError('En az bir DXF parçası ve bir sac tanımlayın.')
        for title, items in [('Malzeme', self.materials), ('Parça', self.parts), ('Sac', self.sheets)]:
            ids = [item.id for item in items]
            if len(ids) != len(set(ids)) or any(not k for k in ids):
                raise ValueError(f'{title} kimlikleri benzersiz olmalı.')
        for m in self.materials:
            number(m.density, 'Yoğunluk', positive=True)
        for item in [*self.parts, *self.sheets]:
            if item.material not in {m.id for m in self.materials}:
                raise ValueError('Parça veya sac malzemesi kütüphanede yok.')
            number(item.thickness, 'Kalınlık', positive=True)
        for p in self.parts:
            if type(p.quantity) is not int or type(p.grain_locked) is not bool:
                raise ValueError('Parça adedi tam sayı, hadde kilidi doğru/yanlış olmalı.')
            integer(p.quantity, 'Parça adedi')
            if type(p.priority) is not int or not 0 <= p.priority <= 9:
                raise ValueError(p.code + ': yerleşim önceliği 0–9 arasında tam sayı olmalı.')
            if not isinstance(p.rotation_mode, str) or p.rotation_mode not in ROTATIONS or type(p.allow_mirror) is not bool:
                raise ValueError(p.code + ': parça dönüşü veya ayna izni geçersiz.')
            _validate_grain_angle(p.grain_angle, p.code)
            if p.bend_count is not None and (type(p.bend_count) is not int or not 0 <= p.bend_count <= 10000):
                raise ValueError(p.code + ': büküm sayısı 0–10000 arasında tam sayı olmalı.')
            if type(p.quantity_is_total) is not bool:
                raise ValueError(p.code + ': toplam adet seçeneği geçersiz.')
            if p.quantity_is_total:
                if p.base_quantity is not None:
                    raise ValueError(p.code + ': doğrudan verilen toplam adedin montaj adedi olamaz.')
            elif p.base_quantity is not None:
                if type(p.base_quantity) is not int or self.order.is_default:
                    raise ValueError('Takım/yedek öncesi parça adedi geçersiz.')
                integer(p.base_quantity, 'Montaj adedi')
                if p.quantity != self.order.total(p.base_quantity):
                    raise ValueError(p.code + ': toplam adet takım ve yedek ayarıyla uyuşmuyor.')
            elif not self.order.is_default and p.quantity != self.order.total(p.quantity):
                raise ValueError(p.code + ': takım/yedek öncesi adet kaydı eksik.')
            g = p.polygon
            if g.geom_type not in ('Polygon', 'MultiPolygon') or not g.is_valid or g.is_empty or g.area <= 0:
                raise ValueError(p.code + ': geçerli kapalı kontur gerekli.')
            if any(not math.isfinite(v) for v in g.bounds):
                raise ValueError('Sonlu olmayan geometri.')
            if not math.isfinite(g.area) or not math.isfinite(g.length):
                raise ValueError(p.code + ': kontur alanı veya uzunluğu hesaplama aralığını aşıyor.')
            number(p.curve_tolerance, 'Kontur toleransı')
            number(p.join_tolerance, 'Birleştirme toleransı', positive=True)
            number(p.endpoint_error,'Uç birleştirme hata payı')
            if not math.isfinite(p.geometry_error):
                raise ValueError(p.code + ': toplam kontur hata payı hesaplama aralığını aşıyor.')
            if p.marking is not None:
                from .marking import validate_settings
                validate_settings(p.marking)
            if p.source_marking is not None:
                from .marking import source_strokes
                source_strokes(p)
        if sum(p.quantity for p in self.parts) > 10000:
            raise ValueError('Bir projede en fazla 10000 parça örneği desteklenir.')
        for s in self.sheets:
            _validate_grain_angle(s.grain_angle, s.name)
            if type(s.stock) is not int:
                raise ValueError('Sac stok adedi tam sayı olmalı.')
            for name in ('width', 'height'):
                number(getattr(s, name), 'Sac ölçüsü', positive=True)
            if not math.isfinite(s.width*s.height):
                raise ValueError('Sac alanı hesaplama aralığını aşıyor.')
            if type(s.geometry_error) not in (float,int):
                raise ValueError('Sac konturu hata payı sayı olmalı.')
            number(s.geometry_error,'Sac konturu hata payı')
            if s.geometry is not None:
                try:
                    outline = s.polygon
                except (TypeError,ValueError,AttributeError,IndexError,KeyError,GEOSException) as error:
                    raise ValueError(s.name+': artık sac konturu okunamadı.') from error
                if (outline.geom_type!='Polygon' or outline.has_z or outline.is_empty or not outline.is_valid
                        or not math.isfinite(outline.area) or outline.area<=0
                        or any(not math.isclose(v,expected,rel_tol=0,abs_tol=1e-7)
                               for v,expected in zip(outline.bounds,(0,0,s.width,s.height)))):
                    raise ValueError(s.name+': artık sac konturu veya zarf ölçüsü geçersiz.')
            elif s.geometry_error:
                raise ValueError(s.name+': kontur hata payı için bir artık sac konturu gerekli.')
            integer(s.stock, 'Stok adedi', minimum=0)
            number(s.price_kg, 'TL/kg'); number(s.price_sheet, 'TL/levha')
            if s.pricing not in ('kg', 'sheet'):
                raise ValueError('Fiyatlandırma kg veya sheet olmalı.')
        o = self.options
        if o.engine not in ('GOKWORKS NFP', 'Sparrow', 'Sparrow + GOKWORKS'):
            raise ValueError('Yerleşim motoru kaydı desteklenmiyor.')
        if type(o.rotation) is not bool or type(o.grain_locked) is not bool:
            raise ValueError('Döndürme ve hadde kilidi doğru/yanlış olmalı.')
        for key in ('gap', 'margin', 'kerf'):
            number(getattr(o, key), key)
        if o.seconds is not None and number(o.seconds, 'Yerleşim hesaplama süresi', positive=True) > 600:
            raise ValueError('Yerleşim hesaplama süresi en fazla 600 saniye olmalı.')
        if o.quality not in ('Hızlı', 'Dengeli', 'Yüksek'):
            raise ValueError('Yerleşim kalitesi Hızlı, Dengeli veya Yüksek olmalı.')
        if o.angles is not None and (not o.angles or len(o.angles) > 360
                                    or any(type(a) not in (int, float) or not math.isfinite(a) for a in o.angles)):
            raise ValueError('1–360 geçerli dönüş açısı tanımlayın.')
        integer(o.seed, 'Deneme sırası kodu', minimum=0, maximum=2**32-1)
        for key, value in asdict(self.operations).items():
            if key != 'price_table':
                number(value, key)
        if validate_price_table(self.operations.price_table) != self.operations.price_table:
            raise ValueError('Kesim fiyat tablosu normalleştirilmemiş.')
