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


def locked_change(locked, entities, annotations, new_entities, new_annotations):
    """LibreCAD layer lock: the message if a change touches existing items of a locked layer, else None.

    New items may still be added; existing ones on a locked layer must stay as they are, in order.
    """
    titles = dict(LAYERS)
    if '0' in locked and list(new_entities[:len(entities)]) != list(entities):
        return f'{titles["0"]} katmanı kilitli: mevcut öğeler değiştirilemez. Kilidi Katmanlar menüsünden (LK) açın.'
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
