"""LibreCAD 2.2.1 circle methods cc, td, tr, t3 and cba (geometry without Qt, then the drawing tab)."""

import pytest
from pytest import approx

from modules.nesting.sketch import Arc, Circle, Line, arc_through, distance
from modules.nesting.sketch_construction import circle_by_arc, circle_two_points_radius, tangent_circle_through
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import click, start


def test_two_points_and_radius_picks_the_clicked_side():
    assert circle_two_points_radius((0, 0), (10, 0), (5, 10), 13).center == approx((5, 12))
    assert circle_two_points_radius((0, 0), (10, 0), (5, -1), 13).center == approx((5, -12))
    with pytest.raises(ValueError, match='en az 5'):
        circle_two_points_radius((0, 0), (10, 0), (5, 1), 4)


def test_three_lines_give_the_in_and_ex_circles_nearest_the_picks():
    sides = [Line((0, 0), (4, 0)), Line((4, 0), (0, 3)), Line((0, 3), (0, 0))]
    inner = tangent_circle_through(sides, [(2, 0), (2, 1.5), (0, 1.5)])
    assert inner.center == approx((1, 1)) and inner.radius == approx(1)
    outer = tangent_circle_through(sides, [(6, 0), (2, 1.5), (0, -2)])   # the excircle beyond the hypotenuse side
    assert all(distance(outer.center, side.start) > 1 for side in sides) and outer.radius > 1


def test_three_circles_and_mixed_tangents():
    ring = [Circle((0, 0), 1), Circle((6, 0), 1), Circle((3, 5), 1)]
    middle = tangent_circle_through(ring, [(1, 0), (5, 0), (3, 4)])
    for circle in ring:
        assert distance(middle.center, circle.center) == approx(middle.radius+1)
    mixed = tangent_circle_through([Line((-10, 0), (10, 0)), Circle((0, 5), 1)], [(0, 0), (0, 4)], [(3, 3)])
    assert mixed.center[1] == approx(mixed.radius)
    assert distance(mixed.center, (0, 5)) == approx(abs(mixed.radius-1)) or \
        distance(mixed.center, (0, 5)) == approx(mixed.radius+1)
    assert distance(mixed.center, (3, 3)) == approx(mixed.radius)


def test_tangent_and_two_points():
    circle = tangent_circle_through([Line((0, 0), (10, 0))], [(5, 0)], [(0, 4), (4, 4)])
    assert circle.center == approx((2, 2.5)) and circle.radius == approx(2.5)
    with pytest.raises(ValueError, match='bulunamadı'):
        tangent_circle_through([Line((0, 0), (10, 0))], [(5, 0)], [(0, 4), (0, -4)])   # points on both sides


def test_circle_by_arc():
    arc = arc_through((10, 0), (0, 10), (-10, 0))
    assert circle_by_arc(arc) == Circle(approx((0, 0)), approx(10))
    with pytest.raises(ValueError):
        circle_by_arc(Line((0, 0), (1, 0)))


def triangle():
    return [Line((0, 0), (40, 0)), Line((40, 0), (0, 30)), Line((0, 30), (0, 0))]


def test_t3_by_mouse_and_command_line_match_and_escape_cancels(window, qtbot):
    sketch = start(qtbot, window, triangle())
    send_command(qtbot, sketch, 't3')
    assert not sketch.radius.isVisible()                  # only the steps' own options are shown
    click(qtbot, sketch, (20, 0))
    click(qtbot, sketch, (20, 15))
    qtbot.keyClick(sketch.view.viewport(), __import__('PySide6.QtCore').QtCore.Qt.Key_Escape)
    assert not sketch.circle_picks and len(sketch.entities) == 3
    for point in ((20, 0), (20, 15), (0, 15)):
        click(qtbot, sketch, point)
    mouse = sketch.entities[-1]
    assert isinstance(mouse, Circle) and mouse.center == approx((10, 10), abs=1e-6) and mouse.radius == approx(10)
    sketch.undo()
    assert len(sketch.entities) == 3
    for text in ('20,0', '20,15', '0,15'):
        send_command(qtbot, sketch, text)
    assert sketch.entities[-1] == mouse


def test_cc_td_and_cba_from_the_command_line(window, qtbot):
    sketch = start(qtbot, window, [*triangle(), arc_through((60, 0), (70, 10), (80, 0))])
    sketch.radius.setValue(25)
    for text in ('cc', '0,40', '30,40', '15,0'):
        send_command(qtbot, sketch, text)
    assert sketch.entities[-1].center == approx((15, 20)) and sketch.entities[-1].radius == approx(25)
    for text in ('td', '20,0', '10,10', '20,10'):
        send_command(qtbot, sketch, text)
    touching = sketch.entities[-1]
    assert touching.center[1] == approx(touching.radius) and distance(touching.center, (10, 10)) == approx(touching.radius)
    for text in ('cba', '70,10'):
        send_command(qtbot, sketch, text)
    assert isinstance(sketch.entities[3], Circle) and sketch.entities[3].center == approx((70, 0))
    assert not any(isinstance(entity, Arc) for entity in sketch.entities)
