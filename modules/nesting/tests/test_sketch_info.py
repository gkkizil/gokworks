"""Bilgi (LibreCAD Info): distance, length, angle and polygonal area — text only, the drawing is unchanged."""

from modules.nesting.sketch import Arc, Circle, Line
from modules.nesting.sketch_info import entity_length, line_angle, point_distance, polygon_area
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import click, start

import pytest


def test_info_values_without_qt():
    assert point_distance((0, 0), (30, 40)) == 'Mesafe 50 mm · ΔX 30 · ΔY 40 · Açı 53,13°'
    assert entity_length(Line((0, 0), (0, 12.5))) == 'Çizgi Uzunluk 12,5 mm · Yön 90°'
    assert entity_length(Circle((0, 0), 10)).startswith('Daire çevresi 62,832 mm · R 10 · Ø 20')
    quarter = Arc((10, 0), (0, 10), (0, 0), 10, 0, 90)
    assert entity_length(quarter) == 'Yay Uzunluk 15,708 mm · R 10 · Açı 90°'
    assert line_angle(Line((0, 0), (10, 0)), Line((0, 0), (10, 10))).startswith('Açı 45° · Dar açı 45°')
    assert line_angle(Line((0, 0), (10, 0)), Line((0, 5), (-10, 5))) == 'Çizgiler paralel · Açı 0°'
    with pytest.raises(ValueError, match='iki çizgi'):
        line_angle(Line((0, 0), (10, 0)), Circle((0, 0), 3))
    assert polygon_area([(0, 0), (40, 0), (40, 30), (0, 30)]) == 'Alan 1200 mm² · Çevre 140 mm · 4 köşe'
    with pytest.raises(ValueError, match='aynı doğru'):
        polygon_area([(0, 0), (10, 0), (20, 0)])


def test_info_tool_by_mouse_and_command_line(window, qtbot):
    square = (Line((0., 0.), (40., 0.)), Line((40., 0.), (40., 30.)), Line((40., 30.), (0., 30.)),
              Line((0., 30.), (0., 0.)), Circle((20., 15.), 5.))
    sketch = start(qtbot, window, square)
    history = len(sketch.past)
    send_command(qtbot, sketch, 'DIST')
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '@30,40')
    assert sketch.note.text().startswith('Mesafe 50 mm') and not sketch.pending

    send_command(qtbot, sketch, 'LEN')
    click(qtbot, sketch, (20., 10.))
    assert sketch.note.text().startswith('Daire çevresi 31,416 mm')

    send_command(qtbot, sketch, 'IA')                             # LibreCAD name
    click(qtbot, sketch, (20., 0.))
    click(qtbot, sketch, (40., 15.))
    assert sketch.note.text().startswith('Açı 90°')

    send_command(qtbot, sketch, 'AREA')
    for text in ('0,0', '40,0', '40,30', '0,30'):
        send_command(qtbot, sketch, text)
    send_command(qtbot, sketch, '')                              # Enter closes the polygon
    assert sketch.note.text().startswith('Alan 1200 mm² · Çevre 140 mm')
    for text in ('0,0', '40,0', '0,30', '0,0'):                  # or click the first corner again
        send_command(qtbot, sketch, text)
    assert sketch.note.text().startswith('Alan 600 mm²')
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, 'ESC')
    assert not sketch.pending
    assert sketch.entities == list(square) and len(sketch.past) == history     # measuring never changes the drawing


def test_point_to_entity_distance_by_mouse_and_command_line(window, qtbot):
    from modules.nesting.sketch_info import entity_distance
    detail, near = entity_distance(Circle((0, 0), 10), (30, 40))
    assert detail == 'Öğeye en kısa mesafe 40 mm · En yakın nokta 6; 8' and near == pytest.approx((6, 8))
    plate = (Line((0., 0.), (40., 0.)), Circle((20., 15.), 5.))
    sketch = start(qtbot, window, plate)
    history = len(sketch.past)
    send_command(qtbot, sketch, 'IP')
    click(qtbot, sketch, (20., 0.))                               # mouse: pick the line
    assert sketch.first_target is not None
    send_command(qtbot, sketch, '10,-8')                          # typed point
    assert sketch.note.text().startswith('Öğeye en kısa mesafe 8 mm · En yakın nokta 10; 0')
    send_command(qtbot, sketch, 'IP')
    click(qtbot, sketch, (25., 15.))                              # the circle
    send_command(qtbot, sketch, '20,30')
    assert sketch.note.text().startswith('Öğeye en kısa mesafe 10 mm · En yakın nokta 20; 20')
    send_command(qtbot, sketch, 'IP')
    click(qtbot, sketch, (20., 0.))
    send_command(qtbot, sketch, 'ESC')
    assert sketch.first_target is None
    assert sketch.entities == list(plate) and len(sketch.past) == history


def test_len_with_a_selection_reports_the_total_length(window, qtbot):
    from math import pi
    from modules.nesting.sketch_info import total_length
    assert total_length([Line((0, 0), (30, 40)), Circle((0, 0), 1)]) == f'Toplam uzunluk {50+2*pi:.3f} mm · 2 öğe'.replace('.', ',')
    plate = (Line((0., 0.), (40., 0.)), Line((40., 0.), (40., 30.)), Circle((20., 15.), 5.))
    sketch = start(qtbot, window, plate)
    send_command(qtbot, sketch, 'SA')
    send_command(qtbot, sketch, 'LEN')
    assert sketch.note.text() == f'Toplam uzunluk {70+10*pi:.3f} mm · 3 öğe'.replace('.', ',')
    assert sketch.active_tool == 'select' and len(sketch.selection.indices) == 3
