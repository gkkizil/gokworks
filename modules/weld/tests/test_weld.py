from math import sqrt

import pytest

from modules.weld.rules import calculate


def inputs(**changes):
    return dict(dict(material='S235', size=4, length=100, thin_plate=10, along_force=10000, across_force=0),
                **changes)


def test_jrc_worked_example_seven_at_room_temperature():
    # JRC worked example 7, before applying its fire reduction factor: Fw,Rd = 1570 N/mm.
    result = calculate(**inputs(material='S355', size=6, fu=510))
    assert result.beta_w == .9
    assert result.resistance_n_per_mm == pytest.approx(1570, abs=.5)
    assert calculate(**inputs(material='S355')).fu_mpa == 470


def test_hand_calculation_for_shear_along_the_weld():
    # S235, a = 4, L = 100: τ∥ = 10000 / 400 = 25 MPa; √3·25 = 43,3 MPa against 360/(0,8·1,25) = 360 MPa.
    result = calculate(**inputs())
    assert result.shear_longitudinal_mpa == 25 and result.normal_mpa == 0
    assert result.equivalent_limit_mpa == pytest.approx(360)
    assert result.directional_ratio == pytest.approx(25*sqrt(3)/360)
    # fvw,d = 360/(√3·0,8·1,25) = 207,8 MPa; Fw,Rd = 831,4 N/mm against 100 N/mm: same 12 %.
    assert result.resistance_n_per_mm == pytest.approx(831.38, abs=.01)
    assert result.simplified_ratio == pytest.approx(result.directional_ratio)
    assert result.ok and result.capacity_n == pytest.approx(10000/result.directional_ratio)


def test_force_across_the_weld_splits_at_45_degrees_and_gains_on_the_simple_method():
    # F⊥ = 100 kN on a = 4, L = 100: σ⊥ = τ⊥ = 100000/(√2·400) = 176,8 MPa; √(σ²+3τ²) = 2σ = 353,6 MPa.
    result = calculate(**inputs(along_force=0, across_force=100000))
    assert result.normal_mpa == result.shear_transverse_mpa == pytest.approx(176.777, abs=.001)
    assert result.equivalent_mpa == pytest.approx(353.553, abs=.001)
    assert result.directional_ratio == pytest.approx(353.553/360, abs=1e-5) and result.ok
    # The simple method ignores the direction: 1000 N/mm against 831,4 N/mm.
    assert result.simplified_ratio == pytest.approx(1000/831.38, abs=1e-4) and result.simplified_ratio > 1
    # Pushing instead of pulling is checked the same way (safe side).
    assert calculate(**inputs(along_force=0, across_force=-100000)).directional_ratio == result.directional_ratio


def test_forces_in_kn_and_kg_are_converted_to_newtons():
    assert calculate(**inputs(along_force=10, force_unit='kN')).along_n == 10000
    kilograms = calculate(**inputs(along_force=1000, across_force=500, force_unit='kg'))
    assert kilograms.along_n == pytest.approx(9806.65) and kilograms.across_n == pytest.approx(4903.325)
    assert kilograms.force(kilograms.along_n) == pytest.approx(1000)
    with pytest.raises(ValueError):
        calculate(**inputs(force_unit='ton'))


def test_leg_size_and_weld_count_are_converted_to_throat_and_total_length():
    leg = calculate(**inputs(size_kind='Bacak z', size=4*sqrt(2)))
    assert leg.throat_mm == pytest.approx(4) and leg.leg_mm == pytest.approx(4*sqrt(2))
    two = calculate(**inputs(count=2, along_force=20000))
    one = calculate(**inputs())
    assert two.total_length_mm == 200 and two.directional_ratio == pytest.approx(one.directional_ratio)


def test_failing_weld_suggests_a_throat_and_length_that_pass():
    result = calculate(**inputs(along_force=50000))
    overloaded = calculate(**inputs(along_force=200000))
    assert result.ok and not overloaded.ok
    assert overloaded.directional_ratio == pytest.approx(4*result.directional_ratio)
    assert overloaded.capacity_n == pytest.approx(result.capacity_n)
    fixed = calculate(**inputs(along_force=200000, size=overloaded.required_throat_mm, thin_plate=20))
    longer = calculate(**inputs(along_force=200000, length=overloaded.required_length_mm))
    assert fixed.ok and longer.ok
    assert overloaded.required_throat_mm % .5 == 0
    assert not calculate(**inputs(along_force=200000, size=overloaded.required_throat_mm-.5, thin_plate=20)).ok


def test_small_throat_short_length_geometry_and_long_joint_have_separate_warnings():
    result = calculate(**inputs(size='2,8', length=20, thin_plate=3))
    assert len(result.warnings) == 3
    assert any('alt sınır' in warning for warning in result.warnings)
    assert any('üst sınır' in warning for warning in result.warnings)
    assert any('dikiş boyu' in warning for warning in result.warnings)
    assert any('uzun birleşim' in w for w in calculate(**inputs(length=700)).warnings)


@pytest.mark.parametrize('value, field', [(0, 'length'), ('nan', 'size'), ('AISI 304', 'material'),
                                          ('1,5', 'count'), (0, 'count'), ('Çap', 'size_kind')])
def test_out_of_scope_or_invalid_input_is_rejected(value, field):
    with pytest.raises(ValueError):
        calculate(**inputs(**{field: value}))


def test_suggested_throat_is_flagged_when_it_does_not_fit_on_the_thin_plate():
    thin = calculate(**inputs(along_force=200000, thin_plate=8))
    assert thin.required_throat_mm > thin.maximum_throat_mm and not thin.throat_fits
    assert calculate(**inputs(along_force=200000, thin_plate=20)).throat_fits


def test_process_is_recorded_with_its_iso_4063_number_and_does_not_change_the_resistance():
    mag = calculate(**inputs())
    assert mag.process.startswith('MAG') and mag.process_code == '135'
    for process in ('Lazer', 'Tozaltı', 'Örtülü elektrot (elektrik ark)', 'TIG · tungsten elektrot'):
        other = calculate(**inputs(process=process))
        assert other.directional_ratio == mag.directional_ratio and other.resistance_n_per_mm == mag.resistance_n_per_mm
    assert calculate(**inputs(process='Lazer')).process_code == '52'
    assert any('MAG (135)' in w for w in calculate(**inputs(process='MIG · gazaltı, soy gaz')).warnings)
    assert not any('MAG (135)' in w for w in mag.warnings)
    with pytest.raises(ValueError):
        calculate(**inputs(process='Kaynak'))
