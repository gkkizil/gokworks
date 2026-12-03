"""Hidrostatik F=pA ve süreklilik Q=Av; Euler/Tetmajer kolon ön kontrolü.

ISO 3320 boyut serisi yaklaşımı görev tanımındaki nominal adaylarla sınırlıdır.
Burkulma, silindir üreticisinin komple kolon/stabilite hesabının yerine geçmez.
Silindir üreticilerinin (ör. Rexroth) yöntemi: narinlik λ = 4·Lk/d sınır
narinliğin λg = π·√(E / (0,8·Re)) üstündeyse Euler, altındaysa Tetmajer
σk = 335 − 0,62·λ [MPa] (mil çeliği E355/St52 kabulü). Kısa, kalın millerde
Euler kritik kuvveti olduğundan büyük verir; Tetmajer bu bölgeyi sınırlar.
"""
import math
from .models import Cylinder, CylinderOperatingPoint
from .catalogs import BORES_MM, RODS_MM, MOUNT_K, BUCKLING_SAFETY, ROD_YIELD, select_up
from .validation import number, finite, efficiency, choice, InputError


def areas(c: Cylinder) -> tuple[float, float, float]:
    number(c.bore, 'bore'); number(c.rod, 'rod'); number(c.stroke, 'stroke')
    efficiency(c.efficiency, 'cylinder_efficiency')
    if c.rod >= c.bore:
        raise InputError('rod', 'Mil çapı piston çapından küçük olmalı.')
    number(c.initial_position, 'initial_position', zero=True)
    if c.initial_position > c.stroke:
        raise InputError('initial_position', 'Başlangıç konumu strok aralığında olmalı.')
    a1 = math.pi * c.bore**2 / 4
    a2 = math.pi * (c.bore-c.rod) * (c.bore+c.rod) / 4
    return a1, a2, a1 / a2


def rod_area(c: Cylinder) -> float:
    return math.pi * c.rod**2 / 4


def effective_area(c: Cylinder, kind: str) -> tuple[float, float]:
    a1, a2, _ = areas(c)
    choice(kind, ('extend','retract','regenerate','hold'), 'movement')
    if kind == 'regenerate':
        # The regenerative effective area is the rod area itself. Subtracting
        # piston and annular areas erases a small but valid rod's contribution.
        return rod_area(c), 0.
    return (a2, a1) if kind == 'retract' else (a1, a2)


def force_at_pressure(c: Cylinder, pressure: float, kind: str = 'extend', back_pressure: float = 0.) -> float:
    number(pressure, 'pressure', zero=True); number(back_pressure, 'back_pressure', zero=True)
    if kind == 'regenerate' and back_pressure:
        raise InputError('back_pressure', 'İdeal rejeneratif bağlantı ayrı karşı basınç kabul etmez.')
    area, _ = effective_area(c, kind)
    signed_rod_area = -rod_area(c) if kind == 'retract' else rod_area(c)
    # Factor out the shared pressure to retain the rod contribution even
    # when the two chamber areas are indistinguishable at float precision.
    return math.fsum(((pressure - back_pressure) * area, back_pressure * signed_rod_area)) * c.efficiency


def required_pressure(c: Cylinder, force: float, kind: str = 'extend', back_pressure: float = 0.) -> float:
    number(force, 'force', zero=True); number(back_pressure, 'back_pressure', zero=True)
    if kind == 'regenerate' and back_pressure:
        raise InputError('back_pressure', 'İdeal rejeneratif bağlantıda iki oda eş basınçlıdır; ayrı karşı basınç modeli yok.')
    a, b = effective_area(c, kind)
    return finite((force / c.efficiency + back_pressure * b) / a, 'force')


def bore_for_force(force: float, pressure: float, *, rod: float = 0., efficiency_value: float = .95,
                   kind: str = 'extend', back_pressure: float = 0.) -> tuple[float | None, float | None]:
    """Smallest feasible bore in the series and theoretical lower bound, in metres."""
    number(force, 'force', zero=True); number(pressure, 'pressure'); number(rod, 'rod', zero=True)
    number(back_pressure, 'back_pressure', zero=True)
    efficiency(efficiency_value, 'efficiency'); choice(kind, ('extend','retract'), 'movement')
    delta = pressure - back_pressure
    force_term = 4 * force / (math.pi * efficiency_value)
    rod_square = rod**2
    series = tuple(value / 1000 for value in BORES_MM if value / 1000 > rod)
    if kind == 'retract':
        if delta <= 0:
            return None, None
        theoretical = math.sqrt(rod_square + (force_term + back_pressure * rod_square) / delta)
        return select_up(theoretical, series), theoretical
    # At equal pressures extension can still exert p × rod area. With
    # higher opposing pressure, widening the piston reduces that force.
    margin = math.fsum((pressure * rod_square, -force_term))
    if delta > 0:
        theoretical = math.sqrt(rod_square + max(0., -margin / delta))
        return select_up(theoretical, series), theoretical
    if margin < 0 or (delta < 0 and margin == 0):
        return None, None
    nominal = next((bore for bore in series
                    if margin + delta * (bore - rod) * (bore + rod) >= 0), None)
    return nominal, rod


def buckling(c: Cylinder, compression_force: float) -> dict:
    areas(c); number(c.effective_length, 'effective_length'); number(c.young_modulus, 'young_modulus')
    number(compression_force, 'compression_force', zero=True); choice(c.mounting, MOUNT_K, 'mounting')
    inertia = math.pi * c.rod**4 / 64
    length = MOUNT_K[c.mounting] * c.effective_length
    slenderness = 4 * length / c.rod                     # λ = Lk / i, i = d/4
    limit = math.pi * math.sqrt(c.young_modulus / (.8 * ROD_YIELD))
    if slenderness > limit:
        method, critical = 'euler', math.pi**2 * c.young_modulus * inertia / length**2
    else:
        method = 'tetmajer'
        critical = math.pi * c.rod**2 / 4 * max(0., 335e6 - .62e6 * slenderness)
    safety = critical / compression_force if compression_force else None
    return dict(critical_force=critical, safety=safety, effective_length=length,
                slenderness=slenderness, slenderness_limit=limit, method=method,
                passed=safety is None or safety >= BUCKLING_SAFETY)


def calculate_cylinder(c: Cylinder, point: CylinderOperatingPoint) -> dict:
    """Bağımsız silindir sekmesi: girdi hız/süre karşılıklı dışlayıcıdır."""
    a1, a2, ratio = areas(c)
    choice(point.kind, ('extend', 'retract', 'regenerate'), 'movement')
    number(point.pressure, 'pressure'); number(point.travel, 'travel')
    if point.travel > c.stroke:
        raise InputError('travel', 'Hareket boyu silindir strokunu aşamaz.')
    if (point.speed is None) == (point.duration is None):
        raise InputError('speed', 'Hız veya süreden yalnız birini girin.')
    if point.speed is None:
        duration = number(point.duration, 'duration')
        speed = number(point.travel / duration, 'speed')
    else:
        speed = number(point.speed, 'speed')
        duration = number(point.travel / speed, 'duration')
    a, opposite = effective_area(c, point.kind)
    pressure = required_pressure(c, point.force, point.kind, point.back_pressure)
    nominal, theoretical = (None, None) if point.kind == 'regenerate' else bore_for_force(
        point.force, point.pressure, rod=c.rod, back_pressure=point.back_pressure,
        efficiency_value=c.efficiency, kind='retract' if point.kind == 'retract' else 'extend')
    # Rejeneratif bağlantıda etkin alan mil alanıdır; D değiştirmek kuvveti
    # artırmaz. İstenen kuvvet için mil serisi ayrıca seçilir.
    rod_min = None
    if point.kind == 'regenerate':
        rod_square = (point.force / point.pressure) / (math.pi * c.efficiency / 4)
        rod_min = math.sqrt(finite(rod_square, 'force'))
    if theoretical is not None:
        finite(theoretical, 'pressure')
    rod_series = tuple(rod for rod in RODS_MM if rod / 1000 < c.bore)
    force = finite(force_at_pressure(c, point.pressure, point.kind, point.back_pressure), 'pressure')
    rod_nominal = select_up(rod_min * 1000, rod_series) if rod_min is not None else None
    return dict(piston_area=a1, annular_area=a2, area_ratio=ratio, effective_area=a,
                force=force, required_pressure=pressure,
                flow=finite(a * speed, 'speed'), return_flow=finite(opposite * speed, 'speed'),
                speed=speed, duration=duration, theoretical_bore=theoretical,
                nominal_bore=nominal, required_regenerative_rod=rod_min,
                nominal_regenerative_rod=None if rod_nominal is None else rod_nominal / 1000,
                buckling=buckling(c, point.force if point.kind != 'retract' else 0.))
