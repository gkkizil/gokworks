"""Turkish number formatting for tables and reports: 12.345,6 (dot thousands, comma decimals)."""
from decimal import Decimal, ROUND_HALF_UP


def tr(value, places=0, *, empty='—'):
    if value is None or value == '': return empty
    number = Decimal(str(value))
    quant = Decimal(1).scaleb(-places) if places else Decimal(1)
    number = number.quantize(quant, rounding=ROUND_HALF_UP)
    sign = '-' if number < 0 else ''
    whole, _, frac = f'{abs(number):f}'.partition('.')
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:]); whole = whole[:-3]
    groups.insert(0, whole)
    return sign + '.'.join(groups) + (',' + frac if frac else '')


def money(value):
    return tr(value, 2) + ' TL' if value is not None else '—'


def length_mm(value):
    """Lengths keep their own precision (no forced decimals): 1.250,5 / 6.000."""
    if value in (None, ''): return '—'
    number = Decimal(str(value)).normalize()
    places = max(0, -number.as_tuple().exponent)
    return tr(number, places)
