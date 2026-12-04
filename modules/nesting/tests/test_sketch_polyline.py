"""Polyline editing on chains of lines and arcs (LibreCAD pd / pr / pt / pe), without Qt."""

import pytest
from pytest import approx

from modules.nesting.sketch import Arc, Line, distance, drawn_part, fillet, rectangle
from modules.nesting.sketch_polyline import chain, delete_between, delete_node, offset_chain, trim_segments


def square(size=40):
    return rectangle((0, 0), (size, size))


def zigzag():
    points = [(0, 0), (10, 10), (20, 0), (30, 10), (40, 0)]
    return [Line(a, b) for a, b in zip(points, points[1:])]


def test_chain_orders_segments_and_detects_closure():
    walk, closed = chain(square(), 2)
    assert closed and len(walk) == 4
    assert all(walk[k][2] == approx(walk[(k+1) % 4][1]) for k in range(4))
    walk, closed = chain(zigzag(), 2)
    assert not closed and [step[0] for step in walk] == [0, 1, 2, 3]


def test_delete_node_joins_the_neighbours_with_a_straight_segment():
    result = delete_node(zigzag(), (10, 10))
    assert len(result) == 3 and result[-1] == Line((0, 0), (20, 0))
    with pytest.raises(ValueError, match='düğüm'):
        delete_node(zigzag(), (0, 0))                      # an open end has one segment
    assert drawn_part(delete_node(square(), (40, 40)), 'P', 'S235JR', 2, 1).area == approx(800)


def test_delete_between_takes_the_shorter_way_on_a_closed_chain():
    result = delete_between(zigzag(), (10, 10), (30, 10))
    assert len(result) == 3 and result[-1] == Line((10, 10), (30, 10))
    corners = delete_between(square(), (0, 0), (40, 40))
    assert len(corners) == 3 and corners[-1] == Line((0, 0), (40, 40))
    with pytest.raises(ValueError, match='tek doğru'):
        delete_between(zigzag(), (0, 0), (10, 10))


def test_trim_segments_meet_at_their_intersection():
    result = trim_segments(zigzag(), 0, 3)
    assert len(result) == 2
    assert result[0] == Line((0, 0), approx((20, 20))) and result[1].end == approx((40, 0))
    with pytest.raises(ValueError, match='aynı zincir'):
        trim_segments([*zigzag(), Line((100, 0), (110, 0))], 0, 4)


def test_offset_chain_keeps_corners_and_arcs():
    rounded = fillet(square(), (40, 40), 10)
    outside, made = offset_chain(rounded, 0, 5, (20, -10))
    copy = [outside[i] for i in made]
    assert len(copy) == 5
    arc = next(piece for piece in copy if isinstance(piece, Arc))
    assert arc.radius == approx(15) and arc.center == approx((30, 30))
    assert drawn_part(copy, 'P', 'S235JR', 2, 1).area == approx(50*50-15*15*(1-3.141592653589793/4), rel=1e-3)
    inside, made = offset_chain(square(), 1, 5, (20, 20), number=2)
    inner = [inside[i] for i in made]
    assert len(inner) == 8 and min(distance(p, (20, 20)) for line in inner[4:] for p in (line.start,)) == approx(10*2**.5)
    open_copy, made = offset_chain(zigzag(), 0, 2, (10, 20))
    first = open_copy[made[0]]
    assert first.start[1] > 0 and all(isinstance(open_copy[i], Line) for i in made)
    with pytest.raises(ValueError, match='yok eder'):
        offset_chain(rounded, 0, 15, (20, 20))


# ---------------------------------------------------------------- drawing tab (Qt)
from .test_nesting_gui import window  # noqa: E402,F401
from .test_sketch_drafting import send_command  # noqa: E402
from .test_sketch_trim_ui import click, start  # noqa: E402


def test_node_commands_by_mouse_and_command_line(window, qtbot):
    sketch = start(qtbot, window, zigzag())
    send_command(qtbot, sketch, 'pd')
    click(qtbot, sketch, (10.3, 9.8))                     # near the node: the node itself is used
    assert len(sketch.entities) == 3 and sketch.entities[-1] == Line((0, 0), (20, 0))
    sketch.undo()
    for text in ('pr', '10,10', '30,10'):
        send_command(qtbot, sketch, text)
    assert sketch.entities[-1] == Line((10, 10), (30, 10)) and len(sketch.entities) == 3
    sketch.undo()
    send_command(qtbot, sketch, 'pt')
    click(qtbot, sketch, (5, 5))
    click(qtbot, sketch, (35, 5))
    assert len(sketch.entities) == 2 and sketch.entities[0].end == approx((20, 20))


def test_offset_chain_from_the_command_line(window, qtbot):
    sketch = start(qtbot, window, square())
    sketch.offset_distance.setValue(5)
    send_command(qtbot, sketch, 'pe')
    assert sketch.offset_distance.isVisible()
    click(qtbot, sketch, (20, -.3))                       # on the bottom edge, just outside
    assert len(sketch.entities) == 8
    assert drawn_part(sketch.entities[4:], 'P', 'S235JR', 2, 1).area == approx(2500)
    qtbot.keyClick(sketch.view.viewport(), __import__('PySide6.QtCore').QtCore.Qt.Key_Escape)
    sketch.undo()
    assert len(sketch.entities) == 4


def test_join_collinear_lines_and_arcs_of_one_circle():
    from modules.nesting.sketch import Circle, arc_through
    from modules.nesting.sketch_polyline import join
    lines = [Line((0, 0), (10, 0)), Line((10, 0), (25, 0)), Line((20, 0), (30, 0)), Line((0, 5), (10, 5))]
    result, made = join(lines, {0, 1, 2, 3})
    assert Line((0, 0), (30, 0)) in result and Line((0, 5), (10, 5)) in result and len(result) == 2
    halves = [arc_through((10, 0), (0, 10), (-10, 0)), arc_through((-10, 0), (0, -10), (10, 0))]
    whole, _made = join(halves, {0, 1})
    assert whole == [Circle(approx((0, 0)), approx(10))]
    with pytest.raises(ValueError, match='birleşemiyor'):
        join([Line((0, 0), (1, 0)), Line((0, 1), (1, 2))], {0, 1})


def test_join_from_the_command_line(window, qtbot):
    sketch = start(qtbot, window, [Line((0, 0), (10, 0)), Line((10, 0), (30, 0)), Line((30, 0), (30, 20))])
    for text in ('sa', 'jo'):
        send_command(qtbot, sketch, text)
    assert sketch.entities[0] == Line((0, 0), (30, 0)) and len(sketch.entities) == 2
    sketch.undo()
    assert len(sketch.entities) == 3
