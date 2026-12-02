"""Verify manual edits and analytic curves through ordinary nesting entry points."""

from io import StringIO

import ezdxf
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QPushButton, QToolButton
from shapely.geometry import box

from .test_nesting_gui import window  # noqa: F401
from modules.nesting.dxf_export import export_dxf
from modules.nesting.geometry import placed
from modules.nesting.manual_layout import layout, new_copy, plate_choices, rotated_copy
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Placement, Sheet
from modules.nesting.sketch import Circle, Line, arc_through, drawn_part, fillet, rectangle
from modules.nesting.sketch_ui import SketchDialog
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


def test_sketch_menu_creates_a_part_without_losing_existing_placements(window,qtbot,monkeypatch):
    page = window.pages['nesting']
    page.project,part = manual_project(); part.quantity = 1
    page.sync_forms(); page.refresh()
    row = Placement(part.id,1,'sheet',1,125.,45.,0.)
    page.show_result(layout(page.project,[row]))

    def draw(dialog):
        dialog.code.setText('Çizim parçası')
        dialog.resize(820,560)
        dialog.show()
        qtbot.waitUntil(dialog.isVisible)
        assert {control.text() for control in dialog.tool_buttons.values()}=={
            'Çizgi','Daire','Yay (3 nokta)','Dikdörtgen','Köşe radyüsü'}
        commands = dialog.findChildren(QToolButton)
        assert len(commands)==10
        icons = [control.icon().pixmap(control.iconSize()).toImage() for control in commands]
        assert all(not image.isNull() for image in icons)
        assert all(image != other for index,image in enumerate(icons) for other in icons[:index])
        assert dialog.width()==820
        for control in commands:
            assert control.isVisible() and dialog.rect().contains(control.mapTo(dialog,control.rect().bottomRight()))
        dialog.tool_buttons['line'].click()
        for x,y in ((0,0),(60,0),(60,35),(0,35)):
            dialog.x.setValue(x); dialog.y.setValue(y)
            command = next(widget for widget in dialog.findChildren(QPushButton)
                           if widget.text()=='Noktayı işle')
            command.click()
        dialog.close_line.click()
        qtbot.mouseClick(dialog.tool_buttons['arc'],Qt.LeftButton)
        dialog.accept_point(15.,15.)
        assert dialog.active_tool=='arc' and dialog.pending
        qtbot.mouseClick(dialog.tool_buttons['fillet'],Qt.LeftButton)
        assert dialog.active_tool=='fillet' and not dialog.pending
        dialog.accept_point(0.,0.)
        qtbot.mouseClick(dialog.tool_buttons['circle'],Qt.LeftButton)
        dialog.accept_point(25.,15.)
        dialog.undo_button.click(); dialog.redo_button.click()
        dialog.save_part()
        return QDialog.Accepted if dialog.part is not None else QDialog.Rejected

    monkeypatch.setattr(SketchDialog,'exec',draw)
    qtbot.mouseClick(page.draw_part_button,Qt.LeftButton)
    assert page.project.parts[-1].code=='Çizim parçası'
    assert len(page.project.parts[-1].polygon.interiors)==1
    assert page.result.placements==[row] and page.result.unplaced==[page.project.parts[-1].id]
    assert validate_result(page.project,page.result,complete=False)
