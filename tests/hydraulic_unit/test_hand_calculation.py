"""The default HPU project recomputed by hand from first principles, line by line."""
import math
from dataclasses import replace

import pytest

from modules.hydraulic_unit.core.models import Cylinder, Phase, Pipe, Project, Pump, Thermal
from modules.hydraulic_unit.core.service import calculate_project
from modules.hydraulic_unit.practical import PracticalInputs, practical_project

D, d, ETA, RHO, NU = .063, .036, .95, 870., 46e-6
A1, A2, AR = math.pi*D**2/4, math.pi*(D**2-d**2)/4, math.pi*d**2/4
PUMP = 16e-6*1450/60*.95


def line_drop(q, diameter, length=5., zeta=2.):
    if q == 0:
        return 0.
    v = 4*q/(math.pi*diameter**2); re = v*diameter/NU
    lam = 64/re if re < 2300 else .3164/re**.25
    return (lam*length/diameter + zeta)*RHO*v**2/2


def test_default_project_matches_an_independent_hand_calculation():
    result = calculate_project(Project()); c = result.cycle
    # pump flow, line flow, cylinder pressure, duration, useful power
    phases = [(AR*.12, A1*.12, 5000/ETA/AR, .25/.12, 5000*.12),        # regenerative approach
              (A1*.025, A1*.025, 35000/ETA/A1, .05/.025, 35000*.025),  # pressing
              (0., 0., 35000/ETA/A1, 3., 0.),                          # hold
              (A2*.1, A2*.1, 3000/ETA/A2, .3/.1, 3000*.1)]             # return
    line = .012                                       # √(4·A1·0.12/(π·4 m/s)) = 10.9 mm → 12
    assert result.pipe['diameter'] == line
    pressures = [p + line_drop(ql, line) for _, ql, p, _, _ in phases]
    relief = 1.1*max(pressures)
    power = relief*PUMP/(.95*.90)                     # fixed pump, every flow below the pump's
    durations = [t for *_, t, _ in phases]
    loss = sum((power-useful)*t for (*_, t, useful) in phases)
    for (q, ql, _, t, _), pressure, phase in zip(phases, pressures, c['phases']):
        assert (phase.flow, phase.line_flow, phase.pressure, phase.duration) == (
            pytest.approx(q), pytest.approx(ql), pytest.approx(pressure), pytest.approx(t))
    assert c['max_pressure'] == pytest.approx(max(pressures))
    assert c['relief_pressure'] == pytest.approx(relief)
    assert c['peak_power'] == pytest.approx(power) and c['rms_power'] == pytest.approx(power)
    assert c['loss_energy'] == pytest.approx(loss) and c['duration'] == pytest.approx(sum(durations))


def test_every_phase_sees_the_one_physical_line_diameter():
    project = replace(Project(), pipe=Pipe(diameter=.016))
    phases = calculate_project(project).cycle['phases']
    for phase in phases:
        assert phase.line_pressure_drop == pytest.approx(line_drop(phase.line_flow, .016))


def test_practical_screen_never_checks_a_column_shorter_than_two_strokes():
    project = practical_project(Project(), PracticalInputs(stroke=1500.))
    assert project.cylinders[0].effective_length == pytest.approx(3.)
    keep = practical_project(replace(Project(), cylinders=(Cylinder(effective_length=4.),)), PracticalInputs(stroke=1500.))
    assert keep.cylinders[0].effective_length == 4.


def test_detailed_column_shorter_than_the_extended_cylinder_is_flagged():
    short = replace(Project(), cylinders=(Cylinder(stroke=.6, effective_length=.8),),
                    phases=Project().phases[:-1] + (replace(Project().phases[-1], stroke=.6),))
    short = replace(short, phases=(replace(short.phases[0], stroke=.55),) + short.phases[1:])
    codes = {issue.code for issue in calculate_project(short).issues}
    assert 'BUCKLING_LENGTH' in codes
    assert 'BUCKLING_LENGTH' not in {issue.code for issue in calculate_project(Project()).issues}


def test_common_return_pressure_enters_the_retraction_force_balance():
    c = Cylinder(initial_position=.3)
    phase = Phase('Çekme', kind='retract', force=7000., speed=.03, back_pressure=2e5)
    pipe = Pipe(role='return', diameter=.01, length=8., zeta=())
    project = Project(cylinders=(c,), phases=(phase,), pipe=pipe)
    result = calculate_project(project)
    retract, = result.cycle['phases']
    # The annulus takes oil while the full-bore side empties. Excess pump
    # flow from the relief valve joins that return upstream of the tank.
    tank_q = A1*.03 + PUMP - A2*.03
    pressure_loss = 128 * RHO * NU * 8 * tank_q / (math.pi * .01**4)
    expected = (7000/ETA + (2e5 + pressure_loss)*A1) / A2
    assert retract.pressure == pytest.approx(expected)
    assert retract.return_pressure_drop == pytest.approx(pressure_loss)
    assert result.pipe['flow'] == pytest.approx(tank_q)
    assert result.pipe['pressure_drop'] == pytest.approx(pressure_loss)

    # A manually chosen relief level above the cylinder-only value still
    # cannot satisfy the required retract pressure in the actual circuit.
    limited = calculate_project(replace(project, relief_pressure=expected - pressure_loss/2))
    assert not limited.cycle['demand_met']
    assert limited.thermal['status'] == 'scenario_only'


def test_fixed_pump_extra_leakage_is_in_required_flow_and_displacement():
    leak = 3/60000
    phase = Phase(speed=(21/60000)/A1, force=5000.)
    result = calculate_project(Project(pump=Pump(leakage_flow=leak), phases=(phase,)))
    stroke, = result.cycle['phases']
    assert not stroke.feasible
    assert stroke.available_flow * 60000 == pytest.approx(22.04)
    assert result.cycle['max_flow'] * 60000 == pytest.approx(21.)
    assert result.cycle['max_pump_demand'] * 60000 == pytest.approx(24.)
    assert result.cycle['displacement']['required'] * 1e6 == pytest.approx(24000 / (1450*.95))
    assert result.cycle['displacement']['nominal'] * 1e6 == pytest.approx(20.)


def test_idle_pressure_sets_relief_requirement_and_checks_manual_setting():
    idle = Phase('Boşta', kind='idle', force=0., speed=None, duration=6.)
    pump = Pump(idle_pressure=20e5)
    result = calculate_project(Project(pump=pump, phases=(idle,)))
    assert result.cycle['demand_met']
    assert result.cycle['max_pressure'] == 20e5
    assert result.cycle['relief_pressure'] == pytest.approx(22e5)
    assert result.thermal['average_loss'] == pytest.approx(20e5 * PUMP / (.95*.90))
    bad = calculate_project(Project(pump=pump, phases=(idle,), relief_pressure=19e5))
    assert not bad.cycle['demand_met'] and bad.thermal['status'] == 'scenario_only'


def test_idle_obeys_pressure_and_power_controller_limits():
    idle = Phase('Boşta', kind='idle', force=0., speed=None, duration=6.)
    pump = Pump(kind='axial_variable', control='power', idle_pressure=80e5, power_limit=850.)
    project = Project(pump=pump, phases=(idle,))
    result = calculate_project(project)
    phase, = result.cycle['phases']
    assert phase.feasible
    assert phase.shaft_power == pytest.approx(850.)
    assert phase.supply_flow == pytest.approx(850.*.95*.90/80e5)
    pressure_pump = replace(pump, control='pressure', compensator_pressure=70e5)
    result = calculate_project(replace(project, pump=pressure_pump))
    assert not result.cycle['demand_met']


def test_reservoir_extremes_follow_signed_rod_volume_of_multiple_cylinders():
    first = Cylinder(rod=.036)
    second = Cylinder(id='C2', bore=.1, rod=.07, initial_position=.3)
    phases = (Phase('1', kind='extend', force=0.), Phase('2', 'C2', 'retract', force=0.),
              Phase('3', kind='retract', force=0.), Phase('4', 'C2', 'extend', force=0.))
    tank = Thermal(length=.2, width=.1, height=.1, fill_fraction=.5)
    result = calculate_project(Project(cylinders=(first,second), phases=phases, thermal=tank))
    assert result.cycle['repeatable_geometry']
    forward_volume = math.pi * .036**2/4 * .3
    reverse_volume = math.pi * .07**2/4 * .3
    assert result.thermal['minimum_oil_volume'] == pytest.approx(.001 - forward_volume)
    assert result.thermal['maximum_oil_volume'] == pytest.approx(.001 + reverse_volume)
    assert result.thermal['required_initial_oil_volume'] == pytest.approx(PUMP * 240 + forward_volume)
    assert any(issue.code == 'TANK_OVERFLOW' and issue.severity == 'critical' for issue in result.issues)

    empty = calculate_project(Project(thermal=replace(tank, fill_fraction=.1)))
    assert empty.thermal['minimum_oil_volume'] < 0
    assert empty.thermal['status'] == 'scenario_only'
    assert any(issue.code == 'TANK_EMPTY' and issue.severity == 'critical' for issue in empty.issues)
