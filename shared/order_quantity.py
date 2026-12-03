"""Set and spare multipliers for production quantities, without Qt.

The assembly (or demand) count is multiplied by the number of sets, a spare
percentage is added and the result rounded up, then a fixed spare count is
added: total = ceil(base · sets · (1 + percent/100)) + fixed.
Exact fractions keep 12 · 2 · 1.15 from becoming 27.599999.
"""

from dataclasses import dataclass, asdict
from fractions import Fraction
import math

MAX_SETS = 1000
MAX_PERCENT = 1000
MAX_FIXED = 10000


def _integer(value, name, minimum, maximum):
    if type(value) is bool:
        raise ValueError(f'{name} tam sayı olmalı.')
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError(f'{name} boş bırakılamaz.')
        try:
            value = int(text)
        except ValueError:
            raise ValueError(f'{name} tam sayı olmalı.') from None
    if type(value) is float and value.is_integer():
        value = int(value)
    if type(value) is not int:
        raise ValueError(f'{name} tam sayı olmalı.')
    if not minimum <= value <= maximum:
        raise ValueError(f'{name} {minimum}–{maximum} arasında olmalı.')
    return value


def _percent(value):
    if type(value) is bool:
        raise ValueError('Yedek yüzdesi sayı olmalı.')
    if isinstance(value, str):
        text = value.strip().replace(',', '.').removesuffix('%').strip()
        if not text:
            raise ValueError('Yedek yüzdesi boş bırakılamaz.')
        try:
            value = Fraction(text)
        except (ValueError, ZeroDivisionError):
            raise ValueError('Yedek yüzdesi sayı olmalı.') from None
    elif isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError('Yedek yüzdesi sonlu olmalı.')
        value = Fraction(str(value))
    else:
        raise ValueError('Yedek yüzdesi sayı olmalı.')
    if not 0 <= value <= MAX_PERCENT:
        raise ValueError(f'Yedek yüzdesi 0–{MAX_PERCENT} arasında olmalı.')
    return value


@dataclass(frozen=True)
class OrderQuantity:
    """Sets (≥1), spare percentage (≥0) and fixed spare count (≥0)."""
    sets: int = 1
    spare_percent: float = 0
    spare_fixed: int = 0

    def __post_init__(self):
        _integer(self.sets, 'Takım adedi', 1, MAX_SETS)
        _percent(self.spare_percent)
        _integer(self.spare_fixed, 'Yedek adet', 0, MAX_FIXED)

    @classmethod
    def parse(cls, sets='1', spare_percent='0', spare_fixed='0'):
        """Read user input (text or numbers); comma decimals are accepted."""
        percent = _percent(spare_percent)
        return cls(_integer(sets, 'Takım adedi', 1, MAX_SETS),
                   int(percent) if percent.denominator == 1 else float(percent),
                   _integer(spare_fixed, 'Yedek adet', 0, MAX_FIXED))

    @classmethod
    def from_data(cls, data):
        """Saved values; a missing record is 1 set and no spares (old projects)."""
        if data is None:
            return cls()
        if not isinstance(data, dict) or set(data) - {'sets', 'spare_percent', 'spare_fixed'}:
            raise ValueError('Takım/yedek kaydı geçersiz.')
        return cls.parse(data.get('sets', 1), data.get('spare_percent', 0), data.get('spare_fixed', 0))

    def to_data(self):
        return asdict(self)

    @property
    def is_default(self):
        return self.sets == 1 and self.spare_percent == 0 and self.spare_fixed == 0

    def total(self, base):
        """Production count for one assembly/demand count; 0 stays 0."""
        base = _integer(base, 'Adet', 0, 10**9)
        if base == 0:
            return 0
        exact = base * self.sets * (100 + _percent(self.spare_percent)) / 100
        return math.ceil(exact) + self.spare_fixed

    def describe(self):
        """Short Turkish summary for logs and reports."""
        parts = [f'{self.sets} takım']
        if self.spare_percent:
            parts.append(f'%{str(self.spare_percent).replace(".", ",")} yedek')
        if self.spare_fixed:
            parts.append(f'+{self.spare_fixed} yedek adet')
        return ' · '.join(parts)
