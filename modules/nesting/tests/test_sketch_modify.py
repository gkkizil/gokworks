"""Trim / Trim Two / Extend / Lengthen geometry without Qt (LibreCAD 2.2.1 rules)."""
import pytest

from modules.nesting.sketch import Arc, Circle, Line, arc_through
from modules.nesting.sketch_modify import (extend, intersections, length, lengthen, reversed_entity, trim,
                                           trim_two)

approx = pytest.approx


def pts(entity):
    return approx([*entity.start, *entity.end], abs=1e-9)


# ---------------------------------------------------------------- intersections
def test_supports_intersect_as_infinite_lines_and_full_circles():
    assert intersections(Line((0, 0), (1, 0)), Line((5, -1), (5, 1))) == [approx((5, 0))]   # beyond both ends
    assert intersections(Line((0, 0), (10, 0)), Line((0, 1), (10, 1))) == []                # parallel
    tangent = intersections(Line((-5, 2), (5, 2)), Circle((0, 0), 2))
    assert tangent == [approx((0, 2))]                                                       # tangency: one point
    two = sorted(intersections(Circle((0, 0), 5), Circle((8, 0), 5)))
    assert two == [approx((4, -3)), approx((4, 3))]
    assert intersections(Circle((0, 0), 1), Circle((5, 0), 1)) == []                         # apart


# ---------------------------------------------------------------- trim: lines
def test_trim_keeps_the_clicked_piece_of_a_line():
    entities = [Line((0, 0), (10, 0)), Line((4, -5), (4, 5))]
    assert pts(trim(entities, 1, 0, (1, 0))[0]) == [0, 0, 4, 0]       # click left of the limit: left kept
    assert pts(trim(entities, 1, 0, (8, 0))[0]) == [4, 0, 10, 0]      # click right: right kept
    assert trim(entities, 1, 0, (1, 0))[1] == entities[1]               # the limit is unchanged


def test_trim_through_the_limit_extension_lengthens_the_line():
    entities = [Line((0, 0), (10, 0)), Line((15, 1), (15, 3))]        # limit does not reach the line
    assert pts(trim(entities, 1, 0, (8, 0))[0]) == [0, 0, 15, 0]


def test_trim_with_several_intersections_uses_the_one_nearest_the_click():
    entities = [Line((-10, 0), (10, 0)), Circle((0, 0), 5)]
    assert pts(trim(entities, 1, 0, (-7, 0))[0]) == [-10, 0, -5, 0]    # click outside, left: cut at x = -5
    assert pts(trim(entities, 1, 0, (2, 0))[0]) == [-10, 0, 5, 0]      # click at x = 2: nearest is x = 5, kept
    # A click nearer to an end than to any intersection takes the next one towards that end.
    entities = [Line((0, 0), (20, 0)), Circle((10, 0), 4)]
    assert pts(trim(entities, 1, 0, (19, 0))[0]) == [14, 0, 20, 0]


def test_trim_refuses_parallel_lines_tangent_endpoints_and_the_same_entity():
    with pytest.raises(ValueError, match='kesmiyor'):
        trim([Line((0, 0), (10, 0)), Line((0, 2), (10, 2))], 1, 0, (5, 0))
    with pytest.raises(ValueError, match='kesmiyor'):                 # intersection exactly on the end
        trim([Line((0, 0), (10, 0)), Line((10, -1), (10, 1))], 1, 0, (5, 0))
    with pytest.raises(ValueError, match='farklı'):
        trim([Line((0, 0), (10, 0))], 0, 0, (5, 0))


# ---------------------------------------------------------------- trim: circles and arcs
def test_trim_turns_a_circle_into_the_clicked_arc_and_refuses_a_tangent_limit():
    entities = [Circle((0, 0), 5), Line((0, -10), (0, 10))]
    right = trim(entities, 1, 0, (5, 0))[0]
    assert isinstance(right, Arc) and right.sweep == approx(180) and right.angle == approx(270)
    assert pts(right) == [0, -5, 0, 5]
    left = trim(entities, 1, 0, (-5, 0))[0]
    assert left.angle == approx(90) and left.sweep == approx(180)
    with pytest.raises(ValueError, match='iki noktada'):
        trim([Circle((0, 0), 5), Line((-9, 5), (9, 5))], 1, 0, (0, 5))


def test_trim_moves_the_arc_end_nearer_the_click():
    arc = arc_through((5, 0), (0, 5), (-5, 0))                          # upper half, 0° → 180°
    limit = Line((0, -10), (0, 10))
    near_start = trim([arc, limit], 1, 0, (4, 3))[0]
    assert near_start.angle == approx(90) and near_start.sweep == approx(90)          # 90° → 180° remains
    near_end = trim([arc, limit], 1, 0, (-4, 3))[0]
    assert near_end.angle == approx(0) and near_end.sweep == approx(90)
    extended = trim([arc, Line((10, -1), (-10, -1))], 1, 0, (-4, 3))[0]               # limit below: extend end
    assert extended.sweep > 180 and extended.end[1] == approx(-1)


# ---------------------------------------------------------------- trim two
def test_trim_two_meets_at_the_common_corner_from_either_side():
    entities = [Line((0, 0), (10, 0)), Line((6, -3), (6, 8))]
    a, b = trim_two(entities, 0, (2, 0), 1, (6, 5))
    assert pts(a) == [0, 0, 6, 0] and pts(b) == [6, 0, 6, 8]
    a, b = trim_two(entities, 0, (9, 0), 1, (6, -2))
    assert pts(a) == [6, 0, 10, 0] and pts(b) == [6, -3, 6, 0]
    gap = [Line((0, 0), (4, 0)), Line((8, 3), (8, 9))]                  # not touching: both are extended
    a, b = trim_two(gap, 0, (1, 0), 1, (8, 8))
    assert pts(a) == [0, 0, 8, 0] and pts(b) == [8, 0, 8, 9]
    with pytest.raises(ValueError, match='kesişmiyor'):
        trim_two([Line((0, 0), (1, 0)), Line((0, 1), (1, 1))], 0, (0, 0), 1, (0, 1))


# ---------------------------------------------------------------- extend
def test_extend_goes_to_the_first_boundary_beyond_the_clicked_end():
    entities = [Line((0, 0), (10, 0)), Circle((20, 0), 3)]
    assert pts(extend(entities, 1, 0, (9, 0))[0]) == [0, 0, 17, 0]      # first crossing, not 23
    assert pts(extend([Line((0, 0), (10, 0)), Line((-4, -1), (-4, 1))], 1, 0, (1, 0))[0]) == [-4, 0, 10, 0]
    with pytest.raises(ValueError, match='ilerisinde değil'):           # boundary crosses the line itself
        extend([Line((0, 0), (10, 0)), Line((5, -1), (5, 1))], 1, 0, (9, 0))
    with pytest.raises(ValueError, match='ilerisinde değil'):           # parallel: no intersection
        extend([Line((0, 0), (10, 0)), Line((0, 2), (10, 2))], 1, 0, (9, 0))
    arc = arc_through((5, 0), (0, 5), (-5, 0))
    longer = extend([arc, Line((-10, -3), (10, -3))], 1, 0, (-4.9, 0.5))[0]
    assert longer.end == approx((-4, -3)) and longer.start == approx((5, 0))


# ---------------------------------------------------------------- lengthen
def test_lengthen_moves_the_clicked_end_by_the_amount_sign_and_total():
    line = [Line((0, 0), (10, 0))]
    assert pts(lengthen(line, 0, (9, 0), 5)[0]) == [0, 0, 15, 0]       # positive lengthens
    assert pts(lengthen(line, 0, (1, 0), -3)[0]) == [3, 0, 10, 0]      # negative shortens the start
    assert pts(lengthen(line, 0, (9, 0), 25, total=True)[0]) == [0, 0, 25, 0]
    with pytest.raises(ValueError, match='en fazla 10'):
        lengthen(line, 0, (9, 0), -10)
    arc = [arc_through((5, 0), (0, 5), (-5, 0))]
    quarter = 3.141592653589793*5/2
    shorter = lengthen(arc, 0, (-5, 0), -quarter)[0]
    assert shorter.sweep == approx(90) and length(shorter) == approx(quarter)
    with pytest.raises(ValueError, match='Daire'):
        lengthen([Circle((0, 0), 1)], 0, (1, 0), 1)


def test_revert_direction_keeps_the_geometry():
    arc = arc_through((5, 0), (0, 5), (-5, 0))
    back = reversed_entity(arc)
    assert back.start == arc.end and back.sweep == -arc.sweep and length(back) == approx(length(arc))
    assert reversed_entity(Line((0, 0), (1, 2))) == Line((1, 2), (0, 0))


def test_extend_reaches_a_tangent_boundary_and_trim_changes_only_the_clicked_chain_segment():
    # A circle touching the extension line is a boundary (one tangent point), like LibreCAD.
    assert pts(extend([Line((0, 3), (10, 3)), Circle((20, 0), 3)], 1, 0, (9, 3))[0]) == [0, 3, 20, 3]
    # Polyline kept as touching segments: only the clicked segment is cut, the chain stays as it was.
    frame = [Line((0, 0), (100, 0)), Line((100, 0), (100, 60)), Line((100, 60), (0, 60)), Line((0, 60), (0, 0))]
    result = trim([*frame, Line((50, -5), (50, 65))], 4, 0, (80, 0))
    assert pts(result[0]) == [50, 0, 100, 0] and result[1:4] == frame[1:]
    other_side = trim([*frame, Line((50, -5), (50, 65))], 4, 0, (20, 0))
    assert pts(other_side[0]) == [0, 0, 50, 0]                          # the clicked side decides
