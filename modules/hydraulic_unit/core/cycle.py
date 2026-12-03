"""Ardışık direnç yükü çevrimi: Q=Av, p=F/A, E=∑PΔt.

Sabit pompa: hız kısılırsa fazla debi emniyet valfinden geçer; beklemede
tüm debi valfe gider. Değişken pompa: kompansatör veya sabit mil gücü sınırı.
Yükün hareketi sürüklediği (overrunning), transient ve eşzamanlı fazlar yoktur.
Basınç hattı tek bir çaptır (kullanıcı çapı veya en yüksek hat debisinin
nominal çapı); her fazın kaybı bu çapla hesaplanır. Rejeneratif bağlantı
valftedir: silindir giriş hattından A1·v, pompadan Ar·v geçer.
Seçili dönüş hattı, ortak tank dönüşüdür. Burada doğan karşı basınç
normal hareketlerde çıkış odasına yansır.
"""
import math
from dataclasses import dataclass, replace
from .models import Phase, Project
from .cylinder import areas, required_pressure, effective_area, buckling, rod_area
from .pump_motor import pump_flow, required_displacement, select_motor, available_flow, shaft_power
from .piping import pipe_result
from .validation import Issue, InputError, number, choice
from .catalogs import MAX_PHASES


@dataclass(frozen=True)
class PhaseResult:
    name: str
    cylinder_id: str
    kind: str
    duration: float
    flow: float
    return_flow: float
    pressure: float
    supply_pressure: float
    supply_flow: float
    shaft_power: float
    useful_power: float
    heat_power: float
    speed: float
    feasible: bool
    available_flow: float
    cylinder_pressure: float
    line_pressure_drop: float
    start_position: float
    end_position: float
    line_flow: float = 0.
    return_pressure_drop: float = 0.
    tank_return_flow: float = 0.
    required_supply_flow: float = 0.


@dataclass(frozen=True)
class PhaseDemand:
    phase: Phase
    duration: float
    speed: float
    flow: float
    return_flow: float
    cylinder_pressure: float
    useful_power: float
    start: float
    end: float
    line_flow: float
    required_supply_flow: float
    supply_flow: float
    tank_return_flow: float


def calculate_cycle(project: Project) -> dict:
    if not project.cylinders or not 1 <= len(project.phases) <= MAX_PHASES:
        raise InputError('phases', f'En az bir silindir ve 1–{MAX_PHASES} faz gerekli.')
    cylinders = {}
    for c in project.cylinders:
        if not isinstance(c.id, str) or not c.id.strip() or c.id in cylinders:
            raise InputError('cylinders', 'Silindir kimlikleri boş veya tekrarlı olamaz.')
        areas(c); buckling(c, 0); cylinders[c.id] = c
    positions = {key: c.initial_position for key,c in cylinders.items()}
    pump = project.pump; capacity = pump_flow(pump)
    if pump.leakage_flow > capacity:
        raise InputError('pump.leakage_flow', 'Kaçak debisi pompa debisini aşamaz.')
    eta = pump.volumetric_efficiency * pump.mechanical_efficiency
    # Boşta verilen basınç pompa çıkışında ölçülen basınçtır. Güç
    # regülatörü bu basınçta deplasmanı kısabilir.
    idle_flow = capacity if pump.control != 'power' else available_flow(pump, pump.idle_pressure)
    rod_areas = {key: rod_area(c) for key,c in cylinders.items()}
    tank_drawdown = 0.
    tank_gain = 0.
    demands = []
    issues = []
    for index, f in enumerate(project.phases):
        field = f'phases.{index}'
        if not isinstance(f.name, str) or not f.name.strip():
            raise InputError(field + '.name', 'Faz adı boş olamaz.')
        choice(f.kind, ('extend','retract','regenerate','hold','idle'), field + '.kind')
        number(f.force, field + '.force', zero=True); number(f.back_pressure, field + '.back_pressure', zero=True)
        if f.cylinder_id not in cylinders:
            raise InputError(field + '.cylinder_id', 'Fazın silindiri bulunamadı.')
        c = cylinders[f.cylinder_id]
        start = positions[c.id]
        speed = 0.; q = 0.; qr = 0.; useful = 0.; pressure = 0.; line = 0.
        if f.kind in ('hold','idle'):
            if f.speed is not None:
                raise InputError(field + '.speed', 'Bekleme/boşta fazında yalnız süre girin.')
            duration = number(f.duration, field + '.duration')
            if f.kind == 'hold':
                pressure = required_pressure(c, f.force, 'extend', f.back_pressure)
            elif f.force != 0:
                raise InputError(field + '.force', 'Boşta fazında kuvvet sıfır olmalı.')
        else:
            number(f.stroke, field + '.stroke')
            if f.stroke > c.stroke:
                raise InputError(field + '.stroke', 'Faz stroku silindir strokunu aşamaz.')
            if (f.speed is None) == (f.duration is None):
                raise InputError(field + '.speed', 'Hız veya süreden yalnız birini girin.')
            if f.speed is None:
                duration = number(f.duration, field + '.duration')
                speed = f.stroke / duration
            else:
                speed = number(f.speed, field + '.speed')
                duration = f.stroke / speed
            number(speed, field + '.speed')
            number(duration, field + '.duration')
            area, opposite = effective_area(c, f.kind)
            q = area * speed
            qr = opposite * speed
            # Regeneration in the valve: the annulus return joins the pump flow,
            # so the cylinder's inlet line carries the full piston-side flow.
            line = areas(c)[0] * speed if f.kind == 'regenerate' else q
            pressure = required_pressure(c, f.force, f.kind, f.back_pressure)
            useful = f.force * speed
            end = start + (-f.stroke if f.kind == 'retract' else f.stroke)
            position_tolerance = c.stroke * 1e-12
            if end < -position_tolerance or end > c.stroke + position_tolerance:
                raise InputError(field + '.stroke', f'{f.name}: ardışık hareket silindirin fiziksel strok sınırını aşıyor.')
            positions[c.id] = min(c.stroke,max(0.,end))
            exchanged = math.fsum(rod_areas[key] * (positions[key] - cylinder.initial_position)
                                  for key,cylinder in cylinders.items())
            tank_drawdown = max(tank_drawdown, exchanged)
            tank_gain = max(tank_gain, -exchanged)
        if f.kind in ('extend','regenerate','hold') and not buckling(c, f.force)['passed']:
            issues.append(Issue('BUCKLING', f'{f.name}: burkulma emniyeti 3,5 altında.', field, 'critical'))
        required_supply = 0. if f.kind == 'idle' else q + pump.leakage_flow
        if f.kind == 'idle':
            supply = idle_flow
        else:
            supply = capacity if pump.control == 'fixed' else required_supply
        tank_return = qr + max(0., supply - q)
        demands.append(PhaseDemand(f, duration, speed, q, qr, pressure, useful,
                                   start, positions[c.id], line, required_supply, supply, tank_return))
    for c in cylinders.values():
        if c.effective_length < 2 * c.stroke:
            issues.append(Issue('BUCKLING_LENGTH', f'{c.id}: burkulma boyu açık silindir boyundan kısa görünüyor '
                                '(pim arası en az ≈ 2 × strok); burkulma kontrolü güvensiz tarafta kalabilir.',
                                'cylinders', 'warning'))

    max_line = max(d.line_flow for d in demands)
    max_return = max(d.tank_return_flow for d in demands)
    role = project.pipe.role
    design_flow = {'pressure': max_line, 'return': max_return, 'suction': capacity}.get(role, max_line)
    pipe = pipe_result(project.pipe, design_flow, project.oil)
    if role == 'pressure' and max_line > 0 and pipe['diameter'] is None:
        raise InputError('pipe.diameter', 'Basınç hattı için nominal seri yetersiz; çap girin.')
    sized_pipe = replace(project.pipe, diameter=pipe['diameter'])
    pressures = []
    has_transition = pipe['regime'] == 'transition'
    for demand in demands:
        cylinder_pressure = demand.cylinder_pressure
        line_drop = return_drop = 0.
        if pipe['diameter'] is not None:
            if role == 'pressure' and demand.line_flow:
                phase_pipe = pipe_result(sized_pipe, demand.line_flow, project.oil)
                line_drop = phase_pipe['pressure_drop']
                has_transition |= phase_pipe['regime'] == 'transition'
            elif role == 'return' and demand.tank_return_flow:
                phase_pipe = pipe_result(sized_pipe, demand.tank_return_flow, project.oil)
                return_drop = phase_pipe['pressure_drop']
                has_transition |= phase_pipe['regime'] == 'transition'
                phase = demand.phase
                if phase.kind in ('extend', 'retract'):
                    cylinder_pressure = required_pressure(cylinders[phase.cylinder_id], phase.force, phase.kind,
                                                          phase.back_pressure + return_drop)
        # Excess pump flow can reach the shared return only if its pressure
        # is at least the return manifold pressure.
        return_floor = return_drop if demand.supply_flow > demand.flow else 0.
        required_outlet = max(cylinder_pressure + line_drop, return_floor)
        if demand.phase.kind == 'idle':
            required_outlet = max(pump.idle_pressure, required_outlet)
        pressures.append((cylinder_pressure, line_drop, return_drop, required_outlet))
    pipe['has_transition'] = has_transition
    peak_pressure = max(outlet for _, _, _, outlet in pressures)
    number(project.relief_factor, 'relief_factor')
    if project.relief_factor < 1:
        raise InputError('relief_factor', 'Emniyet valfi katsayısı en az 1 olmalı.')
    setting_base = max(peak_pressure, pump.compensator_pressure if pump.control == 'pressure' else 0.)
    relief = project.relief_pressure if project.relief_pressure is not None else setting_base * project.relief_factor
    number(relief, 'relief_pressure', zero=True)
    results = []
    for index, (d, (cylinder_pressure, line_drop, return_drop, required_outlet)) in enumerate(zip(demands, pressures)):
        f = d.phase
        pressure = 0. if f.kind == 'idle' else required_outlet
        if f.kind == 'idle':
            supplied_p = pump.idle_pressure
        elif pump.control == 'fixed':
            supplied_p = relief if f.kind == 'hold' or d.required_supply_flow < capacity * (1 - 1e-9) else required_outlet
        elif pump.control == 'pressure':
            supplied_p = max(required_outlet, pump.compensator_pressure)
        else:
            supplied_p = required_outlet
        power = shaft_power(supplied_p, d.supply_flow, eta)
        pressure_needed = max(required_outlet, supplied_p)
        available = available_flow(pump, pressure_needed)
        flow_needed = d.supply_flow if f.kind == 'idle' else d.required_supply_flow
        feasible = (flow_needed <= available * (1 + 1e-9)
                    and pressure_needed <= min(relief, pump.max_pressure)
                    and (pump.control != 'pressure' or pressure_needed <= pump.compensator_pressure)
                    and (f.kind != 'idle' or required_outlet <= supplied_p))
        if not feasible:
            issues.append(Issue('CAPACITY', f'{f.name}: pompa debisi/basıncı/regülatör sınırı ihtiyacı karşılamıyor.',
                                f'phases.{index}', 'critical'))
        # Sağlanamayan fazlarda bunlar istenen senaryonun değerleridir.
        heat = max(0., power - d.useful_power)
        results.append(PhaseResult(
            f.name, f.cylinder_id, f.kind, d.duration, d.flow, d.return_flow, pressure,
            supplied_p, d.supply_flow, power, d.useful_power, heat, d.speed, feasible,
            available, cylinder_pressure, line_drop, d.start, d.end, d.line_flow,
            return_drop, d.tank_return_flow, d.required_supply_flow))
    total = math.fsum(r.duration for r in results)
    peak_power = max(r.shaft_power for r in results)
    # Normalize before squaring so an otherwise finite RMS does not overflow.
    rms = peak_power * math.sqrt(math.fsum((r.shaft_power / peak_power)**2 * (r.duration / total)
                                          for r in results)) if peak_power else 0.
    loss_energy = math.fsum(r.heat_power * r.duration for r in results)
    repeatable = all(abs(positions[c.id] - c.initial_position) <= c.stroke * 1e-12 for c in cylinders.values())
    if not repeatable:
        issues.append(Issue('CYCLE_NOT_CLOSED', 'Silindirler başlangıç konumuna dönmüyor; bu hareket dizisi doğrudan tekrarlanamaz.', 'phases'))
    max_pump_demand = max(r.required_supply_flow for r in results)
    return dict(phases=tuple(results), duration=total, repeatable_geometry=repeatable,
                max_flow=max(r.flow for r in results), max_line_flow=max_line,
                max_pump_demand=max_pump_demand, max_tank_return_flow=max_return,
                tank_drawdown=tank_drawdown, tank_gain=tank_gain,
                max_pressure=peak_pressure, peak_power=peak_power, rms_power=rms,
                loss_energy=loss_energy, average_loss=loss_energy / total, relief_pressure=relief,
                motor=select_motor(peak_power, rms, project.overload),
                displacement=required_displacement(max_pump_demand, pump), pipe=pipe, issues=issues)
