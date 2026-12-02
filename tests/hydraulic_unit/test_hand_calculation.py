"""The default HPU project recomputed by hand from first principles, line by line."""
import math
from dataclasses import replace

import pytest

from modules.hydraulic_unit.core.models import Cylinder, Pipe, Project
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
