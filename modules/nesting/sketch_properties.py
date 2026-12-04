"""Properties of one drawing entity (LibreCAD ``mp``), without Qt.

``properties`` lists the editable numbers of a line, arc or circle and
``with_properties`` builds the edited entity, checking that it stays valid.
"""

from math import atan2, cos, degrees, pi, radians, sin

from .sketch import EPS, Arc, Circle, Curve, Line, distance, ellipse

LIMIT = 100000.


def properties(entity):
    """[(key, Turkish label, value)] in the order they are shown."""
    if isinstance(entity, Curve):
        if entity.kind != 'ellipse':
            raise ValueError('Spline özellikleri düzenlenemez; Taşı, Döndür veya Ölçekle kullanın.')
        (cx, cy), major, minor = entity.definition
        rows = [('cx', 'Merkez X', cx), ('cy', 'Merkez Y', cy), ('rx', 'Ana yarı eksen', distance((cx, cy), major)),
                ('ry', 'Yan yarı eksen', distance((cx, cy), minor)),
                ('turn', 'Eksen açısı (°)', degrees(atan2(major[1]-cy, major[0]-cx)))]
        if not entity.closed:
            rows += [('start', 'Başlangıç parametresi (°)', degrees(entity.params[0])),
                     ('end', 'Bitiş parametresi (°)', degrees(entity.params[1]))]
        return rows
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
    if isinstance(entity, Curve):
        center, turn = (merged['cx'], merged['cy']), radians(merged['turn'])
        if not (merged['rx'] > EPS and merged['ry'] > EPS):
            raise ValueError('Yarı eksenler sıfırdan büyük olmalı.')
        major = center[0]+merged['rx']*cos(turn), center[1]+merged['rx']*sin(turn)
        minor = center[0]-merged['ry']*sin(turn), center[1]+merged['ry']*cos(turn)
        params = (0., 2*pi) if entity.closed else (radians(merged['start']), radians(merged['end']))
        return ellipse(center, major, minor, params)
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
