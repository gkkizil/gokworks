"""Move/copy, rotate, scale, mirror, offset, bevel, divide and stretch without Qt (LibreCAD 2.2.1 options)."""
from math import hypot

import pytest

from modules.nesting.sketch import Circle, Line, arc_through
from modules.nesting.sketch_transform import (arc_between, bevel, divide, mirror_copy, move_copy, offset,
                                              rotate_copy, same_shape, scale_copy, stretch)

approx = pytest.approx


def pts(entity):
    return approx([*entity.start, *entity.end], abs=1e-9)


SQUARE = [Line((0, 0), (10, 0)), Line((10, 0), (10, 10)), Line((10, 10), (0, 10)), Line((0, 10), (0, 0))]


def test_move_replaces_in_place_and_copies_step_by_the_offset():
    moved, made = move_copy(SQUARE, [0, 1, 2, 3], (5, 0))
    assert made == [0, 1, 2, 3] and pts(moved[0]) == [5, 0, 15, 0] and len(moved) == 4
    assert moved[0].end == moved[1].start                       # contour stays closed
    copied, made = move_copy([Circle((0, 0), 2)], [0], (10, 0), number=3, keep=True)
    assert [c.center for c in copied] == [(0, 0), (10, 0), (20, 0), (30, 0)] and made == [1, 2, 3]
    replaced, made = move_copy([Circle((0, 0), 2)], [0], (10, 0), number=2)
    assert [c.center for c in replaced] == [(10, 0), (20, 0)] and made == [0, 1]
    with pytest.raises(ValueError, match='seçin'):
        move_copy(SQUARE, [], (1, 0))
    with pytest.raises(ValueError, match='Kopya'):
        move_copy(SQUARE, [0], (1, 0), number=0)
    with pytest.raises(ValueError, match='hedef'):
        move_copy(SQUARE, [0], (0, 0))


def test_rotate_scale_and_mirror_keep_arcs_exact():
    arc = arc_through((5, 0), (0, 5), (-5, 0))                  # upper half, CCW
    turned, _ = rotate_copy([arc], [0], (0, 0), 90)
    assert turned[0].start == approx((0, 5)) and turned[0].end == approx((0, -5)) and turned[0].sweep == 180
    polar, made = rotate_copy([Line((10, 0), (12, 0))], [0], (0, 0), 90, number=3, keep=True)
    assert [line.start for line in polar] == [(10, 0), approx((0, 10)), approx((-10, 0)), approx((0, -10))]
    bigger, _ = scale_copy([arc, Circle((10, 0), 1)], [0, 1], (0, 0), 2)
    assert bigger[0].radius == 10 and bigger[0].start == approx((10, 0)) and bigger[1] == Circle((20, 0), 2)
    with pytest.raises(ValueError, match='Ölçek'):
        scale_copy([arc], [0], (0, 0), -1)
    flipped, _ = mirror_copy([arc], [0], (0, 0), (1, 0))       # x axis: lower half, clockwise
    assert flipped[0].sweep == -180 and flipped[0].start == approx((5, 0)) and flipped[0].end == approx((-5, 0))
    assert flipped[0].center == approx((0, 0)) and min(y for y in (flipped[0].start[1], -5)) == -5
    kept, made = mirror_copy(SQUARE, [1], (20, 0), (20, 1), keep=True)
    assert len(kept) == 5 and made == [4] and pts(kept[4]) == [30, 0, 30, 10]


def test_offset_follows_the_clicked_side_and_copy_count():
    lines, made = offset([Line((0, 0), (10, 0))], 0, 2, (5, 7), number=2)
    assert made == [1, 2] and pts(lines[1]) == [0, 2, 10, 2] and pts(lines[2]) == [0, 4, 10, 4]
    below, _ = offset([Line((0, 0), (10, 0))], 0, 2, (5, -1))
    assert pts(below[1]) == [0, -2, 10, -2]
    rings, _ = offset([Circle((0, 0), 10)], 0, 3, (1, 0), number=2)
    assert [ring.radius for ring in rings[1:]] == [7, 4]
    arc = arc_through((5, 0), (0, 5), (-5, 0))
    outer, _ = offset([arc], 0, 1, (0, 9))
    assert outer[1].radius == 6 and outer[1].sweep == arc.sweep and outer[1].start == approx((6, 0))
    with pytest.raises(ValueError, match='en fazla'):
        offset([Circle((0, 0), 10)], 0, 6, (1, 0), number=2)
    with pytest.raises(ValueError, match='tarafı'):
        offset([Line((0, 0), (10, 0))], 0, 1, (20, 0))


def test_bevel_with_two_lengths_trim_and_no_trim():
    corner = [Line((0, 0), (20, 0)), Line((0, 0), (0, 30))]
    cut = bevel(corner, 0, (15, 0), 1, (0, 25), 4, 6)
    assert pts(cut[0]) == [4, 0, 20, 0] and pts(cut[1]) == [0, 6, 0, 30] and pts(cut[2]) == [4, 0, 0, 6]
    kept = bevel(corner, 0, (15, 0), 1, (0, 25), 4, 6, trim=False)
    assert kept[:2] == corner and pts(kept[2]) == [4, 0, 0, 6]
    crossing = [Line((-10, 0), (10, 0)), Line((0, -10), (0, 10))]  # picks choose the quadrant
    cut = bevel(crossing, 0, (-8, 0), 1, (0, 8), 2, 2)
    assert pts(cut[0]) == [-10, 0, -2, 0] and pts(cut[1]) == [0, 2, 0, 10]
    with pytest.raises(ValueError, match='sığmıyor'):
        bevel(corner, 0, (15, 0), 1, (0, 25), 25, 2)
    with pytest.raises(ValueError, match='Paralel'):
        bevel([Line((0, 0), (1, 0)), Line((0, 1), (1, 1))], 0, (0, 0), 1, (0, 1), 1, 1)


def test_divide_lines_and_arcs_and_refuse_circles_and_ends():
    parts = divide(SQUARE, 0, (4, 0.3))
    assert len(parts) == 5 and pts(parts[0]) == [0, 0, 4, 0] and pts(parts[1]) == [4, 0, 10, 0]
    arc = arc_through((5, 0), (0, 5), (-5, 0))
    first, second = divide([arc], 0, (0, 9))
    assert first.sweep == approx(90) and second.sweep == approx(90) and first.end == approx(second.start)
    with pytest.raises(ValueError, match='Daire'):
        divide([Circle((0, 0), 1)], 0, (1, 0))
    with pytest.raises(ValueError, match='uçları arasında'):
        divide(SQUARE, 0, (0, 0))


def test_stretch_moves_end_points_inside_the_window():
    wider = stretch(SQUARE, (8, -1), (12, 11), (5, 0))
    assert pts(wider[0]) == [0, 0, 15, 0] and pts(wider[1]) == [15, 0, 15, 10] and pts(wider[2]) == [15, 10, 0, 10]
    assert wider[3] == SQUARE[3]
    arc = arc_through((5, 0), (0, 5), (-5, 0))
    pulled = stretch([arc], (4, -1), (6, 1), (2, 0))[0]
    assert pulled.start == approx((7, 0)) and pulled.end == approx((-5, 0)) and pulled.sweep == approx(180)
    assert same_shape(arc_between((5, 0), (-5, 0), 180), arc)
    with pytest.raises(ValueError, match='uç yok'):
        stretch(SQUARE, (50, 50), (60, 60), (1, 0))


def test_regular_polygons_from_center_corner_side_and_two_corners():
    from math import cos, pi
    from modules.nesting.sketch import distance
    from modules.nesting.sketch_construction import polygon
    hexagon = polygon('center_corner', [(0, 0), (10, 0)], 6)
    assert len(hexagon) == 6 and hexagon[0].start == (10, 0) and hexagon[-1].end == hexagon[0].start
    assert all(distance(e.start, e.end) == approx(10) for e in hexagon)
    square = polygon('center_side', [(0, 0), (5, 0)], 4)
    assert sorted(round(c, 9) for e in square for c in e.start) == [-5, -5, -5, -5, 5, 5, 5, 5]
    triangle = polygon('two_corners', [(0, 0), (10, 0)], 3)
    assert triangle[0].start == (0, 0) and triangle[0].end == (10, 0)
    assert triangle[1].end == approx((5, 10*cos(pi/6)))             # apex left of the first edge (CCW)
    with pytest.raises(ValueError, match='Kenar sayısı'):
        polygon('center_corner', [(0, 0), (1, 0)], 2)


def test_line_methods_angle_orthogonal_bisector_and_tangent():
    from math import sqrt
    from modules.nesting.sketch_construction import (angled_line, bisector_line, orthogonal_line,
                                                     tangent_from_point)
    assert pts(angled_line((0, 0), (10, 3), 0)) == [0, 0, 10, 0]
    assert pts(angled_line((0, 0), (5, 5), 90)) == [0, 0, 0, 5]
    slanted = angled_line((0, 0), (10, 10), 45)
    assert slanted.end == approx((10, 10))
    assert pts(orthogonal_line(Line((0, 0), (10, 0)), (4, 7))) == [4, 7, 4, 0]
    assert pts(orthogonal_line(Line((0, 0), (10, 0)), (15, 3))) == [15, 3, 15, 0]   # beyond the end
    with pytest.raises(ValueError, match='üzerinde'):
        orthogonal_line(Line((0, 0), (10, 0)), (4, 0))
    half = bisector_line(Line((0, 0), (10, 0)), (5, 0), Line((0, 0), (0, 10)), (0, 5), sqrt(2))
    assert pts(half) == [0, 0, 1, 1]
    touch = tangent_from_point((10, 0), Circle((0, 0), 5), (2, 5))
    assert touch.start == (10, 0) and touch.end == approx((2.5, 5*sqrt(3)/2))
    with pytest.raises(ValueError, match='dışında'):
        tangent_from_point((1, 0), Circle((0, 0), 5), (0, 5))


def test_tangent_line_between_two_circles_follows_the_picks():
    from modules.nesting.sketch_construction import tangent_between
    left, right = Circle((0., 0.), 10.), Circle((50., 0.), 10.)
    top = tangent_between(left, (0., 12.), right, (50., 12.))
    assert [*top.start, *top.end] == approx([0, 10, 50, 10])
    bottom = tangent_between(left, (0., -12.), right, (50., -12.))
    assert [*bottom.start, *bottom.end] == approx([0, -10, 50, -10])
    crossing = tangent_between(left, (5., 9.), right, (45., -9.))       # inner tangent
    assert crossing.start[1] > 0 > crossing.end[1]
    assert abs(crossing.start[0]-25)+abs(crossing.end[0]-25) > 0 and crossing.start[0] < 25 < crossing.end[0]
    small = tangent_between(Circle((0., 0.), 10.), (0., 11.), Circle((30., 0.), 5.), (30., 6.))
    sx, sy = small.start
    assert hypot(sx, sy) == approx(10.) and hypot(small.end[0]-30, small.end[1]) == approx(5.)
    with pytest.raises(ValueError, match='Eş merkezli'):
        tangent_between(left, (0., 10.), Circle((0., 0.), 4.), (0., 4.))
    with pytest.raises(ValueError, match='ortak teğet'):
        tangent_between(left, (0., 10.), Circle((1., 0.), 4.), (1., 4.))


def test_move_rotate_copies_follow_librecad():
    from modules.nesting.sketch_transform import move_rotate_copy
    edge = [Line((0., 0.), (10., 0.))]
    result, made = move_rotate_copy(edge, [0], (0., 0.), (20., 0.), 90., number=2, keep=True)
    assert made == [1, 2]
    assert [*result[1].start, *result[1].end] == approx([20, 0, 20, 10])
    assert [*result[2].start, *result[2].end] == approx([40, 0, 30, 0])     # 2·Δ and 2·90° about (40, 0)
    with pytest.raises(ValueError, match='Taşıma veya döndürme'):
        move_rotate_copy(edge, [0], (0., 0.), (0., 0.), 0.)


def test_tangent_arc_continues_from_the_picked_end():
    from modules.nesting.sketch_construction import tangent_arc
    edge = Line((0., 0.), (10., 0.))
    left_turn = tangent_arc(edge, (9., 0.), (20., 10.))                  # quarter turn to the left
    assert left_turn.start == (10., 0.) and left_turn.center == approx((10., 10.))
    assert left_turn.radius == approx(10.) and left_turn.sweep == approx(90.)
    right_turn = tangent_arc(edge, (9., 0.), (20., -10.))
    assert right_turn.center == approx((10., -10.)) and right_turn.sweep == approx(-90.)
    back = tangent_arc(edge, (1., 0.), (0., 20.))                        # from the start end, leaving towards −X
    assert back.start == (0., 0.) and back.center == approx((0., 10.)) and back.sweep == approx(-180.)
    onward = tangent_arc(left_turn, (20., 9.), (10., 20.))               # continues the quarter arc
    assert onward.center == approx((10., 10.)) and onward.sweep == approx(90.)
    with pytest.raises(ValueError, match='teğet doğrultusunda'):
        tangent_arc(edge, (9., 0.), (30., 0.))
    with pytest.raises(ValueError, match='ucundan'):
        tangent_arc(Circle((0., 0.), 5.), (5., 0.), (9., 9.))


def test_rotate_two_turns_about_both_centres():
    from modules.nesting.sketch_transform import rotate_two_copy
    edge = [Line((10., 0.), (20., 0.))]
    result, _made = rotate_two_copy(edge, [0], (0., 0.), (10., 0.), 90., 0.)
    assert [*result[0].start, *result[0].end] == approx([0, 10, 0, 20])
    # 90° about the origin carries the second centre to (0, 10); −90° about it brings the edge back level.
    result, _made = rotate_two_copy(edge, [0], (0., 0.), (10., 0.), 90., -90.)
    assert [*result[0].start, *result[0].end] == approx([0, 10, 10, 10])
    with pytest.raises(ValueError, match='en az biri'):
        rotate_two_copy(edge, [0], (0., 0.), (10., 0.), 0., 360.)


def test_relative_angle_line_starts_on_the_base_line():
    from modules.nesting.sketch_construction import relative_line
    slope = Line((0., 0.), (10., 10.))
    edge = relative_line(slope, (6., 4.), 90., 10.)                    # perpendicular, to the left
    assert edge.start == approx((5., 5.)) and edge.end == approx((5-50**.5, 5+50**.5))
    with pytest.raises(ValueError, match='uzunluğu'):
        relative_line(slope, (6., 4.), 30., 0.)
