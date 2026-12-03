"""Exercise CAD selection and committed edits through the real drawing tab."""

import ezdxf
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from modules.nesting.sketch import Arc, Circle, Line, arc_midpoint, arc_through, rectangle, save_sketch_dxf
from .test_manual_layout import switch_workspace
from .test_nesting_gui import window  # noqa: F401


def editor(window, qtbot, entities):
    nesting = window.pages['nesting']
    switch_workspace(nesting,qtbot,1)
    sketch = nesting.drawing_page
    sketch.commit(entities)
    sketch.view.fit()
    return sketch


def pointer(view, point):
    return view.mapFromScene(QPointF(point[0],-point[1]))


def click(qtbot, view, point, modifiers=Qt.NoModifier):
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,modifiers,pos=pointer(view,point))


def send_move(view, pos, modifiers=Qt.NoModifier):
    viewport = view.viewport()
    event = QMouseEvent(QEvent.MouseMove,QPointF(pos),QPointF(viewport.mapToGlobal(pos)),
                        Qt.NoButton,Qt.LeftButton,modifiers)
    QApplication.sendEvent(viewport,event)


def drag(qtbot, view, start, finish):
    begin, end = pointer(view,start), pointer(view,finish)
    qtbot.mousePress(view.viewport(),Qt.LeftButton,pos=begin)
    send_move(view,end)
    qtbot.mouseRelease(view.viewport(),Qt.LeftButton,pos=end)


def test_pick_move_group_preview_and_keyboard_history(window,qtbot):
    base = [*rectangle((0.,0.),(100.,65.)),Circle((145.,40.),15.)]
    sketch = editor(window,qtbot,base)
    view = sketch.view
    assert sketch.active_tool=='select' and not sketch.delete_button.isEnabled()
    click(qtbot,view,(42.,0.))
    assert sketch.selection.indices=={0}
    assert view.grips==((0.,0.),(100.,0.)) and '100 mm' in sketch.note.text()
    click(qtbot,view,(145.,55.),Qt.ControlModifier)
    assert sketch.selection.indices=={0,4}
    click(qtbot,view,(145.,55.),Qt.ControlModifier)
    assert sketch.selection.indices=={0}
    click(qtbot,view,(145.,55.),Qt.ControlModifier)
    history = len(sketch.past)

    start, finish = pointer(view,(42.,0.)), pointer(view,(50.,25.))
    qtbot.mousePress(view.viewport(),Qt.LeftButton,pos=start)
    send_move(view,finish)
    assert sketch.entities==base and len(sketch.past)==history
    assert view.edit_preview and not view.preview.path().isEmpty()
    qtbot.keyClick(view,Qt.Key_Escape)
    qtbot.mouseRelease(view.viewport(),Qt.LeftButton,pos=finish)
    assert sketch.entities==base and sketch.selection.indices=={0,4}
    assert not view.edit_preview and len(sketch.past)==history

    drag(qtbot,view,(42.,0.),(59.,18.))
    moved = sketch.entities.copy()
    assert moved[0].start==pytest.approx((17.,18.),abs=.5)
    assert moved[4].center==pytest.approx((162.,58.),abs=.5)
    assert moved[1:4]==base[1:4] and len(sketch.past)==history+1
    assert not view.edit_preview
    qtbot.keyClick(view,Qt.Key_Z,Qt.ControlModifier)
    assert sketch.entities==base and sketch.selection.indices=={0,4}
    sketch.redo_button.click()
    assert sketch.entities==moved and sketch.selection.indices=={0,4}
    sketch.ortho.click()
    drag(qtbot,view,(59.,18.),(79.,26.))
    assert sketch.entities[0].start[0]==pytest.approx(moved[0].start[0]+20.,abs=.5)
    assert sketch.entities[0].start[1]==moved[0].start[1]
    sketch.undo_button.click()
    sketch.ortho.click()
    assert sketch.entities==moved

    sketch.x.setValue(-1.375)
    sketch.y.setValue(2.25)
    sketch.coordinate_button.click()
    position = (moved[0].start[0]-1.375,moved[0].start[1]+2.25)
    assert sketch.entities[0].start==position
    qtbot.keyClick(view,Qt.Key_Up,Qt.ShiftModifier)
    assert sketch.entities[0].start==(position[0],position[1]+10.)
    qtbot.keyClick(view,Qt.Key_Delete)
    assert sketch.entities==base[1:4] and not sketch.selection.indices
    sketch.undo_button.click()
    assert len(sketch.entities)==5 and sketch.selection.indices=={0,4}


def test_directional_window_selects_strokes_and_double_click_selects_contour(window,qtbot):
    box = rectangle((125.,5.),(185.,55.))
    entities = [Line((-15.,30.),(120.,30.)),Line((40.,10.),(60.,10.)),Circle((52.,20.),40.),*box]
    sketch = editor(window,qtbot,entities)
    view = sketch.view

    drag(qtbot,view,(33.,43.),(72.,1.))
    assert sketch.selection.indices=={1}
    drag(qtbot,view,(72.,1.),(33.,43.))
    assert sketch.selection.indices=={0,1}  # The circle surrounds the window without crossing it.
    assert view.selection_window is None
    qtbot.mouseDClick(view.viewport(),Qt.LeftButton,pos=pointer(view,(155.,5.)))
    assert sketch.selection.indices=={3,4,5,6}
    qtbot.keyClick(view,Qt.Key_A,Qt.ControlModifier)
    assert sketch.selection.indices==set(range(7))
    qtbot.keyClick(view,Qt.Key_Escape)
    assert not sketch.selection.indices and not view.grips


def test_grips_keep_shared_contour_closed_and_preserve_exact_dxf_curves(window,qtbot,tmp_path):
    curved = arc_through((120.,0.),(140.,20.),(160.,0.))
    entities = [*rectangle((0.,0.),(85.,55.)),Circle((38.,24.),8.),curved]
    sketch = editor(window,qtbot,entities)
    view = sketch.view
    click(qtbot,view,(45.,0.))
    drag(qtbot,view,(0.,0.),(-12.,-10.))
    corner = sketch.entities[0].start
    assert corner==pytest.approx((-12.,-10.),abs=.5)
    assert sketch.entities[3].end==corner and sketch.entities[1:3]==entities[1:3]
    assert len(sketch.past)==2

    click(qtbot,view,(38.,32.))
    drag(qtbot,view,(46.,24.),(51.,24.))
    circle = sketch.entities[4]
    assert circle.center==(38.,24.) and circle.radius==pytest.approx(13.,abs=.5)
    click(qtbot,view,(140.,20.))
    drag(qtbot,view,(140.,20.),(140.,32.))
    arc = sketch.entities[5]
    assert isinstance(arc,Arc) and (arc.start,arc.end)==(curved.start,curved.end)
    assert arc_midpoint(arc)==pytest.approx((140.,32.),abs=.5)

    path = save_sketch_dxf(sketch.entities,tmp_path/'Edited.dxf')
    model = ezdxf.readfile(path).modelspace()
    assert model.query('CIRCLE')[0].dxf.radius==pytest.approx(circle.radius)
    assert model.query('ARC')[0].dxf.radius==pytest.approx(arc.radius)
    sketch.delete_button.click()
    sketch.transfer_button.click()
    page = window.pages['nesting']
    assert page.work_tabs.currentWidget() is page.placement_page, sketch.note.text()
    assert len(page.project.parts[-1].polygon.interiors)==1
