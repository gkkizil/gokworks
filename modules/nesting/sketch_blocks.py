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
from math import cos, radians, sin

from .sketch import EPS, Line, Point, translated
from .sketch_annotation import (DIMENSION_LAYER, GUIDE_LAYER, HATCH_LAYER, POINT_LAYER, TEXT_LAYER,
                                AngularDimension, Dimension, Guide, Hatch, Leader, Mark, Note, RadialDimension)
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
    if isinstance(item, Guide):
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

    ``columns`` × ``rows`` copies, ``spacing`` (column, row) apart, the grid turned with ``angle``
    (LibreCAD insert array; defaults 1 × 1 and 1 mm like its options).
    """
    if not factor > EPS:
        raise ValueError('Blok ölçeği sıfırdan büyük olmalı.')
    if not all(isinstance(n, int) and 1 <= n <= MAX_ARRAY for n in (columns, rows)) or columns*rows > 1000:
        raise ValueError(f'Sütun ve satır 1 ile {MAX_ARRAY} arasında, toplam en çok 1000 kopya olmalı.')
    turn = radians(angle)
    placed = []
    for row in range(rows):
        for column in range(columns):
            dx, dy = column*spacing[0], row*spacing[1]
            x = point[0]+dx*cos(turn)-dy*sin(turn)
            y = point[1]+dx*sin(turn)+dy*cos(turn)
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
            pens[i] = old_pens[i]; changed.append(i)
    unused -= set(changed)
    rest = [i for i, pen in enumerate(pens) if pen is None]
    sources = [k for k in sources if k < len(old_pens)]
    for n, i in enumerate(rest):
        if sources:
            pens[i] = old_pens[sources[n % len(sources)]]
        elif len(unused) == 1 and len(new) <= len(old)+len(rest):
            pens[i] = old_pens[next(iter(unused))]
        else:
            pens[i] = current
    return pens


__all__ += ['LINETYPES', 'Pen', 'inherit_pens']
