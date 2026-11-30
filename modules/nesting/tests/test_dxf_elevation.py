"""Flat parts exported at a constant Z (e.g. Inventor flat patterns) import; true 3D does not."""
import io

import ezdxf
import pytest
from ezdxf import units

from modules.nesting.dxf_import import read_dxf

HIGH = 6895285.550318411          # elevation seen in a real Inventor flat-pattern export


def drawing(path, outer_z, hole_z=None, *, tilted=False):
    doc = ezdxf.new('R2018'); doc.units = units.MM
    msp = doc.modelspace()
    corners = [(0, 0), (100, 0), (100, 50), (0, 50)]
    for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        end_z = outer_z + (5 if tilted and x2 == 100 else 0)
        msp.add_line((x1, y1, outer_z), (x2, y2, end_z if tilted else outer_z), dxfattribs={'layer': 'IV_OUTER_PROFILE'})
    msp.add_circle((50, 25, outer_z if hole_z is None else hole_z), 10, dxfattribs={'layer': 'IV_INTERIOR_PROFILES'})
    doc.saveas(path)
    return path


def test_flat_part_at_a_constant_height_is_moved_to_z0(tmp_path):
    parts = read_dxf(drawing(tmp_path/'inventor.dxf', HIGH), thickness=2)
    assert len(parts) == 1
    part = parts[0]
    assert part.area == pytest.approx(100*50 - 3.14159*100, rel=1e-3)
    assert any('Z = 0 düzlemine taşındı' in note for note in part.notes)
    original = ezdxf.read(io.StringIO(part.original_dxf)).modelspace()
    heights = {round(e.dxf.center.z if e.dxftype() == 'CIRCLE' else e.dxf.start.z, 6) for e in original}
    assert heights == {0.0}                                  # the CAM copy is flat at Z = 0 too


def test_parts_already_at_z0_get_no_extra_note(tmp_path):
    part = read_dxf(drawing(tmp_path/'flat.dxf', 0.0), thickness=2)[0]
    assert not any('taşındı' in note for note in part.notes)


def test_contours_at_different_heights_are_refused(tmp_path):
    with pytest.raises(ValueError, match='farklı Z yüksekliklerinde'):
        read_dxf(drawing(tmp_path/'stacked.dxf', 0.0, hole_z=40.0), thickness=2)


def test_tilted_contour_is_refused(tmp_path):
    with pytest.raises(ValueError, match='XY düzlemine paralel olmalı'):
        read_dxf(drawing(tmp_path/'tilted.dxf', 0.0, tilted=True), thickness=2)
