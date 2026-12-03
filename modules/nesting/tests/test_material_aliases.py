"""H2: two project materials that are the same grade are offered for merging before nesting."""
from PySide6.QtWidgets import QMessageBox
from shapely.geometry import box

from modules.nesting.materials import alias_groups, merge_materials, new_project
from modules.nesting.models import Material, Part, Sheet, uid
from .test_nesting_gui import window  # noqa: F401


def split_project():
    """Parts on a hand-added '304', sheets on the catalog 'AISI 304'."""
    p = new_project()
    p.materials.append(Material('304', '304', 7950, 'elle'))
    p.parts = [Part.create('A', box(0, 0, 50, 50), material='304', thickness=2, quantity=1)]
    p.sheets = [Sheet(uid(), '1250 × 2500', material='AISI 304', thickness=2)]
    return p


def test_groups_only_materials_in_use_and_keeps_the_sheet_material():
    p = split_project()
    assert [[m.id for m in g] for g in alias_groups(p)] == [['AISI 304', '304']]
    p.parts = []
    assert alias_groups(p) == []                     # an unused alias is not a problem
    p = split_project()
    merge_materials(p, 'AISI 304', ['304'])
    assert {x.material for x in (*p.parts, *p.sheets)} == {'AISI 304'} and '304' not in {m.id for m in p.materials}
    p.validate(require_work=False)
    assert alias_groups(p) == []


def test_unknown_names_are_not_merged():
    p = new_project()
    p.materials += [Material('X1', 'Özel A', 7850, ''), Material('X2', 'Özel B', 7850, '')]
    p.parts = [Part.create('A', box(0, 0, 50, 50), material='X1', thickness=2, quantity=1)]
    p.sheets = [Sheet(uid(), 's', material='X2', thickness=2)]
    assert alias_groups(p) == []


def test_nest_asks_and_merges_on_yes(window, monkeypatch):
    window.navigate('nesting'); page = window.pages['nesting']
    page.project = split_project()
    asked = []
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: asked.append(a[2]) or QMessageBox.Yes)
    page.merge_alias_materials()
    assert "'AISI 304', '304'" in asked[0] and 'Yoğunluk' in asked[0]
    assert {x.material for x in (*page.project.parts, *page.project.sheets)} == {'AISI 304'}
    page.project = split_project()
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.No)
    page.merge_alias_materials()
    assert page.project.parts[0].material == '304'
