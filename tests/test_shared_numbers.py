"""A3: one number rule for user input (shared.numbers)."""
import pytest

from shared.numbers import parse, parse_range, parse_number


@pytest.mark.parametrize('text, value', [('12,5', 12.5), ('12.5', 12.5), (' 1 500 ', 1500), ('1.234,5', 1234.5),
                                         ('-0,25', -.25), (7, 7.), (2.5, 2.5), ('1e3', 1000.)])
def test_accepted_forms(text, value):
    assert parse(text) == value


@pytest.mark.parametrize('text, message', [('1.500', 'belirsiz'), ('1,234.5', 'anlaşılamadı'), ('', 'geçerli'),
                                           ('abc', 'geçerli'), ('inf', 'sonlu'), (True, 'geçerli'), (None, 'geçerli')])
def test_refused_forms(text, message):
    with pytest.raises(ValueError, match=message):
        parse(text, 'Boy')


def test_limits_and_the_weight_tool_uses_the_same_rule():
    from modules.weight.rules import parse_number
    assert parse_range('0', minimum=0) == 0 and parse_range('5', maximum=5) == 5
    for kwargs, text in ((dict(positive=True), '0'), (dict(minimum=0), '-1'), (dict(maximum=5), '5,1')):
        with pytest.raises(ValueError):
            parse_range(text, **kwargs)
    assert parse_number('1.234,5') == parse('1.234,5')
    with pytest.raises(ValueError, match='belirsiz'):
        parse_number('1.500')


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
