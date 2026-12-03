"""A3: one number rule for user input (shared.numbers)."""
import pytest

from shared.numbers import parse, parse_range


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
