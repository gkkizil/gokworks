"""LibreCAD 2.2.1.6 tools that were missing (docs/nesting-cizim-librecad.md "Yok" rows) in the Çizim tab:
mouse and command line give the same result, Esc cancels, undo / redo; view and snap commands."""

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from pytest import approx

from modules.nesting.sketch import Arc, Circle, Line
from modules.nesting.sketch_annotation import Mark, Note, Segment
from modules.nesting.sketch_extras import break_divide, star
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import at, send_command
from .test_sketch_librecad_commands import FRAME, by_mouse_and_by_typing, points
from .test_sketch_trim_ui import click, start

BASE = (*FRAME, Line((0., 0.), (100., 0.)))
POSTS = (*FRAME, Line((0., 0.), (100., 0.)), *(Line((x, -10.), (x, 10.)) for x in (20., 50., 80.)))


@pytest.mark.parametrize('command, inputs, setup', [
    ('ST', points((40., 40.), (70., 40.), (40., 52.)), FRAME),
    ('STAR', points((40., 40.), (70., 40.), (40., 52.)), FRAME),
    ('RE1', points((40., 40.)), FRAME),
    ('PL4', points((10., 50.), (20., 20.), (40., 20.), (60., 100.), (30., 60.)), FRAME),
    ('PLFD', [('point', (50., 40.)), ('pick', (70., 0.)), ('point', (20., 40.)), ('point', (90., 40.))], BASE),
    ('P2L', [('point', (30., 40.)), ('pick', (70., 0.))], BASE),
])
def test_new_drawing_tools_mouse_equals_command_line(window, qtbot, command, inputs, setup):
    mouse, typed = by_mouse_and_by_typing(qtbot, window, command, inputs, setup=setup)
    assert mouse == typed


def test_star_rectangle_parabola_and_point_to_line_results(window, qtbot):
    sketch = start(qtbot, window, BASE)
    send_command(qtbot, sketch, 'ST')
    sketch.star_outer.setValue(0.)
    send_command(qtbot, sketch, '6')                                     # a typed number sets the rays
    for point in ('40,40', '70,40', '40,52'):
        send_command(qtbot, sketch, point)
    assert sketch.entities[len(BASE):] == star((40., 40.), (70., 40.), (40., 52.), 6)
    send_command(qtbot, sketch, 'RE1')
    sketch.rect_width.setValue(30.); sketch.rect_height.setValue(20.)
    sketch.rect_anchor.setCurrentIndex(sketch.rect_anchor.findData('bottom_left'))
    sketch.rect_corners.setCurrentIndex(sketch.rect_corners.findData('round'))
    assert {'rect', 'radius', 'rect_round'} <= sketch.visible_options()
    sketch.radius.setValue(3.)
    count = len(sketch.entities)
    send_command(qtbot, sketch, '0,50')
    made = sketch.entities[count:]
    assert sum(isinstance(item, Arc) for item in made) == 4 and len(made) == 8
    assert min(p[0] for item in made if isinstance(item, Line) for p in (item.start, item.end)) == approx(0.)
    send_command(qtbot, sketch, 'P2L')
    sketch.p2l_angle.setValue(90.)
    send_command(qtbot, sketch, '30,40')
    click(qtbot, sketch, (70., 0.))
    assert sketch.entities[-1].start == approx((30., 40.)) and sketch.entities[-1].end == approx((30., 0.))
    send_command(qtbot, sketch, 'PL4')
    for point in ('10,50', '20,20', '40,20', '60,100'):
        send_command(qtbot, sketch, point)
    assert 'İki parabol' in sketch.note.text()
    send_command(qtbot, sketch, '30,60')                                 # near the vertical axis
    curve = sketch.entities[-1]
    assert curve.kind == 'spline' and all(y == approx((x-30)**2/10+10, abs=1e-6) for x, y in curve.points)


def test_snake_lines_alternate_x_and_y_with_typed_lengths(window, qtbot):
    sketch = start(qtbot, window, FRAME)
    send_command(qtbot, sketch, 'SLX')
    assert sketch.snake_axis == 0
    send_command(qtbot, sketch, '0,0')
    for value in ('20', '10', '-5'):
        send_command(qtbot, sketch, value)
    assert sketch.entities[len(FRAME):] == [Line((0., 0.), (20., 0.)), Line((20., 0.), (20., 10.)),
                                            Line((20., 10.), (15., 10.))]
    send_command(qtbot, sketch, 'ESC')
    send_command(qtbot, sketch, 'SLY')
    send_command(qtbot, sketch, '0,0')
    click(qtbot, sketch, (7., 30.))                                     # a click moves along Y only
    assert sketch.entities[-1].start == (0., 0.) and sketch.entities[-1].end[0] == 0.
    send_command(qtbot, sketch, 'SL')
    assert sketch.snake_axis is None and (sketch.active_tool, sketch.method) == ('line', 'chain')


def test_freehand_follows_the_cursor_until_the_second_click(window, qtbot):
    sketch = start(qtbot, window, FRAME)
    send_command(qtbot, sketch, 'FH')
    view = sketch.view
    click(qtbot, sketch, (0., 0.))
    for point in ((10., 5.), (20., 12.), (30., 5.)):
        position = QPointF(at(view, point))
        view.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, position, position, Qt.NoButton, Qt.NoButton,
                                        Qt.NoModifier))
    click(qtbot, sketch, (40., 0.))
    made = sketch.entities[len(FRAME):]
    assert len(made) >= 3 and all(isinstance(line, Line) for line in made)
    assert made[0].start == approx((0., 0.), abs=.5) and made[-1].end == approx((40., 0.), abs=.5)
    assert max(p[1] for line in made for p in (line.start, line.end)) == approx(12., abs=.5)
    sketch.undo()
    assert sketch.entities == list(FRAME)


def test_break_divide_gap_and_slice_by_mouse_and_command_line(window, qtbot):
    results = []
    for command in ('BD', 'BREAKDIVIDE'):
        sketch = start(qtbot, window, POSTS)
        send_command(qtbot, sketch, command)
        assert (sketch.active_tool, sketch.method) == ('divide', 'break')
        click(qtbot, sketch, (65., 0.))
        results.append(sketch.entities)
    assert results[0] == results[1] == break_divide(list(POSTS), 2, (65., 0.))
    sketch.undo()
    assert sketch.entities == list(POSTS)
    send_command(qtbot, sketch, 'GL')                                   # gap: the clicked piece goes
    assert sketch.break_mode.currentData() == 'gap'
    click(qtbot, sketch, (65., 0.))
    assert Line((50., 0.), (80., 0.)) not in sketch.entities and Line((80., 0.), (100., 0.)) in sketch.entities
    sketch.undo(); sketch.redo(); sketch.undo()
    assert sketch.entities == list(POSTS)
    send_command(qtbot, sketch, 'SLL')
    sketch.bisector_count.setValue(3)
    sketch.tick_length.setValue(4.)
    sketch.slice_split.setChecked(True)
    click(qtbot, sketch, (10., 0.))
    ticks = [item for item in sketch.annotations if isinstance(item, Segment)]
    assert len(ticks) == 5 and ticks[1].start == approx((25., -2.)) and ticks[1].end == approx((25., 2.))
    assert Line((0., 0.), (25., 0.)) in sketch.entities and Line((75., 0.), (100., 0.)) in sketch.entities
    sketch.undo()
    assert sketch.entities == list(POSTS) and not sketch.annotations


def test_slice_circle_is_its_own_step_with_start_angle(window, qtbot):
    sketch = start(qtbot, window, (*FRAME, Line((0., 0.), (100., 0.)), Circle((50., 50.), 10.)))
    send_command(qtbot, sketch, 'SLL')
    assert 'circle_start' not in sketch.visible_options() and 'step' in sketch.visible_options()
    click(qtbot, sketch, (60., 50.))                                  # SLL ignores circles (LibreCAD slice line)
    assert not sketch.annotations
    send_command(qtbot, sketch, 'SLC')
    assert sketch.method == 'slice_circle'
    assert 'circle_start' in sketch.visible_options() and not {'step', 'point_edges'} & sketch.visible_options()
    sketch.bisector_count.setValue(3)
    sketch.tick_length.setValue(4.)
    sketch.circle_start.setValue(90.)
    click(qtbot, sketch, (50., 0.))                                   # the line is not a circle
    assert not sketch.annotations
    click(qtbot, sketch, (60., 50.))
    ticks = [item for item in sketch.annotations if isinstance(item, Segment)]
    assert len(ticks) == 4 and sketch.entities[-1] == Circle((50., 50.), 10.)
    middles = sorted((round((t.start[0] + t.end[0]) / 2, 6), round((t.start[1] + t.end[1]) / 2, 6)) for t in ticks)
    assert middles == [(40., 50.), (50., 40.), (50., 60.), (60., 50.)]           # first tick at 90°
    send_command(qtbot, sketch, 'ESC')
    sketch.undo()
    assert not sketch.annotations


def test_cross_line_points_duplicate_and_explode_text(window, qtbot):
    sketch = start(qtbot, window, (*FRAME, Circle((50., 50.), 10.)))
    send_command(qtbot, sketch, 'CX')
    sketch.cross_x.setValue(3.)
    click(qtbot, sketch, (60., 50.))
    marks = [item for item in sketch.annotations if isinstance(item, Segment)]
    assert {(item.start, item.end) for item in marks} == {((37., 50.), (63., 50.)), ((50., 37.), (50., 63.))}
    assert len(sketch.entities) == len(FRAME)+1                          # helper lines are never cut geometry
    send_command(qtbot, sketch, 'LPOINTS')
    sketch.bisector_count.setValue(3)
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '40,0')
    assert [item.position for item in sketch.annotations if isinstance(item, Mark)] == [
        (0., 0.), (10., 0.), (20., 0.), (30., 0.), (40., 0.)]
    send_command(qtbot, sketch, 'DUP')
    sketch.dup_dx.setValue(30.)
    click(qtbot, sketch, (60., 50.))
    assert sketch.entities[-1] == Circle((80., 50.), 10.)
    send_command(qtbot, sketch, 'ESC')
    send_command(qtbot, sketch, 'SA')
    count = len(sketch.entities)
    send_command(qtbot, sketch, 'DUP')                                   # with a selection: all at once
    assert len(sketch.entities) == 2*count
    sketch.undo()
    sketch.commit(sketch.entities, annotations=[*sketch.annotations, Note((0., 80.), 'AB C', 5.)])
    send_command(qtbot, sketch, 'XT')
    assert (sketch.active_tool, sketch.method, sketch.extra_kind()) == ('text', 'explode', 'note'), sketch.note.text()
    click(qtbot, sketch, (2., 82.))
    assert sketch.view.world_at(at(sketch.view, (2., 82.))) == approx((2., 82.), abs=.5), sketch.note.text()
    letters = [item for item in sketch.annotations if isinstance(item, Note)]
    assert [item.text for item in letters] == ['A', 'B', 'C'] and letters[0].position == (0., 80.), sketch.note.text()
    assert letters[0].position[0] < letters[1].position[0] < letters[2].position[0]
    sketch.undo()
    assert [item.text for item in sketch.annotations if isinstance(item, Note)] == ['AB C']


def test_zoom_window_previous_pan_and_redraw(window, qtbot):
    sketch = start(qtbot, window, FRAME)
    view = sketch.view
    fitted = view.transform().m11()
    send_command(qtbot, sketch, 'ZW')
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '20,20')
    assert view.transform().m11() > 3*fitted and sketch.entities == list(FRAME)
    corner = view.world_at(view.viewport().rect().center())
    assert corner == approx((10., 10.), abs=1.)
    send_command(qtbot, sketch, 'ZV')
    assert view.transform().m11() == approx(fitted)
    before = view.world_at(view.viewport().rect().center())
    send_command(qtbot, sketch, 'ZP')
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '10,0')
    after = view.world_at(view.viewport().rect().center())
    assert after[0] == approx(before[0]-10., abs=1.)
    send_command(qtbot, sketch, 'RG')
    assert 'yeniden' in sketch.note.text()
    send_command(qtbot, sketch, 'ZW')
    send_command(qtbot, sketch, 'ESC')                                   # Esc drops the window, not the tool
    assert sketch.view_pick is None


def test_grid_distance_middle_manual_restrict_and_preferences(window, qtbot):
    sketch = start(qtbot, window, (*FRAME, Line((0., 0.), (100., 0.))))
    for mode in sketch.snap_actions:
        sketch.snap_actions[mode].setChecked(False)
    send_command(qtbot, sketch, 'SG 5')
    assert sketch.snap_actions['grid'].isChecked() and sketch.grid_step == 5.
    assert sketch.snapped(12.4, 31.) == approx((10., 30.))
    sketch.snap_actions['grid'].setChecked(False)
    send_command(qtbot, sketch, 'SD 15')
    assert sketch.snapped(13., .2) == approx((15., 0.)) and sketch.snapped(90., .2) == approx((85., 0.))
    sketch.snap_actions['distance'].setChecked(False)
    send_command(qtbot, sketch, 'L')
    send_command(qtbot, sketch, 'SMM 25')
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '40,0')
    assert sketch.pending == [(10., 0.)]                                 # 25 % of the way: the line starts there
    send_command(qtbot, sketch, 'RH')
    assert sketch.snapped(30., 17.) == approx((30., 0.))
    send_command(qtbot, sketch, 'RV')
    assert sketch.snapped(30., 17.) == approx((10., 17.))
    send_command(qtbot, sketch, 'RN')
    assert sketch.restriction is None
    send_command(qtbot, sketch, 'SNAPEXCL')
    send_command(qtbot, sketch, 'SC')
    assert [mode for mode, action in sketch.snap_actions.items() if action.isChecked()] == ['center']
    assert sketch.drawing_preferences((2., 4., 50.))
    assert (sketch.grid_step, sketch.snap_length, sketch.middle_ratio) == (2., 4., .5)


def test_line_join_by_mouse_with_edge_modes(window, qtbot):
    setup = (*FRAME, Line((0., 0.), (40., 0.)), Line((60., 10.), (60., 30.)))
    results = []
    for command in ('LJ', 'LINEJOIN'):                                  # both names, same picks, same result
        sketch = start(qtbot, window, setup)
        send_command(qtbot, sketch, command)
        click(qtbot, sketch, (10., 0.))
        send_command(qtbot, sketch, 'ESC')                              # Esc drops the first pick
        assert not sketch.circle_picks and sketch.entities == list(setup)
        click(qtbot, sketch, (10., 0.))
        click(qtbot, sketch, (60., 20.))
        results.append(sketch.entities)
    assert results[0] == results[1]
    sketch = start(qtbot, window, setup)
    send_command(qtbot, sketch, 'LJ')
    assert (sketch.active_tool, sketch.method) == ('trim', 'join') and sketch.visible_options() == {'join'}
    click(qtbot, sketch, (10., 0.))
    click(qtbot, sketch, (60., 20.))
    assert sketch.entities[len(FRAME):] == [Line((0., 0.), (60., 0.)), Line((60., 0.), (60., 30.))]
    sketch.undo()
    sketch.join_second.setCurrentIndex(sketch.join_second.findData('segment'))
    click(qtbot, sketch, (10., 0.))
    click(qtbot, sketch, (60., 20.))
    assert sketch.entities[len(FRAME):] == [Line((0., 0.), (60., 0.)), Line((60., 10.), (60., 30.)),
                                            Line((60., 10.), (60., 0.))]
