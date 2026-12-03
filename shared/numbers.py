"""Finite numbers from Turkish input fields."""

from math import isfinite
import re


_GROUPED = re.compile(r'[+-]?\d{1,3}(?:\.\d{3})+(?:,\d+)?')


def parse_number(value, title='Değer', *, allow_thousands=False):
    """Read a decimal comma or point, with dot grouping when explicitly enabled."""
    invalid = f'{title}: geçerli bir sayı girin.'
    if isinstance(value, bool):
        raise ValueError(invalid)
    try:
        text = str(value).strip()
        if allow_thousands and _GROUPED.fullmatch(text):
            text = text.replace('.', '')
        number = float(text.replace(',', '.'))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(invalid) from None
    if not isfinite(number):
        raise ValueError(f'{title}: sonlu bir sayı girin.')
    return number
