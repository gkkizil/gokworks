"""Blocks (LibreCAD Block list: create, insert) and drawing layers, without Qt.

A block keeps copies of drawing entities relative to its base point. Inserting
it adds those entities, rotated and scaled, at the clicked point as ordinary
cut geometry (LibreCAD insert followed by explode), so the Nesting reader sees
the same contours. The DXF also stores every block definition in its BLOCKS
section, so the library travels with the file.

Layers are the fixed GOKWORKS layers: cut geometry on ``0`` and one layer per
annotation kind. Annotation layers can be hidden on the canvas; a hidden layer
is written switched off in the DXF. Any layer can be locked: its items stay
visible and snappable but cannot be changed or erased (written locked).
"""

from dataclasses import dataclass

from .sketch import EPS, Line, Point, translated
from .sketch_annotation import (DIMENSION_LAYER, GUIDE_LAYER, HATCH_LAYER, POINT_LAYER, TEXT_LAYER,
                                AngularDimension, Dimension, Guide, Hatch, Leader, Mark, Note, RadialDimension, Segment)
from .sketch_transform import rotated, scaled

MAX_NAME = 64
LAYERS = (('0', 'Kesim'), (DIMENSION_LAYER, 'Ölçü'), (TEXT_LAYER, 'Yazı'), (POINT_LAYER, 'Nokta'),
          (GUIDE_LAYER, 'Yardımcı çizgi'), (HATCH_LAYER, 'Tarama'))


def layer_of(item):
    """The GOKWORKS layer an entity or annotation is drawn and written on."""
    if isinstance(item, (Dimension, RadialDimension, AngularDimension, Leader)):
        return DIMENSION_LAYER
    if isinstance(item, Note):
        return TEXT_LAYER
    if isinstance(item, Mark):
        return POINT_LAYER
    if isinstance(item, (Guide, Segment)):
        return GUIDE_LAYER
    if isinstance(item, Hatch):
        return HATCH_LAYER
    return '0'


def layer_named(text):
    """Layer name from a typed Turkish title or DXF name (``ölçü``, ``GOKWORKS-OLCU``)."""
    wanted = text.strip().casefold()
    for name, title in LAYERS:
        if wanted in (name.casefold(), title.casefold(), title.split()[0].casefold(),
                      name.removeprefix('GOKWORKS-').casefold()):
            return name
    raise ValueError('Katman bulunamadı. Katmanlar: '+', '.join(title for _name, title in LAYERS)+'.')


def _checked_name(name):
    name = name.strip()
    if not name or len(name) > MAX_NAME or any(c in name for c in '<>/\\":;?*|=`'):
        raise ValueError('Blok adı 1–64 karakter olmalı ve <>/\\":;?*|=` içermemeli.')
    return name


def locked_change(locked, entities, annotations, new_entities, new_annotations, pens=None, new_pens=None):
    """LibreCAD layer lock: the message if a change touches existing items of a locked layer, else None.

    New items may still be added; existing ones on a locked layer must stay as they are, in order.
    """
    titles = dict(LAYERS)
    pens = list(pens) if pens is not None else [Pen()]*len(entities)
    new_pens = list(new_pens) if new_pens is not None else [Pen()]*len(new_entities)
    remaining = list(zip(new_entities, new_pens))
    for entity, pen in zip(entities, pens):
        if pen.layer in locked:
            if (entity, pen) not in remaining:
                title = titles.get(pen.layer, pen.layer)
                return f'{title} katmanı kilitli: mevcut öğeler değiştirilemez. Kilidi Katmanlar menüsünden (LK) açın.'
            remaining.remove((entity, pen))
    for name in sorted(locked-{'0'}):
        before = [item for item in annotations if layer_of(item) == name]
        after = [item for item in new_annotations if layer_of(item) == name]
        if after[:len(before)] != before:
            return f'{titles[name]} katmanı kilitli: öğeleri silinemez veya değiştirilemez. Kilidi Katmanlar menüsünden (LK) açın.'
    return None


@dataclass(frozen=True)
class Block:
    name: str
    entities: tuple


def make_block(entities, indices, base, name):
    """LibreCAD "Create block": copies of the chosen entities, the base point at the origin."""
    name = _checked_name(name)
    if not indices:
        raise ValueError('Önce Seç aracıyla bloğa girecek öğeleri seçin.')
    return Block(name, tuple(translated(entities[i], -base[0], -base[1]) for i in sorted(indices)))


MAX_ARRAY = 100


def insert_block(block, point: Point, angle=0., factor=1., *, columns=1, rows=1, spacing=(1., 1.)):
    """LibreCAD "Insert block" (exploded): the block's entities placed at ``point``.

    ``columns`` × ``rows`` copies, ``spacing`` (column, row) apart along the drawing's X and Y: LibreCAD
    2.2.1.6 ``RS_Insert::update`` turns and scales each copy about the base point, then moves it by the
    unturned array offset (2.2.1 still turned the grid). Defaults 1 × 1 and 1 mm like its options.
    """
    if not factor > EPS:
        raise ValueError('Blok ölçeği sıfırdan büyük olmalı.')
    if not all(isinstance(n, int) and 1 <= n <= MAX_ARRAY for n in (columns, rows)) or columns*rows > 1000:
        raise ValueError(f'Sütun ve satır 1 ile {MAX_ARRAY} arasında, toplam en çok 1000 kopya olmalı.')
    placed = []
    for row in range(rows):
        for column in range(columns):
            x, y = point[0]+column*spacing[0], point[1]+row*spacing[1]
            for entity in block.entities:
                if abs(factor-1) > 1e-12:
                    entity = scaled(entity, (0., 0.), factor)
                if abs(angle) > 1e-12:
                    entity = rotated(entity, (0., 0.), angle)
                placed.append(translated(entity, x, y))
    return placed


def rename_block(blocks, old, new):
    """LibreCAD "Rename block": a new library dict, order kept. Inserted copies are already exploded."""
    if old not in blocks:
        raise ValueError('Yeniden adlandırılacak bloğu listeden seçin.')
    new = _checked_name(new)
    if new != old and new in blocks:
        raise ValueError(f'"{new}" adında bir blok zaten var.')
    return {(new if name == old else name): (Block(new, block.entities) if name == old else block)
            for name, block in blocks.items()}


def remove_block(blocks, name):
    """LibreCAD "Remove block": only the definition goes; geometry already placed stays."""
    if name not in blocks:
        raise ValueError('Silinecek bloğu listeden seçin.')
    return {key: block for key, block in blocks.items() if key != name}


def write_blocks(document, blocks, write_entity):
    """Block definitions in the DXF BLOCKS section (not inserted: the drawing holds exploded copies)."""
    for block in blocks:
        if block.name in document.blocks:
            continue
        definition = document.blocks.new(name=block.name)
        for entity in block.entities:
            write_entity(definition, entity)


__all__ = ['LAYERS', 'Block', 'Line', 'insert_block', 'layer_named', 'layer_of', 'locked_change', 'make_block', 'remove_block',
           'rename_block', 'write_blocks']


@dataclass(frozen=True)
class Pen:
    """LibreCAD layer and pen of one drawing entity (the geometry classes stay attribute-free).

    ``color`` is an AutoCAD colour index or None for ByLayer, ``linetype`` a DXF linetype name
    or None for ByLayer, ``width`` a line weight in mm or None for ByLayer. ``insert`` ties the
    exploded copy of a block insert to its reference so editing the block updates it.
    """
    layer: str = '0'
    color: int | None = None
    linetype: str | None = None
    width: float | None = None
    insert: int | None = None


LINETYPES = (('CONTINUOUS', 'Sürekli'), ('DASHED', 'Kesikli'), ('CENTER', 'Eksen'), ('DOT', 'Noktalı'))


def _unlinked(pen):
    """An edited or copied entity of an insert is no longer part of it (LibreCAD edits inserts as a whole)."""
    return pen if pen.insert is None else Pen(pen.layer, pen.color, pen.linetype, pen.width)


def inherit_pens(old, old_pens, new, current, sources=()):
    """Pens for ``new`` entities after an edit of ``old`` (the geometry functions do not carry attributes).

    Unchanged entities keep their pen; an entity changed in place (same index, same kind) keeps the
    pen it had; when one entity became several (divide, fillet) they all inherit it; copies made
    from ``sources`` inherit cyclically; anything else is new and gets ``current``.
    """
    pens = [None]*len(new)
    unused = set(range(len(old)))
    for i, entity in enumerate(new):                      # unchanged entities, same place first
        if i < len(old) and i in unused and old[i] == entity:
            pens[i] = old_pens[i]; unused.discard(i)
    for i, entity in enumerate(new):
        if pens[i] is None:
            match = next((k for k in sorted(unused) if old[k] == entity), None)
            if match is not None:
                pens[i] = old_pens[match]; unused.discard(match)
    changed = []
    for i, entity in enumerate(new):
        if pens[i] is None and i in unused and type(old[i]) is type(entity):
            pens[i] = _unlinked(old_pens[i]); changed.append(i)
    donors = unused | set(changed)                         # old entities that did not stay as they were
    rest = [i for i, pen in enumerate(pens) if pen is None]
    sources = [k for k in sources if k < len(old_pens)]
    for n, i in enumerate(rest):
        if sources:
            pens[i] = _unlinked(old_pens[sources[n % len(sources)]])
        elif len(donors) == 1:
            pens[i] = _unlinked(old_pens[next(iter(donors))])
        else:
            pens[i] = current
    return pens


__all__ += ['LINETYPES', 'Pen', 'inherit_pens']


# --- LibreCAD layer list and Attributes (Pen) helpers -------------------------------------------------

ACI_COLORS = ((7, 'Beyaz/Siyah'), (1, 'Kırmızı'), (2, 'Sarı'), (3, 'Yeşil'), (4, 'Camgöbeği'),
              (5, 'Mavi'), (6, 'Eflatun'), (8, 'Gri'), (30, 'Turuncu'))
LINEWEIGHTS = (0.13, 0.18, 0.25, 0.35, 0.5, 0.7, 1.0, 1.4, 2.0)   # mm, DXF lineweights LibreCAD offers


def color_named(text):
    """ACI colour from a number or Turkish name; ``katman``/``bylayer`` (and empty) mean ByLayer (None)."""
    wanted = text.strip().casefold()
    if wanted in ('', 'katman', 'bylayer', 'katmandan'):
        return None
    for number, title in ACI_COLORS:
        if wanted in (str(number), title.casefold(), title.split('/')[0].casefold()):
            return number
    if wanted.isdigit() and 1 <= int(wanted) <= 255:
        return int(wanted)
    raise ValueError('Renk bulunamadı: 1–255 arası ACI numarası veya '+', '.join(t for _n, t in ACI_COLORS)+'.')


def color_title(color):
    return 'Katmandan' if color is None else dict(ACI_COLORS).get(color, f'ACI {color}')


def checked_layer_name(name, existing, *, keep=None):
    """A new user layer name: valid DXF characters, not a GOKWORKS layer, not taken (``keep`` may stay)."""
    name = name.strip()
    if not name or len(name) > MAX_NAME or any(c in name for c in '<>/\\":;?*|=`'):
        raise ValueError('Katman adı 1–64 karakter olmalı ve <>/\\":;?*|=` içermemeli.')
    if name.casefold().startswith('gokworks-'):
        raise ValueError('GOKWORKS- ile başlayan adlar açıklama katmanlarına ayrılmıştır.')
    taken = {text.casefold() for pair in existing for text in pair} - ({keep.casefold()} if keep else set())
    if name.casefold() in taken:
        raise ValueError(f'"{name}" adında bir katman zaten var.')
    return name


def with_pen(pens, indices, **changes):
    """LibreCAD Attributes: the pens with ``changes`` (layer, color, linetype, width) applied to ``indices``."""
    if 'width' in changes and changes['width'] is not None and changes['width'] not in LINEWEIGHTS:
        raise ValueError('Çizgi kalınlığı: '+', '.join(f'{w:g}' for w in LINEWEIGHTS)+' mm.')
    if 'linetype' in changes and changes['linetype'] not in (None, *dict(LINETYPES)):
        raise ValueError('Çizgi tipi: '+', '.join(dict(LINETYPES).values())+'.')
    from dataclasses import replace
    return [replace(pen, **changes) if i in indices else pen for i, pen in enumerate(pens)]


def renamed_pens(pens, old, new):
    from dataclasses import replace
    return [replace(pen, layer=new) if pen.layer == old else pen for pen in pens]


# --- Referenced inserts (LibreCAD block edit / explode) ------------------------------------------------

@dataclass(frozen=True)
class Insertion:
    """How one insert of a block was placed; its entities carry ``Pen.insert`` = the insert's id."""
    block: str
    point: Point
    angle: float = 0.
    factor: float = 1.
    columns: int = 1
    rows: int = 1
    spacing: tuple = (1., 1.)

    def entities(self, block):
        return insert_block(block, self.point, self.angle, self.factor, columns=self.columns, rows=self.rows,
                            spacing=self.spacing)


def regenerate_inserts(entities, pens, inserts, block):
    """LibreCAD block edit: every insert of ``block`` is drawn again from its new definition.

    Returns (entities, pens, number of inserts redrawn). Each redrawn insert keeps the layer and pen of
    its first entity; entities no longer linked to an insert (exploded, edited) stay as they are.
    """
    members = {}
    for i, pen in enumerate(pens):
        if pen.insert is not None and pen.insert in inserts and inserts[pen.insert].block == block.name:
            members.setdefault(pen.insert, []).append(i)
    removed = {i for indices in members.values() for i in indices}
    result = [entity for i, entity in enumerate(entities) if i not in removed]
    result_pens = [pen for i, pen in enumerate(pens) if i not in removed]
    for insert, indices in members.items():
        placed = inserts[insert].entities(block)
        result += placed
        result_pens += [pens[indices[0]]]*len(placed)
    return result, result_pens, len(members)


def exploded(pens, indices):
    """LibreCAD Explode: the chosen entities lose their insert link (they no longer follow block edits)."""
    from dataclasses import replace
    return [replace(pen, insert=None) if i in indices and pen.insert is not None else pen for i, pen in enumerate(pens)]
