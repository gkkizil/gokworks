"""Test the CAD point-picking, command entry and XY canvas of the draft tab."""

import ezdxf
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QTimer, Qt
from PySide6.QtGui import QIcon, QMouseEvent
from PySide6.QtWidgets import QApplication

from modules.nesting.sketch import Arc, Circle, Line, distance, save_sketch_dxf
from modules.nesting.sketch_construction import construction, coordinate, fillet_pair, tangent_circle
from .test_manual_layout import switch_workspace
from .test_nesting_gui import window  # noqa: F401


def drawing(window,qtbot):
    page = window.pages['nesting']
    switch_workspace(page,qtbot,1)
    return page.drawing_page


def send_command(qtbot,sketch,text):
    sketch.command_input.setText(text)
    qtbot.keyClick(sketch.command_input,Qt.Key_Return)
    assert not sketch.command_input.text(),sketch.note.text()


def at(view,point):
    return view.mapFromScene(QPointF(point[0],-point[1]))


def move(view,pos):
    viewport = view.viewport()
    event = QMouseEvent(QEvent.MouseMove,QPointF(pos),QPointF(viewport.mapToGlobal(pos)),
                        Qt.NoButton,Qt.NoButton,Qt.NoModifier)
    QApplication.sendEvent(viewport,event)


def test_construction_methods_and_cad_coordinate_syntax_are_exact():
    assert coordinate('#12,5; -3,25',(100.,100.))==(12.5,-3.25)
    assert coordinate('80, 15',(100.,100.))==(80.,15.)
    assert coordinate('@40,-5',(20.,30.))==(60.,25.)
    assert coordinate('@25<90',(-20.,10.))==pytest.approx((-20.,35.))
    assert coordinate('10<180',(9.,9.))==pytest.approx((-10.,0.))
    with pytest.raises(ValueError):
        coordinate('NaN,0',(0.,0.))

    assert construction('circle','diameter_points',[(0.,0.),(20.,0.)],1)==[Circle((10.,0.),10.)]
    assert construction('circle','through_points',[(5.,0.),(0.,5.),(-5.,0.)],1)==[Circle((0.,0.),5.)]
    with pytest.raises(ValueError):
        construction('circle','through_points',[(0.,0.),(5.,0.),(10.,0.)],1)
    arc, = construction('arc','center_cw',[(0.,0.),(10.,0.),(0.,-25.)],1)
    assert arc.radius==10. and arc.sweep==-90. and arc.end==pytest.approx((0.,-10.))
    edges = construction('rectangle','rotated',[(0.,0.),(3.,4.),(-4.,3.)],1)
    assert [distance(edge.start,edge.end) for edge in edges]==pytest.approx([5.]*4)
    assert edges[-1].end==edges[0].start

    horizontal = Line((-20.,0.),(20.,0.))
    vertical = Line((0.,-20.),(0.,20.))
    assert tangent_circle(horizontal,(5.,0.),vertical,(0.,5.),2.)==Circle((2.,2.),2.)
    assert tangent_circle(horizontal,(0.,0.),Circle((0.,6.),2.),(0.,4.),2.)==Circle((0.,2.),2.)
    assert tangent_circle(Circle((0.,0.),2.),(2.,0.),Circle((10.,0.),2.),(8.,0.),3.)==Circle((5.,0.),3.)
    rounded = fillet_pair([horizontal,vertical],0,(9.,0.),1,(0.,9.),2.)
    assert rounded[0].end==horizontal.end and rounded[1].end==vertical.end
    assert rounded[2].radius==pytest.approx(2.)
    assert rounded[0].start==pytest.approx((2.,0.)) and rounded[1].start==pytest.approx((0.,2.))
    kept = fillet_pair([horizontal,vertical],0,(9.,0.),1,(0.,9.),2.,trim=False)
    assert kept[:2]==[horizontal,vertical] and kept[2]==rounded[2]


def test_default_circle_takes_two_mouse_points_and_accepts_typed_sizes(window,qtbot,tmp_path):
    sketch = drawing(window,qtbot)
    view = sketch.view
    sketch.snap.setChecked(False)
    qtbot.mouseClick(sketch.tool_buttons['circle'],Qt.LeftButton)
    center_pos = at(view,(20.,30.))
    edge_pos = at(view,(46.,40.))
    center,rim = view.world_at(center_pos),view.world_at(edge_pos)
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,pos=center_pos)
    assert not sketch.entities and sketch.pending==[center]
    move(view,edge_pos)
    radius = distance(center,rim)
    assert view.preview.path().boundingRect().width()==pytest.approx(2*radius)
    assert view.readout[1][0].startswith('X ') and view.readout[1][1].startswith('R ')
    assert not view.guide.path().isEmpty()
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,pos=edge_pos)
    assert sketch.entities==[Circle(center,radius)] and not sketch.pending
    assert not view.readout

    send_command(qtbot,sketch,'CIRCLE')
    send_command(qtbot,sketch,'80,40')
    send_command(qtbot,sketch,'D')
    assert sketch.radius_label.text()=='Çap (mm)'
    send_command(qtbot,sketch,'24')
    assert sketch.entities[-1]==Circle((80.,40.),12.)
    send_command(qtbot,sketch,'CIRCLE')
    send_command(qtbot,sketch,'120,40')
    send_command(qtbot,sketch,'R 8,5')
    assert sketch.entities[-1]==Circle((120.,40.),8.5)
    send_command(qtbot,sketch,'160,40')
    size_input = sketch.radius.lineEdit()
    size_input.setFocus()
    size_input.selectAll()
    qtbot.keyClicks(size_input,'6'+sketch.radius.locale().decimalPoint()+'25')
    qtbot.keyClick(size_input,Qt.Key_Return)
    assert sketch.entities[-1]==Circle((160.,40.),6.25)
    path = save_sketch_dxf(sketch.entities,tmp_path/'Exact circles.dxf')
    assert [entity.dxf.radius for entity in ezdxf.readfile(path).modelspace().query('CIRCLE')]==pytest.approx(
        [radius,12.,8.5,6.25])


def test_tool_menu_arc_entry_and_xy_rulers_follow_the_view(window,qtbot):
    sketch = drawing(window,qtbot)
    view = sketch.view
    circle = sketch.tool_buttons['circle']
    assert set(sketch.method_actions)=={'circle','arc','rectangle','fillet','trim','extend','transform','offset','polygon','dimension','text','line','info','curve','divide','point'}
    for actions in sketch.method_actions.values():
        assert sum(action.isChecked() for action in actions.values())==1
        icons = [action.icon().pixmap(20,20).toImage() for action in actions.values()]
        assert all(not image.isNull() for image in icons)
        assert all(image!=other for index,image in enumerate(icons) for other in icons[:index])
    observed = []

    def choose_two_points():
        menu = circle.menu()
        observed.append(menu.isVisible())
        if menu.isVisible():
            action = sketch.method_actions['circle']['diameter_points']
            qtbot.mouseClick(menu,Qt.LeftButton,pos=menu.actionGeometry(action).center())
            menu.close()

    QTimer.singleShot(40,choose_two_points)
    qtbot.mouseClick(circle,Qt.LeftButton,pos=QPoint(circle.width()-4,circle.height()//2))
    qtbot.waitUntil(lambda:bool(observed))
    assert observed==[True] and sketch.active_tool=='circle' and sketch.method=='diameter_points'
    assert sketch.method_actions['circle']['diameter_points'].text().startswith('☑')
    assert sketch.method_actions['circle']['center_point'].text().startswith('☐')
    send_command(qtbot,sketch,'0,0')
    send_command(qtbot,sketch,'20,0')
    assert sketch.entities[-1]==Circle((10.,0.),10.)
    send_command(qtbot,sketch,'C3')
    for text in ('40,10','50,20','60,10'):
        send_command(qtbot,sketch,text)
    assert sketch.entities[-1]==Circle((50.,10.),10.)
    sketch.method_actions['arc']['center_cw'].trigger()
    for text in ('0,50','10,50','90'):
        send_command(qtbot,sketch,text)
    assert isinstance(sketch.entities[-1],Arc) and sketch.entities[-1].sweep==-90.

    assert view.ruler_x.isVisible() and view.ruler_y.isVisible()
    assert view.ruler_x.height()>=20 and view.ruler_y.width()>=45
    assert view.world_at(at(view,(0.,30.)))[1]>view.world_at(at(view,(0.,10.)))[1]
    previous = view.ruler_x.grab().toImage()
    bar = view.horizontalScrollBar()
    bar.setValue(bar.value()+85)
    QApplication.processEvents()
    assert previous!=view.ruler_x.grab().toImage()
    move(view,at(view,(22.,30.)))
    assert view.readout is not None
    # Offscreen, the closed method menu leaves no active window or focus widget for shortcuts.
    window.activateWindow()
    view.setFocus()
    qtbot.waitUntil(lambda:QApplication.focusWidget() is view)
    qtbot.keyClick(view,Qt.Key_F12)
    assert view.readout is None and view.ruler_x.isVisible()
    qtbot.keyClick(view,Qt.Key_F12)
    assert view.readout is not None


def test_popup_renders_icons_and_checked_snap_settings(window,qtbot):
    sketch = drawing(window,qtbot)
    snap_menu = sketch.snap_menu
    distances = next(action.menu() for action in snap_menu.actions() if action.menu())
    for menu in (sketch.tool_buttons['circle'].menu(), snap_menu, distances):
        actions = [action for action in menu.actions() if not action.isSeparator()]
        assert all(action.isIconVisibleInMenu() and not action.icon().isNull() for action in actions)
        menu.popup(sketch.snap.mapToGlobal(QPoint(0,0)))
        try:
            qtbot.waitUntil(menu.isVisible)
            before = menu.grab().toImage()
            action = actions[0]
            original = action.icon()
            action.setIcon(QIcon())
            QApplication.processEvents()
            assert menu.grab().toImage() != before
            action.setIcon(original)
        finally:
            menu.close()
    actions = distances.actions()
    images = [action.icon().pixmap(20,20).toImage() for action in actions]
    assert all(image != other for index,image in enumerate(images) for other in images[:index])
    actions[-1].trigger()
    assert sketch.snap_radius == 14
    assert actions[-1].text().startswith('☑')
    assert sum(action.isChecked() for action in actions) == 1
    sketch.snap.setChecked(False)
    assert any(action.text() == '☐  Yakalama etkin' for action in snap_menu.actions())
    original = actions[-1].icon().pixmap(20,20).toImage()
    sketch.theme_changed('dark' if window.appearance == 'light' else 'light')
    assert actions[-1].icon().pixmap(20,20).toImage() != original


def test_typing_in_the_canvas_and_exact_relative_and_polar_segments(window,qtbot):
    sketch = drawing(window,qtbot)
    qtbot.keyClick(sketch.view,Qt.Key_L)
    assert sketch.command_input.text().casefold()=='l'
    qtbot.keyClick(sketch.command_input,Qt.Key_Return)
    assert sketch.active_tool=='line'
    for text in ('10,20','@40,0','@20<90','C'):
        send_command(qtbot,sketch,text)
    assert sketch.entities==[Line((10.,20.),(50.,20.)),Line((50.,20.),(50.,40.)),
                             Line((50.,40.),(10.,20.))]
    send_command(qtbot,sketch,'LINE')
    send_command(qtbot,sketch,'0,65')
    qtbot.keyClick(sketch.command_input,Qt.Key_F8)
    move(sketch.view,at(sketch.view,(27.,72.)))
    send_command(qtbot,sketch,'35')
    assert sketch.entities[-1]==Line((0.,65.),(35.,65.))


def test_tangent_circle_uses_the_sides_picked_on_the_canvas(window,qtbot):
    sketch = drawing(window,qtbot)
    view = sketch.view
    lines = [Line((0.,0.),(100.,0.)),Line((0.,0.),(0.,80.))]
    sketch.commit(lines)
    view.fit()
    send_command(qtbot,sketch,'TTR')
    send_command(qtbot,sketch,'R 9')
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,pos=at(view,(30.,0.)))
    assert sketch.first_target[0]==0 and not view.selected.path().isEmpty()
    target = at(view,(0.,25.))
    move(view,target)
    assert view.preview.path().boundingRect().width()==pytest.approx(18.)
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,pos=target)
    assert sketch.entities==[*lines,Circle((9.,9.),9.)]
    assert sketch.first_target is None and view.selected.path().isEmpty()


def test_question_mark_lists_commands_and_keys(window,qtbot):
    sketch = drawing(window,qtbot)
    send_command(qtbot,sketch,'?')
    help_text = sketch.note.text()
    assert all(word in help_text for word in ('L çizgi','@mesafe<açı','F8 Ortho','F3 nesne yakalama','U geri al'))
