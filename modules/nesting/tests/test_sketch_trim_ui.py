"""Kırp / İki öğeyi kırp / Uzat / Boy değiştir in the drawing tab: mouse, command line, Esc, undo."""

import pytest
from PySide6.QtCore import Qt

from modules.nesting.sketch import Arc, Circle, Line
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import at, drawing, move, send_command

approx = pytest.approx


def ends(entity):
    return approx([*entity.start, *entity.end], abs=1e-9)


def click(qtbot, sketch, point):
    qtbot.mouseClick(sketch.view.viewport(), Qt.LeftButton, pos=at(sketch.view, point))


def start(qtbot, window, entities):
    sketch = drawing(window, qtbot)
    sketch.commit(list(entities))
    sketch.view.fit()
    return sketch


CROSS = (Line((0., 0.), (100., 0.)), Line((40., -30.), (40., 30.)))


def test_trim_by_mouse_and_command_line_give_the_same_result_and_keep_the_limit(window, qtbot):
    sketch = start(qtbot, window, CROSS)
    qtbot.mouseClick(sketch.tool_buttons['trim'], Qt.LeftButton)
    assert (sketch.active_tool, sketch.method) == ('trim', 'single')
    assert sketch.note.text() == 'Sınır öğesini seçin.'
    click(qtbot, sketch, (40., 20.))
    assert sketch.first_target[0] == 1 and not sketch.view.selected.path().isEmpty()
    assert sketch.note.text().startswith('Kırpılacak öğenin kalacak tarafını')
    move(sketch.view, at(sketch.view, (80., 0.)))
    assert not sketch.view.preview.path().isEmpty()
    assert sketch.view.readout[1][1] == 'L 60 mm'
    click(qtbot, sketch, (80., 0.))
    by_mouse = list(sketch.entities)
    assert ends(by_mouse[0]) == [40, 0, 100, 0] and by_mouse[1] == CROSS[1]
    assert sketch.first_target[0] == 1                       # limit held for the next trim, as in LibreCAD

    sketch.undo()
    assert sketch.entities == list(CROSS) and sketch.first_target is None
    sketch.redo()
    assert sketch.entities == by_mouse
    sketch.undo()
    for text in ('TM', '40,20', '80,0'):
        send_command(qtbot, sketch, text)
    assert sketch.entities == by_mouse
    send_command(qtbot, sketch, 'MODTRIM')
    sketch.command_input.setText('70,70')                  # nothing there
    qtbot.keyClick(sketch.command_input, Qt.Key_Return)
    assert sketch.entities == by_mouse and 'geçerli bir nesne' in sketch.note.text()


def test_escape_drops_the_limit_then_the_tool(window, qtbot):
    sketch = start(qtbot, window, CROSS)
    send_command(qtbot, sketch, 'kirp')
    click(qtbot, sketch, (40., 20.))
    assert sketch.first_target is not None
    qtbot.keyClick(sketch.view, Qt.Key_Escape)
    assert sketch.first_target is None and sketch.active_tool == 'trim'
    assert sketch.view.selected.path().isEmpty()
    qtbot.keyClick(sketch.view, Qt.Key_Escape)
    assert sketch.active_tool == 'select' and sketch.entities == list(CROSS)


def test_trim_a_circle_to_the_clicked_half_and_refuse_a_missing_intersection(window, qtbot):
    sketch = start(qtbot, window, (Circle((0., 0.), 20.), Line((0., -40.), (0., 40.)), Line((60., -30.), (60., 30.))))
    send_command(qtbot, sketch, 'TM')
    click(qtbot, sketch, (0., 35.))
    click(qtbot, sketch, (20., 0.))
    arc = sketch.entities[0]
    assert isinstance(arc, Arc) and arc.sweep == approx(180.) and arc.start == approx((0., -20.))
    before = list(sketch.entities)
    qtbot.keyClick(sketch.view, Qt.Key_Escape)
    click(qtbot, sketch, (0., 35.))                       # limit: the vertical line
    click(qtbot, sketch, (60., 10.))                      # parallel: nothing to trim
    assert sketch.entities == before and 'kesmiyor' in sketch.note.text()


def test_trim_two_by_mouse_and_command_line(window, qtbot):
    corner = (Line((0., 0.), (60., 0.)), Line((45., -20.), (45., 50.)))
    sketch = start(qtbot, window, corner)
    send_command(qtbot, sketch, 'T2')
    assert sketch.method == 'both' and sketch.method_actions['trim']['both'].text().startswith('☑')
    click(qtbot, sketch, (10., 0.))
    click(qtbot, sketch, (45., 40.))
    by_mouse = list(sketch.entities)
    assert ends(by_mouse[0]) == [0, 0, 45, 0] and ends(by_mouse[1]) == [45, 0, 45, 50]
    assert sketch.first_target is None                    # Trim Two starts over
    sketch.undo()
    for text in ('TM2', '10,0', '45,40'):
        send_command(qtbot, sketch, text)
    assert sketch.entities == by_mouse


def test_extend_to_a_boundary_and_lengthen_by_typed_amounts(window, qtbot):
    sketch = start(qtbot, window, (Line((0., 0.), (50., 0.)), Line((80., -20.), (80., 20.)),
                                   Line((0., 40.), (30., 40.))))
    send_command(qtbot, sketch, 'EX')
    click(qtbot, sketch, (80., 10.))
    click(qtbot, sketch, (45., 0.))
    assert ends(sketch.entities[0]) == [0, 0, 80, 0]
    click(qtbot, sketch, (25., 40.))                      # same boundary, next entity
    assert ends(sketch.entities[2]) == [0, 40, 80, 40]
    assert not sketch.amount.isVisibleTo(sketch)

    send_command(qtbot, sketch, 'LE')
    assert sketch.amount.isVisibleTo(sketch) and not sketch.radius.isVisibleTo(sketch)
    assert sketch.amount_label.text() == 'Mesafe (mm)'
    send_command(qtbot, sketch, '-2,5')
    assert sketch.amount.value() == -2.5 and sketch.note.text().startswith('Mesafe: -2,5 mm')
    click(qtbot, sketch, (78., 0.))
    assert ends(sketch.entities[0]) == [0, 0, 77.5, 0]
    send_command(qtbot, sketch, 'BOYT')
    assert sketch.amount_label.text() == 'Toplam uzunluk (mm)'
    send_command(qtbot, sketch, '100')
    click(qtbot, sketch, (2., 40.))                       # start end moves
    assert ends(sketch.entities[2]) == [-20, 40, 80, 40]
    sketch.command_input.setText('0')
    qtbot.keyClick(sketch.command_input, Qt.Key_Return)
    assert 'sıfırdan büyük' in sketch.note.text()
    sketch.undo()
    sketch.undo()
    assert ends(sketch.entities[0]) == [0, 0, 80, 0] and ends(sketch.entities[2]) == [0, 40, 80, 40]


def test_trim_and_extend_tools_have_method_menus_icons_and_help(window, qtbot):
    sketch = drawing(window, qtbot)
    assert set(sketch.method_actions['trim']) == {'single', 'both', 'join'}         # join: LibreCAD lj
    assert set(sketch.method_actions['extend']) == {'boundary', 'amount', 'total'}
    for key in ('trim', 'extend'):
        assert not sketch.tool_buttons[key].icon().isNull()
        assert sketch.tool_buttons[key].menu() is not None
    sketch.method_actions['extend']['total'].trigger()
    assert (sketch.active_tool, sketch.method) == ('extend', 'total')
    send_command(qtbot, sketch, '?')
    assert all(word in sketch.note.text() for word in ('TM kırp', 'T2', 'EX uzat', 'LE boy'))
