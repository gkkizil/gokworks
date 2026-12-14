from dataclasses import asdict
import json
from copy import deepcopy

from gui_qt.app import MainWindow
from modules.nesting.ui_widgets import Editor
from .test_nesting_gui import window  # noqa: F401
from modules.nesting.materials import new_project


def add_sheet(page,monkeypatch):
    def accept(dialog):
        for key,value in dict(name='Paslanmaz stok',width='1500',height='3000',thickness='4',
                              stock='17',price_kg='145',price_sheet='12000',pricing='TL/levha',grain_angle='90').items():
            dialog.form.set_value(key,value)
        material=next(label for label,key in dialog.form.material_ids.items() if key=='AISI 304')
        dialog.form.set_value('material',material)
        dialog.submit();return dialog.result()
    monkeypatch.setattr(Editor,'exec',accept)
    page.edit_sheet(new=True)
    return page.project.sheets[-1]


def test_added_sheet_survives_new_project_with_all_properties(window,monkeypatch):
    page=window.pages['nesting'];sheet=add_sheet(page,monkeypatch);expected=asdict(sheet)
    page.new_project()
    assert asdict(page.project.sheet(sheet.id))==expected
    assert page.project.sheet(sheet.id).grain_angle==90
    assert not page.project.parts and not page.imports
    page.project.sheet(sheet.id).stock=0
    page.new_project()
    assert page.project.sheet(sheet.id).stock==17


def test_stock_is_written_automatically_and_restored_after_restart(window,qtbot,monkeypatch):
    page=window.pages['nesting'];sheet=add_sheet(page,monkeypatch)
    # No explicit project save or SettingsStore.flush call.
    saved=json.loads(window.settings.path.read_text())
    assert any(s['id']==sheet.id for s in saved['nesting_stock_library']['sheets'])
    reopened=MainWindow(window.settings.path);qtbot.addWidget(reopened)
    try:
        assert asdict(reopened.pages['nesting'].project.sheet(sheet.id))==asdict(sheet)
    finally:reopened.close()


def test_inspector_changes_and_zero_stock_are_remembered(window):
    page=window.pages['nesting'];sheet=page.project.sheets[0];inspector=page.inspector
    inspector.sheet_form.set_value('width','900')
    inspector.sheet_form.set_value('stock','0')
    assert inspector.apply_sheet()
    page.new_project()
    assert page.project.sheet(sheet.id).width==900 and page.project.sheet(sheet.id).stock==0


def test_loading_an_old_project_does_not_replace_shared_stock(window,monkeypatch):
    page=window.pages['nesting'];sheet=add_sheet(page,monkeypatch)
    saved=deepcopy(window.settings.get('nesting_stock_library'))
    old=new_project();old.sheets[0].width=444
    page.handle_events([('nest_project',(old,None,[],None))])
    assert page.project.sheets[0].width==444 and window.settings.get('nesting_stock_library')==saved
    page.new_project()
    assert page.project.sheet(sheet.id).width==1500


def test_removing_every_sheet_keeps_new_project_empty(window,monkeypatch):
    page=window.pages['nesting'];add_sheet(page,monkeypatch)
    while page.project.sheets:
        page.sheet_table.selectRow(0);page.remove_sheet()
    page.new_project()
    assert not page.project.sheets


def test_save_failure_is_visible_and_keeps_the_current_sheet(window,monkeypatch):
    page=window.pages['nesting']
    with monkeypatch.context() as fault:
        fault.setattr(window.settings,'flush',lambda:False)
        sheet=add_sheet(page,monkeypatch)
        assert page.project.sheet(sheet.id).stock==17
        assert 'kaydedilemedi' in page.status_text and window.settings.dirty


def test_corrupt_library_is_not_overwritten_by_a_stock_edit(window,monkeypatch):
    page=window.pages['nesting'];broken={'version':999,'sheets':[]}
    window.settings.set('nesting_stock_library',broken)
    add_sheet(page,monkeypatch)
    assert window.settings.get('nesting_stock_library')==broken
    assert 'kaydedilemedi' in page.status_text


def test_remnant_stock_dialog_imports_persists_and_previews_the_void(window,qtbot,monkeypatch,tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QGraphicsPathItem
    from .test_remnant_stock import OUTLINE, write_dxf

    page = window.pages['nesting']
    source = tmp_path/'artık sac.dxf'
    write_dxf(source,OUTLINE)
    existing = len(page.project.sheets)

    def accept(dialog):
        dialog.form.set_value('shape','DXF/DWG konturu')
        dialog.form.set_value('outline',source)
        assert dialog.form.value('stock')=='1'
        dialog.submit()
        return dialog.result()

    monkeypatch.setattr(Editor,'exec',accept)
    page.edit_sheet(new=True)
    qtbot.waitUntil(lambda:len(page.project.sheets)==existing+1 and not page.busy,timeout=6000)
    sheet = page.project.sheets[-1]
    assert sheet.polygon.equals(OUTLINE) and sheet.stock==1
    assert page.preview_target==('stock',sheet.id)
    page.new_project()
    remnant = page.project.sheet(sheet.id)
    assert remnant.polygon.equals(OUTLINE)
    page.inspector.sheet.setCurrentIndex(page.inspector.sheet.findData(sheet.id))
    assert page.inspector.sheet_form.fields['width'].isReadOnly()
    page.canvas.render_stock(page.project,remnant)
    boundary, = [item for item in page.canvas.scene().items()
                 if isinstance(item,QGraphicsPathItem) and item.zValue()==-3]
    assert boundary.path().contains(QPointF(5,-5))
    assert not boundary.path().contains(QPointF(15,-15))


def test_completed_cut_command_requires_confirmation_and_updates_next_job(window,qtbot,monkeypatch,tmp_path):
    import csv
    from openpyxl import load_workbook
    from PySide6.QtWidgets import QCheckBox, QDialogButtonBox, QFileDialog
    from modules.nesting.remnant_dialog import RemnantDialog
    from modules.nesting.stock_movements_ui import StockMovementsDialog
    from .test_recover_stock import cut_order

    page = window.pages['nesting']
    page.project,result = cut_order()
    page.sync_forms(); page.refresh(); page.show_result(result)
    source = page.project.sheets[0]
    assert page.cut_stock_action.isEnabled()

    def thresholds(dialog):
        dialog.form.set_value('extra_clearance','.2')
        dialog.submit()
        return dialog.result()

    def accept(dialog):
        ok = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
        assert not ok.isEnabled() and dialog.list.count()==1
        dialog.findChild(QCheckBox).setChecked(True)
        assert ok.isEnabled()
        ok.click()
        return dialog.result()

    monkeypatch.setattr(Editor,'exec',thresholds)
    monkeypatch.setattr(RemnantDialog,'exec',accept)
    page.cut_stock_action.trigger()
    qtbot.waitUntil(lambda:'Kesim stoğa işlendi' in page.status_text,timeout=6000)
    assert page.result is result and page.dxf_button.isEnabled()
    assert not page.cut_stock_action.isEnabled()
    next_order = page.fresh_stock_project()
    assert next_order.sheet(source.id).stock==0
    remnant, = [sheet for sheet in next_order.sheets if sheet.stock>0]
    assert remnant.stock==1 and remnant.polygon.interiors

    ledger = page.stock_library.ledger()
    ledger.db.execute('UPDATE sheets SET stock = 2 WHERE sheet_key = ?', (remnant.id,))
    page.show_settings()
    assert page.stock_difference.isVisible()
    assert 'ayarlarda 1, defterde 2' in page.stock_difference.text()

    csv_path, xlsx_path = tmp_path/'hareketler.csv', tmp_path/'hareketler.xlsx'
    choices = iter([(str(csv_path), 'CSV (*.csv)'), (str(xlsx_path), 'Excel (*.xlsx)')])
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: next(choices))

    def export_moves(dialog):
        assert 'Çıkış (kesim)' in {row['kind'] for row in dialog.model.rows}
        assert 'Artık oluşumu' in {row['kind'] for row in dialog.model.rows}
        dialog.export_button.click()
        dialog.export_button.click()
        return dialog.result()

    monkeypatch.setattr(StockMovementsDialog, 'exec', export_moves)
    page.stock_movements_button.click()
    page.settings_dialog.reject()
    assert page.stock_library.read().sheet(remnant.id).stock == 1
    with csv_path.open(encoding='utf-8-sig', newline='') as stream:
        assert any(row['Hareket'] == 'Çıkış (kesim)' and row['Miktar · adet'] == '-1'
                   for row in csv.DictReader(stream, delimiter=';'))
    book = load_workbook(xlsx_path, read_only=True)
    try:
        headers, *rows = list(book.active.values)
        assert any(row[headers.index('Hareket')] == 'Çıkış (kesim)' and row[headers.index('Miktar · adet')] == -1
                   for row in rows)
    finally:
        book.close()
