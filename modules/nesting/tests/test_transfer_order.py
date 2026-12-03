"""H1: counts from a DXF/DWG export with sets/spares are not multiplied twice in Nesting."""
import ezdxf
import pytest
from PySide6.QtWidgets import QDialog
from shapely.geometry import box

from modules.nesting.import_ui import ImportDialog
from modules.nesting.materials import new_project
from modules.nesting.models import Part
from modules.nesting.transfer_import import listed_values
from shared import transfer_list
from shared.order_quantity import OrderQuantity
from .test_nesting_gui import window  # noqa: F401

ORDER = OrderQuantity(2, 10, 0)          # 3 per assembly → ceil(3 · 2 · 1.1) = 7


def drawing(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new('R2018'); doc.units = 4
    doc.modelspace().add_lwpolyline([(0, 0), (50, 0), (50, 30), (0, 30)], close=True)
    doc.saveas(path); return path


def export(root, order=ORDER):
    part = drawing(root/'2 mm'/'BRAKET - 2 mm - 7 adet.dxf')
    transfer_list.write(root, [dict(
        path='2 mm/BRAKET - 2 mm - 7 adet.dxf', source='C:/cad/x.SLDPRT', configuration='Default', body='Gövde',
        code='BRAKET', material='S235JR', catalog_material='S235JR', format='dxf', thickness_mm=2,
        quantity=order.total(3), assembly_quantity=3, order=order.to_data(), sha256=transfer_list.sha256(part))])
    return str(part)


def test_list_keeps_the_applied_order_and_rejects_a_bad_one(tmp_path):
    export(tmp_path)
    entry = next(iter(transfer_list.read(tmp_path).values()))
    assert (entry['quantity'], entry['assembly_quantity'], entry['order']) == (7, 3, ORDER.to_data())
    raw = dict(entry, order={'sets': 0})
    with pytest.raises(ValueError, match='takım/yedek'):
        transfer_list._entry(raw)
    assert transfer_list._entry(dict(entry, order=None))['order'] is None      # old lists: no record


def test_empty_project_adopts_the_lists_order_and_a_second_entry_changes_nothing(tmp_path):
    part = export(tmp_path)
    project = new_project()
    values, warnings, _, adopt = listed_values([part], project)
    assert adopt == ORDER and values[part]['quantity'] == 3 and 'aktarım listesinden alındı' in warnings[0]
    project.apply_order(adopt)
    project.parts = [project.ordered(Part.create('BRAKET', box(0, 0, 50, 30), quantity=3), values[part]['quantity'])]
    assert project.parts[0].quantity == 7
    project.apply_order(OrderQuantity(2, 10, 0))          # the user enters the same sets/spares again
    assert project.parts[0].quantity == 7
    project.validate(require_work=False)


def test_project_with_its_own_order_applies_it_to_the_assembly_count(tmp_path):
    part = export(tmp_path)
    project = new_project(); project.apply_order(OrderQuantity(3, 0, 0))
    values, warnings, _, adopt = listed_values([part], project)
    assert adopt is None and values[part]['quantity'] == 3            # 3 sets × 3 = 9, not 3 × 7
    assert any('farklı takım/yedek' in w and 'BRAKET' in w for w in warnings)


def test_project_with_parts_keeps_the_total_and_warns(tmp_path):
    part = export(tmp_path)
    project = new_project(); project.parts = [Part.create('A', box(0, 0, 10, 10), quantity=1)]
    values, warnings, _, adopt = listed_values([part], project)
    assert adopt is None and values[part]['quantity'] == 7
    assert any('ayrıca takım/yedek girmeyin' in w for w in warnings)


def test_nesting_import_takes_the_order_from_the_list(window, qtbot, tmp_path, monkeypatch):
    part = export(tmp_path/'cikti')
    window.navigate('nesting'); page = window.pages['nesting']
    seen = {}

    def accept(dialog):
        seen['quantity'] = dialog.drafts[0].options(dialog.preview_model.defaults)['quantity']
        dialog.submit()
        assert dialog.result() == QDialog.Accepted
        return dialog.result()
    monkeypatch.setattr(ImportDialog, 'exec', accept)
    page.project.parts = []
    page.configure_import([part])
    qtbot.waitUntil(lambda: not window.jobs.busy, timeout=10000)
    assert seen == {'quantity': 3} and page.project.order == ORDER
    assert [part.quantity for part in page.project.parts] == [7]
