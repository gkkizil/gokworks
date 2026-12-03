import pytest

from shared.numbers import parse_number


@pytest.mark.parametrize('value, expected', [(' 1,25 ', 1.25), ('1.500', 1.5), (7, 7.)])
def test_decimal_input_without_grouping(value, expected):
    assert parse_number(value) == expected


def test_dot_grouping_is_opt_in_and_requires_complete_groups():
    assert parse_number(' -1.500,5 ', allow_thousands=True) == -1500.5
    assert parse_number('1.500', allow_thousands=True) == 1500.
    assert parse_number('1.500.000,25', allow_thousands=True) == 1500000.25
    with pytest.raises(ValueError, match='geçerli bir sayı'):
        parse_number('1.500,5')
    with pytest.raises(ValueError, match='geçerli bir sayı'):
        parse_number('1.50,5', allow_thousands=True)


@pytest.mark.parametrize('value', ['NaN', '-inf', float('inf')])
def test_nonfinite_numbers_are_rejected(value):
    with pytest.raises(ValueError, match='Boy: sonlu bir sayı'):
        parse_number(value, 'Boy')


@pytest.mark.parametrize('value', [True, None, '', '1 2'])
def test_invalid_input_has_a_turkish_field_error(value):
    with pytest.raises(ValueError, match='Boy: geçerli bir sayı'):
        parse_number(value, 'Boy')
