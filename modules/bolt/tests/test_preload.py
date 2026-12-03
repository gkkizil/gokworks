import pytest

from modules.bolt.preload import calculate
from modules.bolt_torque.rules import calculate as quick_calculate


@pytest.mark.parametrize(('metric', 'friction', 'preload_n', 'torque_nm'), [
    ('M8', .10, 19100, 21.6),   # Bossard table F.053, 8.8, 90% yield utilization.
    ('M12', .14, 41900, 93.),   # Bossard table F.054, same section and grade.
])
def test_assembly_preload_and_torque_match_bossard(metric, friction, preload_n, torque_nm):
    result = calculate(metric=metric, grade='8.8', thread_series='Kaba diş', pitch=None,
                       preload_percent=90, mu_thread=friction, mu_bearing=friction)
    assert result.preload_n == pytest.approx(preload_n, rel=.03)
    assert result.torque_nm == pytest.approx(torque_nm, rel=.03)


def test_fast_torque_agrees_at_same_axial_load_and_equivalent_k():
    result = calculate(metric='M10', grade='8.8', thread_series='İnce diş', pitch='1,25')
    full_yield = quick_calculate(metric='M10', grade='8.8', thread_series='İnce diş',
                                 pitch='1,25', preload_percent=100)
    quick = quick_calculate(metric='M10', grade='8.8', thread_series='İnce diş', pitch='1,25',
                            preload_percent=100*result.preload_n/full_yield.preload_n, k=result.equivalent_k)
    assert quick.preload_n == pytest.approx(result.preload_n)
    assert quick.torque_nm == pytest.approx(result.torque_nm)
    assert result.quick_torque_nm == pytest.approx(.2*result.preload_n*.01)


def test_alpha_range_and_settlement_produce_conservative_remaining_minimum():
    result = calculate(metric='M10', grade='8.8', thread_series='Kaba diş', pitch=None,
                       settlement=10, compliance=5, alpha_low='1,6', alpha_high='2')
    assert result.minimum_range_n == pytest.approx((result.preload_n/2, result.preload_n/1.6))
    assert result.settlement_loss_n == 2000
    assert result.retained_minimum_range_n == pytest.approx([load-2000 for load in result.minimum_range_n])


@pytest.mark.parametrize(('changes', 'message'), [
    ({'alpha_low': '1,6', 'alpha_high': '1,2'}, 'Üst sıkma faktörü'),
    ({'settlement': 4}, 'Toplam esneklik'),
    ({'mu_bearing': 'NaN'}, 'Baş altı sürtünmesi'),
    ({'metric': 'M39'}, 'DKm'),
])
def test_invalid_preload_input_is_rejected(changes, message):
    params = dict(metric='M10', grade='8.8', thread_series='Kaba diş', pitch=None)
    params.update(changes)
    with pytest.raises(ValueError, match=message):
        calculate(**params)
