"""D1: DFM-BUK bending rules against hand-computed values on flat patterns with bend lines."""

import copy

import pytest

from modules.dfm_analyzer.controller import analyze
from modules.dfm_analyzer.models import PASSED, FAILED, NOT_EVALUATED
from modules.dfm_analyzer.profiles import bundled

from .test_geometry_rules import dxf, rect, findings, outcome


@pytest.fixture
def profile():
    return copy.deepcopy(bundled()['laser_generic'])


def bent(tmp_path, name, outline, bends, extra=lambda msp: None):
    def build(doc, msp):
        doc.layers.add('BEND_LINES')
        outline(msp)
        for a, b in bends:
            msp.add_line(a, b, dxfattribs={'layer': 'BEND_LINES'})
        extra(msp)
    return dxf(tmp_path/name, build)


def test_without_bend_lines_the_rules_are_not_evaluated(tmp_path, profile):
    result = analyze(dxf(tmp_path/'flat.dxf', lambda doc, msp: rect(msp, 0, 0, 100, 50)), profile, thickness=2)
    for rid in ('DFM-BUK-001', 'DFM-BUK-002', 'DFM-BUK-003'):
        assert outcome(result, rid).status == NOT_EVALUATED and 'büküm çizgisi' in outcome(result, rid).reason
        assert not findings(result, rid)


def test_bend_line_is_kept_out_of_the_cut_geometry(tmp_path, profile):
    result = analyze(bent(tmp_path, 'b.dxf', lambda msp: rect(msp, 0, 0, 100, 50), [((40, 0), (40, 50))]),
                     profile, thickness=2)
    assert len(result.parts) == 1 and outcome(result, 'DFM-GEO-001').status in (PASSED, FAILED)
    assert all(c['layer'] != 'BEND_LINES' for c in result.contours)


@pytest.mark.parametrize('bend', [((110, 0), (110, 50)), ((0, 0), (100, 0))])
def test_off_part_or_boundary_only_bend_does_not_pass(tmp_path, profile, bend):
    path = bent(tmp_path, 'outside.dxf', lambda msp: rect(msp, 0, 0, 100, 50), [bend])
    result = analyze(path, profile, thickness=2)
    for rid in ('DFM-BUK-001', 'DFM-BUK-002', 'DFM-BUK-003'):
        assert outcome(result, rid).status == NOT_EVALUATED


def test_partial_bend_inside_hole_reports_zero_clearance_without_assuming_a_flange(tmp_path, profile):
    path = bent(tmp_path, 'inside.dxf', lambda msp: rect(msp, 0, 0, 100, 50), [((39, 25), (41, 25))],
                lambda msp: msp.add_circle((40, 25), 4))
    result = analyze(path, profile, thickness=2)
    [contact] = findings(result, 'DFM-BUK-001')
    assert contact.measured == 0 and contact.marks[0].kind == 'point'
    assert outcome(result, 'DFM-BUK-002').status == NOT_EVALUATED


@pytest.mark.parametrize('x, failed', [(45, True), (46, False), (50, False)])
def test_hole_to_bend_distance_at_the_limit(tmp_path, profile, x, failed):
    # Limit max(2 mm, 2.5 × 2 mm) = 5 mm; hole centre x + 1, radius 2 → edge at x − 1, bend at x = 40
    # (45: 4 mm fails, 46: exactly 5 mm passes).
    result = analyze(bent(tmp_path, 'h.dxf', lambda msp: rect(msp, 0, 0, 100, 50), [((40, 0), (40, 50))],
                          lambda msp: msp.add_circle((x+1, 25), 2)), profile, thickness=2)
    found = findings(result, 'DFM-BUK-001')
    assert outcome(result, 'DFM-BUK-001').limit == pytest.approx(5)
    assert bool(found) is failed
    if failed:
        assert found[0].measured == pytest.approx(x+1-2-40, abs=.011)


def test_short_flange_is_found_on_the_short_side_only(tmp_path, profile):
    # Limit max(4, 4 × 2) = 8 mm. Bend at x = 6: left flange 6 mm (short), right 94 mm.
    result = analyze(bent(tmp_path, 'f.dxf', lambda msp: rect(msp, 0, 0, 100, 50), [((6, 0), (6, 50))]),
                     profile, thickness=2)
    found = findings(result, 'DFM-BUK-002')
    assert len(found) == 1 and found[0].measured == pytest.approx(6) and found[0].limit == pytest.approx(8)
    ok = analyze(bent(tmp_path, 'g.dxf', lambda msp: rect(msp, 0, 0, 100, 50), [((8, 0), (8, 50))]),
                 profile, thickness=2)
    assert not findings(ok, 'DFM-BUK-002') and outcome(ok, 'DFM-BUK-002').status == PASSED


def L_flat(relief):
    """Base 100 × 40 with a 60 mm wide flange on top; the bend at y = 40 ends at the inner corner (60, 40)."""
    def outline(msp):
        if relief:
            # 2 mm wide, 3 mm deep relief slot at the bend end: corners at x = 59 and 61.
            points = [(0, 0), (100, 0), (100, 40), (61, 40), (61, 37), (59, 37), (59, 40), (59, 70), (0, 70)]
        else:
            points = [(0, 0), (100, 0), (100, 40), (60, 40), (60, 70), (0, 70)]
        msp.add_lwpolyline(points, close=True)
    return outline


def test_missing_relief_at_an_inner_corner(tmp_path, profile):
    result = analyze(bent(tmp_path, 'r.dxf', L_flat(False), [((0, 40), (60, 40))]), profile, thickness=2)
    found = findings(result, 'DFM-BUK-003')
    assert len(found) == 1 and found[0].measured == pytest.approx(0) and found[0].limit == pytest.approx(1)
    relieved = analyze(bent(tmp_path, 's.dxf', L_flat(True), [((0, 40), (60, 37))]), profile, thickness=2)
    assert not findings(relieved, 'DFM-BUK-003')


def test_profile_marks_the_limits_as_unverified(profile):
    for rid in ('DFM-BUK-001', 'DFM-BUK-002', 'DFM-BUK-003'):
        cfg = profile.rules[rid]
        assert cfg['factor_t'] > 0 and cfg['min_mm'] > 0 and 'doğrulanmamış' in cfg['reference']
