"""S3: one catalog used by Nesting, K factor and profile stock; user SOLIDWORKS name mapping."""
from PySide6.QtWidgets import QDialog
import pytest

from gui_qt.material_map import MaterialMapDialog, rows_to_mapping, load
from modules.k_factor.rules import material_for
from modules.nesting.materials import new_project, resolve
from modules.profile_cutting.stock_ui import COMMON_MATERIALS
from shared.materials import map_name, family, MAP_KEY
from test_fusion_workbench import window  # noqa: F401


def test_user_mapping_wins_then_catalog_aliases():
    mapping = {'Paslanmaz Sac': 'AISI 304', 'Plain Carbon Steel': 'S235JR'}
    assert map_name('paslanmaz sac', mapping) == '1.4301 (AISI 304)'
    assert map_name('Plain Carbon Steel', mapping) == 'S235JR'
    assert map_name('304') == '1.4301 (AISI 304)' and map_name('Bilinmeyen') == 'Bilinmeyen'
    assert family('AlMg3') == 'aluminium' and family('X') is None


def test_nesting_resolves_aliases_and_mapped_names_to_existing_ids():
    project = new_project()
    assert resolve(project, 'AISI 304') == 'AISI 304'           # exact id
    assert resolve(project, '1.4301') == 'AISI 304'             # catalog alias
    assert resolve(project, 'DX51D+Z') == 'DX51D'
    assert resolve(project, 'Paslanmaz Sac', {'Paslanmaz Sac': '316'}) == 'AISI 316'
    assert resolve(project, 'Bilinmeyen') is None
    assert next(m for m in project.materials if m.id == 'EN AW-5754').density == 2700


def test_k_factor_and_profile_stock_use_the_catalog():
    assert material_for('AISI 316').key == 'stainless' and material_for('S355JR').key == 'steel'
    assert material_for('5754').key == 'aluminium' and material_for('Ahşap') is None
    assert COMMON_MATERIALS[0] == 'S235JR' and '1.4301 (AISI 304)' in COMMON_MATERIALS


def test_mapping_rows_are_validated():
    assert rows_to_mapping([('A', 'S235JR'), ('', ''), ('B', '304')]) == {'A': 'S235JR', 'B': '304'}
    with pytest.raises(ValueError):
        rows_to_mapping([('A', '')])
    with pytest.raises(ValueError):
        rows_to_mapping([('A', 'S235JR'), ('a', 'S355JR')])


def test_dxf_page_edits_and_saves_the_mapping(window, monkeypatch):
    window.navigate('dxf_dwg'); page = window.pages['dxf_dwg']
    page.inventory = [dict(material='Plain Carbon Steel'), dict(material='S235JR')]

    def accept(dialog):
        row = dialog.add_row(dialog.next_source(), 'S235JR')
        assert dialog.source(row) == 'Plain Carbon Steel'
        dialog.submit(); return dialog.result()
    monkeypatch.setattr(MaterialMapDialog, 'exec', accept)
    page.material_map_button.click()
    assert load(window.settings) == {'Plain Carbon Steel': 'S235JR'}
    assert window.settings.get(MAP_KEY) == {'Plain Carbon Steel': 'S235JR'} and '1 satır' in page.status_text
    page.inventory = None


def test_old_projects_keep_their_saved_densities_and_hash(tmp_path):
    from dataclasses import replace
    from shapely.geometry import box
    from modules.nesting.models import Part
    from modules.nesting.storage import save_project, load_project
    project = new_project()
    project.materials = [replace(m, density=2660) if m.id == 'EN AW-5754' else m for m in project.materials]
    project.parts = [Part.create('A', box(0, 0, 10, 10), material='EN AW-5754')]
    before = project.fingerprint(); save_project(project, tmp_path/'eski.json')
    loaded, _ = load_project(tmp_path/'eski.json')
    assert loaded.material('EN AW-5754').density == 2660 and loaded.fingerprint() == before
