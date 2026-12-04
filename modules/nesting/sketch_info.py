"""Bilgi (LibreCAD Info) for the drawing tab, without Qt.

Distance between two points, from a point to an entity, the length of an entity, the angle between two
lines and the area / perimeter of a clicked polygon. Results are text only:
nothing is added to the drawing.
"""

from math import atan2, degrees, hypot, pi

from .sketch import EPS, Arc, Circle, Curve, Line, distance, nearest_on_entity
from .sketch_modify import length


def _number(value, digits=3):
    text = f'{value:.{digits}f}'.rstrip('0').rstrip('.')
    return ('0' if text in ('-0', '') else text).replace('.', ',')


def _direction(start, end):
    return degrees(atan2(end[1]-start[1], end[0]-start[0])) % 360


def point_distance(start, end):
    """LibreCAD "Distance point to point": length, ΔX, ΔY and the direction."""
    dx, dy = end[0]-start[0], end[1]-start[1]
    return (f'Mesafe {_number(hypot(dx, dy))} mm · ΔX {_number(dx)} · ΔY {_number(dy)} · '
            f'Açı {_number(_direction(start, end))}°')


def entity_distance(entity, point):
    """LibreCAD "Distance entity to point": shortest distance and the nearest point on the entity."""
    near = nearest_on_entity(entity, point)
    return (f'Öğeye en kısa mesafe {_number(distance(near, point))} mm · '
            f'En yakın nokta {_number(near[0])}; {_number(near[1])}'), near


def entity_length(entity):
    """LibreCAD "Total length of selected entities" for one entity."""
    if isinstance(entity, Circle):
        return (f'Daire çevresi {_number(2*pi*entity.radius)} mm · '
                f'R {_number(entity.radius)} · Ø {_number(2*entity.radius)}')
    text = f'Uzunluk {_number(length(entity))} mm'
    if isinstance(entity, Curve):
        if entity.kind == 'spline':
            return f'Spline {text} · {len(entity.definition)} kontrol noktası'
        center, major, minor = entity.definition
        return (f'Elips {text} · Ana yarı eksen {_number(distance(center, major))} · '
                f'Yan yarı eksen {_number(distance(center, minor))}')
    if isinstance(entity, Arc):
        return f'Yay {text} · R {_number(entity.radius)} · Açı {_number(abs(entity.sweep))}°'
    return f'Çizgi {text} · Yön {_number(_direction(entity.start, entity.end))}°'


def total_length(entities):
    """LibreCAD "Total length of selected entities" (``ii`` with a selection)."""
    total = sum(2*pi*entity.radius if isinstance(entity, Circle) else length(entity) for entity in entities)
    return f'Toplam uzunluk {_number(total)} mm · {len(entities)} öğe'


def line_angle(first, second):
    """Angle between two lines measured counter-clockwise from the first (LibreCAD "Angle between two lines")."""
    if not (isinstance(first, Line) and isinstance(second, Line)):
        raise ValueError('Açı için iki çizgi seçin.')
    turn = (_direction(second.start, second.end)-_direction(first.start, first.end)) % 360
    if min(turn % 180, 180-turn % 180) <= 1e-9:
        return 'Çizgiler paralel · Açı 0°'
    acute = min(turn % 180, 180-turn % 180)
    return f'Açı {_number(turn)}° · Dar açı {_number(acute)}° · Tamamlayan {_number(180-acute)}°'


def polygon_area(points):
    """Area and perimeter of the polygon through ``points`` (LibreCAD "Polygonal area")."""
    if len(points) < 3:
        raise ValueError('Alan için en az üç nokta tıklayın.')
    twice = sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))
    if abs(twice)/2 <= EPS:
        raise ValueError('Noktalar aynı doğru üzerinde; alan sıfır.')
    perimeter = sum(distance(a, b) for a, b in zip(points, points[1:]+points[:1]))
    return f'Alan {_number(abs(twice)/2)} mm² · Çevre {_number(perimeter)} mm · {len(points)} köşe'
