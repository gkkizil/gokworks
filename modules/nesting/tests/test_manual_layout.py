"""Verify manual edits and analytic curves through ordinary nesting entry points."""

from io import StringIO

import ezdxf
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QToolButton
from shapely.geometry import box

from .test_nesting_gui import window  # noqa: F401
from modules.nesting.dxf_export import export_dxf
from modules.nesting.geometry import placed
from modules.nesting.manual_layout import DragProbe, layout, new_copy, plate_choices, rotated_copy
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Placement, Sheet
from modules.nesting.sketch import Circle, Line, arc_through, drawn_part, fillet, rectangle
from modules.nesting.storage import load_project, save_project
from modules.nesting.ui_widgets import Editor
from modules.nesting.validation import validate_result


def manual_project():
    project = new_project()
    part = Part.create('Braket',box(0,0,40,30),quantity=2)
    project.parts = [part]
    project.sheets = [Sheet('sheet','Test sacı',240,180,stock=2)]
    return project,part


def test_manual_part_numbers_stock_and_rotations_share_native_contract():
    project,part = manual_project()
    first = new_copy(project,None,part.id,('sheet',1),55,55)
    starting = layout(project,[first]); assert validate_result(project,starting,complete=False)
    assert list((row.id,n,used) for row,n,used in plate_choices(project,starting)) == [
        ('sheet',1,True),('sheet',2,False)]
    second = new_copy(project,starting,part.id,('sheet',2),85,85)
    assert second.instance==2
    assert validate_result(project,layout(project,[first,second]))
    rotated = rotated_copy(project,second)
    assert rotated.angle==90
    assert placed(part,rotated).centroid.equals_exact(placed(part,second).centroid,1e-7)
    part.grain_locked = True
    with pytest.raises(ValueError,match='hadde'):
        validate_result(project,layout(project,[first,rotated]))


def test_drag_snap_uses_cutting_gap_and_preserves_remnant_holes():
    project,part = manual_project()
    project.options.margin = 4
    project.options.gap = 1
    project.options.kerf = 2
    part.curve_tolerance = .1
    first = Placement(part.id,1,'sheet',1,20,20,0)
    second = Placement(part.id,2,'sheet',1,100,20,0)
    result = layout(project,[first,second])
    probe = DragProbe(project,result,('sheet',1),(part.id,1))
    dx,dy,error,hint = probe.preview(36.5,0,3)
    assert (dx,dy) == pytest.approx((37.8,0))
    assert not error and 'Parça aralığı' in hint
    assert probe.preview(36.5,0,0) == (36.5,0,'','')
    assert 'çakışma' in probe.preview(80,0,3)[2]
    dx,dy,error,hint = probe.preview(-16,0,3)
    assert (dx,dy) == pytest.approx((-14.9,0))
    assert not error and 'Sac kenarı' in hint

    outline = box(0,0,240,180).difference(box(78,65,112,125))
    project.sheets[0] = project.sheets[0].with_outline(outline,geometry_error=.2)
    probe = DragProbe(project,layout(project,[first,second]),('sheet',1),(part.id,1))
    assert 'kenar payı' in probe.preview(40,60,3)[2]
    dx,dy,error,hint = probe.preview(11,65,3)
    assert (dx,dy) == pytest.approx((12.7,65))
    assert not error and 'Artık sac kenarı' in hint


def test_drawn_lines_tangent_fillet_and_circle_survive_project_and_analytic_dxf(tmp_path):
    outline = rectangle((0.,0.),(80.,50.))
    rounded = fillet(outline,(0.,0.),5.)
    assert rounded[-1].radius==pytest.approx(5.)
    curve = arc_through((50.,30.),(25.,55.),(0.,30.))
    assert curve.radius==pytest.approx(25.) and curve.sweep==pytest.approx(180.)
    with pytest.raises(ValueError,match='sığmıyor'):
        fillet(outline,(0.,0.),100.)
    with pytest.raises(ValueError):
        drawn_part([Line((0.,0.),(20.,0.))],'Açık','S235JR',2.,1)
    part = drawn_part([*rounded,Circle((40.,25.),6.)],'Köşeli','S235JR',2.,1)
    assert len(part.polygon.interiors)==1
    originals = ezdxf.read(StringIO(part.original_dxf)).modelspace()
    assert [entity.dxf.radius for entity in originals.query('ARC')]==pytest.approx([5.])
    project,_ = manual_project(); project.parts = [part]
    result = layout(project,[Placement(part.id,1,'sheet',1,100.,25.,90.)])
    source = tmp_path/'sketch.goknest.json'; save_project(project,source,result)
    restored,plan = load_project(source)
    assert plan.placements==result.placements and validate_result(restored,plan)
    paths = export_dxf(restored,plan,tmp_path/'export')
    model = ezdxf.readfile(paths[0]).modelspace()
    assert [obj.dxf.radius for obj in model.query('ARC[layer=="PART_OUTER"]')]==pytest.approx([5.])
    assert [obj.dxf.radius for obj in model.query('CIRCLE[layer=="PART_INNER"]')]==pytest.approx([6.])


def test_manual_button_canvas_drag_collision_and_cross_plate_edit(window,qtbot,tmp_path,monkeypatch):
    page = window.pages['nesting']
    page.project,part = manual_project()
    page.project.options.seconds = 42.
    page.sync_forms(); page.refresh(); page.select_canvas_part(part.id)
    qtbot.mouseClick(page.manual_button,Qt.LeftButton)
    assert page.manual.active and page.canvas.mode=='layout' and page.result is None
    assert page.sheet_tabs.tabText(0)=='Boş levha' and page.selected_sheet_key()==('sheet',1)
    assert page.selected_part_ids()=={part.id}

    def point(x,y):
        return page.canvas.mapFromScene(QPointF(x,-y))

    for x in (50,140):
        qtbot.keyClick(page.canvas,Qt.Key_P)
        qtbot.mouseClick(page.canvas.viewport(),Qt.LeftButton,pos=point(x,60))
    assert len(page.result.placements)==2 and page.dxf_button.isEnabled()
    assert validate_result(page.project,page.result)
    before = page.result
    qtbot.mousePress(page.canvas.viewport(),Qt.LeftButton,pos=point(50,60))
    qtbot.mouseMove(page.canvas.viewport(),pos=point(140,60))
    qtbot.waitUntil(page.canvas.drag_note.isVisible)
    assert 'çakışma' in page.canvas.drag_note.text()
    assert page.result is before
    qtbot.mouseRelease(page.canvas.viewport(),Qt.LeftButton,pos=point(140,60))
    assert page.result is before and 'çakışma' in page.status_text
    qtbot.mousePress(page.canvas.viewport(),Qt.LeftButton,pos=point(50,60))
    qtbot.mouseMove(page.canvas.viewport(),pos=point(50,123))
    qtbot.mouseRelease(page.canvas.viewport(),Qt.LeftButton,pos=point(50,123))
    assert page.result.placements[0].y==pytest.approx(before.placements[0].y+63,abs=1.)
    qtbot.keyClick(page.canvas,Qt.Key_R)
    assert page.result.placements[0].angle==90
    after = page.result
    qtbot.keyClick(page.canvas,Qt.Key_Z,Qt.ControlModifier)
    assert page.result.placements[0].angle==0
    page.manual.redo_action.trigger()
    assert page.result is after

    def numeric(dialog):
        dialog.form.fields['plate'].setCurrentIndex(1)
        dialog.form.fields['x'].setText('85,250')
        dialog.form.fields['y'].setText('30')
        dialog.submit()
        return dialog.result()

    monkeypatch.setattr(Editor,'exec',numeric)
    page.manual.position.trigger()
    assert page.result.placements[0].sheet_number==2 and page.result.placements[0].x==85.25
    assert page.canvas.key==('sheet',2) and validate_result(page.project,page.result)
    qtbot.keyClick(page.canvas,Qt.Key_Delete)
    assert page.result.unplaced==[part.id] and not page.dxf_button.isEnabled()
    page.manual.undo_action.trigger()
    before_save = page.result.placements
    target = tmp_path/'manual.goknest.json'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(target),''))
    page.save_project(); qtbot.waitUntil(lambda:not window.jobs.busy,timeout=8000)
    saved_project,saved = load_project(target)
    assert saved_project.options.seconds==42.
    assert saved.engine=='Elle yerleşim' and saved.placements==before_save
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *args:(str(target),''))
    page.open_project(); qtbot.waitUntil(lambda:not window.jobs.busy,timeout=8000)
    assert not page.manual.active and page.result.placements==before_save
    page.manual_button.click()
    assert page.manual.active and validate_result(page.project,page.result)
    page.form.set_value('gap','7')
    assert not page.manual.active and page.result is None and page.sheet_tabs.count()==0


def switch_workspace(page,qtbot,index):
    tabs = page.work_tabs.tabBar()
    qtbot.mouseClick(tabs,Qt.LeftButton,pos=tabs.tabRect(index).center())


def test_sketch_tab_saves_dxf_and_transfers_via_separate_actions(window,qtbot,tmp_path,monkeypatch):
    page = window.pages['nesting']
    page.project,part = manual_project(); part.quantity = 1
    page.sync_forms(); page.refresh()
    row = Placement(part.id,1,'sheet',1,125.,45.,0.)
    page.show_result(layout(page.project,[row]))

    assert [page.work_tabs.tabText(index) for index in range(page.work_tabs.count())]==['Yerleşim','Çizim']
    assert page.workspace.isVisible()
    assert window.property_dock.isVisible()==(window.width()>=1320)
    switch_workspace(page,qtbot,1)
    sketch = page.drawing_page
    assert page.work_tabs.currentWidget() is sketch and sketch.window() is window
    assert sketch.isVisible() and not page.workspace.isVisible()
    assert QApplication.activeModalWidget() is None and not window.property_dock.isVisible()
    assert window.inspector_requested
    assert {control.text() for control in sketch.tool_buttons.values()}=={
        'Seç','Çizgi','Daire','Yay','Dikdörtgen','Çokgen','Eğri','Köşe','Kırp','Uzat','Dönüştür','Ötele','Böl','Ölçü','Yazı','Bilgi','Nokta'}
    commands = sketch.findChildren(QToolButton)
    assert len(commands)==26
    icons = [control.icon().pixmap(control.iconSize()).toImage() for control in commands]
    assert all(not image.isNull() for image in icons)
    assert all(image != other for index,image in enumerate(icons) for other in icons[:index])
    for theme in ('light','dark'):
        window.set_theme(theme)
        window.resize(820,560); qtbot.wait(60)
        assert sketch.view.height()>=105
        contextual = [sketch.close_line]          # shown only while the line tool is active
        for control in [c for c in commands if c not in contextual] + [sketch.save_button,sketch.transfer_button]:
            assert control.isVisible() and sketch.rect().contains(control.mapTo(sketch,control.rect().bottomRight()))
        assert not sketch.close_line.isVisible()
    sketch.code.setText('Çizim parçası')
    qtbot.mouseClick(sketch.tool_buttons['line'],Qt.LeftButton)
    assert sketch.close_line.isVisible() and sketch.rect().contains(
        sketch.close_line.mapTo(sketch,sketch.close_line.rect().bottomRight()))
    command = sketch.coordinate_button
    for x,y in ((0,0),(60,0),(60,35),(0,35)):
        sketch.x.setValue(x); sketch.y.setValue(y)
        command.click()
    qtbot.mouseClick(sketch.transfer_button,Qt.LeftButton)
    assert page.work_tabs.currentWidget() is sketch and page.project.parts==[part]
    sketch.close_line.click()
    qtbot.mouseClick(sketch.tool_buttons['arc'],Qt.LeftButton)
    sketch.accept_point(15.,15.)
    assert sketch.active_tool=='arc' and sketch.pending
    qtbot.mouseClick(sketch.tool_buttons['fillet'],Qt.LeftButton)
    assert sketch.active_tool=='fillet' and not sketch.pending
    sketch.accept_point(20.,0.)
    sketch.accept_point(0.,15.)
    qtbot.mouseClick(sketch.tool_buttons['circle'],Qt.LeftButton)
    sketch.accept_point(25.,15.)
    sketch.accept_point(30.,15.)
    sketch.undo_button.click(); sketch.redo_button.click()
    entities = sketch.entities.copy()
    switch_workspace(page,qtbot,0)
    assert page.workspace.isVisible() and not sketch.isVisible() and page.result.placements==[row]
    switch_workspace(page,qtbot,1)
    assert sketch.entities==entities and sketch.code.text()=='Çizim parçası'

    target = tmp_path/'çizim.dxf'
    monkeypatch.setattr(QFileDialog,'exec',lambda _:QDialog.Rejected)
    sketch.save_button.click()
    assert not target.exists() and sketch.entities==entities
    monkeypatch.setattr(QFileDialog,'exec',lambda _:QDialog.Accepted)
    monkeypatch.setattr(QFileDialog,'selectedFiles',lambda _:[str(target)])
    qtbot.mouseClick(sketch.save_button,Qt.LeftButton)
    saved = ezdxf.readfile(target)
    assert saved.units==ezdxf.units.MM
    assert len(saved.modelspace().query('ARC'))==1 and len(saved.modelspace().query('CIRCLE'))==1
    assert page.work_tabs.currentWidget() is sketch and page.project.parts==[part]
    assert page.result.placements==[row] and page.dxf_button.isEnabled()

    qtbot.mouseClick(sketch.transfer_button,Qt.LeftButton)
    assert page.work_tabs.currentWidget() is page.placement_page and page.workspace.isVisible()
    assert page.project.parts[-1].code=='Çizim parçası'
    assert len(page.project.parts[-1].polygon.interiors)==1
    assert page.selected_part_ids()=={page.project.parts[-1].id}
    assert page.result.placements==[row] and page.result.unplaced==[page.project.parts[-1].id]
    assert validate_result(page.project,page.result,complete=False)
    switch_workspace(page,qtbot,1)
    assert sketch.entities==entities
    qtbot.mouseClick(sketch.transfer_button,Qt.LeftButton)
    assert len(page.project.parts)==2 and 'zaten aktarıldı' in sketch.note.text()
    after_transfer = tmp_path/'aktarılan.dxf'
    monkeypatch.setattr(QFileDialog,'selectedFiles',lambda _:[str(after_transfer)])
    sketch.save_button.click()
    assert len(ezdxf.readfile(after_transfer).modelspace().query('ARC CIRCLE'))==2
    sketch.clear_button.click(); assert not sketch.entities
    sketch.undo_button.click(); assert sketch.entities==entities


def test_ortho_constrains_mouse_preview_and_lines_with_shift_override(window,qtbot):
    page = window.pages['nesting']
    switch_workspace(page,qtbot,1)
    sketch = page.drawing_page
    view = sketch.view
    qtbot.mouseClick(sketch.tool_buttons['line'],Qt.LeftButton)
    assert not sketch.ortho.isChecked()
    sketch.snap.setChecked(False)
    sketch.accept_point(0.,0.)
    qtbot.keyClick(view,Qt.Key_F8)
    assert sketch.ortho.isChecked()

    def pointer(x,y):
        return view.mapFromScene(QPointF(x,-y))

    viewport = view.viewport()
    target = pointer(50.,20.)
    move = QMouseEvent(QEvent.MouseMove,QPointF(target),QPointF(viewport.mapToGlobal(target)),
                       Qt.NoButton,Qt.NoButton,Qt.NoModifier)
    QApplication.sendEvent(viewport,move)
    ghost = view.preview.path()
    assert ghost.elementCount()==2 and ghost.elementAt(1).y==0.
    qtbot.keyPress(view,Qt.Key_Shift)
    assert view.preview.path().elementAt(1).y!=0.
    qtbot.keyRelease(view,Qt.Key_Shift)
    assert view.preview.path().elementAt(1).y==0.
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,pos=pointer(50.,20.))
    first = sketch.entities[-1]
    assert first.end[0]==pytest.approx(50.,abs=1.) and first.end[1]==0.
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,pos=pointer(60.,40.))
    second = sketch.entities[-1]
    assert second.end[0]==first.end[0] and second.end[1]==pytest.approx(40.,abs=1.)
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,Qt.ShiftModifier,pos=pointer(90.,65.))
    assert sketch.entities[-1].end==pytest.approx((90.,65.),abs=1.)
    qtbot.keyClick(view,Qt.Key_F8)
    assert not sketch.ortho.isChecked()
    qtbot.mouseClick(view.viewport(),Qt.LeftButton,Qt.ShiftModifier,pos=pointer(120.,73.))
    assert sketch.entities[-1].end[1]==sketch.entities[-2].end[1]
