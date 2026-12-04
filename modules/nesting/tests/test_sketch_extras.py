"""LibreCAD 2.2.1.6 extra tools without Qt: star, cross, break/divide, slice, re1, points, p2l, parabolas."""

from math import cos, hypot, radians, sin

import ezdxf
import pytest

from modules.nesting.dxf_import import read_dxf
from modules.nesting.sketch import Arc, Circle, Line, distance, ellipse, endpoints, rectangle, save_sketch_dxf
from modules.nesting.sketch_annotation import Segment
from modules.nesting.sketch_extras import (break_divide, cross, duplicated, freehand, line_points, nearest_parabola,
                                           parabola_focus, parabolas_through, point_to_line, rectangle_at,
                                           slice_divide, star)


def near(a, b, tol=1e-6):
    return distance(a, b) <= tol


def test_star_has_rays_tips_on_the_outer_point_and_valleys_halfway():
    lines = star((0., 0.), (10., 0.), (0., 4.), 5)
    assert len(lines) == 10 and all(isinstance(line, Line) for line in lines)
    tips = [line.start for line in lines[0::2]]
    valleys = [line.start for line in lines[1::2]]
    assert near(tips[0], (10., 0.)) and all(abs(hypot(*p)-10) < 1e-9 for p in tips)
    assert all(abs(hypot(*p)-4) < 1e-9 for p in valleys)
    assert near(valleys[0], (4*cos(radians(36)), 4*sin(radians(36))))       # symmetric: half the ray step
    assert all(near(a.end, b.start) for a, b in zip(lines, lines[1:]+lines[:1]))


def test_star_asymmetric_follows_the_inner_point_and_rounds_the_tips():
    lines = star((0., 0.), (10., 0.), (4*cos(radians(20)), 4*sin(radians(20))), 6, symmetric=False)
    assert near(lines[1].start, (4*cos(radians(20)), 4*sin(radians(20))))
    rounded = star((0., 0.), (50., 0.), (0., 20.), 5, outer_radius=2.)
    assert sum(isinstance(item, Arc) for item in rounded) == 5
    assert all(abs(arc.radius-2.) < 1e-9 for arc in rounded if isinstance(arc, Arc))
    too_big = star((0., 0.), (10., 0.), (0., 4.), 5, outer_radius=50.)       # LibreCAD keeps sharp tips
    assert not any(isinstance(item, Arc) for item in too_big)
    with pytest.raises(ValueError):
        star((0., 0.), (10., 0.), (0., 4.), 2)


def test_cross_extends_a_circle_and_follows_an_ellipse_axis():
    (h, v) = cross(Circle((5., 5.), 10.), 'extend', 2.)
    assert near(h[0], (-7., 5.)) and near(h[1], (17., 5.)) and near(v[0], (5., -7.)) and near(v[1], (5., 17.))
    (h, v) = cross(Circle((0., 0.), 10.), 'length', 6., 4., 45.)
    assert abs(distance(*h)-6) < 1e-9 and abs(distance(*v)-4) < 1e-9
    (h, v) = cross(ellipse((0., 0.), (0., 8.), (-3., 0.)), 'percent', 50.)
    assert near(h[0], (0., -4.)) and near(h[1], (0., 4.)) and abs(distance(*v)-3) < 1e-9
    with pytest.raises(ValueError):
        cross(Line((0., 0.), (1., 0.)))


def test_break_divide_splits_at_the_neighbouring_intersections():
    base = Line((0., 0.), (100., 0.))
    posts = [Line((x, -5.), (x, 5.)) for x in (20., 50., 80.)]
    entities = [base, *posts]
    divided = break_divide(entities, 0, (60., 1.))
    assert [(line.start, line.end) for line in divided[:3]] == [((0., 0.), (50., 0.)), ((50., 0.), (80., 0.)),
                                                                ((80., 0.), (100., 0.))]
    gap = break_divide(entities, 0, (60., 1.), remove=True, remove_selected=True)
    assert [(line.start, line.end) for line in gap[:2]] == [((0., 0.), (50., 0.)), ((80., 0.), (100., 0.))]
    only = break_divide(entities, 0, (60., 1.), remove=True)
    assert (only[0].start, only[0].end) == ((50., 0.), (80., 0.)) and len(only) == 4
    edge = break_divide(entities, 0, (5., 0.))                                  # piece at the start
    assert [(line.start, line.end) for line in edge[:2]] == [((0., 0.), (20., 0.)), ((20., 0.), (100., 0.))]
    with pytest.raises(ValueError, match='kesen'):
        break_divide([base], 0, (5., 0.))


def test_break_divide_on_a_circle_and_an_arc():
    circle = Circle((0., 0.), 10.)
    bar = Line((-20., 0.), (20., 0.))
    halves = break_divide([circle, bar], 0, (0., 10.))
    arcs = [item for item in halves if isinstance(item, Arc)]
    assert len(arcs) == 2 and {round(arc.sweep) for arc in arcs} == {180}
    assert near(arcs[0].start, (10., 0.)) and near(arcs[0].end, (-10., 0.))
    gap = break_divide([circle, bar], 0, (0., 10.), remove=True, remove_selected=True)
    assert len([item for item in gap if isinstance(item, Arc)]) == 1
    arc = Arc((10., 0.), (-10., 0.), (0., 0.), 10., 0., 180.)
    post = Line((0., 5.), (0., 15.))
    pieces = break_divide([arc, post], 0, (8., 6.))
    assert near(pieces[0].end, (0., 10.)) and near(pieces[1].start, (0., 10.))


def test_slice_divide_line_ticks_and_division():
    line = Line((0., 0.), (30., 0.))
    ticks, pieces = slice_divide(line, 2, length=4.)
    assert len(ticks) == 4 and pieces is None
    assert near(ticks[1][0], (10., -2.)) and near(ticks[1][1], (10., 2.))
    ticks, pieces = slice_divide(line, 2, length=4., snap='start', edges='none', divide=True)
    assert len(ticks) == 2 and near(ticks[0][0], (10., 0.)) and near(ticks[0][1], (10., 4.))
    assert [(p.start, p.end) for p in pieces] == [((0., 0.), (10., 0.)), ((10., 0.), (20., 0.)), ((20., 0.), (30., 0.))]
    ticks, _ = slice_divide(line, 1, length=2., fixed=7., edges='none', angle=0., relative=False)
    assert [round(t[0][0]+1, 9) for t in ticks] == [7., 14., 21., 28.]
    with pytest.raises(ValueError):
        slice_divide(line, 2, length=0.)


def test_slice_divide_circle_and_arc():
    ticks, pieces = slice_divide(Circle((0., 0.), 10.), 3, length=2., snap='start', relative=True, angle=-90.,
                                 divide=True)
    assert len(ticks) == 4 and near(ticks[0][0], (10., 0.)) and near(ticks[0][1], (12., 0.))
    assert len(pieces) == 4 and all(abs(p.sweep-90) < 1e-9 for p in pieces)
    arc = Arc((10., 0.), (0., 10.), (0., 0.), 10., 0., 90.)
    ticks, pieces = slice_divide(arc, 1, length=0., divide=True)
    assert ticks == [] and len(pieces) == 2 and near(pieces[0].end, (10*cos(radians(45)), 10*sin(radians(45))))


def test_rectangle_by_one_point_anchor_corners_and_angle():
    lines = rectangle_at((0., 0.), 20., 10., anchor='bottom_left')
    assert {line.start for line in lines} == {(0., 0.), (20., 0.), (20., 10.), (0., 10.)}
    middle = rectangle_at((0., 0.), 20., 10.)
    assert {line.start for line in middle} == {(-10., -5.), (10., -5.), (10., 5.), (-10., 5.)}
    rounded = rectangle_at((0., 0.), 20., 10., corners='round', radius=2.)
    assert sum(isinstance(item, Arc) for item in rounded) == 4
    inner = rectangle_at((0., 0.), 20., 10., corners='round', radius=2., inner=True, anchor='bottom_left')
    assert max(p[0] for item in inner for p in endpoints(item)) == pytest.approx(24.)
    bevelled = rectangle_at((0., 0.), 20., 10., corners='bevel', bevel=(2., 1.))
    assert len(bevelled) == 8
    turned = rectangle_at((0., 0.), 20., 10., anchor='bottom_left', angle=90.)
    assert any(near(p, (-10., 20.)) for item in turned for p in endpoints(item))
    vertical = rectangle_at((0., 0.), 20., 10., edges='vertical')
    assert len(vertical) == 2 and all(abs(line.start[0]-line.end[0]) < 1e-9 for line in vertical)
    with pytest.raises(ValueError):
        rectangle_at((0., 0.), 20., 10., corners='round', radius=6.)


def test_line_points_counts_edges_and_fixed_distance():
    assert line_points((0., 0.), (10., 0.), 4) == [(0., 0.), (2., 0.), (4., 0.), (6., 0.), (8., 0.), (10., 0.)]
    assert line_points((0., 0.), (10., 0.), 1, edges='none') == [(5., 0.)]
    fixed = line_points((0., 0.), (10., 0.), 2, fixed=3., edges='end')
    assert [round(x, 9) for x, _y in fixed] == [3., 6., 9.]
    within = line_points((0., 0.), (10., 0.), 1, fixed=3., within=True)
    assert [round(x, 9) for x, _y in within] == [0., 3., 6., 9., 10.]


def test_point_to_line_orthogonal_angled_and_fixed_length():
    target = Line((0., 0.), (100., 0.))
    foot = point_to_line((30., 20.), target)
    assert near(foot.start, (30., 20.)) and near(foot.end, (30., 0.))
    angled = point_to_line((30., 20.), target, angle=45.)
    assert abs(angled.end[1]) < 1e-9 and abs(abs(angled.end[0]-30.)-20.) < 1e-9
    past = point_to_line((30., 20.), target, offset=5.)                      # LibreCAD: the end offset runs past
    assert near(past.end, (30., -5.))
    assert near(point_to_line((30., 20.), target, offset=5., alternative=True).end, (30., -5.))
    short = point_to_line((30., 20.), target, offset=-5.)                    # a negative offset stops short
    assert near(short.end, (30., 5.))
    fixed = point_to_line((30., 20.), target, length=8.)
    assert near(fixed.start, (30., 20.)) and near(fixed.end, (30., 12.))
    below = point_to_line((30., -20.), target)
    assert near(below.end, (30., 0.))
    with pytest.raises(ValueError):
        point_to_line((50., 0.), target)


def test_parabola_by_focus_directrix_and_by_four_points():
    directrix = Line((-50., -1.), (50., -1.))
    curve = parabola_focus((0., 1.), directrix, (-4., 0.), (6., 0.))
    assert curve.kind == 'spline' and curve.params == (2,)
    for x, y in curve.points:
        assert abs(y-x*x/4) < 1e-6                                              # y = x²/(4·1)
    assert near(curve.start, (-4., 4.)) and near(curve.end, (6., 9.))
    points = [(-2., 4.), (-1., 1.), (1., 1.), (3., 9.)]                          # on y = x², convex
    found = parabolas_through(points)
    assert 1 <= len(found) <= 2
    chosen = nearest_parabola(found, (0., 20.))
    assert all(abs(y-x*x) < 1e-5 for x, y in chosen.points)
    assert near(chosen.start, (-2., 4.)) and near(chosen.end, (3., 9.))
    with pytest.raises(ValueError):
        parabolas_through([(0., 0.), (1., 1.), (2., 2.), (3., 3.)])


def test_duplicate_and_freehand():
    entities, made = duplicated([Line((0., 0.), (1., 0.))], [0], 5., 2.)
    assert made == [1] and entities[1] == Line((5., 2.), (6., 2.))
    lines = freehand([(0., 0.), (.1, 0.), (1., 0.), (2., 1.), (2.05, 1.)], .5)
    assert lines[0].start == (0., 0.) and lines[-1].end == (2.05, 1.)
    with pytest.raises(ValueError):
        freehand([(0., 0.)])


def test_helper_segments_are_written_but_never_cut(tmp_path):
    plate = rectangle((0., 0.), (100., 60.))
    hole = Circle((50., 30.), 10.)
    marks = [Segment(*segment) for segment in cross(hole, 'extend', 3.)]
    ticks, _ = slice_divide(plate[0], 3, length=5.)
    marks += [Segment(*tick) for tick in ticks]
    path = tmp_path/'yardimci.dxf'
    save_sketch_dxf([*plate, hole], path, annotations=marks)
    document = ezdxf.readfile(path)
    helpers = [e for e in document.modelspace() if e.dxf.layer == 'GOKWORKS-YARDIMCI']
    assert len(helpers) == len(marks) and all(e.dxftype() == 'LINE' for e in helpers)
    part, = read_dxf(path)
    assert part.polygon.area == pytest.approx(100*60-3.14159265*100, rel=1e-3)
    assert len(part.polygon.interiors) == 1


def test_line_join_extends_trims_adds_segments_and_joins_collinear_lines():
    from modules.nesting.sketch_extras import line_join
    across = [Line((0., 0.), (10., 0.)), Line((20., -5.), (20., -1.))]
    joined = line_join(across, 0, (5., 0.), 1, (20., -3.))               # both extended to (20, 0)
    assert joined == [Line((0., 0.), (20., 0.)), Line((20., -5.), (20., 0.))]
    crossing = [Line((0., 0.), (40., 0.)), Line((20., -10.), (20., 10.))]
    kept = line_join(crossing, 0, (5., 0.), 1, (20., 8.))                 # the clicked sides stay
    assert kept == [Line((0., 0.), (20., 0.)), Line((20., 0.), (20., 10.))]
    added = line_join(across, 0, (5., 0.), 1, (20., -3.), first_edge='segment', second_edge='none')
    assert added == [*across, Line((10., 0.), (20., 0.))]
    collinear = line_join([Line((0., 0.), (10., 0.)), Line((15., 0.), (30., 0.))], 0, (5., 0.), 1, (20., 0.))
    assert collinear == [Line((0., 0.), (30., 0.))]
    with pytest.raises(ValueError, match='paralel'):
        line_join([Line((0., 0.), (10., 0.)), Line((0., 5.), (10., 5.))], 0, (5., 0.), 1, (5., 5.))
