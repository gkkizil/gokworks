"""Properties of one drawing entity (LibreCAD ``mp``), without Qt.

``properties`` lists the editable numbers of a line, arc or circle and
``with_properties`` builds the edited entity, checking that it stays valid.
"""

from math import cos, radians, sin

from .sketch import EPS, Arc, Circle, Curve, Line, distance

LIMIT = 100000.


def properties(entity):
    """[(key, Turkish label, value)] in the order they are shown."""
    if isinstance(entity, Curve):
        raise ValueError('Elips ve spline özellikleri düzenlenemez; Taşı, Döndür veya Ölçekle kullanın.')
    if isinstance(entity, Line):
        (x1, y1), (x2, y2) = entity.start, entity.end
        return [('x1', 'Başlangıç X', x1), ('y1', 'Başlangıç Y', y1), ('x2', 'Bitiş X', x2), ('y2', 'Bitiş Y', y2)]
    rows = [('cx', 'Merkez X', entity.center[0]), ('cy', 'Merkez Y', entity.center[1]),
            ('radius', 'Yarıçap', entity.radius)]
    if isinstance(entity, Arc):
        rows += [('angle', 'Başlangıç açısı (°)', entity.angle), ('sweep', 'Yay açısı (°, eksi saat yönü)', entity.sweep)]
    return rows


def with_properties(entity, values):
    """The entity rebuilt from ``values`` (missing keys keep their current value)."""
    current = {key: value for key, _label, value in properties(entity)}
    unknown = set(values)-set(current)
    if unknown:
        raise ValueError(f'Bilinmeyen özellik: {", ".join(sorted(unknown))}')
    merged = {**current, **values}
    if any(not abs(value) <= LIMIT for value in merged.values()):
        raise ValueError('Değerler ±100.000 aralığında olmalı.')
    if isinstance(entity, Line):
        start, end = (merged['x1'], merged['y1']), (merged['x2'], merged['y2'])
        if distance(start, end) <= EPS:
            raise ValueError('Çizginin başlangıç ve bitişi farklı olmalı.')
        return Line(start, end)
    center, radius = (merged['cx'], merged['cy']), merged['radius']
    if not radius > EPS:
        raise ValueError('Yarıçap sıfırdan büyük olmalı.')
    if isinstance(entity, Circle):
        return Circle(center, radius)
    angle, sweep = merged['angle'] % 360, merged['sweep']
    if not EPS < abs(sweep) < 360:
        raise ValueError('Yay açısı 0° ile 360° arasında (eksi saat yönü) olmalı.')

    def at(degrees_):
        return center[0]+radius*cos(radians(degrees_)), center[1]+radius*sin(radians(degrees_))
    return Arc(at(angle), at(angle+sweep), center, radius, angle, sweep)
