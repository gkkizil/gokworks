"""Stock, ledger and catalogue tabs and the reserve → cut → reverse flow on the real page."""
import json
import time
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QInputDialog

from modules.profile_cutting.models import Demand
from modules.profile_cutting.stock import SETTINGS_KEY, FULL, OFFCUT
from modules.profile_cutting.stock_dialogs import PurchaseDialog, ProfileDialog, CountDialog
from modules.profile_cutting.inventory import repository as repo, db as database
from .test_ui import page  # noqa: F401


def yes(monkeypatch, asked=None):
    def answer(parent, title, text, *args, **kwargs):
        if asked is not None: asked.append(text)
        return QMessageBox.Yes
    monkeypatch.setattr(QMessageBox, 'question', answer)


def test_tabs_are_list_source_plan_stock_ledger_catalogue(page):  # noqa: F811
    p, _ = page
    assert [p.tabs.tabText(i) for i in range(p.tabs.count())] == \
        ['Kesim listesi', 'SolidWorks’ten al', 'Kesim planı', 'Stok', 'Hareketler', 'Katalog']
    p.tabs.setCurrentIndex(3)
    assert p.stock_tab.bar_model.rowCount() == 0 and p.stock_tab.demo_button.isVisible()
    assert p.inventory.path.name == 'profile_stock.db'


def test_purchase_plan_reserve_cut_and_reverse_from_the_ledger(page, qtbot, monkeypatch):  # noqa: F811
    p, w = page
    dialog = PurchaseDialog(p.stock_tab, p.inventory)
    dialog.section.setEditText('40x40x2'); dialog.material.setEditText('S235JR'); dialog.length.setEditText('6000')
    dialog.count.setValue(3); dialog.location.setText('A-1'); dialog.supplier.setText('Borusan')
    dialog.check()
    assert dialog.result() == 1
    p.stock_changed(); p.tabs.setCurrentIndex(3)
    assert [(r['length'], r['count'], r['location']) for r in p.stock_tab.bar_model.rows] == [('6000', 3, 'A-1')]
    assert 'kg' in p.stock_tab.kpis.cards[1].value.text()
    p.project.demands = [Demand('a', '40x40x2', 'S235JR', '1400', 5)]; p.refresh_demands()
    assert '3 çubuk' in p.stock_note.text()
    p.calculate(); qtbot.waitUntil(lambda: not w.jobs.busy and p.plan is not None, timeout=8000)
    assert all(b.stock_id.startswith('bar:') for b in p.plan.bars) and 'satın alma yok' in p.plan_summary.text()
    assert p.plan_kpis.cards[0].value.text() == str(len(p.plan.bars)) and p.cut_map.groups
    assert p.reserve_button.isEnabled()
    p.job_name.setText('İE-42'); p.reserve_button.click()
    assert p.plan_reservation is not None and not p.reserve_button.isEnabled()
    assert p.stock_tab.reservation_model.rows[0]['name'] == 'İE-42'
    assert p.stock_tab.bar_model.rows[0]['reserved'] == len(p.plan.bars)
    asked = []; yes(monkeypatch, asked)
    p.cut_button.click()
    assert 'Bu plan kesildi mi?' in asked[-1] and p.plan is None
    assert p.inventory.reservations() == [] and 'Kesim stoktan düşüldü' in p.status_text
    assert sum(r['count'] for r in p.stock_tab.bar_model.rows) < 3
    offcuts = p.inventory.offcuts()
    assert all(c.source_project == 'İE-42' for c in offcuts)
    p.tabs.setCurrentIndex(4)
    rows = p.ledger_tab.model.rows
    assert any(r['kind'] == 'Çıkış (kesim)' and r['project'] == 'İE-42' for r in rows)
    index = next(i for i, r in enumerate(rows) if r['kind'] == 'Çıkış (kesim)')
    p.ledger_tab.view.selectRow(index)
    assert p.ledger_tab.reverse_button.isEnabled()
    p.ledger_tab.reverse_button.click()
    assert 'geri alınsın mı' in asked[-1] and 'ters kayıtla geri alındı' in p.status_text
    assert [b.count for b in p.inventory.bars()] == [3] and p.inventory.offcuts() == []
    assert p.inventory.reservations()[0]['name'] == 'İE-42'          # back to the reserved state
    assert any(r['state'] == 'Geri alındı' for r in p.ledger_tab.model.rows)


def test_old_settings_stock_moves_into_the_database_on_first_use(qtbot, tmp_path):
    from gui_qt.app import MainWindow, create_application
    settings = tmp_path/'settings.json'
    settings.write_text(json.dumps({SETTINGS_KEY: [
        dict(id='a', profile='40x40x2', material='S235JR', length='6000', count=4, kind=FULL),
        dict(id='b', profile='40x40x2', material='S235JR', length='900', count=2, kind=OFFCUT)]}), encoding='utf-8')
    create_application([])
    w = MainWindow(settings); qtbot.addWidget(w); w.navigate('profile_cutting')
    p = w.pages['profile_cutting']
    inv = p.inventory
    assert sum(b.count for b in inv.bars()) == 4 and len(inv.offcuts()) == 2
    assert 'stok veritabanına taşındı' in p.status_text
    assert list(tmp_path.glob('settings.json.bak-*'))
    assert len(json.loads(settings.read_text(encoding='utf-8'))[SETTINGS_KEY]) == 2     # old keys untouched
    w.close()


def test_invalid_purchase_and_profile_card_say_what_to_fix(page):  # noqa: F811
    p, _ = page
    dialog = PurchaseDialog(p.stock_tab, p.inventory)
    dialog.section.setEditText(''); dialog.check()
    assert dialog.error.isVisibleTo(dialog) and 'kesiti girin' in dialog.error.text() and not p.inventory.bars()
    dialog.section.setEditText('40x40x2'); dialog.material.setEditText('S235JR'); dialog.length.setEditText('6 m')
    dialog.check(); assert 'sayı olmalı' in dialog.error.text()
    card = ProfileDialog(p.catalog_tab, p.inventory)
    card.fields['section'].setText('40x40x2'); card.fields['material'].setText('S235JR')
    card.fields['purchase_lengths'].setText('6000, 12000'); card.fields['price'].setText('abc')
    card.check(); assert 'Birim fiyat sayı olmalı' in card.error.text()
    card.fields['price'].setText('41,5'); card.check()
    profile = p.inventory.find_profile('40x40x2', 'S235JR')
    assert profile.price == '41.5' and profile.purchase_lengths == ('6000', '12000') and profile.kg_per_m == '2.306'
    p.stock_changed(); p.tabs.setCurrentIndex(5)
    assert p.catalog_tab.model.rows[0]['lengths'] == '6.000, 12.000'


def test_count_transfer_scrap_and_labels(page, monkeypatch, tmp_path):  # noqa: F811
    p, _ = page
    inv = p.inventory
    inv.purchase('40x40x2', 'S235JR', '6000', 2, location='A-1')
    from modules.profile_cutting.optimizer import optimize
    from modules.profile_cutting.models import Project
    inv.confirm_cut(optimize(Project([Demand('a', '40x40x2', 'S235JR', '2000', 1)]), stock_items=inv.stock_items()),
                    keep_from='500')
    p.stock_changed(); p.tabs.setCurrentIndex(3)
    count = CountDialog(p.stock_tab, inv)
    bar_row = next(i for i, r in enumerate(count.model.rows) if r['kind'] == 'bar')
    count.model.setData(count.model.index(bar_row, 4), '5', Qt.EditRole); count.check()
    assert count.result() == 1 and inv.bars()[0].count == 5
    tab = p.stock_tab; tab.refresh(); tab.views.setCurrentIndex(1)
    tab.offcut_view.selectRow(0)
    monkeypatch.setattr(QInputDialog, 'getText', lambda *a, **k: ('R-9', True))
    tab.transfer()
    assert inv.offcuts()[0].location == 'R-9' and 'R-9' in p.status_text
    from PySide6.QtWidgets import QFileDialog
    target = tmp_path/'etiket.pdf'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **k: (str(target), ''))
    tab.offcut_view.selectRow(0); tab.labels()
    assert target.stat().st_size > 1000
    monkeypatch.setattr(QInputDialog, 'getText', lambda *a, **k: ('çatlak', True))
    tab.offcut_view.selectRow(0); tab.scrap()
    assert inv.offcuts() == [] and 'hurdaya' in p.status_text


def test_two_thousand_rows_filter_instantly(page):  # noqa: F811
    p, _ = page
    inv = p.inventory
    with database.transaction(inv.db):
        for i in range(2000):
            profile = inv._ensure_in_tx(f'{20+i % 50}x{20+i % 50}x2', 'S235JR' if i % 2 else 'S355JR') \
                if inv.find_profile(f'{20+i % 50}x{20+i % 50}x2', 'S235JR' if i % 2 else 'S355JR') is None \
                else inv.find_profile(f'{20+i % 50}x{20+i % 50}x2', 'S235JR' if i % 2 else 'S355JR')
            bar = repo.insert_bar(inv.db, profile.id, str(3000 + i), 0, location=f'R-{i % 40}')
            repo.set_state(inv.db, 'bar', bar, dict(count=1 + i % 5))
    p.tabs.setCurrentIndex(3); tab = p.stock_tab
    assert tab.bar_model.rowCount() == 2000
    started = time.perf_counter()
    tab.search.setText('45x45'); tab.apply_search()
    tab.filter('material', 'S235JR'); tab.filter('location', 'R-1')
    elapsed = time.perf_counter() - started
    assert tab.bar_proxy.rowCount() > 0 and all('45x45' in tab.bar_proxy.data(tab.bar_proxy.index(i, 0))
                                                for i in range(tab.bar_proxy.rowCount()))
    assert elapsed < 0.25, elapsed


def test_workshop_sheet_and_exports(page, qtbot, monkeypatch, tmp_path):  # noqa: F811
    p, w = page
    p.inventory.purchase('40x40x2', 'S235JR', '6000', 1)
    p.project.demands = [Demand('a', '40x40x2', 'S235JR', '1250', 7)]; p.refresh_demands()
    p.calculate(); qtbot.waitUntil(lambda: not w.jobs.busy and p.plan is not None, timeout=8000)
    from PySide6.QtWidgets import QFileDialog
    sheet = tmp_path/'foy.pdf'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **k: (str(sheet), ''))
    p.cutting_sheet()
    assert sheet.read_bytes()[:4] == b'%PDF' and 'föyü kaydedildi' in p.status_text
    for kind, name in (('stock', 's.xlsx'), ('offcuts', 'a.csv'), ('needs', 'n.xlsx'), ('value', 'v.csv')):
        target = tmp_path/name
        monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, t=target, **k: (str(t), ''))
        p.stock_tab.export(kind)
        assert target.is_file() and target.stat().st_size > 0
    from openpyxl import load_workbook
    needs = list(load_workbook(tmp_path/'n.xlsx').active.iter_rows(values_only=True))
    assert needs[0][0] == 'Neden' and any(r[0] == 'Kesim planı' for r in needs[1:])


def test_closing_the_window_closes_the_stock_database(qtbot, tmp_path):
    # Windows cannot delete a folder (self-check's temporary folder) while SQLite keeps the file open.
    from gui_qt.app import MainWindow, create_application
    create_application([])
    w = MainWindow(tmp_path/'settings.json'); qtbot.addWidget(w); w.navigate('profile_cutting')
    p = w.pages['profile_cutting']
    assert not (tmp_path/'profile_stock.db').exists()
    inventory = p.inventory
    inventory.purchase('40x40x2', 'S235JR', '6000', 1)
    w.close()
    assert p._inventory is None
    import sqlite3
    with __import__('pytest').raises(sqlite3.ProgrammingError):
        inventory.db.execute('SELECT 1')
    assert not list(tmp_path.glob('profile_stock.db-*'))          # no -wal / -shm left behind


def test_quick_entry_adds_bars_and_numbered_offcuts_with_enter(page, qtbot):  # noqa: F811
    p, _ = page
    p.open_stock_entry()
    q = p.stock_tab.quick
    assert p.tabs.currentWidget() is p.stock_tab
    q.section.setEditText('50x50x3'); q.material.setEditText('S235JR'); q.length.setEditText('6000')
    q.count.setValue(4); q.location.setText('R-2')
    q.section.lineEdit().returnPressed.emit()
    rows = p.stock_tab.bar_model.rows
    assert [(r['profile'], r['length'], r['count'], r['location']) for r in rows] == [('50x50x3', '6000', 4, 'R-2')]
    assert q.feedback.isVisible() and 'Eklendi: 4 × 50x50x3' in q.feedback.text()
    assert p.stock_tab.bar_view.selectionModel().selectedRows() and '4 çubuk' in p.stock_note.text()
    assert q.count.value() == 1
    q.kind.setCurrentText('Artık parça'); assert q.add_button.text() == 'Artık ekle' and q.length.currentText() == ''
    q.length.setEditText('1450'); q.count.setValue(2); q.add()
    cuts = p.inventory.offcuts()
    assert [c.length for c in cuts] == ['1450', '1450'] and all(c.location == 'R-2' for c in cuts)
    assert p.stock_tab.views.currentIndex() == 1 and len(p.stock_tab.offcut_view.selectionModel().selectedRows()) == 1
    op = p.inventory.operations()[0]['operation']
    p.inventory.reverse(op); p.stock_changed()
    assert p.inventory.offcuts() == []


def test_quick_entry_explains_missing_or_bad_values_in_place(page):  # noqa: F811
    p, _ = page
    p.tabs.setCurrentWidget(p.stock_tab); q = p.stock_tab.quick
    q.section.setEditText(''); q.add()
    assert q.feedback.property('role') == 'error' and 'Profil kesitini' in q.feedback.text()
    q.section.setEditText('40x40x2'); q.length.setEditText('abc'); q.add()
    assert q.feedback.property('role') == 'error' and p.inventory.bars() == []
