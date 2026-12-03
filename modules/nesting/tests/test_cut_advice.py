"""DXF guidance layers may never be interpreted as cutting contours."""

import ezdxf
import pytest
from shapely.geometry import LineString, Point, box

from modules.nesting.cut_advice import LEAD_LAYER, TAB_LAYER
from modules.nesting.dxf_export import export_dxf
from modules.nesting.dxf_import import read_dxf
from modules.nesting.geometry import placed
from modules.nesting.materials import new_project
from modules.nesting.models import Placement, Result, Sheet


def fixture(part):
    project = new_project()
    project.parts = [part]
    project.sheets = [Sheet('s', 'Sac', 220, 170)]
    placements = [Placement(part.id, 1, 's', 1, 30, 30, 0)]
    result = Result(project.fingerprint(), placements, [], 'test', '1', 0, 1, '')
    return project, result


def test_export_suggests_waste_side_entries_and_three_gaps_without_changing_the_cut(tmp_path):
    source = tmp_path/'source.dxf'
    original = ezdxf.new('R2018')
    original.units = ezdxf.units.MM
    model = original.modelspace()
    for ring in (box(0, 0, 100, 70).exterior, box(30, 20, 65, 50).exterior):
        model.add_lwpolyline(list(ring.coords)[:-1], close=True)
    original.saveas(source)
    part, = read_dxf(source)
    project, result = fixture(part)
    baseline, = export_dxf(project, result, tmp_path/'ordinary')
    output, = export_dxf(project, result, tmp_path/'advice', advice_tabs=3)
    doc = ezdxf.readfile(output)
    ordinary = ezdxf.readfile(baseline)
    assert LEAD_LAYER not in ordinary.layers and TAB_LAYER not in ordinary.layers
    leads = [entity for entity in doc.modelspace().query('LINE') if entity.dxf.layer == LEAD_LAYER]
    tabs = [entity for entity in doc.modelspace().query('LWPOLYLINE') if entity.dxf.layer == TAB_LAYER]
    assert len(leads) == 2 and len(tabs) == 3

    cut = placed(part, result.placements[0])
    outer = box(*cut.bounds)
    hole = box(60, 50, 95, 80)
    start_points = [Point(tuple(entity.dxf.start)[:2]) for entity in leads]
    assert sum(outer.disjoint(point) for point in start_points) == 1
    assert sum(hole.contains(point) for point in start_points) == 1
    for entity in leads:
        end = Point(tuple(entity.dxf.end)[:2])
        assert cut.boundary.distance(end) < 1e-8
        assert all(end.distance(Point(corner)) >= 1 for corner in (*outer.exterior.coords, *hole.exterior.coords))
    for entity in tabs:
        path = LineString(list(entity.get_points('xy')))
        assert outer.boundary.covers(path)
        assert path.length == pytest.approx(1)

    before, = read_dxf(baseline, excluded_layers=['SHEET_BOUNDARY'])
    after, = read_dxf(output, excluded_layers=['SHEET_BOUNDARY'])
    assert after.polygon.equals_exact(before.polygon, 1e-8)
    assert {entity.dxftype() for entity in doc.modelspace() if entity.dxf.layer == 'PART_OUTER'} == {'LWPOLYLINE'}


def test_analytic_circle_keeps_its_contour_and_skips_straight_entry(tmp_path):
    source = tmp_path/'circle.dxf'
    doc = ezdxf.new(); doc.units = ezdxf.units.MM
    doc.modelspace().add_circle((0, 0), 15)
    doc.saveas(source)
    part, = read_dxf(source)
    project, result = fixture(part)
    output, = export_dxf(project, result, tmp_path/'advice', advice_tabs=2)
    model = ezdxf.readfile(output).modelspace()
    assert not any(entity.dxf.layer == LEAD_LAYER for entity in model)
    assert len(model.query('CIRCLE')) == 1
    assert sum(entity.dxf.layer == TAB_LAYER for entity in model) == 2
    notes = (output.parent/'KESIM-NOTLARI.txt').read_text(encoding='utf-8')
    assert 'Giriş önerisi verilemeyen kontur: 1' in notes
