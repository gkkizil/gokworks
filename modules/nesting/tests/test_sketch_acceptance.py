"""Acceptance: draw a holed part, fix it with Kırp / Uzat, save DXF, reopen and compare."""

from math import pi

import ezdxf
import pytest

from modules.nesting.dxf_import import read_dxf
from modules.nesting.sketch import Arc, Circle, Line, drawn_part, save_sketch_dxf
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import click, start

approx = pytest.approx


def test_holed_part_edited_with_trim_and_extend_survives_a_dxf_round_trip(window, qtbot, tmp_path):
    # Rough sketch: the bottom and right edges overshoot, the left edge stops 5 mm short.
    sketch = start(qtbot, window, ())
    for chain in (('0,0', '110,0'), ('100,-10', '100,60'), ('100,60', '0,60'), ('0,60', '0,5')):
        send_command(qtbot, sketch, 'L')
        for text in chain:
            send_command(qtbot, sketch, text)
        send_command(qtbot, sketch, '')                       # Enter ends the line chain
    send_command(qtbot, sketch, 'C')
    send_command(qtbot, sketch, '50,30')
    send_command(qtbot, sketch, 'R 10')
    assert len(sketch.entities) == 5

    send_command(qtbot, sketch, 'TM')                          # LibreCAD trim: limit, then the piece to keep
    click(qtbot, sketch, (100., 30.))
    click(qtbot, sketch, (50., 0.))
    send_command(qtbot, sketch, 'ESC')
    click(qtbot, sketch, (50., 0.))
    click(qtbot, sketch, (100., 40.))
    send_command(qtbot, sketch, 'EX')                          # extend the short left edge to the bottom
    click(qtbot, sketch, (50., 0.))
    click(qtbot, sketch, (0., 8.))
    bottom, right, top, left, hole = sketch.entities
    assert [*bottom.start, *bottom.end] == approx([0, 0, 100, 0])
    assert [*right.start, *right.end] == approx([100, 0, 100, 60])
    assert [*left.start, *left.end] == approx([0, 60, 0, 0])

    send_command(qtbot, sketch, 'F')                           # R5 on the top-right corner adds an arc
    send_command(qtbot, sketch, 'R 5')
    click(qtbot, sketch, (60., 60.))
    click(qtbot, sketch, (100., 30.))
    corner = sketch.entities[-1]
    assert isinstance(corner, Arc) and corner.radius == approx(5.)

    sketch.undo()                                              # undo/redo keep the edited geometry
    sketch.redo()
    entities = list(sketch.entities)
    path = save_sketch_dxf(entities, tmp_path / 'Delikli parça.dxf')

    space = ezdxf.readfile(path).modelspace()
    lines = [(e.dxf.start, e.dxf.end) for e in space.query('LINE')]
    assert len(lines) == 4 and len(space.query('ARC')) == 1 and len(space.query('CIRCLE')) == 1
    assert sorted(round(abs(a.x-b.x)+abs(a.y-b.y), 6) for a, b in lines) == [55, 60, 95, 100]
    arc = space.query('ARC')[0]
    assert arc.dxf.radius == approx(5.) and (arc.dxf.center.x, arc.dxf.center.y) == approx((95., 55.))
    assert space.query('CIRCLE')[0].dxf.radius == approx(10.)

    part, = read_dxf(path, material='S235JR', thickness=2., quantity=1)
    polygon = part.polygon
    assert polygon.bounds == approx((0., 0., 100., 60.), abs=1e-6)
    assert len(polygon.interiors) == 1                          # the hole stays a hole
    corner_loss = 25-25*pi/4
    assert polygon.area == approx(6000-corner_loss-pi*100, rel=2e-3)   # arcs are tessellated
    transferred = drawn_part(entities, 'Delikli', 'S235JR', 2., 1)
    assert transferred.polygon.area == approx(polygon.area) and len(transferred.polygon.interiors) == 1

    # Dimensions, text, leader, construction line, point and hatch are saved but never cut.
    from modules.nesting.sketch_annotation import Guide, Mark, Note, hatch_at, leader, linear_dimension
    notes = [linear_dimension((0., 0.), (100., 0.), (50., -12.)), Note((5., 65.), 'S235 2 mm'),
             leader(((50., 40.), (70., 50.)), 'Ø20'), Guide((0., 30.), 0.), Mark((50., 30.)),
             hatch_at(entities, (20., 10.))]
    annotated = save_sketch_dxf(entities, tmp_path / 'Açıklamalı.dxf', annotations=notes)
    kinds = {(e.dxftype(), e.dxf.layer) for e in ezdxf.readfile(annotated).modelspace()}
    assert {('DIMENSION', 'GOKWORKS-OLCU'), ('LEADER', 'GOKWORKS-OLCU'), ('TEXT', 'GOKWORKS-YAZI'),
            ('XLINE', 'GOKWORKS-YARDIMCI'), ('POINT', 'GOKWORKS-NOKTA'), ('HATCH', 'GOKWORKS-TARAMA')} <= kinds
    same, = read_dxf(annotated, material='S235JR', thickness=2., quantity=1)
    assert same.polygon.area == approx(polygon.area) and len(same.polygon.interiors) == 1
    assert same.polygon.bounds == approx(polygon.bounds, abs=1e-6)


def test_open_contour_is_refused_on_transfer_until_extended(window, qtbot):
    sketch = start(qtbot, window, (Line((0., 0.), (50., 0.)), Line((50., 0.), (50., 30.)),
                                   Line((50., 30.), (0., 30.)), Line((0., 30.), (0., 4.))))
    sketch.code.setText('Açık')
    sketch.transfer()
    assert 'kontur' in sketch.note.text().casefold() or 'tek dış' in sketch.note.text()
    send_command(qtbot, sketch, 'EX')
    click(qtbot, sketch, (25., 0.))
    click(qtbot, sketch, (0., 6.))
    part = drawn_part(sketch.entities, 'Kapalı', 'S235JR', 2., 1)
    assert part.polygon.area == approx(1500.)
    assert not any(isinstance(e, Circle) for e in sketch.entities)
