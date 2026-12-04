"""Entity attributes (LibreCAD pen: layer, colour, line type, width), user layers and referenced blocks."""

import ezdxf
import pytest

from modules.nesting.sketch import Circle, Line, drawn_part, rectangle, save_sketch_dxf
from modules.nesting.sketch_blocks import Pen, color_named, inherit_pens, with_pen
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import start


def test_pens_follow_entities_through_edits():
    red = Pen('Delik', 1)
    old = [Line((0, 0), (10, 0)), Circle((5, 5), 2)]
    pens = [Pen(), red]
    assert inherit_pens(old, pens, [old[1]], Pen()) == [red]                       # delete keeps the survivor's pen
    assert inherit_pens(old, pens, [old[0], Circle((5, 5), 3)], Pen()) == pens     # edited in place
    split = [old[0], Line((0, 0), (5, 0)), Line((5, 0), (10, 0))]
    assert inherit_pens([old[0]], [red], split[1:], Pen()) == [red, red]           # divide
    assert inherit_pens(old, pens, [*old, Line((1, 1), (2, 2))], Pen('0', 3))[-1] == Pen('0', 3)
    assert with_pen(pens, {0}, layer='Delik', width=0.5)[0] == Pen('Delik', width=0.5)
    with pytest.raises(ValueError, match='kalınlığı'):
        with_pen(pens, {0}, width=0.33)
    assert color_named('kırmızı') == 1 and color_named('katman') is None and color_named('30') == 30


def test_dxf_writes_layers_colours_line_types_and_nesting_reads_every_layer(tmp_path):
    entities = [*rectangle((0, 0), (100, 60)), Circle((20, 20), 5)]
    pens = [Pen()]*4+[Pen('Delik', 1, 'DASHED', 0.5)]
    path = tmp_path/'nitelik.dxf'
    save_sketch_dxf(entities, path, pens=pens, layers=(('Delik', 5),))
    document = ezdxf.readfile(path)
    circle = document.modelspace().query('CIRCLE')[0]
    assert (circle.dxf.layer, circle.dxf.color, circle.dxf.linetype, circle.dxf.lineweight) == ('Delik', 1, 'DASHED', 50)
    assert document.layers.get('Delik').color == 5
    line = document.modelspace().query('LINE')[0]
    assert line.dxf.layer == '0' and line.dxf.color == 256              # ByLayer
    assert drawn_part(entities, 'P', 'S235JR', 2, 1).area == pytest.approx(6000-78.54, rel=1e-3)
    from modules.nesting.dxf_import import read_dxf
    parts = read_dxf(path, material='S235JR', thickness=2, quantity=1)
    assert len(parts) == 1 and parts[0].area == pytest.approx(6000-78.54, rel=1e-3)   # the hole on "Delik" is cut too


def test_user_layers_current_layer_colour_hide_lock_rename_delete(window, qtbot):
    sketch = start(qtbot, window, rectangle((0, 0), (100, 60)))
    send_command(qtbot, sketch, 'lan Delik;kırmızı')
    assert sketch.user_layers == {'Delik': 1} and sketch.current_pen.layer == 'Delik'
    assert sketch.current_layer_actions['Delik'].isChecked()
    send_command(qtbot, sketch, 'c')
    send_command(qtbot, sketch, '20,20')
    send_command(qtbot, sketch, '5')
    assert isinstance(sketch.entities[-1], Circle) and sketch.aligned_pens()[-1].layer == 'Delik'
    assert sketch.view.styled and sketch.view.styled[0].pen().color().red() == 255       # drawn in the layer colour
    send_command(qtbot, sketch, 'la delik')                                             # hide
    assert 'Delik' in sketch.hidden_layers and not sketch.view.styled
    sketch.selection.select({4})
    assert sketch.selection.indices == set()                                            # hidden: not selectable
    send_command(qtbot, sketch, 'la delik')
    send_command(qtbot, sketch, 'lk delik')
    sketch.commit(sketch.entities[:4])
    assert len(sketch.entities) == 5 and 'kilitli' in sketch.note.text()
    send_command(qtbot, sketch, 'lk delik')
    send_command(qtbot, sketch, 'lar delik;Delikler;mavi')
    assert sketch.user_layers == {'Delikler': 5} and sketch.aligned_pens()[-1].layer == 'Delikler'
    assert all(entry[3][-1].layer == 'Delikler' for entry in sketch.past if len(entry[3]) == 5)
    with pytest.raises(ValueError, match='1 öğe'):
        sketch.delete_layer('Delikler')
    sketch.commit(sketch.entities[:4])
    send_command(qtbot, sketch, 'lad delikler')
    assert sketch.user_layers == {} and sketch.current_pen.layer == '0'
    sketch.undo()                                                                       # undo brings the layer back
    assert 'Delikler' in sketch.user_layers and sketch.aligned_pens()[-1].layer == 'Delikler'


def test_layer_menu_dialogs(window, qtbot, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    sketch = start(qtbot, window, rectangle((0, 0), (100, 60)))
    monkeypatch.setattr(QInputDialog, 'getText', lambda *a, **k: ('Bükum', True))
    monkeypatch.setattr(QInputDialog, 'getItem', lambda parent, title, label, items, *a: (
        'Yeşil' if label == 'Renk:' else items[0], True))
    sketch.ask_new_layer()
    assert sketch.user_layers == {'Bükum': 3}
    assert any(action.text().startswith('Bükum') for action in sketch.layer_menu.actions())
    monkeypatch.setattr(QInputDialog, 'getText', lambda *a, **k: ('Büküm', True))
    sketch.ask_edit_layer()
    assert sketch.user_layers == {'Büküm': 3} and sketch.current_pen.layer == 'Büküm'
    sketch.ask_delete_layer()
    assert sketch.user_layers == {}
    assert not any(action.text().startswith('Büküm') for action in sketch.layer_menu.actions())


def test_properties_and_attributes_dialogs_change_layer_and_pen(window, qtbot, monkeypatch):
    from PySide6.QtWidgets import QDialog
    sketch = start(qtbot, window, [*rectangle((0, 0), (100, 60)), Circle((20, 20), 5)])
    send_command(qtbot, sketch, 'lan Delik;mavi')
    send_command(qtbot, sketch, 'lac 0')

    def accept(dialog, choices):
        def run():
            for key, text in choices.items():
                dialog.pen_fields[key].setCurrentText(text)
            return QDialog.Accepted
        dialog.exec = run
        return dialog
    make = sketch.properties_dialog
    monkeypatch.setattr(sketch, 'properties_dialog', lambda index: accept(make(index), {
        'layer': 'Delik', 'color': 'Kırmızı', 'linetype': 'Kesikli', 'width': '0,50'}))
    sketch.selection.select({4})
    send_command(qtbot, sketch, 'mp')
    assert sketch.aligned_pens()[4] == Pen('Delik', 1, 'DASHED', 0.5)
    sketch.undo()
    assert sketch.aligned_pens()[4] == Pen()
    make_attributes = sketch.attributes_dialog
    monkeypatch.setattr(sketch, 'attributes_dialog', lambda count: accept(make_attributes(count), {'layer': 'Delik'}))
    sketch.selection.select({0, 1})
    send_command(qtbot, sketch, 'ma')
    assert [pen.layer for pen in sketch.aligned_pens()] == ['Delik', 'Delik', '0', '0', '0']
    assert sketch.aligned_pens()[0].color is None                          # "Değiştirme" left the colour alone
    dialog = make_attributes(2)
    assert dialog.pen_fields['color'].currentText() == 'Değiştirme'


def test_block_edit_redraws_every_insert_and_explode_detaches(window, qtbot):
    sketch = start(qtbot, window, [*rectangle((0, 0), (200, 100)), Circle((20, 20), 5)])
    sketch.selection.select({4})
    send_command(qtbot, sketch, 'bc')
    sketch.block_name.setEditText('Delik')
    send_command(qtbot, sketch, '20,20')
    sketch.commit(sketch.entities[:4])                                   # only the inserts below remain
    send_command(qtbot, sketch, 'ib')
    send_command(qtbot, sketch, '50,50')
    send_command(qtbot, sketch, '100,50')
    assert sketch.entities[4:] == [Circle((50, 50), 5), Circle((100, 50), 5)]
    assert [pen.insert for pen in sketch.aligned_pens()[4:]] == [1, 2]
    sketch.tool_buttons['select'].click()
    sketch.selection.select({5})
    send_command(qtbot, sketch, 'xp')                                     # the second insert stops following
    assert sketch.aligned_pens()[5].insert is None
    sketch.commit([*sketch.entities, Circle((150, 50), 8)])               # new definition: R 8
    sketch.selection.select({6})
    send_command(qtbot, sketch, 'be')
    assert sketch.active_tool == 'block' and sketch.method == 'edit'
    sketch.block_name.setCurrentText('Delik')
    send_command(qtbot, sketch, '150,50')
    assert sketch.blocks['Delik'].entities == (Circle((0, 0), 8),)
    circles = [entity for entity in sketch.entities if isinstance(entity, Circle)]
    assert Circle((50, 50), 8) in circles and Circle((100, 50), 5) in circles     # exploded one unchanged
    assert 'güncellendi' in sketch.note.text()
    sketch.undo()
    assert Circle((50, 50), 5) in sketch.entities


def test_librecad_2216_scale_projection_and_visible_current_layer(window, qtbot):
    from modules.nesting.sketch_ui import scale_factor
    assert scale_factor((0, 0), (10, 0), (20, 7)) == pytest.approx(2.)        # target projected on the line
    with pytest.raises(ValueError, match='yönünde'):
        scale_factor((0, 0), (10, 0), (-5, 3))
    sketch = start(qtbot, window, rectangle((0, 0), (100, 60)))
    send_command(qtbot, sketch, 'lan Delik')
    send_command(qtbot, sketch, 'la delik')                                   # hiding the current layer
    assert sketch.current_pen.layer == '0'


def test_librecad_2216_refillet_replaces_the_old_arc():
    from modules.nesting.sketch import Arc
    from modules.nesting.sketch_construction import fillet_pair, old_fillet
    corner = [Line((0., 0.), (100., 0.)), Line((0., 0.), (0., 60.))]
    once = fillet_pair(corner, 0, (50., 0.), 1, (0., 30.), 10.)
    assert sum(isinstance(e, Arc) for e in once) == 1 and old_fillet(once, 0, 1) == 2
    twice = fillet_pair(once, 0, (50., 0.), 1, (0., 30.), 20.)
    arcs = [e for e in twice if isinstance(e, Arc)]
    assert len(arcs) == 1 and arcs[0].radius == pytest.approx(20.)
    assert twice[0].start == pytest.approx((20., 0.)) or twice[0].end == pytest.approx((20., 0.))
    pie = [Line((0., 0.), (10., 0.)), Line((0., 0.), (0., 10.)), Arc((10., 0.), (0., 10.), (0., 0.), 10., 0., 90.)]
    assert old_fillet(pie, 0, 1) is None                          # joins the lines but is not tangent: kept
