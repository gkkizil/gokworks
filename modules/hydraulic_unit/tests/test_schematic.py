"""Ünite şeması: sonuç değerleri eleman üzerinde, durum işaretli; tıklama ilgili ayarı açar."""
from PySide6.QtCore import Qt

from gui_qt.app import create_application
from modules.hydraulic_unit.schematic import NODES, ORDER, Node, UnitSchematic


def test_labels_do_not_overlap_each_other_or_leave_the_canvas(qtbot):
    create_application([])
    w = UnitSchematic('dark'); qtbot.addWidget(w)
    w.set_nodes({key: Node('123,4 kW', 'öneri', 'success') for key in NODES})        # accumulator included
    rects = {key: w.label_rect(key) for key in ORDER}
    for a in ORDER:
        assert rects[a].left() >= 0 and rects[a].right() <= 1000 and rects[a].bottom() <= 356
        for b in ORDER:
            assert a == b or not rects[a].intersects(rects[b]), (a, b)
    for width in (560, 760, 1100):
        w.resize(width, 10); w.show(); qtbot.wait(10)
        assert w.height() == w.heightForWidth(width) and w.grab().height() == w.height()


def test_keyboard_selection_survives_the_pointer_leaving_or_moving_over_empty_space(qtbot):
    """Scrolling under a resting cursor makes Windows send leave/move events; focus selection must stay."""
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    create_application([])
    w = UnitSchematic('dark'); qtbot.addWidget(w); w.resize(900, 400); w.show()
    w.set_nodes({key: Node('1', '', 'success') for key in NODES if key != 'accumulator'})
    w.setFocus(); qtbot.waitUntil(w.hasFocus, timeout=2000)
    assert w.hover == 'cylinder'
    empty = QPointF(5, w.height()-5)
    QApplication.sendEvent(w, QMouseEvent(QEvent.MouseMove, empty, w.mapToGlobal(empty.toPoint()), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    QApplication.sendEvent(w, QEvent(QEvent.Leave))
    assert w.hover == 'cylinder'
    w.clearFocus(); qtbot.waitUntil(lambda: not w.hasFocus(), timeout=2000)
    assert w.hover is None                                                # without focus, pointer rules again


def test_a_scroll_bar_sized_width_change_does_not_move_the_height(qtbot):
    """A ~15 px narrowing (a scroll bar) must not change the height, or a page at the limit shakes."""
    create_application([])
    w = UnitSchematic('dark'); qtbot.addWidget(w); w.show()
    w.resize(900, 10); qtbot.wait(5); first = w.height()
    w.resize(885, first); qtbot.wait(5); assert w.height() == first
    w.resize(900, first); qtbot.wait(5); assert w.height() == first
    assert w.factor()*356 <= w.height()-8+1e-6                            # the drawing still fits the box
    w.resize(700, first); qtbot.wait(5); assert w.height() == w.heightForWidth(700) < first   # real resizes follow
