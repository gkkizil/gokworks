"""Manufacturing rules shared by Sparrow, contour search and exported layouts."""

from dataclasses import replace
import json
import time

import ezdxf
import pytest
from shapely.geometry import Polygon, box

from modules.nesting import constructive, engine, sparrow
from modules.nesting.accounting import calculate
from modules.nesting.dxf_export import export_dxf
from modules.nesting.dxf_import import flatten_entity, read_dxf
from modules.nesting.geometry import placed
from modules.nesting.manual_layout import new_copy, rotated_copy
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Sheet
from modules.nesting.pdf_report import report_html
from modules.nesting.rotations import allowed_angles
from modules.nesting.storage import load_project, save_project
from modules.nesting.validation import validate_result


def project(part, sheet):
    value = new_project()
    value.parts = [part]
    value.sheets = [sheet]
    value.options.margin = 2
    value.options.seconds = 7
    return value


def test_parcel_and_sheet_axes_apply_after_reflection():
    part = Part.create('L', box(0, 0, 90, 20), allow_mirror=True, rotation_mode='90', grain_angle=45)
    sheet = Sheet('s', 'Sac', 40, 110, stock=1, grain_angle=45)
    value = project(part, sheet)
    assert allowed_angles(part, value.options, sheet) == [0, 180]
    assert allowed_angles(part, value.options, sheet, mirrored=True) == [90, 270]
    assert allowed_angles(replace(part, rotation_mode='180'), value.options, sheet, mirrored=True) == []
    value.options.rotation = False
    assert allowed_angles(part, value.options, sheet) == [0]
    assert allowed_angles(part, value.options, sheet, mirrored=True) == []


@pytest.mark.parametrize('motor', [sparrow.nest, engine.nest])
def test_mirror_only_orientation_fits_and_is_verified(motor):
    shape = Polygon([(0, 0), (90, 0), (90, 9), (16, 9), (16, 20), (0, 20)])
    part = Part.create('L', shape, allow_mirror=True, rotation_mode='90', grain_angle=45)
    sheet = Sheet('s', 'Sac', 40, 110, stock=1, grain_angle=45)
    value = project(part, sheet)
    result = motor(value)
    assert validate_result(value, result)
    [row] = result.placements
    assert row.mirrored and row.angle in (90, 270)
    assert rotated_copy(value, row).angle == (row.angle+180)%360
    with pytest.raises(ValueError, match='hadde'):
        validate_result(value, replace(result, placements=[replace(row, angle=0)]))
    part.allow_mirror = False
    with pytest.raises(ValueError, match='ayna'):
        validate_result(value, replace(result, digest=value.fingerprint()))


@pytest.mark.parametrize('motor', [
    sparrow.nest,
    engine.nest,
    lambda value: constructive.nest(value,deadline=time.monotonic()+2),
])
def test_limited_stock_keeps_the_higher_priority_copy(motor):
    small = Part.create('Normal', box(0, 0, 55, 45), quantity=2)
    hot = Part.create('Öncelikli', box(0, 0, 80, 45), priority=3)
    value = project(small, Sheet('s', 'Tek sac', 120, 55, stock=1))
    value.parts.append(hot)
    value.options.rotation = False
    result = motor(value)
    assert validate_result(value, result, complete=False)
    assert [row.part_id for row in result.placements] == [hot.id]
    assert result.unplaced == [small.id, small.id]


def test_mirrored_dxf_and_saved_project_use_the_same_geometry(tmp_path):
    original = tmp_path/'L.dxf'
    drawing = ezdxf.new()
    drawing.units = 4
    drawing.modelspace().add_lwpolyline([(0,0),(90,0),(90,10),(20,10),(20,25),(0,25)],close=True)
    drawing.modelspace().add_circle((10,16), 2)
    drawing.saveas(original)
    old_bytes = original.read_bytes()
    [part] = read_dxf(original)
    part.allow_mirror, part.rotation_mode, part.grain_angle = True, '90', 45
    value = project(part, Sheet('s', 'Sac', 40, 110, stock=1, grain_angle=45))
    row = replace(new_copy(value,None,part.id,('s',1),20,55), angle=90, mirrored=True, x=5, y=7)
    from modules.nesting.manual_layout import layout
    result = layout(value, [row])
    expected = placed(part,row)
    save_project(value,tmp_path/'plan.goknest.json',result)
    assert json.loads((tmp_path/'plan.goknest.json').read_text(encoding='utf-8'))['version'] == 5
    loaded,saved = load_project(tmp_path/'plan.goknest.json')
    assert saved.placements == result.placements
    assert loaded.parts[0].grain_angle == 45 and loaded.sheets[0].grain_angle == 45
    [output] = export_dxf(loaded,saved,tmp_path/'dxf')
    model = ezdxf.readfile(output).modelspace()
    [outer] = model.query('*[layer=="PART_OUTER"]')
    vertices,_,_ = flatten_entity(outer,.02)
    assert Polygon([(p.x,p.y) for p in vertices]).equals_exact(Polygon(expected.exterior),1e-6,normalize=True)
    [hole] = model.query('*[layer=="PART_INNER"]')
    assert hole.dxftype() == 'CIRCLE'
    vertices,_,_ = flatten_entity(hole,.02)
    assert Polygon([(p.x,p.y) for p in vertices]).centroid.distance(Polygon(expected.interiors[0]).centroid) < 1e-6
    assert 'Aynalı yerleşen' in report_html(loaded,saved,calculate(loaded,saved))
    assert original.read_bytes() == old_bytes
