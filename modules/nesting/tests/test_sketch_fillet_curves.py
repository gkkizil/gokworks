"""LibreCAD fillet between a line and an arc/circle and between two arcs (geometry, then the drawing tab)."""

import pytest
from pytest import approx

from modules.nesting.sketch import Arc, Circle, Line, arc_through, distance
from modules.nesting.sketch_construction import fillet_pair
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import click, start


def tangent_to(curve, entity):
    if isinstance(entity, Line):
        dx, dy = entity.end[0]-entity.start[0], entity.end[1]-entity.start[1]
        gap = abs(dx*(curve.center[1]-entity.start[1])-dy*(curve.center[0]-entity.start[0]))/(dx*dx+dy*dy)**.5
        return gap == approx(curve.radius)
    gap = distance(curve.center, entity.center)
    return gap == approx(curve.radius+entity.radius) or gap == approx(abs(curve.radius-entity.radius))


def test_line_and_circle_fillet_keeps_the_circle_whole():
    entities = [Line((-50, 18), (50, 18)), Circle((0, 0), 10)]
    result = fillet_pair(entities, 0, (-30, 18), 1, (-7, 7), 5)
    arc = result[-1]
    assert isinstance(arc, Arc) and arc.radius == approx(5)
    assert tangent_to(arc, entities[0]) and tangent_to(arc, entities[1])
    assert result[1] == entities[1]
    assert result[0] == Line((-50, 18), approx((-(15**2-13**2)**.5, 18)))    # clicked side kept, cut at contact
    assert abs(arc.sweep) < 180


def test_line_and_arc_fillet_trims_both():
    arc = arc_through((30, 0), (0, 30), (-30, 0))
    line = Line((-60, 10), (60, 10))
    result = fillet_pair([line, arc], 0, (50, 10), 1, (20, 22), 4)
    fillet = result[-1]
    assert tangent_to(fillet, line) and tangent_to(fillet, arc)
    ends = {tuple(round(v, 6) for v in point) for point in (fillet.start, fillet.end)}
    assert {tuple(round(v, 6) for v in result[0].start), tuple(round(v, 6) for v in result[1].start),
            tuple(round(v, 6) for v in result[1].end), tuple(round(v, 6) for v in result[0].end)} & ends
    untrimmed = fillet_pair([line, arc], 0, (50, 10), 1, (20, 22), 4, trim=False)
    assert untrimmed[:2] == [line, arc]


def test_two_arcs_and_impossible_radius():
    first, second = Circle((0, 0), 10), Circle((25, 0), 10)
    result = fillet_pair([first, second], 0, (8, 6), 1, (17, 6), 4)
    assert tangent_to(result[-1], first) and tangent_to(result[-1], second)
    with pytest.raises(ValueError):
        fillet_pair([Line((0, 0), (10, 0)), Circle((100, 100), 1)], 0, (5, 0), 1, (100, 101), 2)


def test_fillet_line_and_arc_by_mouse_and_command_line(window, qtbot):
    arc = arc_through((30, 0), (0, 30), (-30, 0))
    line = Line((-60, 10), (60, 10))
    sketch = start(qtbot, window, [line, arc])
    sketch.radius.setValue(4)
    send_command(qtbot, sketch, 'f')
    click(qtbot, sketch, (50, 10))
    click(qtbot, sketch, (20, 22.36))
    mouse = sketch.entities[-1]
    assert isinstance(mouse, Arc) and tangent_to(mouse, line)
    expected = fillet_pair([line, arc], 0, (50, 10), 1, (20, 22.36), 4)[-1]
    assert mouse.center == approx(expected.center, abs=.05)
    sketch.undo()
    assert sketch.entities == [line, arc]
