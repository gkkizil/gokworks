import pytest

from modules.weld.rules import calculate


def inputs(**changes):
    return dict(dict(material='S235', throat=4, length=100, thin_plate=10, normal_force=0,
                     transverse_force=0, longitudinal_force=10000), **changes)


def test_jrc_worked_example_seven_at_room_temperature():
    # JRC worked example 7, before applying its fire reduction factor.
    result = calculate(**inputs(material='S355', throat=6, fu=510))
    assert result.beta_w == .9
    assert result.resistance_n_per_mm == pytest.approx(1570, abs=.5)
    assert calculate(**inputs(material='S355')).fu_mpa == 470


def test_directional_applies_separate_tension_limit_and_resolves_shear():
    tension = calculate(**inputs(normal_force=104000, longitudinal_force=0))
    compression = calculate(**inputs(normal_force=-104000, longitudinal_force=0))
    shear = calculate(**inputs(transverse_force=60000, longitudinal_force=0))
    assert tension.normal_mpa == 260 and tension.normal_limit_mpa == pytest.approx(259.2)
    assert tension.directional_ratio > 1 > compression.directional_ratio
    assert shear.shear_transverse_mpa == 150
    assert shear.equivalent_mpa == pytest.approx(259.808, abs=.001)
    assert shear.directional_ratio == pytest.approx(shear.simplified_ratio)


def test_small_throat_and_short_length_and_geometry_limit_have_separate_warnings():
    result = calculate(**inputs(throat='2,8', length=20, thin_plate=3))
    assert len(result.warnings) == 3
    assert any('alt sınır' in warning for warning in result.warnings)
    assert any('üst sınır' in warning for warning in result.warnings)
    assert any('dikiş boyu' in warning for warning in result.warnings)


@pytest.mark.parametrize('value, field', [(0, 'length'), ('nan', 'throat'), ('AISI 304', 'material')])
def test_out_of_scope_or_invalid_input_is_rejected(value, field):
    with pytest.raises(ValueError):
        calculate(**inputs(**{field: value}))
