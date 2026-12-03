"""Miter pairing (T2): complementary angled ends side by side, the second piece turned over.

Two pieces whose touching ends have the same miter angle (SOLIDWORKS ANGLE1/
ANGLE2, 0 = square) can share one saw cut when the second piece is turned
over. The saving is the profile depth × tan(angle). The depth is known only
for square and round sections (A×A×t, ØD×t); other sections are not paired,
because the miter plane is not recorded. No Qt.
"""

from dataclasses import replace
from decimal import Decimal
import math
import re

_DIMS = re.compile(r'^\s*([Øø⌀]?)\s*(\d+(?:[.,]\d+)?)(?:\s*[xX×*]\s*(\d+(?:[.,]\d+)?))?')
NOTE = 'Çevir · önceki parçayla ortak gönye kesimi'


def section_depth(profile):
    """Depth in the miter plane (mm) for square or round sections, else None."""
    match = _DIMS.match(str(profile))
    if not match:
        return None
    first = Decimal(match[2].replace(',', '.'))
    if match[1]:
        return first
    if match[3] is not None and Decimal(match[3].replace(',', '.')) == first:
        return first
    return None


def angle(value):
    try:
        number = Decimal(str(value).replace(',', '.'))
    except Exception:
        return None
    return number if number and 0 < abs(number) < 90 else None


def saving(depth, miter):
    """Material saved by one shared miter cut, rounded to 0.01 mm."""
    return Decimal(str(float(depth)*math.tan(math.radians(abs(float(miter)))))).quantize(Decimal('0.01'))


def pair(cuts):
    """Reorder one bar's cuts: each piece with a miter end is followed by a matching piece, turned over.

    Returns (cuts, total saving). A piece takes part in at most one pair.
    """
    ordered, used, total = [], set(), Decimal(0)
    for i, cut in enumerate(cuts):
        if i in used:
            continue
        used.add(i); ordered.append(cut)
        depth, end = section_depth(cut.label), angle(cut.angle2)
        if depth is None or end is None or getattr(cut, 'saving', ''):
            continue
        for j in range(i+1, len(cuts)):
            other = cuts[j]
            if j in used or other.label != cut.label:
                continue
            if angle(other.angle1) == end:
                first, second = other.angle1, other.angle2
            elif angle(other.angle2) == end:
                first, second = other.angle2, other.angle1      # turned end for end
            else:
                continue
            amount = saving(depth, end)
            if amount <= 0 or amount >= Decimal(other.consumption):
                break
            used.add(j); total += amount
            ordered.append(replace(other, angle1=first, angle2=second, flip=True, saving=str(amount),
                                   consumption=str(Decimal(other.consumption)-amount),
                                   note='; '.join(filter(None, (other.note, f'{NOTE} ({amount} mm kazanç)')))))
            break
    return ordered, total


def check(previous, cut, profile):
    """The saving a paired cut may claim after ``previous``; raises when it does not hold."""
    if not getattr(cut, 'saving', ''):
        return Decimal(0)
    depth, end = section_depth(profile), angle(previous.angle2 if previous is not None else '')
    if previous is None or depth is None or end is None or angle(cut.angle1) != end:
        raise ValueError('Gönye eşleşmesi kesim sırası veya açılarıyla uyuşmuyor; yeniden hesaplayın.')
    expected = saving(depth, end)
    if Decimal(cut.saving) != expected:
        raise ValueError('Gönye kazancı hesabı tutarsız; yeniden hesaplayın.')
    return expected
