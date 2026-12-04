"""Ellipse and spline (LibreCAD ``ea``/``ei``/``spl``/``stp``) without Qt."""

from math import pi

import ezdxf
import pytest
from pytest import approx

from modules.nesting.dxf_import import read_dxf
from modules.nesting.sketch import (
    Circle, Line, distance, drawn_part, ellipse, nearest_on_entity, save_sketch_dxf, spline_through,
)
from modules.nesting.sketch_info import entity_length
from modules.nesting.sketch_modify import extend, intersections, length, reversed_entity, trim
from modules.nesting.sketch_snap import snap_point
from modules.nesting.sketch_transform import mirrored, rotated, scaled, stretch


def frame(width=200, height=120):
    x, y = width/2, height/2
    corners = [(-x, -y), (x, -y), (x, y), (-x, y)]
    return [Line(a, b) for a, b in zip(corners, corners[1:]+corners[:1])]


def test_ellipse_points_follow_axes():
    curve = ellipse((10, 5), (60, 5), (10, 30))
    assert curve.closed and curve.kind == 'ellipse'
    assert curve.definition[2] == approx((10, 30))
    assert min(p[1] for p in curve.points) == approx(-20, abs=.05)
    assert max(p[0] for p in curve.points) == approx(60)
    # The minor end may be given anywhere on its side: only its distance from the axis counts.
    assert ellipse((10, 5), (60, 5), (35, -20)).definition[2] == approx((10, 30))


def test_ellipse_rejects_degenerate_input():
    with pytest.raises(ValueError, match='ana ekseni'):
        ellipse((0, 0), (0, 0), (0, 5))
    with pytest.raises(ValueError, match='ana eksenin dışında'):
        ellipse((0, 0), (50, 0), (20, 0))
    with pytest.raises(ValueError, match='farklı'):
        ellipse((0, 0), (50, 0), (0, 20), (1., 1.))


def test_elliptic_arc_ends():
    curve = ellipse((0, 0), (50, 0), (0, 20), (0., pi/2))
    assert not curve.closed
    assert curve.start == approx((50, 0)) and curve.end == approx((0, 20))


def test_spline_passes_through_fit_points():
    fit = [(0, 0), (20, 15), (45, -10), (70, 5)]
    curve = spline_through(fit)
    assert curve.start == approx(fit[0]) and curve.end == approx(fit[-1])
    for point in fit[1:-1]:
        assert distance(nearest_on_entity(curve, point), point) < .05
    assert len(spline_through(fit[:2]).definition) == 2           # two points: a straight degree-1 spline
    with pytest.raises(ValueError, match='en az iki'):
        spline_through([(0, 0)])
    with pytest.raises(ValueError, match='en az dört'):
        spline_through(fit[:3], control=True)


def test_transforms_map_the_definition_exactly():
    curve = ellipse((0, 0), (50, 0), (0, 20))
    turned = rotated(curve, (0, 0), 90)
    assert turned.definition[1] == approx((0, 50)) and turned.definition[2] == approx((-20, 0))
    assert scaled(curve, (0, 0), 2).definition[1] == approx((100, 0))
    flipped = mirrored(ellipse((0, 0), (50, 0), (0, 20), (0., pi/2)), (0, 0), (0, 1))
    assert flipped.start == approx((-50, 0)) and flipped.end == approx((0, 20))
    moved = stretch([curve], (-60, -30), (60, 30), (5, 5))[0]
    assert moved.definition[0] == approx((5, 5))


def test_curve_is_a_trim_and_extend_boundary():
    curve = ellipse((0, 0), (50, 0), (0, 20))
    line = Line((-80, 0), (0, 0))
    points = intersections(line, curve)
    assert sorted(points) == [approx((-50, 0)), approx((50, 0))]
    entities = [curve, line]
    trimmed = trim(entities, 0, 1, (-70, 0))                       # the clicked side stays (LibreCAD)
    assert trimmed[1].start == approx((-80, 0)) and trimmed[1].end == approx((-50, 0))
    short = [curve, Line((-30, 0), (0, 0))]
    assert extend(short, 0, 1, (-29, 0))[1].start == approx((-50, 0))
    with pytest.raises(ValueError, match='kırpılamaz'):
        trim([line, curve], 0, 1, (40, 0))


def test_ellipse_arc_limits_its_intersections():
    arc = ellipse((0, 0), (50, 0), (0, 20), (0., pi/2))
    assert intersections(Line((-80, 0), (80, 0)), arc) == [approx((50, 0))]
    assert intersections(Circle((0, 0), 30), ellipse((0, 0), (50, 0), (0, 20)))


def test_length_reverse_and_info():
    circle_like = ellipse((0, 0), (40, 0), (0, 40))
    assert length(circle_like) == approx(2*pi*40, rel=1e-3)
    spline = spline_through([(0, 0), (20, 15), (45, -10), (70, 5)])
    back = reversed_entity(spline)
    assert back.start == approx(spline.end) and back.end == approx(spline.start)
    assert entity_length(circle_like).startswith('Elips Uzunluk 251,')
    assert 'kontrol noktası' in entity_length(spline)


def test_snaps_on_ellipse():
    curve = ellipse((0, 0), (50, 0), (0, 20))
    modes = {'center', 'quadrant', 'intersection'}
    assert snap_point((1, 1), [curve], modes, 5).point == approx((0, 0))
    assert snap_point((-49, 1), [curve], modes, 5).point == approx((-50, 0))
    crossing = snap_point((-40, 11), [curve, Line((-40, -40), (-40, 40))], modes, 5)
    assert crossing.mode == 'intersection' and crossing.point == approx((-40, 12), abs=.05)


def test_holed_part_with_ellipse_and_spline_round_trip(tmp_path):
    hole = ellipse((-40, 0), (-10, 0), (-40, 20))
    rotated_hole = rotated(ellipse((50, 0), (75, 0), (50, 10)), (50, 0), 30)
    slot = [spline_through([(10, -30), (20, -20), (30, -30)]), Line((30, -30), (10, -30))]
    entities = [*frame(), hole, rotated_hole, *slot]
    part = drawn_part(entities, 'P1', 'S235JR', 2, 1)
    path = tmp_path/'curve.dxf'
    save_sketch_dxf(entities, path)
    space = ezdxf.readfile(path).modelspace()
    assert sorted(e.dxftype() for e in space) == ['ELLIPSE', 'ELLIPSE', 'LINE', 'LINE', 'LINE', 'LINE', 'LINE', 'SPLINE']
    again = read_dxf(path, material='S235JR', thickness=2, quantity=1)
    assert len(again) == 1 and len(again[0].polygon.interiors) == 3 == len(part.polygon.interiors)
    expected = 200*120-pi*30*20-pi*25*10
    assert again[0].area < expected and again[0].area == approx(expected, rel=.01)


def test_mirrored_ellipse_arc_writes_the_same_dxf_curve(tmp_path):
    arc = mirrored(ellipse((0, 0), (50, 0), (0, 20), (.3, 2.)), (0, 0), (1, 1))
    path = tmp_path/'arc.dxf'
    save_sketch_dxf([arc], path)
    written = next(iter(ezdxf.readfile(path).modelspace()))
    ends = {tuple(round(v, 6) for v in tuple(point)[:2]) for point in (written.start_point, written.end_point)}
    assert ends == {tuple(round(v, 6) for v in point) for point in (arc.start, arc.end)}


# ---------------------------------------------------------------- drawing tab (Qt)
from PySide6.QtCore import Qt  # noqa: E402

from .test_nesting_gui import window  # noqa: E402,F401
from .test_sketch_drafting import send_command  # noqa: E402
from .test_sketch_trim_ui import click, start  # noqa: E402


def drawn_curves(sketch):
    return [entity for entity in sketch.entities if type(entity).__name__ == 'Curve']


def test_ellipse_by_mouse_and_command_line_match(window, qtbot):
    typed = start(qtbot, window, frame())
    for text in ('ea', '0,0', '50,0', '0,20'):
        send_command(qtbot, typed, text)
    [a] = drawn_curves(typed)                                     # the same page is reused below
    clicked = start(qtbot, window, frame())
    clicked.activate_tool('curve')
    assert clicked.method == 'ellipse_axes'
    for point in ((0, 0), (50, 0), (0, 20)):
        click(qtbot, clicked, point)
    [b] = drawn_curves(clicked)
    assert a.definition == (approx((0, 0)), approx((50, 0)), approx((0, 20)))
    for p, q in zip(a.definition, b.definition):
        assert q == approx(p, abs=.3)


def test_elliptic_arc_and_box_from_the_command_line(window, qtbot):
    sketch = start(qtbot, window, frame())
    for text in ('ae', '0,0', '50,0', '0,20', '60,0', '0,30'):
        send_command(qtbot, sketch, text)
    [arc] = drawn_curves(sketch)
    assert arc.start == approx((50, 0)) and arc.end == approx((0, 20))
    for text in ('eb', '-80,-50', '@40,20'):
        send_command(qtbot, sketch, text)
    box = drawn_curves(sketch)[-1]
    assert box.definition == (approx((-60, -40)), approx((-40, -40)), approx((-60, -30)))


def test_spline_collects_points_until_enter_and_supports_escape_and_undo(window, qtbot):
    sketch = start(qtbot, window, frame())
    before = len(sketch.entities)
    for text in ('sp', '0,0', '20,15'):
        send_command(qtbot, sketch, text)
    qtbot.keyClick(sketch.view.viewport(), Qt.Key_Escape)
    assert not sketch.pending and len(sketch.entities) == before
    for text in ('0,0', '20,15', '45,-10', '70,5', ''):
        send_command(qtbot, sketch, text)
    [spline] = drawn_curves(sketch)
    assert spline.start == approx((0, 0)) and spline.end == approx((70, 5))
    assert sketch.view.scene() is not None
    sketch.undo()
    assert not drawn_curves(sketch)
    sketch.redo()
    assert drawn_curves(sketch)


def test_control_spline_needs_four_points(window, qtbot):
    sketch = start(qtbot, window, frame())
    for text in ('spl', '0,0', '10,20', '30,20'):
        send_command(qtbot, sketch, text)
    sketch.command_input.setText('')
    qtbot.keyClick(sketch.command_input, Qt.Key_Return)
    assert 'dört' in sketch.note.text() and not drawn_curves(sketch)
    for text in ('40,0', ''):
        send_command(qtbot, sketch, text)
    [spline] = drawn_curves(sketch)
    assert spline.start == approx((0, 0)) and spline.end == approx((40, 0))


def test_line_trims_at_a_drawn_ellipse(window, qtbot):
    sketch = start(qtbot, window, [*frame(), ellipse((0, 0), (50, 0), (0, 20)), Line((-80, 0), (0, 0))])
    send_command(qtbot, sketch, 'tm')
    click(qtbot, sketch, (0, -20))
    click(qtbot, sketch, (-70, 0))
    assert sketch.entities[-1].end == approx((-50, 0), abs=1e-6)


def test_separate_x_y_scale_turns_circles_and_arcs_into_ellipses(tmp_path):
    from modules.nesting.sketch import Arc, arc_through
    from modules.nesting.sketch_transform import scale_copy, scaled_xy
    oval = scaled_xy(Circle((10, 0), 5), (0, 0), 2, 1)
    assert oval.kind == 'ellipse' and oval.definition == (approx((20, 0)), approx((30, 0)), approx((20, 5)))
    arc = arc_through((5, 0), (0, 5), (-5, 0))
    half = scaled_xy(arc, (0, 0), 1, 3)
    assert half.start == approx((5, 0)) and half.end == approx((-5, 0))
    assert max(p[1] for p in half.points) == approx(15)
    assert scaled_xy(Line((1, 1), (2, 3)), (0, 0), 2, 3) == Line((2, 3), (4, 9))
    assert isinstance(scale_copy([arc], {0}, (0, 0), 2)[0][0], Arc)            # isotropic stays an arc
    # A turned ellipse scaled along X is no longer on its old axes: the DXF ellipse must still match.
    skew = scaled_xy(rotated(ellipse((0, 0), (40, 0), (0, 10)), (0, 0), 30), (0, 0), 1.5, .5)
    (cx, cy), (mx, my), (nx, ny) = skew.definition
    assert abs((mx-cx)*(nx-cx)+(my-cy)*(ny-cy)) < 1e-6 and distance((cx, cy), (mx, my)) >= distance((cx, cy), (nx, ny))
    path = tmp_path/'skew.dxf'
    save_sketch_dxf([skew], path)
    written = next(iter(ezdxf.readfile(path).modelspace()))
    for vertex in written.vertices([.3, 1.7, 4.]):
        assert distance(nearest_on_entity(skew, tuple(vertex)[:2]), tuple(vertex)[:2]) < .05


def test_scale_with_separate_factors_from_the_command_line(window, qtbot):
    sketch = start(qtbot, window, [Circle((0, 0), 10), Line((-10, -20), (10, -20))])
    for text in ('sa', 'sz'):
        send_command(qtbot, sketch, text)
    for text in ('0,0', 'F 2;0,5'):
        send_command(qtbot, sketch, text)
    oval, line = sketch.entities
    assert oval.kind == 'ellipse' and oval.definition[1] == approx((20, 0)) and oval.definition[2] == approx((0, 5))
    assert line == Line((-20, -10), (20, -10))
    sketch.undo()
    assert sketch.entities[0] == Circle((0, 0), 10)


def test_ellipse_from_foci_center_and_three_points_and_four_points():
    from modules.nesting.sketch_construction import curve_construction
    foci = curve_construction('ellipse_foci', [(-30, 0), (30, 0), (0, 40)])
    assert foci.definition == (approx((0, 0)), approx((50, 0)), approx((0, 40)))
    turned = rotated(ellipse((5, 5), (45, 5), (5, 25)), (5, 5), 30)
    on = [turned.points[k] for k in (3, 30, 61)]
    three = curve_construction('ellipse_center3', [(5, 5), *on])
    for point in turned.points[::12]:
        assert distance(nearest_on_entity(three, point), point) < .02
    axis = ellipse((10, -5), (40, -5), (10, 15))
    four = curve_construction('ellipse_points4', [axis.points[k] for k in (5, 30, 50, 80)])
    center, major, minor = four.definition
    assert center == approx((10, -5)) and distance(center, major) == approx(30) and distance(center, minor) == approx(20)
    assert major[1] == approx(-5)                                   # axes parallel to X / Y
    with pytest.raises(ValueError, match='elips yok'):
        curve_construction('ellipse_center3', [(0, 0), (10, 0), (-10, 0), (0, 0.000001)])


def test_ellipse_foci_from_the_command_line(window, qtbot):
    sketch = start(qtbot, window, frame())
    for text in ('ef', '-30,0', '30,0', '0,40'):
        send_command(qtbot, sketch, text)
    assert drawn_curves(sketch)[0].definition[1] == approx((50, 0))


def test_ellipse_inscribed_in_four_lines_by_mouse(window, qtbot):
    from modules.nesting.sketch_construction import ellipse_inscribed
    sides = [Line((0., 0.), (20., 0.)), Line((20., 0.), (20., 10.)), Line((20., 10.), (0., 10.)), Line((0., 10.), (0., 0.))]
    box = ellipse_inscribed(sides)
    (cx, cy), major, minor = box.definition
    assert (cx, cy) == approx((10, 5)) and abs(major[1]-5) < 1e-9 and abs(major[0]-10) == approx(10)
    assert abs(minor[0]-10) < 1e-9 and abs(minor[1]-5) == approx(5)          # touches the side midpoints
    quad = [Line((0., 0.), (40., 0.)), Line((40., 0.), (30., 20.)), Line((30., 20.), (5., 25.)), Line((5., 25.), (0., 0.))]
    general = ellipse_inscribed(quad)
    shuffled = ellipse_inscribed([quad[2], quad[0], quad[3], quad[1]])  # picking order does not matter
    assert shuffled.definition[0] == approx(general.definition[0]) and all(
        min(((x-u)**2+(y-v)**2)**.5 for u, v in general.points) < .05 for x, y in shuffled.points)
    for side in quad:                         # touches every side, stays on its inner side
        (x1, y1), (x2, y2) = side.start, side.end
        size = ((x2-x1)**2+(y2-y1)**2)**.5
        gaps = [((x2-x1)*(p[1]-y1)-(y2-y1)*(p[0]-x1))/size for p in general.points]
        assert min(gaps) == approx(0, abs=0.02) and min(gaps) > -1e-6

    def meet(a, b, c, d):
        det = (a[0]-b[0])*(c[1]-d[1])-(a[1]-b[1])*(c[0]-d[0])
        u, v = a[0]*b[1]-a[1]*b[0], c[0]*d[1]-c[1]*d[0]
        return ((u*(c[0]-d[0])-(a[0]-b[0])*v)/det, (u*(c[1]-d[1])-(a[1]-b[1])*v)/det)

    corners = [side.start for side in quad]
    cross = meet(corners[0], corners[2], corners[1], corners[3])     # LibreCAD: diagonals' intersection
    (cx, cy), major, minor = general.definition
    axes = [((end[0]-cx), (end[1]-cy)) for end in (major, minor)]
    for k, side in enumerate(quad):
        before, after = quad[k-1], quad[(k+1) % 4]                    # the other pair's vanishing point
        vanish = meet(before.start, before.end, after.start, after.end)
        touch = meet(side.start, side.end, cross, vanish)
        on = sum((((touch[0]-cx)*ax+(touch[1]-cy)*ay)/(ax*ax+ay*ay))**2 for ax, ay in axes)
        assert on == approx(1, abs=1e-9)                              # the tangent point lies on the ellipse
    with pytest.raises(ValueError, match='dışbükey'):
        ellipse_inscribed([Line((0., 0.), (10., 0.)), Line((0., 1.), (10., 1.)), Line((0., 2.), (10., 2.)), Line((0., 3.), (10., 3.))])
    sketch = start(qtbot, window, quad)
    send_command(qtbot, sketch, 'EI')
    assert (sketch.active_tool, sketch.method) == ('curve', 'ellipse_lines')
    for side in quad:
        middle = ((side.start[0]+side.end[0])/2, (side.start[1]+side.end[1])/2)
        click(qtbot, sketch, middle)
    [made] = drawn_curves(sketch)
    assert made.definition[0] == approx(general.definition[0]) and all(
        min(((x-u)**2+(y-v)**2)**.5 for u, v in general.points) < .05 for x, y in made.points)
    sketch.undo()
    assert sketch.entities == quad
    send_command(qtbot, sketch, 'EI')
    click(qtbot, sketch, (20., 0.))
    send_command(qtbot, sketch, 'ESC')
    assert not sketch.circle_picks
