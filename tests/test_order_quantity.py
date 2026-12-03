"""Set and spare multiplication shared by DXF/DWG, Nesting and Profile cutting (S1)."""
import pytest

from shared.order_quantity import OrderQuantity


def test_default_keeps_the_assembly_count():
    order = OrderQuantity()
    assert order.is_default and order.total(12) == 12 and order.total(0) == 0


def test_sets_percent_and_fixed_spares_round_up_exactly():
    # 12 · 2 · 1.15 = 27.6 → 28, then +3 fixed spares.
    assert OrderQuantity(2, 15, 3).total(12) == 31
    # Exact fractions: 10 · 3 · 1.1 is 33, not 33.000000000000004 → 34.
    assert OrderQuantity(3, 10, 0).total(10) == 33
    assert OrderQuantity(1, 12.5, 0).total(8) == 9
    assert OrderQuantity(1, 0, 2).total(0) == 0


def test_user_input_accepts_comma_decimals_and_rejects_bad_values():
    assert OrderQuantity.parse('2', '7,5', '1') == OrderQuantity(2, 7.5, 1)
    assert OrderQuantity.parse(' 3 ', '10%', '0') == OrderQuantity(3, 10, 0)
    for args in (('0', '0', '0'), ('1,5', '0', '0'), ('1', '-1', '0'), ('1', 'abc', '0'),
                 ('1', '0', '-2'), ('', '0', '0'), ('1', '0', '2.5'), ('1', '2000', '0')):
        with pytest.raises(ValueError):
            OrderQuantity.parse(*args)
    with pytest.raises(ValueError):
        OrderQuantity(True, 0, 0)


def test_saved_records_round_trip_and_old_files_mean_one_set():
    order = OrderQuantity(4, 2.5, 6)
    assert OrderQuantity.from_data(order.to_data()) == order
    assert OrderQuantity.from_data(None) == OrderQuantity()
    assert OrderQuantity.from_data({}) == OrderQuantity()
    with pytest.raises(ValueError):
        OrderQuantity.from_data({'sets': 2, 'unknown': 1})


def test_description_names_only_what_is_set():
    assert OrderQuantity().describe() == '1 takım'
    assert OrderQuantity(2, 7.5, 3).describe() == '2 takım · %7,5 yedek · +3 yedek adet'
