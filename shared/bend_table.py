"""Workshop bend table (K1): material × thickness × V × R → measured values.

One row is one measured coupon from the shop: inner radius, K factor, bend
deduction, optional springback, who measured and when. The K-factor page writes
rows; K-factor helper, press brake and sheet unfolding read them. Without a
matching row, callers say they used the general band. Stored in the
application settings under ``KEY``. No Qt.
"""

from dataclasses import dataclass, asdict
from datetime import date
import math

from shared.materials import same_material

KEY = 'workshop_bend_table'
MAX_ROWS = 2000
TOL = 1e-6


def _number(value, name, *, zero=False, optional=False, low=0., high=1e6):
    if value in (None, '') and optional:
        return None
    if isinstance(value, bool):
        raise ValueError(f'{name} sayı olmalı.')
    try:
        value = float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        raise ValueError(f'{name} sayı olmalı.') from None
    if not math.isfinite(value) or value < low or value > high or (not zero and value == 0):
        raise ValueError(f'{name} {low:g}–{high:g} aralığında olmalı.')
    return value


@dataclass(frozen=True)
class Row:
    material: str
    thickness_mm: float
    die_opening_mm: float
    punch_radius_mm: float
    inner_radius_mm: float
    k_factor: float
    bend_deduction_mm: float
    springback_deg: float | None = None
    measured_by: str = ''
    measured_on: str = ''
    note: str = ''

    @classmethod
    def create(cls, **values):
        material = str(values.get('material', '')).strip()
        if not material:
            raise ValueError('Atölye tablosu satırında malzeme gerekli.')
        when = str(values.get('measured_on') or date.today().isoformat()).strip()
        try:
            date.fromisoformat(when)
        except ValueError:
            raise ValueError('Ölçüm tarihi YYYY-AA-GG olmalı.') from None
        return cls(material, _number(values.get('thickness_mm'), 'Kalınlık'),
                   _number(values.get('die_opening_mm'), 'V açıklığı'),
                   _number(values.get('punch_radius_mm'), 'Bıçak R', zero=True),
                   _number(values.get('inner_radius_mm'), 'İç R', zero=True),
                   _number(values.get('k_factor'), 'K', zero=True, high=1.),
                   _number(values.get('bend_deduction_mm'), 'BD', zero=True, low=-1e6),
                   _number(values.get('springback_deg'), 'Yaylanma', zero=True, optional=True, low=-45, high=45),
                   str(values.get('measured_by', '')).strip()[:120], when, str(values.get('note', '')).strip()[:500])

    def key(self):
        return (self.material.casefold(), round(self.thickness_mm, 6), round(self.die_opening_mm, 6), round(self.punch_radius_mm, 6))

    def describe(self):
        spring = f' · yaylanma {self.springback_deg:g}°' if self.springback_deg is not None else ''
        who = ' · '.join(filter(None, (self.measured_by, self.measured_on)))
        return (f'Atölye tablosu: {self.material} · t {self.thickness_mm:g} · V {self.die_opening_mm:g} · R {self.punch_radius_mm:g} → '
                f'iç R {self.inner_radius_mm:g} mm · K {self.k_factor:.4g} · BD {self.bend_deduction_mm:.4g} mm{spring}'
                + (f' ({who})' if who else '')).replace('.', ',')


def load(settings):
    """Rows from the settings; damaged rows are skipped, never fatal."""
    rows = []
    for raw in settings.get(KEY, []) or []:
        if isinstance(raw, dict):
            try:
                rows.append(Row.create(**raw))
            except (ValueError, TypeError):
                continue
    return rows[:MAX_ROWS]


def save(settings, rows):
    if len(rows) > MAX_ROWS:
        raise ValueError(f'Atölye tablosunda en çok {MAX_ROWS} satır olabilir.')
    settings.set(KEY, [asdict(row) for row in rows])


def add(settings, row):
    """Insert or replace the row with the same material, thickness, V and R."""
    rows = [r for r in load(settings) if r.key() != row.key()]
    rows.append(row)
    save(settings, sorted(rows, key=lambda r: r.key()))
    return rows


def lookup(rows, material, thickness, die_opening=None, punch_radius=None):
    """Best measured row: same grade (aliases count) and thickness; V and R when given."""
    def close(a, b):
        return b is None or math.isclose(a, b, rel_tol=0, abs_tol=TOL)
    matches = [r for r in rows if same_material(r.material, material) and close(r.thickness_mm, thickness)
               and close(r.die_opening_mm, die_opening) and close(r.punch_radius_mm, punch_radius)]
    return max(matches, key=lambda r: r.measured_on) if matches else None


def general_band_note(material, thickness):
    return f'Atölye tablosunda {material} · {thickness:g} mm için ölçüm yok; genel bant kullanıldı.'


def forming_rows(rows, material, angle_deg=90.):
    """Rows as ``core.unfolding.forming`` BD table entries (method 'bd_table')."""
    result = []
    for row in rows:
        if not same_material(row.material, material):
            continue
        result.append(dict(material_grade=row.material, process='air_bending',
                           tool_id=f'V{row.die_opening_mm:g}-R{row.punch_radius_mm:g}', grain_direction='unspecified',
                           source='Atölye tablosu' + (f' · {row.measured_by}' if row.measured_by else '') + f' · {row.measured_on}',
                           thickness_mm=row.thickness_mm, inside_radius_mm=row.inner_radius_mm,
                           angle_deg=angle_deg, deduction_mm=row.bend_deduction_mm, angle_kind='turn'))
    return result
