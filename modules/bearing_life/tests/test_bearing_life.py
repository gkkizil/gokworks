import pytest

from modules.bearing_life import catalog
from modules.bearing_life.rules import calculate, equivalent_factors, select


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


def bearing(designation):
    return next(b for b in catalog.BEARINGS if b.designation == designation)


def test_catalogue_rows_are_complete_and_grouped_by_type():
    assert len(catalog.BEARINGS) == 298
    assert {b.kind for b in catalog.BEARINGS} == set(catalog.TYPES)
    for b in catalog.BEARINGS:
        assert 10 <= b.d < b.D and b.B > 0 and b.C > 0 and b.C0 > 0 and b.limiting_speed > 0
    sample = bearing('6208')
    assert (sample.d, sample.D, sample.B, sample.C, sample.C0, sample.f0) == (40, 80, 18, 32.5, 19, 13.8)
    assert (bearing('30208').e, bearing('30208').Y) == (.37, 1.6)
    assert (bearing('22210 E').Y1, bearing('22210 E').Y2) == (2.8, 4.2)


def test_deep_groove_factors_follow_the_f0_fa_c0_table():
    # f0·Fa/C0 = 13.8 · 1000 / 19000 = 0.726 → e ≈ 0.262, Y ≈ 1.692; Fa/Fr = 0.4 > e.
    x, y = equivalent_factors(bearing('6208'), 2500, 1000)
    assert x == .56 and y == pytest.approx(1.6925, abs=1e-4)
    assert equivalent_factors(bearing('6208'), 2500, 500) == (1, 0)  # Fa/Fr = 0.2 ≤ e
    assert equivalent_factors(bearing('6208'), 2500, 0) == (1, 0)


@pytest.mark.parametrize(('designation', 'radial', 'axial', 'expected'), [
    ('30208', 2500, 500, (1, 0)), ('30208', 2500, 1000, (.4, 1.6)),
    ('22210 E', 5000, 1000, (1, 2.8)), ('22210 E', 2000, 1000, (.67, 4.2)),
    ('1208 ETN9', 2500, 1000, (.65, 4.5)), ('7208 BECBP', 1000, 2000, (.35, .57)),
    ('51108', 0, 3000, (0, 1)),
])
def test_equivalent_load_rules_per_type(designation, radial, axial, expected):
    assert equivalent_factors(bearing(designation), radial, axial) == expected


@pytest.mark.parametrize(('designation', 'radial', 'axial', 'message'), [
    ('NU 208 ECP', 2500, 100, 'eksenel yük taşımaz'), ('51108', 100, 1000, 'radyal yük taşımaz'),
    ('51108', 0, 0, 'eksenel yük gerekir'), ('6208', 0, 1000, 'radyal yük gerekir'),
])
def test_bearings_that_cannot_carry_the_load_say_why(designation, radial, axial, message):
    with pytest.raises(ValueError, match=message):
        equivalent_factors(bearing(designation), radial, axial)


def test_selector_recommends_the_smallest_bearing_that_lasts():
    selection = select(bore=40, radial=2500, axial=1000, rpm=900, required_hours=20000)
    names = [c.bearing.designation for c in selection.suitable]
    assert names[0] == '6208' and '6008' not in names and 'NU 208 ECP' not in names
    best = selection.suitable[0]
    assert best.equivalent_load_n == pytest.approx(.56*2500+1.6925*1000, abs=.2)
    assert best.basic_hours == pytest.approx(1e6/60/900*(32500/best.equivalent_load_n)**3)
    assert [c.bearing.D for c in selection.suitable] == sorted(c.bearing.D for c in selection.suitable)
    unsuitable = {c.bearing.designation: c.reasons for c in selection.candidates if not c.ok}
    assert unsuitable['6008'] == ('Ömür yetersiz.',)


def test_selector_filters_by_type_reliability_and_speed():
    rollers = select(bore=50, kind='Oynak makaralı', radial=20000, axial=3000, rpm=1500, required_hours=30000)
    assert {c.bearing.kind for c in rollers.candidates} == {'Oynak makaralı'}
    strict = select(bore=40, radial=2500, axial=1000, rpm=900, required_hours=20000, reliability=99)
    assert strict.a1 == .25 and '6208' not in [c.bearing.designation for c in strict.suitable]
    fast = select(bore=40, kind='Konik makaralı', radial=2000, axial=0, rpm=8000, required_hours=1000)
    assert all('sınır devri' in ' '.join(c.reasons) for c in fast.candidates if c.bearing.limiting_speed < 8000)


@pytest.mark.parametrize(('changes', 'message'), [
    ({'bore': 41}, 'Kullanılabilir delik çapları'),
    ({'radial': 0, 'axial': 0}, 'radyal veya eksenel yük'),
    ({'kind': 'Yok'}, 'çeşidini listeden'),
    ({'required_hours': 0}, 'İstenen ömür sıfırdan büyük'),
])
def test_selector_rejects_unusable_requests(changes, message):
    params = dict(bore=40, radial=2500, axial=0, rpm=900, required_hours=20000)
    params.update(changes)
    with pytest.raises(ValueError, match=message):
        select(**params)
