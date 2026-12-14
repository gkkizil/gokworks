"""Power–speed calculators checked against worked examples of the gear-motor selection guide."""

import pytest

from modules.power_drive import rules
from modules.power_drive.motor import BRAKES, _motion, linear_jn2, select_brake, select_power

APPROX = dict(rel=.02)


def run(key, **raw):
    return rules.evaluate(key, {k: str(v).replace('.', ',') if isinstance(v, float) else str(v)
                                for k, v in raw.items()})


@pytest.mark.parametrize('app', rules.APPS, ids=lambda app: app.key)
def test_every_application_computes_with_its_defaults(app):
    result = rules.evaluate(app.key, {})
    assert result.output.power_kw > 0 and result.output.speed_rpm > 0
    assert result.selected_kw in rules.STANDARD_POWERS
    assert result.output_torque_nm == pytest.approx(9550 * result.output.power_kw / result.output.speed_rpm)
    assert result.ratio == pytest.approx(1400 / result.output.speed_rpm)
    if app.dynamics == 'start':
        assert result.start.time_s > 0
    if app.dynamics == 'braked':
        assert result.braked.brake_nm in BRAKES and result.braked.up.brake_mm > 0


def test_travel_drive_matches_example_one():
    # 3000 kg on steel rails, 0.3 m/s, wheel 300 mm, axle 80 mm, rolling bearings, η 0.85
    result = run('travel', mass=3000, speed=.3, wheel_d=300, axle_d=80, safety=1, efficiency=.85)
    force = dict(result.output.rows)['Yürüme direnci · N']
    assert force == pytest.approx(284, rel=.01)
    assert result.output.power_kw == pytest.approx(.10, abs=.005)
    assert result.output.speed_rpm == pytest.approx(19.1, rel=.01)


def test_roller_belt_conveyor_is_close_to_example_three():
    # The guide applies the incline to belt and load together and drops cos α; that prints 4.85 kW.
    result = run('conveyor', load='Dökme yük', angle=5, speed=.5, length=15, belt_mass=10, capacity=320,
                 roller_d=80, roller_bearing_d=35, site='Çok temiz', drum_d=450, safety=1, efficiency=.8,
                 belt_w=1400)
    assert result.output.power_kw == pytest.approx(4.85, rel=.06)
    assert result.output.speed_rpm == pytest.approx(21.2, rel=.01)


def test_sliding_plastic_belt_is_close_to_example_four():
    result = run('conveyor', type='Sac üzerinde kayan plastik bant', angle=5, speed=.5, length=15,
                 belt_mass=1, part_mass=80, spacing=.3, site='Çok temiz', drum_d=450, safety=1,
                 efficiency=.8)
    assert result.output.power_kw == pytest.approx(8.3, rel=.03)


def test_screw_jack_matches_example_five():
    result = run('screw_jack', mass=5000, speed=2, thread='Kare / düz profil', pitch=10, starts=1, pitch_d=65,
                 pair='Kendi değerim', mu=.4, safety=1, efficiency=.8)
    assert result.output.speed_rpm == pytest.approx(200)
    assert result.output.power_kw == pytest.approx(19.3, rel=.01)
    assert 'Var' in dict(result.output.rows)['Kendiliğinden kilitlenme']


def test_rope_hoist_matches_example_six():
    # the guide's 0.8 total efficiency = 0.8889 gear × 0.9 rope efficiency of two falls
    result = run('hoist', mass=5000, speed=7 / 60, drum_d=350, reeving='İki donam', safety=1,
                 efficiency=.8889)
    assert result.output.power_kw == pytest.approx(7.15, rel=.01)
    assert result.output.speed_rpm == pytest.approx(12.73, rel=.01)
    assert result.selected_kw == 7.5


def test_braked_start_and_stop_follow_example_six_dynamics():
    up = _motion(1430, 1400, 7 / 60, .022, .00304, .8, 125.25, 48, 48 * .64, 96, .05, .2)
    assert up.accel_s == pytest.approx(.25, abs=.005)
    assert up.brake_s == pytest.approx(.067, abs=.003)
    # the guide prints 4.6 mm; its own numbers give 5.29 mm
    assert up.brake_mm == pytest.approx(5.29, rel=.02)


def test_linear_inertia_and_tables():
    assert linear_jn2(1000, 1) == pytest.approx(91190, rel=1e-4)
    assert select_power(.2) == .25 and select_power(37) == 37 and select_power(38) is None
    assert select_brake(10) == 12 and select_brake(401) is None


def test_load_class_from_inertia_factor():
    assert rules.load_class(.1).startswith('U')
    assert rules.load_class(1).startswith('M')
    assert rules.load_class(5).startswith('H')
    result = rules.evaluate('conveyor', {})
    assert result.inertia_factor > 0 and result.load_class


def test_manual_motor_and_brake_choices_are_checked():
    with pytest.raises(ValueError, match='standart'):
        rules.evaluate('hoist', {}, motor_power='1,3')
    with pytest.raises(ValueError):
        rules.evaluate('hoist', {}, motor_power='0,18')
    with pytest.raises(ValueError, match='Fren'):
        rules.evaluate('hoist', {}, brake='7')
    with pytest.raises(ValueError):
        rules.evaluate('hoist', {}, motor_speed='1500')
    bigger = rules.evaluate('hoist', {}, motor_power='11', brake='150', braking='Ani frenleme')
    assert (bigger.selected_kw, bigger.braked.brake_nm) == (11, 150)
    assert bigger.braked.up.brake_s < rules.evaluate('hoist', {}).braked.up.brake_s


@pytest.mark.parametrize('key,field,value', [
    ('conveyor', 'speed', '0'), ('conveyor', 'speed', 'abc'), ('hoist', 'efficiency', '1,5'),
    ('conveyor', 'spacing', '50'), ('travel', 'pair', 'yok'),
])
def test_bad_inputs_raise_readable_errors(key, field, value):
    with pytest.raises(ValueError) as error:
        rules.evaluate(key, {field: value})
    assert str(error.value)


def test_downhill_travel_reports_a_driving_load():
    result = run('travel', angle=10)
    assert result.output.power_down_kw < 0
    assert result.braked.down is not None
    assert any('sürüklüyor' in text for text in result.warnings)


def test_unknown_application_is_rejected():
    with pytest.raises(KeyError):
        rules.evaluate('nope', {})
