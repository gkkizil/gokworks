"""S2: Nesting import prefers the DXF/DWG transfer list over the file name."""
import json
from pathlib import Path

import ezdxf
import pytest

from modules.nesting.import_ui import ImportDialog
from modules.nesting.materials import new_project
from modules.nesting.storage import load_project, save_project
from modules.nesting.transfer_import import listed_values
from shared import transfer_list
from shared.order_quantity import OrderQuantity
from .test_nesting_gui import window  # noqa: F401


def drawing(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new('R2018'); doc.units = 4
    doc.modelspace().add_lwpolyline([(0, 0), (50, 0), (50, 30), (0, 30)], close=True)
    doc.saveas(path); return path


def export(root):
    """What a DXF/DWG export leaves behind: thickness folders and the list."""
    good = drawing(root/'1.5 mm'/'BRAKET - 1.5 mm - 7 adet.dxf')
    changed = drawing(root/'2 mm'/'KAPAK - 2 mm - 3 adet.dxf')
    plain = drawing(root/'2 mm'/'ELLE - 2 mm - 2 adet.dxf')       # not in the list
    base = dict(source='C:/cad/x.SLDPRT', configuration='Default', body='Gövde', format='dxf', assembly_quantity=3)
    transfer_list.write(root, [
        dict(base, path='1.5 mm/BRAKET - 1.5 mm - 7 adet.dxf', code='BRAKET', material='Paslanmaz Sac',
             catalog_material='1.4301 (AISI 304)', thickness_mm=1.5, quantity=9, sha256=transfer_list.sha256(good)),
        dict(base, path='2 mm/KAPAK - 2 mm - 3 adet.dxf', code='KAPAK', material='S235JR', catalog_material='S235JR',
             thickness_mm=2, quantity=3, sha256='0'*64)])
    return good, changed, plain


def test_list_values_come_first_and_a_changed_file_is_flagged(tmp_path):
    good, changed, plain = export(tmp_path/'cikti')
    values, warnings, *_ = listed_values([str(good), str(changed), str(plain)], new_project())
    # The list says 9 (sets/spares applied after the name was written), and maps the material.
    assert values == {str(good): dict(thickness=1.5, quantity=9, material='AISI 304')}
    assert 'KAPAK' in warnings[0] and 'SHA-256' in warnings[0]
    # 9 ≠ 3: sets/spares were applied at the export, so the user is told not to apply them again (H1).
    assert len(warnings) == 2 and 'ayrıca takım/yedek girmeyin' in warnings[1]


def test_unknown_material_is_reported_and_left_to_the_default(tmp_path):
    good, _, _ = export(tmp_path/'cikti')
    project = new_project(); project.materials = [m for m in project.materials if m.id != 'AISI 304']
    values, warnings, *_ = listed_values([str(good)], project)
    assert 'material' not in values[str(good)] and "Paslanmaz Sac" in warnings[0]


def test_dxf_page_sends_the_last_export_to_the_nesting_import(window, tmp_path, monkeypatch):
    good, changed, plain = export(tmp_path/'cikti')
    seen = {}

    def capture(dialog):
        seen['files'] = [d.source for d in dialog.drafts]
        seen['options'] = {d.source: d.options(dialog.preview_model.defaults) for d in dialog.drafts}
        seen['detail'] = ' '.join(w.text() for w in dialog.findChildren(type(dialog.summary)))
        return 0
    monkeypatch.setattr(ImportDialog, 'exec', capture)
    window.navigate('dxf_dwg'); page = window.pages['dxf_dwg']
    page.last_transfer = str(tmp_path/'cikti'/transfer_list.NAME)
    page.set_busy(False); assert page.nesting_button.isEnabled()
    page.nesting_button.click()
    assert window.mode == 'nesting'
    assert sorted(Path(f).name for f in seen['files']) == ['BRAKET - 1.5 mm - 7 adet.dxf', 'KAPAK - 2 mm - 3 adet.dxf']
    braket = seen['options'][str(good)]
    assert braket['quantity'] == 9 and braket['thickness'] == 1.5 and braket['material'] == 'AISI 304'
    assert seen['options'][str(changed)]['quantity'] == 3            # from the file name
    assert 'aktarım listesinden' in seen['detail'] and 'SHA-256 tutmuyor' in seen['detail']


def transfer_entry(path, base, order, *, old_total=None):
    total = order.total(base) if order is not None else old_total
    entry = dict(path=path.name, thickness_mm=2, assembly_quantity=base,
                 quantity=total, sha256=transfer_list.sha256(path))
    if order is not None:
        entry['order'] = order.to_data()
    return entry


def accept_transfer(monkeypatch):
    seen = {}

    def accept(dialog):
        seen['quantities'] = [draft.options(dialog.preview_model.defaults)['quantity']
                              for draft in dialog.drafts]
        seen['detail'] = ' '.join(w.text() for w in dialog.findChildren(type(dialog.summary)))
        dialog.submit()
        return dialog.result()

    monkeypatch.setattr(ImportDialog, 'exec', accept)
    return seen


def test_matching_order_imports_base_and_reapplying_order_does_not_multiply_it(
        window, qtbot, tmp_path, monkeypatch):
    path = drawing(tmp_path/'BRAKET - 2 mm - 27 adet.dxf')
    order = OrderQuantity(2, 10)
    transfer_list.write(tmp_path, [transfer_entry(path, 12, order)])
    seen = accept_transfer(monkeypatch)

    page = window.pages['nesting']
    page.configure_import([path])
    qtbot.waitUntil(lambda: not window.jobs.busy, timeout=10000)

    assert seen['quantities'] == [12]
    assert page.project.order == order
    assert [(p.ordered_from, p.quantity) for p in page.project.parts] == [(12, 27)]
    page.project.apply_order(order)
    assert [p.quantity for p in page.project.parts] == [27]
    assert '2 takım' in page.order_button.text()


@pytest.mark.parametrize('other_order', [OrderQuantity(4), None])
def test_mixed_order_keeps_production_totals_and_current_project_order(
        window, qtbot, tmp_path, monkeypatch, other_order):
    first = drawing(tmp_path/'BRAKET - 2 mm - 27 adet.dxf')
    other = drawing(tmp_path/'KAPAK - 2 mm - 20 adet.dxf')
    transfer_list.write(tmp_path, [transfer_entry(first, 12, OrderQuantity(2, 10)),
                                   transfer_entry(other, 5, other_order, old_total=20)])
    seen = accept_transfer(monkeypatch)

    page = window.pages['nesting']
    order = OrderQuantity(3)
    page.project.apply_order(order)
    page.configure_import([first, other])
    qtbot.waitUntil(lambda: not window.jobs.busy, timeout=10000)

    assert seen['quantities'] == [27, 20] and 'listedeki toplam adetler kullanılır' in seen['detail']
    assert page.project.order == order
    assert [p.quantity for p in page.project.parts] == [27, 20]
    assert all(p.quantity_is_total for p in page.project.parts)
    stored = tmp_path/'mixed.goknest.json'
    save_project(page.project, stored, imports=page.imports)
    assert json.loads(stored.read_text(encoding='utf-8'))['version'] == 3
    loaded, _, imports = load_project(stored, with_imports=True)
    assert all(entry['quantity_is_total'] for entry in imports)
    loaded.apply_order(OrderQuantity(5))
    assert [p.quantity for p in loaded.parts] == [27, 20]


def test_transfer_limit_uses_production_quantities(window, qtbot, tmp_path, monkeypatch):
    files = [drawing(tmp_path/f'P{index} - 2 mm - 6000 adet.dxf') for index in range(2)]
    order = OrderQuantity(2)
    transfer_list.write(tmp_path, [transfer_entry(path, 3000, order) for path in files])
    accept_transfer(monkeypatch)
    page = window.pages['nesting']
    page.configure_import(files)
    qtbot.waitUntil(lambda: not window.jobs.busy, timeout=10000)

    assert [p.quantity for p in page.project.parts] == [6000]
    assert [entry['status'] for entry in page.imports] == ['success', 'error']
    assert '10000' in page.imports[1]['detail']
