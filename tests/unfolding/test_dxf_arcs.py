"""DXF kesim konturları: örneklenmiş eğriler çizgi/yaya dönüşür, sapma sınırlı kalır."""
import math

import ezdxf.path
import pytest
from ezdxf.entities import LWPolyline
from shapely.geometry import LineString, Point

from core.unfolding.dxf import fit_arcs, FIT_TOLERANCE


def outline(vertices):
    poly = LWPolyline.new(); poly.set_points(vertices, format='xyb'); poly.closed = True
    flat = [(p.x, p.y) for p in ezdxf.path.make_path(poly).flattening(0.001)]
    return LineString(flat + [flat[0]])


def test_sampled_circle_becomes_a_few_arcs():
    points = [(100 * math.cos(2 * math.pi * k / 400), 100 * math.sin(2 * math.pi * k / 400), 0.) for k in range(400)]
    fitted = fit_arcs(points)
    assert len(fitted) <= 4 and all(abs(b) > 0 for *_, b in fitted)
    assert sum(4 * math.atan(b) for *_, b in fitted) == pytest.approx(2 * math.pi)


def test_square_stays_four_straight_lines():
    square = [(0, 0, 0.), (50, 0, 0.), (50, 30, 0.), (0, 30, 0.)]
    assert fit_arcs(square) == square


def test_corners_are_kept_and_engine_arcs_untouched():
    # a densely sampled straight edge, a corner, then an engine arc (bulge) that must stay as it is
    contour = [(x, 0., 0.) for x in range(0, 101, 5)] + [(100., 50., 0.4142), (50., 100., 0.), (0., 100., 0.)]
    fitted = [tuple(v) for v in fit_arcs(contour)]
    assert fitted[0] == (0, 0., 0.) and (100., 0., 0.) in fitted and (100., 50., 0.4142) in fitted
    assert len(fitted) == 5


def test_wavy_cut_is_fitted_within_tolerance():
    # the top edge of an angled cylinder cut: a sine over 628 mm, sampled every ~2.5 mm
    top = [(x, 200 + 60 * math.sin(x / 100), 0.) for x in [i * 628.3 / 256 for i in range(257)]]
    contour = [(0., 0., 0.), (628.3, 0., 0.)] + top[::-1][:-1] + [(0., top[0][1], 0.)]
    fitted = fit_arcs(contour)
    assert len(fitted) < 40
    line = outline(fitted)
    assert max(line.distance(Point(x, y)) for x, y, _ in contour) <= FIT_TOLERANCE + 1e-6
