"""Single-stroke manufacturing text placed on the nominal part material."""

from dataclasses import dataclass
from functools import lru_cache
import math
from pathlib import Path
from string import Formatter
import unicodedata

from shapely import affinity
from shapely.errors import GEOSException
from shapely.geometry import MultiLineString, shape as geometry_from_data

from .geometry import placed, polygons
from .models import Marking, number


FIELDS = ('parca', 'sira', 'adet', 'proje')
LAYER = 'PART_MARKING'


@dataclass(frozen=True)
class Mark:
    text: str
    strokes: MultiLineString


def layer_names(layers):
    return {name.strip().casefold() for name in ((LAYER,) if layers is None else layers) if name.strip()}


def source_strokes(part):
    try:
        geometry = geometry_from_data(part.source_marking)
    except (TypeError, ValueError, KeyError, AttributeError, IndexError, GEOSException):
        raise ValueError(f'{part.code}: DXF markalama izleri geçersiz.') from None
    if (geometry.geom_type != 'MultiLineString' or geometry.is_empty or not geometry.is_valid
            or not math.isfinite(geometry.length) or geometry.length <= 0):
        raise ValueError(f'{part.code}: DXF markalama izleri geçersiz.')
    return geometry


def template_values(template):
    if not isinstance(template, str) or not template.strip():
        raise ValueError('Markalama metni boş olamaz.')
    try:
        fields = tuple(Formatter().parse(template))
    except ValueError:
        raise ValueError('Markalama metninde süslü parantezler eşleşmiyor.') from None
    if any(field is not None and (field not in FIELDS or format_spec or conversion)
           for _, field, format_spec, conversion in fields):
        raise ValueError('Markalama alanları {parca}, {sira}, {adet} ve {proje} olabilir.')
    return fields


def validate_settings(settings):
    if not isinstance(settings, Marking):
        raise ValueError('Markalama ayarları geçersiz.')
    template_values(settings.text)
    number(settings.height, 'Markalama harf yüksekliği', positive=True)
    number(settings.clearance, 'Markalama kontur payı')
    if (not isinstance(settings.angle, (int, float)) or isinstance(settings.angle, bool)
            or not math.isfinite(settings.angle)):
        raise ValueError('Markalama açısı sonlu bir sayı olmalı.')
    if (settings.x is None) != (settings.y is None):
        raise ValueError('Manuel markalama için X ve Y birlikte girilmeli.')
    if settings.x is not None:
        number(settings.x, 'Markalama X')
        number(settings.y, 'Markalama Y')


@lru_cache(maxsize=1)
def _stroke_font():
    source = Path(__file__).with_name('fonts') / 'rowmans.jhf'
    font = {}
    for code, row in enumerate(source.read_text(encoding='ascii').splitlines(), 32):
        left, right = (ord(value) for value in row[8:10])
        paths = []
        for path in row[10:].split(' R'):
            coordinates = tuple((ord(path[i])-left, ord('R')-ord(path[i+1]))
                                for i in range(0, len(path), 2))
            if len(coordinates) >= 2:
                paths.append(coordinates)
        font[chr(code)] = (right-left, tuple(paths))
    return font


def _glyph(char):
    font = _stroke_font()
    base, *accents = unicodedata.normalize('NFD', char)
    dotless = base == 'ı' or (base == 'i' and bool(accents))
    if dotless:
        base = 'i'
    if base not in font or not ' ' <= base <= '~':
        raise ValueError(f'Markalama yazı tipi {char!r} karakterini desteklemiyor.')
    advance, paths = font[base]
    if dotless:
        paths = paths[-1:]
    if not accents:
        return advance, paths
    if not paths:
        raise ValueError(f'Markalama yazı tipi {char!r} karakterini desteklemiyor.')
    top = max(y for path in paths for _, y in path) + 2
    low = min(y for path in paths for _, y in path) - 2
    center = advance / 2
    shapes = {
        '\u0306': ((-4,top+2),(-2,top),(2,top),(4,top+2)),  # breve
        '\u0307': ((-1,top),(1,top),(1,top+2),(-1,top+2),(-1,top)),
        '\u0308': ((-4,top),(-2,top),(2,top),(4,top)),
        '\u0327': ((0,low+2),(-1,low),(2,low-2),(1,low-4),(-2,low-4)),
        '\u0301': ((-2,top),(2,top+3)),
        '\u0300': ((-2,top+3),(2,top)),
        '\u0302': ((-4,top),(0,top+3),(4,top)),
        '\u0303': ((-4,top),(-2,top+2),(2,top),(4,top+2)),
    }
    for accent in accents:
        if accent not in shapes:
            raise ValueError(f'Markalama yazı tipi {char!r} karakterini desteklemiyor.')
        points = shapes[accent]
        if accent == '\u0308':
            paths += (tuple((center+x,y) for x,y in points[:2]),
                      tuple((center+x,y) for x,y in points[2:]))
        else:
            paths += (tuple((center+x,y) for x,y in points),)
    return advance, paths


def _text_strokes(text, height):
    x = 0
    rows = []
    for char in unicodedata.normalize('NFC', text):
        advance, paths = _glyph(char)
        rows.extend(tuple((x+px,py) for px,py in path) for path in paths)
        x += advance
    if not rows:
        raise ValueError('Markalama metni çizilebilir bir karakter içermeli.')
    # Roman Simplex's cap height is 21 font units. Lowercase and diacritics
    # keep their actual proportions, including descenders.
    scale = height / 21
    return affinity.scale(MultiLineString(rows), scale, scale, origin=(0,0))


def _automatic_centers(material, width, height):
    """Try the center, each island, then a bounded grid suited to the text size."""
    minx,miny,maxx,maxy = material.bounds
    yield (minx+maxx)/2, (miny+maxy)/2
    for region in sorted(polygons(material),key=lambda polygon: polygon.area,reverse=True):
        point = region.representative_point()
        yield point.x, point.y
        x0,y0,x1,y1 = region.bounds
        x0,x1 = x0+width/2,x1-width/2
        y0,y1 = y0+height/2,y1-height/2
        if x0 > x1 or y0 > y1:
            continue
        fractions = (.5,.25,.75,.125,.875,0.,1.)
        for tx in fractions:
            for ty in fractions:
                yield x0+(x1-x0)*tx, y0+(y1-y0)*ty


def _fit_strokes(material, glyphs, angle, center=None):
    strokes = affinity.rotate(glyphs, angle, origin=(0, 0))
    envelope = affinity.rotate(glyphs.envelope, angle, origin=(0, 0))
    x0, y0, x1, y1 = envelope.bounds
    center_x, center_y = (x0+x1)/2, (y0+y1)/2
    centers = (center,) if center is not None else _automatic_centers(material, x1-x0, y1-y0)
    for x, y in centers:
        dx, dy = x-center_x, y-center_y
        if material.covers(affinity.translate(envelope, dx, dy)):
            return affinity.translate(strokes, dx, dy)
    return None


def label_strokes(project, part, placement, lines, occupied=None):
    """Fit identification strokes inside material, away from cuts and existing marks."""
    height = 2.5
    clearance = 1.0
    setback = part.geometry_error + project.options.kerf/2 + clearance
    material = placed(part, placement).buffer(-setback, join_style=2)
    if occupied is not None:
        material = material.difference(occupied.buffer(clearance))
    if material.is_empty:
        return None
    glyphs = MultiLineString([
        line
        for index, text in enumerate(lines)
        for line in affinity.translate(_text_strokes(text, height), yoff=-index*height*1.65).geoms
    ])
    for angle in (placement.angle, placement.angle+90):
        fitted = _fit_strokes(material, glyphs, angle)
        if fitted is not None:
            return fitted
    return None


def part_mark(project, part, instance, *, cache=None):
    """Return physical marking strokes in the same local coordinates as the part."""
    settings = part.marking
    if not part.has_marking:
        return None
    text = ''
    if settings is not None:
        values = dict(parca=part.code, sira=str(instance).zfill(len(str(part.quantity))),
                      adet=str(part.quantity), proje=project.name)
        text = ''.join(literal+(values[field] if field is not None else '')
                       for literal, field, _, _ in template_values(settings.text)).strip()
        if not text or len(text) > 160:
            raise ValueError(f'{part.code}: markalama metni 1–160 karakter arasında olmalı.')
    key = (part.id,text)
    if cache is not None and key in cache:
        return cache[key]
    shape = part.polygon
    setback = part.geometry_error+project.options.kerf/2
    source = source_strokes(part) if part.source_marking is not None else None
    if source is not None:
        safe = shape.buffer(-setback,join_style=2) if setback else shape
        if not safe.covers(source):
            raise ValueError(f'{part.code}: DXF markalama izi kesim konturuna veya deliğe taşıyor.')
    if settings is None:
        mark = Mark('DXF izleri',source)
        if cache is not None:
            cache[key] = mark
        return mark

    clearance = number(settings.clearance,'Markalama kontur payı')
    setback += clearance
    material = shape.buffer(-setback,join_style=2) if setback else shape
    if source is not None:
        material = material.difference(source.buffer(max(clearance,1e-6)))
    if not material.is_empty:
        height = number(settings.height,'Markalama harf yüksekliği',positive=True)
        glyphs = _text_strokes(text,height)
        center = None
        if settings.x is not None:
            left,bottom,*_ = shape.bounds
            center = (left+number(settings.x,'Markalama X'),bottom+number(settings.y,'Markalama Y'))
        generated = _fit_strokes(material,glyphs,settings.angle,center)
        if generated is not None:
            mark = (Mark(text,generated) if source is None else
                    Mark('DXF izleri · '+text,MultiLineString([*source.geoms,*generated.geoms])))
            if cache is not None:
                cache[key] = mark
            return mark
    raise ValueError(f'{part.code} · {instance}: markalama seçilen ölçü ve konumla parça içine sığmıyor.')


def placement_mark(project, part, placement, *, cache=None):
    mark = part_mark(project,part,placement.instance,cache=cache)
    if mark is None:
        return None
    from .core.orientation import orient_geometry

    rotated = orient_geometry(mark.strokes,placement.angle,placement.mirrored)
    return Mark(mark.text, affinity.translate(rotated,placement.x,placement.y))
