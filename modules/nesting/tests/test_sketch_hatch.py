"""LibreCAD hatch (ha): lines in a closed region, holes left empty, never part of the cut."""

import ezdxf
import pytest
from pytest import approx

from modules.nesting.dxf_import import read_dxf
from modules.nesting.sketch import Circle, distance, drawn_part, ellipse, rectangle, save_sketch_dxf
from modules.nesting.sketch_annotation import Hatch, hatch_at, hatch_segments
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import click, start


def plate():
    return [*rectangle((0, 0), (100, 60)), Circle((30, 30), 10), ellipse((70, 30), (85, 30), (70, 20))]


def test_hatch_fills_the_clicked_region_and_skips_the_holes():
    item = hatch_at(plate(), (5, 5), 45., 4.)
    assert len(item.loops) == 3                               # outline and two holes
    segments = hatch_segments(item)
    assert segments
    for first, last in segments:
        middle = ((first[0]+last[0])/2, (first[1]+last[1])/2)
        assert distance(middle, (30, 30)) >= 10-1e-6 or distance(first, last) < 1e-6
        assert abs((last[1]-first[1])-(last[0]-first[0])) < 1e-6   # 45° lines
    inside = hatch_at(plate(), (30, 30), 0., 2.)
    assert len(inside.loops) == 1 and all(abs(a[1]-b[1]) < 1e-9 for a, b in hatch_segments(inside))


def test_hatch_refuses_open_space_and_tiny_spacing():
    with pytest.raises(ValueError, match='kapalı'):
        hatch_at(plate(), (200, 200))
    with pytest.raises(ValueError, match='çok küçük'):
        hatch_at(plate(), (5, 5), 45., .01)


def test_hatch_is_written_on_its_own_layer_and_not_cut(tmp_path):
    entities = plate()
    path = tmp_path/'tarama.dxf'
    save_sketch_dxf(entities, path, annotations=[hatch_at(entities, (5, 5), 45., 4.)])
    [hatch] = ezdxf.readfile(path).modelspace().query('HATCH')
    assert hatch.dxf.layer == 'GOKWORKS-TARAMA' and hatch.dxf.pattern_name == 'ANSI31' and len(hatch.paths) == 3
    [part] = read_dxf(path, material='S235JR', thickness=2, quantity=1)
    assert part.area == approx(drawn_part(entities, 'P', 'S235JR', 2, 1).area)


def test_hatch_by_mouse_and_command_line_match_and_undo(window, qtbot):
    sketch = start(qtbot, window, plate())
    sketch.hatch_spacing.setValue(5)
    for text in ('ha', '5,5'):
        send_command(qtbot, sketch, text)
    typed = sketch.annotations[-1]
    assert isinstance(typed, Hatch) and typed.spacing == 5 and typed.angle == approx(45+sketch.line_angle.value())
    assert sketch.hatch_spacing.isVisible() and sketch.line_angle.isVisible()
    sketch.undo()
    assert not sketch.annotations
    click(qtbot, sketch, (5, 5))
    assert sketch.annotations[-1].loops == typed.loops
    assert len(sketch.entities) == 6                           # the drawing itself is unchanged
