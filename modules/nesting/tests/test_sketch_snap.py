"""Check object snaps analytically and through the drawing status bar."""

from math import pi

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from modules.nesting.sketch import Circle, Line, arc_through, rectangle
from modules.nesting.sketch_snap import SNAP_MODES, snap_point
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_selection import editor, pointer


def test_discrete_snaps_centroid_and_exact_perpendicular_and_tangent():
    line = Line((0.,0.),(100.,0.))
    circle = Circle((0.,0.),5.)
    upper_arc = arc_through((10.,0.),(0.,10.),(-10.,0.))
    bottom = Line((10.,0.),(-10.,0.))

    assert snap_point((.6,.5),[line],{'nearest','endpoint'},1.).point==(0.,0.)
    assert snap_point((49.5,.3),[line],{'midpoint'},1.).point==(50.,0.)
    assert snap_point((.2,.3),[circle],{'center'},1.).point==(0.,0.)
    assert snap_point((-.1,10.1),[upper_arc],{'quadrant'},1.).point==pytest.approx((0.,10.))
    assert snap_point((0.,-9.9),[upper_arc],{'quadrant'},1.) is None
    centroid = snap_point((0.,4.2),[upper_arc,bottom],{'centroid'},1.)
    assert centroid.point==pytest.approx((0.,40/(3*pi)),abs=1e-9)
    assert snap_point((2.1,1.1),rectangle((0.,0.),(4.,2.)),{'centroid'},1.).point==(2.,1.)
    assert snap_point((0.,4.2),[upper_arc],{'centroid'},1.) is None
    foot = snap_point((39.1,.2),[line],{'perpendicular'},1.,reference=(39.,25.))
    assert foot.point==(39.,0.)
    tangent = snap_point((2.,4.6),[circle],{'tangent'},1.,reference=(13.,0.))
    assert tangent.point==pytest.approx((25/13,60/13))
    assert snap_point((2.,4.6),[circle],{'tangent'},1.,reference=(2.,0.)) is None


def test_intersections_use_finite_analytical_curves_and_respect_ortho():
    horizontal = Line((-10.,0.),(10.,0.))
    vertical = Line((2.,-10.),(2.,10.))
    circle = Circle((0.,0.),5.)
    right_circle = Circle((6.,0.),5.)
    arc = arc_through((5.,0.),(0.,5.),(-5.,0.))
    assert snap_point((1.9,.3),[horizontal,vertical],{'intersection'},.7).point==(2.,0.)
    assert snap_point((5.1,.2),[horizontal,circle],{'intersection'},.7).point==(5.,0.)
    assert snap_point((3.1,4.2),[circle,right_circle],{'intersection'},.7).point==pytest.approx((3.,4.))
    assert snap_point((3.,-4.1),[arc,right_circle],{'intersection'},.7) is None
    assert snap_point((2.1,.4),[horizontal,vertical],{'intersection'},.7,axis=1) is None
    assert snap_point((2.1,0.),[horizontal,vertical],{'intersection'},.7,axis=1).point==(2.,0.)


def test_status_bar_menu_and_f3_change_the_cursor_and_the_inserted_point(window,qtbot):
    base = Line((0.,0.),(100.,0.))
    sketch = editor(window,qtbot,[base,Circle((145.,36.),13.)])
    qtbot.mouseClick(sketch.tool_buttons['line'],Qt.LeftButton)
    view = sketch.view
    assert set(sketch.snap_actions)==set(SNAP_MODES)
    assert all(not action.icon().isNull() for action in sketch.snap_actions.values())
    midpoint = sketch.snap_actions['midpoint']
    assert midpoint.isChecked() and midpoint.text().startswith('☑')

    # Activate the split arrow, then disable midpoints through the actual popup.
    displayed = []
    def toggle_midpoint_from_menu():
        menu = sketch.snap_menu
        displayed.append(menu.isVisible())
        if menu.isVisible():
            rect = menu.actionGeometry(sketch.snap_actions['midpoint'])
            qtbot.mouseClick(menu,Qt.LeftButton,pos=rect.center())
            menu.close()
    QTimer.singleShot(40,toggle_midpoint_from_menu)
    qtbot.mouseClick(sketch.snap,Qt.LeftButton,pos=QPoint(sketch.snap.width()-5,sketch.snap.height()//2))
    qtbot.waitUntil(lambda:bool(displayed))
    assert displayed==[True] and not midpoint.isChecked() and midpoint.text().startswith('☐')
    assert 'midpoint' not in window.settings.get('nesting_sketch_snap_modes')
    sketch.snap_actions['midpoint'].trigger()

    target = pointer(view,(50.4,.3))
    viewport = view.viewport()
    event = QMouseEvent(QEvent.MouseMove,QPointF(target),QPointF(viewport.mapToGlobal(target)),
                        Qt.NoButton,Qt.NoButton,Qt.NoModifier)
    QApplication.sendEvent(viewport,event)
    assert view.snap_marker.point==(50.,0.) and 'Orta nokta' in sketch.cursor_position.text()
    qtbot.keyClick(view,Qt.Key_F3)
    assert not sketch.snap.isChecked() and view.snap_marker is None
    qtbot.keyClick(view,Qt.Key_F3)
    assert sketch.snap.isChecked() and view.snap_marker.mode=='midpoint'
    qtbot.mouseClick(viewport,Qt.LeftButton,pos=target)
    assert sketch.pending==[(50.,0.)]
    qtbot.keyClick(view,Qt.Key_F8)
    qtbot.mouseClick(viewport,Qt.LeftButton,pos=pointer(view,(105.,14.)))
    assert sketch.entities[-1].end[1]==0.
