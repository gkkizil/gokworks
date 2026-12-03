"""S1: project sets and spares; Adet stays the demand count, layout uses the total."""
import json

import pytest
from shapely.geometry import box

from modules.nesting.materials import new_project
from modules.nesting.models import Part
from modules.nesting.storage import save_project, load_project
from modules.nesting.ui_widgets import Editor
from shared.order_quantity import OrderQuantity
from .test_nesting_gui import window  # noqa: F401


def project():
    p = new_project()
    p.parts = [Part.create('A', box(0, 0, 60, 40), quantity=12), Part.create('B', box(0, 0, 20, 20), quantity=3)]
    return p


def test_order_multiplies_every_part_and_returns_to_the_demand_count():
    p = project(); plain = p.fingerprint()
    p.apply_order(OrderQuantity(2, 15, 3))
    assert [(x.ordered_from, x.quantity) for x in p.parts] == [(12, 31), (3, 10)]
    p.validate(require_work=False)
    p.parts[1] = p.ordered(p.parts[1], 5)
    assert (p.parts[1].ordered_from, p.parts[1].quantity) == (5, 15)
    p.apply_order(OrderQuantity())
    assert [(x.base_quantity, x.quantity) for x in p.parts] == [(None, 12), (None, 5)]
    p.parts[1] = p.ordered(p.parts[1], 3)
    assert p.fingerprint() == plain                      # old projects keep their hash


def test_limit_and_inconsistent_totals_are_rejected():
    p = project()
    with pytest.raises(ValueError, match='10000'):
        p.apply_order(OrderQuantity(1000, 0, 0))
    assert p.order.is_default and p.parts[0].quantity == 12
    p.apply_order(OrderQuantity(2, 0, 0))
    p.parts[0].quantity = 25
    with pytest.raises(ValueError, match='uyuşmuyor'):
        p.validate(require_work=False)


def test_version_two_only_when_used_and_old_files_still_open(tmp_path):
    p = project(); old = tmp_path/'old.gwnest'; new = tmp_path/'new.gwnest'
    save_project(p, old)
    assert json.loads(old.read_text(encoding='utf-8'))['version'] == 1
    assert 'order' not in json.loads(old.read_text(encoding='utf-8'))['project']
    loaded, _ = load_project(old)
    assert loaded.order.is_default and [x.quantity for x in loaded.parts] == [12, 3]
    p.apply_order(OrderQuantity(3, 0, 1)); save_project(p, new)
    data = json.loads(new.read_text(encoding='utf-8'))
    assert data['version'] == 2 and data['project']['order'] == dict(sets=3, spare_percent=0, spare_fixed=1)
    loaded, _ = load_project(new)
    assert loaded.order == OrderQuantity(3, 0, 1)
    assert [(x.ordered_from, x.quantity) for x in loaded.parts] == [(12, 37), (3, 10)]
    data['version'] = 1; old.write_text(json.dumps(data), encoding='utf-8')
    with pytest.raises(ValueError):
        load_project(old)


def test_page_shows_demand_and_total_and_edits_keep_the_demand_count(window, monkeypatch):
    p = window.pages['nesting']
    p.project.parts = project().parts; p.refresh()
    assert p.part_tree.isColumnHidden(5)

    def accept(dialog):
        dialog.form.set_value('sets', '2'); dialog.form.set_value('spare_percent', '10')
        dialog.form.set_value('spare_fixed', '0'); dialog.submit()
        return dialog.result()
    monkeypatch.setattr(Editor, 'exec', accept)
    p.edit_order()
    assert p.project.order == OrderQuantity(2, 10, 0) and not p.part_tree.isColumnHidden(5)
    first = p.project.parts[0]
    index = p.part_tree_model.index_for_id(first.id)
    assert index.siblingAtColumn(1).data() == 12 and index.siblingAtColumn(5).data() == 27
    assert p.set_part_quantity(first.id, 10)
    assert (p.project.part(first.id).ordered_from, p.project.part(first.id).quantity) == (10, 22)
    assert 'toplam 22 adet' in p.status_text and '2 takım' in p.order_button.text()
