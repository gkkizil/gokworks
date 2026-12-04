"""Dimensions and text for the drawing tab (no Qt).

They live beside the cutting entities, never among them: ``drawn_part`` and
the Nesting transfer only see lines, arcs and circles. In the DXF they are
written on their own layers as real DIMENSION and TEXT entities, which the
Nesting DXF reader treats as annotations and skips (``dxf_import.ANNOTATIONS``).

Commands follow LibreCAD 2.2.1: aligned ``da``, horizontal ``dh``, vertical
``dv``, radius ``dr``, diameter ``dd``; text ``tx`` / ``mt``.
"""

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, radians, sin

from .sketch import EPS, Point, distance

DIMENSION_LAYER = 'GOKWORKS-OLCU'
TEXT_LAYER = 'GOKWORKS-YAZI'
POINT_LAYER = 'GOKWORKS-NOKTA'
GUIDE_LAYER = 'GOKWORKS-YARDIMCI'
HATCH_LAYER = 'GOKWORKS-TARAMA'
MAX_HATCH_LINES = 2000
GUIDE_REACH = 2000.   # drawn half length of an infinite construction line (mm)
ARROW = 2.5          # tick length (mm)
GAP = 1.             # text clearance from the dimension line (mm)


@dataclass(frozen=True)
class Dimension:
    """Linear dimension between two points; ``location`` is a point on the dimension line."""
    start: Point
    end: Point
    location: Point
    kind: str = 'aligned'          # aligned, horizontal, vertical
    height: float = 3.5


@dataclass(frozen=True)
class RadialDimension:
    center: Point
    radius: float
    angle: float                   # degrees, where the leader meets the curve
    diameter: bool = False
    height: float = 3.5


@dataclass(frozen=True)
class AngularDimension:
    """Angle between two lines, drawn as an arc about their intersection (LibreCAD ``dg``)."""
    vertex: Point
    start: float                   # degrees, counter-clockwise from +X
    sweep: float                   # degrees, positive
    radius: float
    height: float = 3.5


@dataclass(frozen=True)
class Note:
    position: Point
    text: str
    height: float = 3.5
    angle: float = 0.
    font: str = 'standard'                       # key of FONTS (LibreCAD default font "standard")
    align: str = 'bottom_left'                   # vertical_horizontal of ALIGNMENTS; bottom = last baseline


# LibreCAD text alignment: (vertical, horizontal) → title, DXF TEXT alignment, MTEXT attachment point.
ALIGNMENTS = {'bottom_left': ('Sol alt', 'LEFT', 7), 'bottom_center': ('Orta alt', 'CENTER', 8),
              'bottom_right': ('Sağ alt', 'RIGHT', 9), 'middle_left': ('Sol orta', 'MIDDLE_LEFT', 4),
              'middle_center': ('Orta', 'MIDDLE_CENTER', 5), 'middle_right': ('Sağ orta', 'MIDDLE_RIGHT', 6),
              'top_left': ('Sol üst', 'TOP_LEFT', 1), 'top_center': ('Orta üst', 'TOP_CENTER', 2),
              'top_right': ('Sağ üst', 'TOP_RIGHT', 3)}


# Text fonts: key → (title, DXF text style, font file, screen font family; '' = the application font).
FONTS = {'standard': ('Standart', 'Standard', 'txt', ''),
         'iso': ('ISO', 'GOKWORKS-ISO', 'isocp.shx', 'ISOCPEUR'),
         'arial': ('Arial', 'GOKWORKS-ARIAL', 'arial.ttf', 'Arial')}


def text_style(document, font):
    """The DXF text style of ``font``, created on first use."""
    _title, style, file, _family = FONTS.get(font, FONTS['standard'])
    if style not in document.styles:
        document.styles.new(style, dxfattribs={'font': file})
    return style


@dataclass(frozen=True)
class Guide:
    """Infinite construction line (LibreCAD xline / construction layer): snaps, never cut."""
    point: Point
    angle: float                   # degrees
    height: float = 1.


def guide_through(first, second):
    if distance(first, second) <= EPS:
        raise ValueError('Yardımcı çizgi için iki farklı nokta seçin.')
    return Guide(first, degrees(atan2(second[1]-first[1], second[0]-first[0])) % 180)


def guide_segment(item):
    ux, uy = cos(radians(item.angle)), sin(radians(item.angle))
    x, y = item.point
    return (x-GUIDE_REACH*ux, y-GUIDE_REACH*uy), (x+GUIDE_REACH*ux, y+GUIDE_REACH*uy)


@dataclass(frozen=True)
class Segment:
    """Finite helper line (LibreCAD cross ``cx`` / slice ticks): LINE on the helper layer, never cut."""
    start: Point
    end: Point
    height: float = 1.


@dataclass(frozen=True)
class Leader:
    """Arrow, polyline and text (LibreCAD ``ld``); ``points`` start at the arrow tip."""
    points: tuple
    text: str
    height: float = 3.5


@dataclass(frozen=True)
class Mark:
    """A reference point (LibreCAD ``po``); written as a DXF POINT, never cut."""
    position: Point
    height: float = 1.            # pick tolerance beyond the cross


def leader(points, text, height=3.5):
    points = tuple(points)
    if len(points) < 2 or distance(points[0], points[1]) <= EPS:
        raise ValueError('Kılavuz için ok ucu ve en az bir farklı nokta gerekir.')
    if not text.strip():
        raise ValueError('Önce kılavuz yazısını alana veya komut satırına yazın.')
    return Leader(points, text.strip(), height)


def _number(value):
    text = f'{value:.3f}'.rstrip('0').rstrip('.')
    return text.replace('.', ',')


def _direction(dimension):
    if dimension.kind == 'horizontal':
        return 1., 0.
    if dimension.kind == 'vertical':
        return 0., 1.
    span = distance(dimension.start, dimension.end)
    return (dimension.end[0]-dimension.start[0])/span, (dimension.end[1]-dimension.start[1])/span


def linear_dimension(start, end, location, kind='aligned', height=3.5):
    if kind not in ('aligned', 'horizontal', 'vertical'):
        raise ValueError('Ölçü türü yatay, dikey veya hizalı olmalı.')
    if not height > 0:
        raise ValueError('Yazı yüksekliği sıfırdan büyük olmalı.')
    dimension = Dimension(start, end, location, kind, height)
    if measured(dimension) <= EPS:
        raise ValueError('Ölçülecek iki nokta bu yönde aynı yerde; farklı noktalar seçin.')
    return dimension


def angular_dimension(first, second, location, height=3.5):
    """The angle of the sector of two crossing lines that contains ``location``."""
    from .sketch_transform import corner_of
    vertex = corner_of(first, second)
    radius = distance(vertex, location)
    if radius <= EPS:
        raise ValueError('Ölçü yayının yeri köşeden farklı olmalı.')
    if not height > 0:
        raise ValueError('Yazı yüksekliği sıfırdan büyük olmalı.')
    bounds = sorted({round(degrees(atan2(line.end[1]-line.start[1], line.end[0]-line.start[0]))+turn, 9) % 360
                     for line in (first, second) for turn in (0, 180)})
    aim = degrees(atan2(location[1]-vertex[1], location[0]-vertex[0])) % 360
    for low, high in zip(bounds, bounds[1:]+[bounds[0]+360]):
        if (aim-low) % 360 < high-low:
            return AngularDimension(vertex, low, high-low, radius, height)
    return AngularDimension(vertex, bounds[0], bounds[1]-bounds[0], radius, height)


def measured(item):
    if isinstance(item, AngularDimension):
        return item.sweep
    if isinstance(item, RadialDimension):
        return item.radius*(2 if item.diameter else 1)
    ux, uy = _direction(item)
    return abs((item.end[0]-item.start[0])*ux+(item.end[1]-item.start[1])*uy)


def label(item):
    if isinstance(item, AngularDimension):
        return _number(item.sweep)+'°'
    if isinstance(item, RadialDimension):
        return ('Ø' if item.diameter else 'R')+_number(measured(item))
    return _number(measured(item))


def _readable(angle):
    """Text angle in (-90°, 90°] so it is never upside down."""
    angle = (angle+180) % 360-180
    if angle <= -90:
        angle += 180
    elif angle > 90:
        angle -= 180
    return angle


def _ticks(point, ux, uy, sign):
    """Two short strokes forming an arrow head at ``point`` pointing along ``sign``·u."""
    result = []
    for turn in (15, -15):
        c, s = cos(radians(turn)), sin(radians(turn))
        dx, dy = -sign*ARROW*(ux*c-uy*s), -sign*ARROW*(ux*s+uy*c)
        result.append((point, (point[0]+dx, point[1]+dy)))
    return result


@dataclass(frozen=True)
class Hatch:
    """LibreCAD hatch (``ha``) of one closed region: parallel lines, never part of the cut.

    ``loops`` holds the outer boundary first, then the holes; ``angle`` is the
    direction of the lines (ANSI31 is 45°) and ``spacing`` their distance.
    """
    loops: tuple
    angle: float = 45.
    spacing: float = 3.
    height: float = 0.


def _samples(entity):
    from .sketch import Arc, Circle, Curve, Line
    if isinstance(entity, Line):
        return [entity.start, entity.end]
    if isinstance(entity, Curve):
        return list(entity.points)
    sweep = 360. if isinstance(entity, Circle) else entity.sweep
    start = 0. if isinstance(entity, Circle) else entity.angle
    count = max(8, int(abs(sweep)/3))
    (cx, cy), r = entity.center, entity.radius
    points = [(cx+r*cos(radians(start+sweep*k/count)), cy+r*sin(radians(start+sweep*k/count))) for k in range(count+1)]
    if isinstance(entity, Arc):
        points[0], points[-1] = entity.start, entity.end      # exact shared ends keep the region closed
    else:
        points[-1] = points[0]
    return points


def hatch_at(entities, point, angle=45., spacing=3.):
    """The hatch of the closed region around ``point`` (holes inside it stay empty)."""
    from shapely.geometry import LineString, Point as ShapelyPoint
    from shapely.ops import polygonize, unary_union
    if not spacing > 0:
        raise ValueError('Tarama aralığı sıfırdan büyük olmalı.')
    # Ends computed by different edits (trim, extend, fillet) may differ by rounding noise: snap to 1 nm.
    lines = [LineString([(round(x, 6), round(y, 6)) for x, y in _samples(entity)]) for entity in entities]
    faces = list(polygonize(unary_union(lines))) if lines else []
    face = next((face for face in faces if face.contains(ShapelyPoint(point))), None)
    if face is None:
        raise ValueError('Tıklanan yer kapalı bir konturun içinde değil.')
    loops = (tuple(face.exterior.coords), *(tuple(ring.coords) for ring in face.interiors))
    item = Hatch(loops, angle, spacing)
    hatch_segments(item)                                    # checks the line count
    return item


def hatch_segments(item):
    """The hatch lines clipped to the region."""
    from math import ceil, floor
    from shapely import affinity
    from shapely.geometry import LineString, Polygon
    region = affinity.rotate(Polygon(item.loops[0], item.loops[1:]), -item.angle, origin=(0, 0))
    left, bottom, right, top = region.bounds
    first, last = ceil(bottom/item.spacing), floor(top/item.spacing)
    if last-first+1 > MAX_HATCH_LINES:
        raise ValueError('Tarama aralığı bu bölge için çok küçük.')
    turn, segments = radians(item.angle), []
    c, s = cos(turn), sin(turn)
    for row in range(first, last+1):
        y = row*item.spacing
        cut = LineString([(left-1, y), (right+1, y)]).intersection(region)
        for piece in getattr(cut, 'geoms', [cut]):
            if piece.geom_type == 'LineString' and piece.length > EPS:
                (x1, y1), (x2, y2) = piece.coords[0], piece.coords[-1]
                segments.append(((x1*c-y1*s, x1*s+y1*c), (x2*c-y2*s, x2*s+y2*c)))
    return segments


def leader_points_left(item):
    """True when the last leg of a leader runs to the left: its text is right-aligned to the end."""
    return item.points[-1][0] < item.points[-2][0]


def layout(item):
    """(segments, text position, text angle, text) to draw a dimension or a note."""
    if isinstance(item, Note):
        return [], item.position, item.angle, item.text
    if isinstance(item, Guide):
        return [guide_segment(item)], item.point, 0., ''
    if isinstance(item, Segment):
        return [(item.start, item.end)], item.start, 0., ''
    if isinstance(item, Hatch):
        return hatch_segments(item), item.loops[0][0], 0., ''
    if isinstance(item, Leader):
        points = item.points
        (tx, ty), (nx, ny) = points[0], points[1]
        span = distance(points[0], points[1])
        segments = list(zip(points, points[1:]))+_ticks(points[0], (tx-nx)/span, (ty-ny)/span, 1)
        bx, by = points[-1]
        side = -1 if leader_points_left(item) else 1
        return segments, (bx+side*GAP, by+GAP/2), 0., item.text
    if isinstance(item, Mark):
        x, y = item.position
        return [((x-ARROW/2, y), (x+ARROW/2, y)), ((x, y-ARROW/2), (x, y+ARROW/2))], item.position, 0., ''
    if isinstance(item, AngularDimension):
        cx, cy = item.vertex
        count = max(8, int(item.sweep/4))
        arc = [(cx+item.radius*cos(radians(item.start+item.sweep*k/count)),
                cy+item.radius*sin(radians(item.start+item.sweep*k/count))) for k in range(count+1)]
        segments = list(zip(arc, arc[1:]))
        for angle, sign in ((item.start, -1), (item.start+item.sweep, 1)):
            segments += _ticks(arc[0] if sign < 0 else arc[-1], -sin(radians(angle)), cos(radians(angle)), sign)
        middle = radians(item.start+item.sweep/2)
        anchor = cx+(item.radius+GAP)*cos(middle), cy+(item.radius+GAP)*sin(middle)
        return segments, anchor, _readable(degrees(middle)-90), label(item)
    if isinstance(item, RadialDimension):
        ux, uy = cos(radians(item.angle)), sin(radians(item.angle))
        cx, cy = item.center
        tip = cx+item.radius*ux, cy+item.radius*uy
        if item.diameter:
            back = cx-item.radius*ux, cy-item.radius*uy
            segments = [(back, tip), *_ticks(tip, ux, uy, 1), *_ticks(back, ux, uy, -1)]
            anchor = cx, cy
        else:
            segments = [((cx, cy), tip), *_ticks(tip, ux, uy, 1)]
            anchor = (cx+tip[0])/2, (cy+tip[1])/2
        angle = _readable(item.angle)
        nx, ny = -sin(radians(angle)), cos(radians(angle))
        return segments, (anchor[0]+nx*GAP, anchor[1]+ny*GAP), angle, label(item)
    ux, uy = _direction(item)
    nx, ny = -uy, ux
    lx, ly = item.location

    def foot(point):
        t = (point[0]-lx)*ux+(point[1]-ly)*uy
        return lx+t*ux, ly+t*uy

    a, b = foot(item.start), foot(item.end)
    segments = [(a, b)]
    for origin, base in ((item.start, a), (item.end, b)):
        dx, dy = base[0]-origin[0], base[1]-origin[1]
        size = hypot(dx, dy)
        if size > EPS:                                    # extension line, 1 mm past the dimension line
            segments.append((origin, (base[0]+dx/size*GAP, base[1]+dy/size*GAP)))
    sign = 1 if (b[0]-a[0])*ux+(b[1]-a[1])*uy > 0 else -1
    segments += [*_ticks(b, ux, uy, sign), *_ticks(a, ux, uy, -sign)]
    angle = _readable(degrees(atan2(uy, ux)))
    tx, ty = -sin(radians(angle)), cos(radians(angle))
    middle = (a[0]+b[0])/2, (a[1]+b[1])/2
    return segments, (middle[0]+tx*GAP, middle[1]+ty*GAP), angle, label(item)


def nearest_annotation(annotations, point, tolerance):
    """Index of the annotation whose drawing passes nearest to ``point``, or None."""
    from .sketch import Line, distance_to_entity
    best = (tolerance, None)
    for index, item in enumerate(annotations):
        segments, anchor, _angle, _text = layout(item)
        gaps = [distance_to_entity(Line(p, q), point) for p, q in segments if distance(p, q) > EPS]
        gaps.append(distance(anchor, point)-item.height)
        gap = min(gaps)
        if gap <= best[0]:
            best = (gap, index)
    return best[1]


def write_annotations(space, annotations):
    """Real DIMENSION / TEXT entities on their own layers of an ezdxf modelspace."""
    document = space.doc
    for name, color in ((DIMENSION_LAYER, 3), (TEXT_LAYER, 5), (POINT_LAYER, 1), (GUIDE_LAYER, 8)):
        if name not in document.layers:
            document.layers.add(name, color=color)
    if any(isinstance(item, Hatch) for item in annotations) and HATCH_LAYER not in document.layers:
        document.layers.add(HATCH_LAYER, color=8)
    for item in annotations:
        if isinstance(item, Hatch):
            hatch = space.add_hatch(dxfattribs={'layer': HATCH_LAYER})
            hatch.set_pattern_fill('ANSI31', scale=item.spacing/3.175, angle=item.angle-45.)
            for k, loop in enumerate(item.loops):
                hatch.paths.add_polyline_path(loop[:-1], is_closed=True, flags=1 if k == 0 else 0)
            continue
        if isinstance(item, Segment):
            space.add_line(item.start, item.end, dxfattribs={'layer': GUIDE_LAYER})
            continue
        if isinstance(item, Guide):
            space.add_xline(item.point, (cos(radians(item.angle)), sin(radians(item.angle))), dxfattribs={'layer': GUIDE_LAYER})
            continue
        if isinstance(item, Leader):
            space.add_leader(item.points, override={'dimasz': ARROW}, dxfattribs={'layer': DIMENSION_LAYER})
            _segments, anchor, _angle, _text = layout(item)
            text = space.add_text(item.text, height=item.height, dxfattribs={'layer': TEXT_LAYER})
            if leader_points_left(item):                # LibreCAD: text ends at a leader that turns left
                from ezdxf.enums import TextEntityAlignment
                text.set_placement(anchor, align=TextEntityAlignment.BOTTOM_RIGHT)
            else:
                text.set_placement(anchor)
            continue
        if isinstance(item, Mark):
            space.add_point(item.position, dxfattribs={'layer': POINT_LAYER})
            continue
        if isinstance(item, Note):
            _title, single, attachment = ALIGNMENTS.get(item.align, ALIGNMENTS['bottom_left'])
            if '\n' in item.text:                       # LibreCAD mtext: lines joined with \P
                space.add_mtext(item.text.replace('\n', '\\P'), dxfattribs={
                    'layer': TEXT_LAYER, 'char_height': item.height, 'insert': item.position,
                    'rotation': item.angle, 'attachment_point': attachment, 'style': text_style(document, item.font)})
                continue
            from ezdxf.enums import TextEntityAlignment
            text = space.add_text(item.text, height=item.height,
                                  dxfattribs={'layer': TEXT_LAYER, 'rotation': item.angle,
                                              'style': text_style(document, item.font)})
            text.set_placement(item.position, align=TextEntityAlignment[single])
            continue
        attributes = {'layer': DIMENSION_LAYER}
        overrides = {'dimtxt': item.height, 'dimasz': ARROW, 'dimdec': 3, 'dimdsep': ord(',')}
        if isinstance(item, AngularDimension):
            overrides = {'dimtxt': item.height, 'dimasz': ARROW, 'dimadec': 2, 'dimdsep': ord(',')}
            dimension = space.add_angular_dim_cra(item.vertex, item.radius, item.start, item.start+item.sweep, 0.,
                                                  override=overrides, dxfattribs=attributes)
        elif isinstance(item, RadialDimension):
            if item.diameter:
                dimension = space.add_diameter_dim(item.center, radius=item.radius, angle=item.angle,
                                                   override=overrides, dxfattribs=attributes)
            else:
                dimension = space.add_radius_dim(item.center, radius=item.radius, angle=item.angle,
                                                 override=overrides, dxfattribs=attributes)
        elif item.kind == 'aligned':
            ux, uy = _direction(item)
            offset = (item.location[0]-item.start[0])*-uy+(item.location[1]-item.start[1])*ux
            dimension = space.add_aligned_dim(p1=item.start, p2=item.end, distance=offset,
                                              override=overrides, dxfattribs=attributes)
        else:
            dimension = space.add_linear_dim(base=item.location, p1=item.start, p2=item.end,
                                             angle=0 if item.kind == 'horizontal' else 90,
                                             override=overrides, dxfattribs=attributes)
        dimension.render()
