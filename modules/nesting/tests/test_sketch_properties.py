"""Özellikler (LibreCAD mp): edit the numbers of one selected line, arc or circle."""

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from modules.nesting.sketch import Arc, Circle, Line
from modules.nesting.sketch_properties import properties, with_properties
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import start

approx = pytest.approx


def test_properties_rebuild_valid_entities_without_qt():
    edge = Line((0., 0.), (10., 0.))
    assert [key for key, _title, _value in properties(edge)] == ['x1', 'y1', 'x2', 'y2']
    assert with_properties(edge, {'y2': 5.}) == Line((0., 0.), (10., 5.))
    assert with_properties(Circle((0., 0.), 5.), {'radius': 8., 'cx': 2.}) == Circle((2., 0.), 8.)
    arc = with_properties(Arc((5., 0.), (0., 5.), (0., 0.), 5., 0., 90.), {'angle': 90., 'sweep': -45.})
    assert arc.angle == 90. and arc.sweep == -45. and arc.start == approx((0., 5.))
    assert arc.end == approx((5*2**-.5, 5*2**-.5))
    with pytest.raises(ValueError, match='farklı'):
        with_properties(edge, {'x2': 0.})
    with pytest.raises(ValueError, match='Yarıçap'):
        with_properties(Circle((0., 0.), 5.), {'radius': 0.})
    with pytest.raises(ValueError, match='Yay açısı'):
        with_properties(Arc((5., 0.), (0., 5.), (0., 0.), 5., 0., 90.), {'sweep': 360.})
    with pytest.raises(ValueError, match='Bilinmeyen'):
        with_properties(edge, {'radius': 3.})


def typed(qtbot, sketch, text):
    sketch.command_input.setText(text)
    qtbot.keyClick(sketch.command_input, Qt.Key_Return)


def test_mp_edits_the_selected_entity_with_undo(window, qtbot):
    sketch = start(qtbot, window, (Line((0., 0.), (40., 0.)), Circle((20., 20.), 5.)))
    typed(qtbot, sketch, 'MP')
    assert 'Seç aracıyla' in sketch.note.text()
    send_command(qtbot, sketch, 'SEÇ')
    sketch.selection.select([1])

    def fill():
        dialog = QApplication.activeModalWidget()
        dialog.fields['radius'].setValue(7.5)
        dialog.accept()
    QTimer.singleShot(50, fill)
    send_command(qtbot, sketch, 'MP')
    assert sketch.entities[1] == Circle((20., 20.), 7.5) and sketch.selection.indices == {1}
    sketch.undo()
    assert sketch.entities[1] == Circle((20., 20.), 5.)
    sketch.selection.select([0, 1])
    typed(qtbot, sketch, 'MP')
    assert 'tek bir öğe' in sketch.note.text()


def test_ellipse_properties_round_trip_and_edit():
    from math import pi
    from pytest import approx
    from modules.nesting.sketch import ellipse, spline_through
    from modules.nesting.sketch_properties import properties, with_properties
    curve = ellipse((10, 5), (40, 5), (10, 15))
    values = {key: value for key, _label, value in properties(curve)}
    assert values == {'cx': approx(10), 'cy': approx(5), 'rx': approx(30), 'ry': approx(10), 'turn': approx(0)}
    turned = with_properties(curve, {'turn': 90, 'rx': 20})
    assert turned.definition == (approx((10, 5)), approx((10, 25)), approx((0, 5)))
    arc = ellipse((0, 0), (30, 0), (0, 10), (0., pi/2))
    assert with_properties(arc, {'end': 180}).end == approx((-30, 0))
    import pytest
    with pytest.raises(ValueError, match='Spline'):
        properties(spline_through([(0, 0), (5, 5), (10, 0)]))
