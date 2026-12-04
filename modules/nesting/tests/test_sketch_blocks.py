"""Blocks (create, insert) and layer visibility of the drawing tab."""

import ezdxf
import pytest
from pytest import approx

from modules.nesting.sketch import Circle, Line, drawn_part, rectangle, save_sketch_dxf
from modules.nesting.sketch_annotation import Guide, Hatch, Mark, Note
from modules.nesting.sketch_blocks import Block, insert_block, layer_named, layer_of, make_block
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import click, start


def test_block_keeps_entities_relative_to_its_base_and_inserts_turned():
    hole = [Circle((15, 10), 3), Line((10, 10), (20, 10))]
    block = make_block(hole, {0, 1}, (10, 10), 'Delik')
    assert block.entities == (Circle((5, 0), 3), Line((0, 0), (10, 0)))
    placed = insert_block(block, (50, 20), 90.)
    assert placed[0].center == approx((50, 25)) and placed[1].end == approx((50, 30))
    assert insert_block(block, (0, 0), 0., 2.)[0].radius == approx(6)
    with pytest.raises(ValueError, match='Blok adı'):
        make_block(hole, {0}, (0, 0), 'a/b')
    with pytest.raises(ValueError, match='seçin'):
        make_block(hole, set(), (0, 0), 'Boş')


def test_layers_of_items_and_typed_names():
    assert [layer_of(item) for item in (Line((0, 0), (1, 0)), Note((0, 0), 'a'), Mark((0, 0)),
                                         Guide((0, 0), 0.), Hatch(((0, 0),)))] == \
        ['0', 'GOKWORKS-YAZI', 'GOKWORKS-NOKTA', 'GOKWORKS-YARDIMCI', 'GOKWORKS-TARAMA']
    assert layer_named('ölçü') == layer_named('GOKWORKS-OLCU') == layer_named('olcu') == 'GOKWORKS-OLCU'
    with pytest.raises(ValueError, match='Katmanlar'):
        layer_named('renk')


def test_dxf_keeps_block_definitions_and_hidden_layers_off(tmp_path):
    entities = [*rectangle((0, 0), (100, 60)), Circle((20, 20), 5)]
    block = Block('Delik', (Circle((0, 0), 5),))
    path = tmp_path/'blok.dxf'
    save_sketch_dxf(entities, path, annotations=[Note((5, 50), 'Not')], blocks=(block,),
                    hidden_layers=('GOKWORKS-YAZI',))
    document = ezdxf.readfile(path)
    assert [e.dxftype() for e in document.blocks.get('Delik')] == ['CIRCLE']
    assert document.layers.get('GOKWORKS-YAZI').is_off()
    assert not document.modelspace().query('INSERT')                # the drawing holds exploded copies
    assert drawn_part(entities, 'P', 'S235JR', 2, 1).area == approx(6000-78.54, rel=1e-3)


def test_create_and_insert_block_from_the_command_line_and_menu(window, qtbot):
    sketch = start(qtbot, window, [*rectangle((0, 0), (100, 60)), Circle((20, 20), 5)])
    sketch.selection.select({4})
    send_command(qtbot, sketch, 'bc')
    assert sketch.active_tool == 'block' and sketch.block_name.isVisible()
    assert not any(button.isChecked() for button in sketch.tool_buttons.values())
    sketch.block_name.setEditText('Delik')
    send_command(qtbot, sketch, '20,20')
    assert sketch.active_tool == 'select' and 'Delik' in sketch.blocks
    send_command(qtbot, sketch, 'ib')
    assert sketch.block_angle.isVisible() and sketch.block_factor.isVisible() and not sketch.line_angle.isVisible()
    send_command(qtbot, sketch, '80,20')
    click(qtbot, sketch, (80, 40))
    assert sketch.entities[-2] == Circle(approx((80, 20)), approx(5))
    assert sketch.entities[-1].center == approx((80, 40), abs=.2)
    sketch.undo()
    assert len(sketch.entities) == 6
    qtbot.keyClick(sketch.view.viewport(), __import__('PySide6.QtCore').QtCore.Qt.Key_Escape)
    assert sketch.active_tool == 'select'
    assert len(drawn_part(sketch.entities, 'P', 'S235JR', 2, 1).polygon.interiors) == 2


def test_layer_visibility_hides_annotations_but_not_the_cut(window, qtbot):
    sketch = start(qtbot, window, rectangle((0, 0), (100, 60)))
    sketch.commit(sketch.entities, annotations=[Note((10, 30), 'Yazı'), Guide((0, 30), 0.)])
    filled = sketch.view.annotation_text.path().elementCount()
    send_command(qtbot, sketch, 'la yazı')
    assert 'GOKWORKS-YAZI' in sketch.hidden_layers and not sketch.layer_actions['GOKWORKS-YAZI'].isChecked()
    assert sketch.view.annotation_text.path().elementCount() < filled
    sketch.layer_actions['GOKWORKS-YARDIMCI'].setChecked(False)
    assert sketch.view.guide_lines.path().isEmpty()
    assert len(sketch.snap_entities()) == 4                           # hidden guides do not snap
    send_command(qtbot, sketch, 'la yazı')
    assert 'GOKWORKS-YAZI' not in sketch.hidden_layers
    assert not sketch.layer_actions['0'].isEnabled()
    sketch.command_input.setText('la kesim')
    qtbot.keyClick(sketch.command_input, __import__('PySide6.QtCore').QtCore.Qt.Key_Return)
    assert 'gizlenemez' in sketch.note.text()


def test_block_rename_remove_and_scaled_insert(window, qtbot, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    from modules.nesting.sketch_blocks import remove_block, rename_block
    library = {'A': Block('A', (Circle((0, 0), 5),)), 'B': Block('B', (Circle((0, 0), 1),))}
    renamed = rename_block(library, 'A', 'Flanş')
    assert list(renamed) == ['Flanş', 'B'] and renamed['Flanş'].name == 'Flanş'
    with pytest.raises(ValueError, match='zaten var'):
        rename_block(library, 'A', 'B')
    with pytest.raises(ValueError, match='karakter'):
        rename_block(library, 'A', 'a/b')
    assert list(remove_block(library, 'B')) == ['A']
    sketch = start(qtbot, window, [*rectangle((0, 0), (100, 60)), Circle((20, 20), 5)])
    sketch.selection.select({4})
    send_command(qtbot, sketch, 'bc')
    sketch.block_name.setEditText('Delik')
    send_command(qtbot, sketch, '20,20')
    send_command(qtbot, sketch, 'BR Delik M10')
    assert list(sketch.blocks) == ['Delik M10'] and sketch.block_name.currentText() == 'Delik M10'
    monkeypatch.setattr(QInputDialog, 'getText', lambda *args, **kwargs: ('Delik büyük', True))
    sketch.ask_block_rename()
    assert list(sketch.blocks) == ['Delik büyük']
    send_command(qtbot, sketch, 'ib')
    sketch.block_factor.setValue(2.)
    sketch.block_angle.setValue(90.)
    send_command(qtbot, sketch, '70,30')
    assert sketch.entities[-1] == Circle(approx((70, 30)), approx(10))
    send_command(qtbot, sketch, 'BLOKSİL')
    assert not sketch.blocks and sketch.entities[-1] == Circle(approx((70, 30)), approx(10))
    path = save_sketch_dxf(sketch.entities, sketch.nesting.settings.path.parent/'blok.dxf', blocks=tuple(sketch.blocks.values()))
    assert 'Delik büyük' not in ezdxf.readfile(path).blocks


def test_locked_layers_keep_their_items_but_allow_new_ones(window, qtbot, tmp_path):
    from modules.nesting.sketch_blocks import locked_change
    square = rectangle((0, 0), (100, 60))
    note = Note((10, 70), 'Not')
    assert locked_change({'0'}, square, [], [*square, Circle((50, 30), 5)], []) is None
    assert 'Kesim katmanı kilitli' in locked_change({'0'}, square, [], square[1:], [])
    assert 'Yazı katmanı kilitli' in locked_change({'GOKWORKS-YAZI'}, square, [note], square, [])
    assert locked_change({'GOKWORKS-YAZI'}, square, [note], square[1:], [note, Mark((1, 1))]) is None
    drawing = [*square, Line((50., -10.), (50., 70.))]
    sketch = start(qtbot, window, drawing)
    send_command(qtbot, sketch, 'LK kesim')
    assert sketch.locked_layers == {'0'} and sketch.lock_actions['0'].isChecked()
    send_command(qtbot, sketch, 'TM')                                    # trimming changes an existing line
    click(qtbot, sketch, (20, 0))
    click(qtbot, sketch, (50, -6))
    assert sketch.entities == drawing and 'kilitli' in sketch.note.text()
    send_command(qtbot, sketch, 'ESC')
    send_command(qtbot, sketch, 'SA')
    sketch.selection.delete()
    assert len(sketch.entities) == 5 and 'kilitli' in sketch.note.text()
    send_command(qtbot, sketch, 'C')                                     # drawing new geometry still works
    send_command(qtbot, sketch, '70,30')
    send_command(qtbot, sketch, 'R 4')
    assert sketch.entities[-1] == Circle(approx((70, 30)), approx(4))
    path = save_sketch_dxf(sketch.entities, tmp_path/'kilit.dxf', locked_layers=('0',))
    assert ezdxf.readfile(path).layers.get('0').is_locked()
    sketch.lock_actions['0'].setChecked(False)                         # menu unlocks
    assert not sketch.locked_layers
    send_command(qtbot, sketch, 'SA')
    sketch.selection.delete()
    assert sketch.entities == []


def test_block_insert_array_like_librecad_options(window, qtbot):
    block = Block('D', (Circle((0., 0.), 2.),))
    grid = insert_block(block, (10., 10.), columns=3, rows=2, spacing=(20., 15.))
    assert [c.center for c in grid] == [approx(p) for p in ((10, 10), (30, 10), (50, 10), (10, 25), (30, 25), (50, 25))]
    turned = insert_block(block, (0., 0.), 90., columns=2, spacing=(10., 1.))
    assert turned[1].center == approx((10, 0))                      # LibreCAD 2.2.1.6: the grid stays on X/Y
    with pytest.raises(ValueError, match='Sütun'):
        insert_block(block, (0., 0.), columns=0)
    sketch = start(qtbot, window, [*rectangle((0, 0), (100, 60)), Circle((20, 20), 5)])
    sketch.selection.select({4})
    send_command(qtbot, sketch, 'bc')
    sketch.block_name.setEditText('Delik')
    send_command(qtbot, sketch, '20,20')
    send_command(qtbot, sketch, 'ib')
    assert sketch.block_columns.isVisible() and sketch.block_row_gap.isVisible()
    assert (sketch.block_columns.value(), sketch.block_rows.value(), sketch.block_column_gap.value()) == (1, 1, 1.)
    for text in ('columns 3', 'rows 2', 'columnspacing 25', 'satıraralığı 20'):   # LibreCAD keywords, Turkish too
        send_command(qtbot, sketch, text)
    send_command(qtbot, sketch, '30,15')
    assert len(sketch.entities) == 5+6
    centers = sorted((round(c.center[0], 6), round(c.center[1], 6)) for c in sketch.entities[5:])
    assert centers == sorted(((30, 15), (55, 15), (80, 15), (30, 35), (55, 35), (80, 35)))
    sketch.undo()
    assert len(sketch.entities) == 5
    for control, value in ((sketch.block_columns, 1), (sketch.block_rows, 1), (sketch.block_column_gap, 1.), (sketch.block_row_gap, 1.)):
        control.setValue(value)
