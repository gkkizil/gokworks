import pytest

from modules.bearing_life.rules import calculate


def inputs(**changes):
    params = dict(kind='Bilyalı', dynamic_rating=32000, radial=2500, axial=0, x=1, y=0, rpm=900)
    params.update(changes)
    return params


def test_nsk_6208_radial_example():
    result = calculate(**inputs())
    assert result.equivalent_load_n == 2500
    assert result.basic_million_revs == pytest.approx(2097.152)
    assert result.basic_hours == pytest.approx(39000, rel=.005)  # NSK rounds to 39,000 h.
    assert result.reliability_percent == 90 and result.a1 == 1


def test_nsk_6208_combined_example_and_iso_reliability():
    result = calculate(**inputs(axial=1000, x='0,56', y='1,67', reliability='95'))
    assert result.equivalent_load_n == 3070
    assert result.basic_hours == pytest.approx(21000, rel=.005)
    assert result.a1 == .64
    assert result.reliability_hours == pytest.approx(13422.117)
    assert result.reliability_million_revs == pytest.approx(result.basic_million_revs*.64)


def test_roller_uses_ten_thirds_power():
    result = calculate(**inputs(kind='Makaralı', dynamic_rating=25000, rpm=1000, reliability=99))
    assert result.basic_million_revs == pytest.approx(2154.43469)
    assert result.a1 == .25


@pytest.mark.parametrize(('changes', 'message'), [
    ({'radial': 0}, 'Eşdeğer yük P sıfırdan büyük'),
    ({'x': 0, 'y': 0}, 'Eşdeğer yük P sıfırdan büyük'),
    ({'rpm': 0}, 'Devir n sıfırdan büyük'),
    ({'radial': -1}, 'Radyal yük Fr negatif olamaz'),
])
def test_unusable_loads_and_speed_are_reported(changes, message):
    with pytest.raises(ValueError, match=message):
        calculate(**inputs(**changes))
