"""Dönüştür, Ötele, Böl, Pah, Yön çevir and Sil in the drawing tab: mouse and command line, Esc, undo."""

import pytest
from PySide6.QtCore import Qt

from modules.nesting.sketch import Arc, Circle, Line
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import at, move, send_command
from .test_sketch_trim_ui import click, ends, start

approx = pytest.approx
SQUARE = (Line((0., 0.), (40., 0.)), Line((40., 0.), (40., 40.)), Line((40., 40.), (0., 40.)), Line((0., 40.), (0., 0.)))


def test_move_uses_the_selection_made_before_the_tool_and_copies(window, qtbot):
    sketch = start(qtbot, window, SQUARE)
    sketch.selection.select(range(4))
    send_command(qtbot, sketch, 'MV')
    assert sketch.modify_ready and sketch.modify_indices == {0, 1, 2, 3}
    assert sketch.copies.isVisibleTo(sketch) and sketch.keep_original.isVisibleTo(sketch)
    assert not sketch.radius.isVisibleTo(sketch)
    send_command(qtbot, sketch, '0,0')
    move(sketch.view, at(sketch.view, (25., 5.)))
    assert not sketch.view.preview.path().isEmpty() and sketch.view.readout[1][1].startswith('Δ')
    send_command(qtbot, sketch, '@100,0')
    assert ends(sketch.entities[0]) == [100, 0, 140, 0] and len(sketch.entities) == 4
    assert sketch.entities[0].end == sketch.entities[1].start          # contour stays closed
    assert not sketch.modify_ready and sketch.active_tool == 'transform'
    sketch.undo()
    assert sketch.entities == list(SQUARE)

    # Same result by clicking the entities and pressing Enter on the canvas, with copies kept.
    send_command(qtbot, sketch, 'TAŞI')
    for point in ((20., 0.), (40., 20.), (20., 40.), (0., 20.)):
        click(qtbot, sketch, point)
    assert sketch.modify_indices == {0, 1, 2, 3} and sketch.note.text().startswith('4 öğe seçili')
    click(qtbot, sketch, (0., 20.))                                         # a second click removes it
    assert sketch.modify_indices == {0, 1, 2}
    click(qtbot, sketch, (0., 20.))
    sketch.view.setFocus()
    qtbot.keyClick(sketch.view, Qt.Key_Return)
    assert sketch.modify_ready
    sketch.keep_original.setChecked(True)
    send_command(qtbot, sketch, 'N 2')
    assert sketch.copies.value() == 2
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '100,0')
    assert sketch.entities[:4] == list(SQUARE) and len(sketch.entities) == 12
    assert ends(sketch.entities[4]) == [100, 0, 140, 0] and ends(sketch.entities[8]) == [200, 0, 240, 0]


def test_rotate_and_scale_take_a_typed_value_or_reference_points(window, qtbot):
    sketch = start(qtbot, window, (Line((10., 0.), (30., 0.)),))
    send_command(qtbot, sketch, 'RO')
    click(qtbot, sketch, (20., 0.))
    send_command(qtbot, sketch, '')                                          # Enter in the command line
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '90')
    assert sketch.entities[0].start == approx((0., 10.)) and sketch.entities[0].end == approx((0., 30.))
    sketch.undo()
    send_command(qtbot, sketch, 'DÖNDÜR')
    click(qtbot, sketch, (20., 0.))
    send_command(qtbot, sketch, '')
    for text in ('0,0', '10,0', '0,5'):                                      # reference then target direction
        send_command(qtbot, sketch, text)
    assert sketch.entities[0].start == approx((0., 10.))
    sketch.undo()
    sketch.selection.select([0])
    sketch.tool_buttons['select'].setChecked(True)
    sketch.selection.select([0])
    send_command(qtbot, sketch, 'SZ')
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, 'F 1,5')                                     # decimal comma factor
    assert ends(sketch.entities[0]) == [15, 0, 45, 0]


def test_mirror_keeps_the_original_and_flips_arcs(window, qtbot):
    arc = Arc((10., 0.), (0., 10.), (0., 0.), 10., 0., 90.)
    sketch = start(qtbot, window, (arc,))
    send_command(qtbot, sketch, 'MI')
    assert sketch.keep_original.isVisibleTo(sketch) and not sketch.copies.isVisibleTo(sketch)
    click(qtbot, sketch, arc.start)
    send_command(qtbot, sketch, '')
    sketch.keep_original.setChecked(True)
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '0,1')
    assert sketch.entities[0] == arc
    flipped = sketch.entities[1]
    assert flipped.sweep == -90. and flipped.start == approx((-10., 0.)) and flipped.end == approx((0., 10.))


def test_stretch_moves_only_the_end_points_in_the_window(window, qtbot):
    sketch = start(qtbot, window, SQUARE)
    send_command(qtbot, sketch, 'SS')
    assert not sketch.gathering()
    for text in ('30,-5', '50,45', '40,0', '@15,0'):
        send_command(qtbot, sketch, text)
    assert ends(sketch.entities[0]) == [0, 0, 55, 0] and ends(sketch.entities[1]) == [55, 0, 55, 40]
    assert sketch.entities[3] == SQUARE[3]


def test_offset_side_through_and_esc(window, qtbot):
    sketch = start(qtbot, window, (Line((0., 0.), (50., 0.)), Circle((100., 0.), 10.)))
    send_command(qtbot, sketch, 'MO')
    assert sketch.offset_distance.isVisibleTo(sketch) and sketch.copies.isVisibleTo(sketch)
    send_command(qtbot, sketch, '3')
    send_command(qtbot, sketch, 'N 2')
    click(qtbot, sketch, (25., 1.))
    assert ends(sketch.entities[2]) == [0, 3, 50, 3] and ends(sketch.entities[3]) == [0, 6, 50, 6]
    click(qtbot, sketch, (100., 9.))                                         # inside the circle: smaller
    assert sketch.entities[4] == Circle((100., 0.), 7.) and sketch.entities[5] == Circle((100., 0.), 4.)
    sketch.method_actions['offset']['through'].trigger()
    sketch.copies.setValue(1)
    click(qtbot, sketch, (10., 0.))
    move(sketch.view, at(sketch.view, (10., -8.)))
    assert sketch.view.readout[1][1].startswith('Öteleme 8')
    qtbot.keyClick(sketch.view, Qt.Key_Escape)
    assert sketch.first_target is None and sketch.active_tool == 'offset'
    click(qtbot, sketch, (10., 0.))
    send_command(qtbot, sketch, '0;-8')
    assert ends(sketch.entities[-1]) == [0, -8, 50, -8]


def test_bevel_divide_revert_and_delete(window, qtbot):
    sketch = start(qtbot, window, (Line((0., 0.), (40., 0.)), Line((0., 0.), (0., 30.))))
    send_command(qtbot, sketch, 'CH')
    assert sketch.bevel_first.isVisibleTo(sketch) and not sketch.radius.isVisibleTo(sketch)
    send_command(qtbot, sketch, '4 6')
    assert (sketch.bevel_first.value(), sketch.bevel_second.value()) == (4., 6.)
    click(qtbot, sketch, (30., 0.))
    click(qtbot, sketch, (0., 20.))
    assert ends(sketch.entities[0]) == [4, 0, 40, 0] and ends(sketch.entities[2]) == [4, 0, 0, 6]

    send_command(qtbot, sketch, 'DI')
    click(qtbot, sketch, (20., 0.))
    assert len(sketch.entities) == 4 and sketch.entities[0].end == approx((20., 0.), abs=.5)
    sketch.undo()
    assert len(sketch.entities) == 3

    send_command(qtbot, sketch, 'SEÇ')
    sketch.selection.select([0])
    send_command(qtbot, sketch, 'MD')
    assert ends(sketch.entities[0]) == [40, 0, 4, 0]
    send_command(qtbot, sketch, 'ER')
    assert len(sketch.entities) == 2
    send_command(qtbot, sketch, 'IS')
    assert sketch.selection.indices == {0, 1}
    send_command(qtbot, sketch, 'SA')
    assert sketch.selection.indices == {0, 1}
    sketch.selection.select([1])
    send_command(qtbot, sketch, 'IS')
    assert sketch.selection.indices == {0}
    sketch.selection.select([])
    sketch.command_input.setText('ER')
    qtbot.keyClick(sketch.command_input, Qt.Key_Return)
    assert 'Seç aracıyla' in sketch.note.text()


def test_escape_steps_back_through_points_then_entities_then_the_tool(window, qtbot):
    sketch = start(qtbot, window, SQUARE)
    send_command(qtbot, sketch, 'MV')
    click(qtbot, sketch, (20., 0.))
    send_command(qtbot, sketch, '')
    send_command(qtbot, sketch, '0,0')
    assert sketch.pending
    for expected in ('points', 'entities', 'tool'):
        sketch.view.setFocus()
        qtbot.keyClick(sketch.view, Qt.Key_Escape)
        if expected == 'points':
            assert not sketch.pending and sketch.modify_indices == {0}
        elif expected == 'entities':
            assert not sketch.modify_indices and sketch.active_tool == 'transform'
        else:
            assert sketch.active_tool == 'select'
    assert sketch.entities == list(SQUARE)


def test_polygon_tool_by_command_line_with_typed_sides(window, qtbot):
    from modules.nesting.sketch import distance
    sketch = start(qtbot, window, ())
    send_command(qtbot, sketch, 'PP')
    assert sketch.sides.isVisibleTo(sketch) and sketch.method == 'center_corner'
    send_command(qtbot, sketch, '8')
    assert sketch.sides.value() == 8
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '20,0')
    assert len(sketch.entities) == 8 and sketch.entities[-1].end == sketch.entities[0].start
    send_command(qtbot, sketch, 'P2')
    send_command(qtbot, sketch, '50,0')
    send_command(qtbot, sketch, '60,0')
    assert len(sketch.entities) == 16 and all(distance(e.start, e.end) == approx(10) for e in sketch.entities[8:])


def test_line_methods_from_the_command_line(window, qtbot):
    sketch = start(qtbot, window, (Line((0., 0.), (60., 0.)), Circle((100., 0.), 10.)))
    send_command(qtbot, sketch, 'LH')
    send_command(qtbot, sketch, '0,20')
    send_command(qtbot, sketch, '25')                                         # typed length
    assert ends(sketch.entities[-1]) == [0, 20, 25, 20]
    send_command(qtbot, sketch, 'ALINE')
    assert sketch.line_angle.isVisibleTo(sketch)
    send_command(qtbot, sketch, '90')                                         # angle before the first point
    send_command(qtbot, sketch, '70,0')
    send_command(qtbot, sketch, '15')
    assert ends(sketch.entities[-1]) == [70, 0, 70, 15]
    send_command(qtbot, sketch, 'LO')
    click(qtbot, sketch, (30., 0.))
    send_command(qtbot, sketch, '20,-12')
    assert ends(sketch.entities[-1]) == [20, -12, 20, 0]
    send_command(qtbot, sketch, 'LT')
    send_command(qtbot, sketch, '100,30')
    click(qtbot, sketch, (108., 6.))
    tangent = sketch.entities[-1]
    assert tangent.start == (100., 30.) and tangent.end[0] > 100.
    assert ((tangent.end[0]-100.)**2 + tangent.end[1]**2) == approx(100.)    # touches the circle
    sketch.commit([*sketch.entities, Circle((140., 0.), 10.)])
    send_command(qtbot, sketch, 'LC')                                          # tangent to two circles
    click(qtbot, sketch, (100., 10.))
    click(qtbot, sketch, (140., 10.))
    assert ends(sketch.entities[-1]) == [100, 10, 140, 10]
    send_command(qtbot, sketch, 'L')
    assert sketch.method == 'chain'


def test_fillet_trim_box_keeps_the_lines_when_off(window, qtbot):
    corner = (Line((0., 0.), (40., 0.)), Line((0., 0.), (0., 30.)))
    sketch = start(qtbot, window, corner)
    send_command(qtbot, sketch, 'FI')
    assert sketch.bevel_trim.isVisibleTo(sketch) and sketch.radius.isVisibleTo(sketch)
    send_command(qtbot, sketch, 'R 5')
    sketch.bevel_trim.setChecked(False)
    click(qtbot, sketch, (30., 0.))
    click(qtbot, sketch, (0., 20.))
    assert sketch.entities[:2] == list(corner) and isinstance(sketch.entities[2], Arc)
    assert sketch.entities[2].radius == approx(5.)
    sketch.undo()
    sketch.bevel_trim.setChecked(True)
    click(qtbot, sketch, (30., 0.))
    click(qtbot, sketch, (0., 20.))
    assert sketch.entities[0].start == approx((5., 0.)) and sketch.entities[1].start == approx((0., 5.))


def test_move_rotate_moves_then_turns_about_the_target(window, qtbot):
    sketch = start(qtbot, window, SQUARE)
    sketch.selection.select(range(4))
    send_command(qtbot, sketch, 'MR')
    assert sketch.line_angle.isVisibleTo(sketch) and sketch.copies.isVisibleTo(sketch)
    send_command(qtbot, sketch, 'A 90')
    assert sketch.line_angle.value() == 90.
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '100,0')
    assert len(sketch.entities) == 4
    assert [*sketch.entities[0].start, *sketch.entities[0].end] == approx([100, 0, 100, 40])
    assert [*sketch.entities[1].end] == approx([60, 40])


def test_tangent_arc_from_a_line_end(window, qtbot):
    sketch = start(qtbot, window, (Line((0., 0.), (40., 0.)),))
    send_command(qtbot, sketch, 'AT')
    assert sketch.method == 'tangential'
    click(qtbot, sketch, (38., 0.))
    move(sketch.view, at(sketch.view, (60., 20.)))
    assert not sketch.view.preview.path().isEmpty()
    send_command(qtbot, sketch, '60,20')
    curve = sketch.entities[-1]
    assert isinstance(curve, Arc) and curve.start == (40., 0.) and curve.center == approx((40., 20.))
    assert curve.radius == approx(20.) and curve.sweep == approx(90.)



def test_relative_zero_can_be_set_and_locked(window, qtbot):
    sketch = start(qtbot, window, ())
    send_command(qtbot, sketch, 'RZ 100,50')
    assert sketch.last_point == (100., 50.) and sketch.view.relative_zero == ((100., 50.), False)
    send_command(qtbot, sketch, 'L')
    send_command(qtbot, sketch, '@10,0')
    send_command(qtbot, sketch, '@0,10')                          # follows the last point while unlocked
    assert ends(sketch.entities[-1]) == [110, 50, 110, 60]
    send_command(qtbot, sketch, '')
    send_command(qtbot, sketch, 'RZ 0,0')
    send_command(qtbot, sketch, 'RZL')
    assert sketch.relative_locked and 'kilitlendi' in sketch.note.text()
    send_command(qtbot, sketch, '@10,10')
    send_command(qtbot, sketch, '@20,10')                         # still measured from the locked zero
    assert ends(sketch.entities[-1]) == [10, 10, 20, 10]
    assert sketch.view.relative_zero == ((0., 0.), True)
    send_command(qtbot, sketch, 'RZL')
    assert not sketch.relative_locked


def test_rotate_two_from_the_command_line(window, qtbot):
    sketch = start(qtbot, window, (Line((10., 0.), (20., 0.)),))
    sketch.selection.select([0])
    send_command(qtbot, sketch, 'R2')
    assert sketch.line_angle.isVisibleTo(sketch) and sketch.second_angle.isVisibleTo(sketch)
    send_command(qtbot, sketch, '90 -90')
    assert (sketch.line_angle.value(), sketch.second_angle.value()) == (90., -90.)
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '10,0')
    assert [*sketch.entities[0].start, *sketch.entities[0].end] == approx([0, 10, 10, 10])


def test_polyline_mixes_lines_and_tangent_arcs_into_a_closed_slot(window, qtbot):
    sketch = start(qtbot, window, ())
    send_command(qtbot, sketch, 'PL')
    assert sketch.method == 'polyline' and sketch.polyline_arc.isVisibleTo(sketch)
    sketch.polyline_arc.setChecked(True)
    send_command(qtbot, sketch, '0,0')
    sketch.command_input.setText('10,10')                     # the first piece cannot be an arc
    qtbot.keyClick(sketch.command_input, Qt.Key_Return)
    assert 'İlk parça çizgi' in sketch.note.text() and not sketch.entities
    sketch.command_input.clear()
    sketch.polyline_arc.setChecked(False)
    send_command(qtbot, sketch, '40,0')
    sketch.polyline_arc.setChecked(True)
    send_command(qtbot, sketch, '40,20')                       # half circle R10 to the left
    sketch.polyline_arc.setChecked(False)
    send_command(qtbot, sketch, '0,20')
    sketch.polyline_arc.setChecked(True)
    send_command(qtbot, sketch, '0,0')                         # back to the start closes the slot
    bottom, right, top, left = sketch.entities
    assert isinstance(right, Arc) and right.center == approx((40., 10.)) and right.sweep == approx(180.)
    assert isinstance(left, Arc) and left.center == approx((0., 10.)) and left.end == (0., 0.)
    assert not sketch.pending
    from modules.nesting.sketch import drawn_part
    from math import pi
    assert drawn_part(sketch.entities, 'Kanal', 'S235JR', 2., 1).polygon.area == approx(800+pi*100, rel=2e-3)


def test_relative_angle_line_by_mouse(window, qtbot):
    sketch = start(qtbot, window, (Line((0., 0.), (60., 0.)),))
    send_command(qtbot, sketch, 'LR')
    assert sketch.line_angle.isVisibleTo(sketch) and sketch.line_length.isVisibleTo(sketch)
    sketch.line_angle.setValue(60.)
    sketch.line_length.setValue(20.)
    click(qtbot, sketch, (30., 0.))
    send_command(qtbot, sketch, '20,5')                           # the foot of this point is (20, 0)
    edge = sketch.entities[-1]
    assert edge.start == approx((20., 0.)) and edge.end == approx((30., 20*3**.5/2))



def test_bisector_number_divides_the_angle_into_equal_parts(window, qtbot):
    from math import atan2, degrees
    from modules.nesting.sketch_construction import bisector_lines
    lines = bisector_lines(Line((0, 0), (10, 0)), (5, 0), Line((0, 0), (0, 10)), (0, 5), 10, 2)
    assert [round(degrees(atan2(line.end[1], line.end[0])), 9) for line in lines] == [30, 60]
    clockwise = bisector_lines(Line((0, 0), (0, 10)), (0, 5), Line((0, 0), (10, 0)), (5, 0), 10, 3)
    assert [round(degrees(atan2(line.end[1], line.end[0])), 9) for line in clockwise] == [67.5, 45, 22.5]
    corner = (Line((0., 0.), (60., 0.)), Line((0., 0.), (0., 60.)))
    sketch = start(qtbot, window, corner)
    send_command(qtbot, sketch, 'BI')
    assert sketch.bisector_count.isVisibleTo(sketch) and sketch.line_length.isVisibleTo(sketch)
    sketch.bisector_count.setValue(2)
    send_command(qtbot, sketch, '20')                             # typed length
    click(qtbot, sketch, (30., 0.))
    click(qtbot, sketch, (0., 30.))
    added = sketch.entities[2:]
    assert len(added) == 2 and all(line.start == approx((0., 0.)) for line in added)
    assert added[0].end == approx((20*3**.5/2, 10.)) and added[1].end == approx((10., 20*3**.5/2))
    sketch.undo()
    assert sketch.entities == list(corner)
    sketch.bisector_count.setValue(1)


def test_select_intersected_entities_and_deselect_all(window, qtbot):
    from modules.nesting.sketch_modify import crossed_by
    shapes = (*SQUARE, Circle((20., 20.), 5.), Line((60., 0.), (60., 40.)))
    assert crossed_by(shapes, (-5., 20.), (30., 20.)) == {3, 4}           # left edge and the circle
    assert crossed_by(shapes, (-5., 20.), (100., 20.)) == {1, 3, 4, 5}
    with pytest.raises(ValueError, match='iki farklı'):
        crossed_by(shapes, (1., 1.), (1., 1.))
    sketch = start(qtbot, window, shapes)
    send_command(qtbot, sketch, 'KESİŞENSEÇ')                                    # typed points
    assert sketch.active_tool == 'select' and 'ilk noktasını' in sketch.note.text()
    send_command(qtbot, sketch, '-5,20')
    assert 'ikinci noktasını' in sketch.note.text()
    send_command(qtbot, sketch, '30,20')
    assert sketch.selection.indices == {3, 4} and sketch.crossing_points is None
    send_command(qtbot, sketch, 'KESİŞENSEÇ')                                    # mouse; adds to the selection
    click(qtbot, sketch, (50., 30.))
    click(qtbot, sketch, (70., 30.))
    assert sketch.selection.indices == {3, 4, 5}
    send_command(qtbot, sketch, 'TN')
    assert not sketch.selection.indices
    send_command(qtbot, sketch, 'KESİŞENSEÇ')
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, 'ESC')
    assert sketch.crossing_points is None and sketch.entities == list(shapes)
