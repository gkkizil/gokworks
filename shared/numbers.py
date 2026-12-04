"""One rule for numbers typed by the user (A3), without Qt.

Decimal comma or point are both accepted ("12,5" = "12.5"). A thousands group
is accepted only together with a decimal comma ("1.234,5" = 1234.5); "1.500" on
its own is refused as ambiguous (1500 or 1,5?). Spaces (also no-break spaces)
are ignored, so "1 500" = 1500. Infinity and NaN are refused. Modules move to
this rule as they are touched; the weight tool already uses it.
"""

import math
import re

_GROUPED = re.compile(r'[+-]?\d{1,3}(\.\d{3})+')
_GROUPED_DECIMAL = re.compile(r'[+-]?\d{1,3}(\.\d{3})+,\d+')


def parse(value, label='Değer'):
    """float from user text or a number; ValueError with a Turkish message otherwise."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f'{label} için geçerli bir sayı girin.')
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip().replace(' ', '').replace(' ', '').replace(' ', '')
        if ',' in text and '.' in text:
            if text.rfind(',') > text.rfind('.') and _GROUPED_DECIMAL.fullmatch(text):
                text = text.replace('.', '').replace(',', '.')   # 1.234,5
            else:
                raise ValueError(f'{label}: “{value}” anlaşılamadı. Ondalık için yalnız virgül kullanın (ör. 1234,5).')
        elif ',' in text:
            text = text.replace(',', '.')
        elif _GROUPED.fullmatch(text):
            raise ValueError(f'{label}: “{value}” belirsiz (bin mi, ondalık mı?). '
                             'Ondalık için virgül kullanın, binlik ayırıcı yazmayın.')
        try:
            number = float(text)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f'{label} için geçerli bir sayı girin.') from None
    if not math.isfinite(number):
        raise ValueError(f'{label} sonlu bir sayı olmalı.')
    return number


def parse_range(value, label='Değer', *, minimum=None, maximum=None, positive=False):
    """``parse`` plus limits: positive (> 0) or an inclusive minimum/maximum."""
    number = parse(value, label)
    if positive and number <= 0:
        raise ValueError(f'{label} sıfırdan büyük olmalı.')
    if minimum is not None and number < minimum:
        raise ValueError(f'{label} en az {minimum:g} olmalı.' if minimum else f'{label} negatif olamaz.')
    if maximum is not None and number > maximum:
        raise ValueError(f'{label} en fazla {maximum:g} olabilir.')
    return number


def parse_number(value, title='Değer', *, allow_thousands=False):
    """Read a decimal comma or point, with dot grouping when explicitly enabled."""
    invalid = f'{title}: geçerli bir sayı girin.'
    if isinstance(value, bool):
        raise ValueError(invalid)
    try:
        text = str(value).strip()
        if allow_thousands and (_GROUPED.fullmatch(text) or _GROUPED_DECIMAL.fullmatch(text)):
            text = text.replace('.', '')
        number = float(text.replace(',', '.'))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(invalid) from None
    if not math.isfinite(number):
        raise ValueError(f'{title}: sonlu bir sayı girin.')
    return number
