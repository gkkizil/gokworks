"""M3: bend count from the DXF/DWG scan to the transfer list and Nesting's bend and setup prices."""
from dataclasses import replace
from types import SimpleNamespace
import json

import pytest

from modules.dxf_dwg.sheetmetal import bend_count
from modules.nesting.accounting import calculate, money
from modules.nesting.report import summary_rows
from modules.nesting.storage import save_project, load_project
from shared import transfer_list
from .test_price_table import project, stamp


class Feature:
    def __init__(self, kind, following=None):
        self.kind, self.following = kind, following

    def GetTypeName2(self):
        return self.kind

    def GetNextSubFeature(self):
        return self.following


def test_bends_are_the_uibend_children_of_the_flat_pattern():
    chain = Feature('UiBend', Feature('ProfileFeature', Feature('UiBend', Feature('UiBend'))))
    assert bend_count(SimpleNamespace(GetFirstSubFeature=lambda: chain)) == 3
    assert bend_count(SimpleNamespace(GetFirstSubFeature=lambda: None)) == 0
    assert bend_count(SimpleNamespace()) is None                       # unreadable → unknown, not 0


def test_bend_and_setup_prices_follow_pieces_and_part_types():
    p, r = project()
    p.parts = [replace(p.parts[0], bend_count=2), p.parts[1]]           # İNCE: 2 pcs × 2 bends; KALIN: unknown
    p.operations = replace(p.operations, bend_price=1.5, bend_setup=10.01, vat_percent=20)
    r = stamp(p, r); totals = calculate(p, r)
    # 2 pieces · 2 bends · 1.50 = 6.00 plus one setup 10.01 for the bent type; KALIN is not charged.
    assert totals['bend_cost'] == pytest.approx(16.01) and totals['bend_unknown'] == ['KALIN']
    thin = next(x for x in totals['part_summary'] if x['code'] == 'İNCE')
    assert thin['bend_cost'] == pytest.approx(16.01) and thin['bend_count'] == 2
    assert sum(money(x['total']) for x in totals['part_summary']) == money(totals['total'])
    rows = dict(summary_rows(p, r, totals))
    assert rows['Büküm TL'] == pytest.approx(16.01) and 'KALIN' in rows['Büküm sayısı bilinmeyen parçalar']


def test_old_projects_keep_their_hash_and_bends_need_version_two(tmp_path):
    p, r = project(); before = p.fingerprint()
    p.operations = replace(p.operations, bend_price=0, bend_setup=0)
    assert p.fingerprint() == before
    p.parts = [replace(p.parts[0], bend_count=4), p.parts[1]]
    save_project(p, tmp_path/'p.json')
    data = json.loads((tmp_path/'p.json').read_text(encoding='utf-8'))
    assert data['version'] == 2 and load_project(tmp_path/'p.json')[0].parts[0].bend_count == 4
    p.parts[0] = replace(p.parts[0], bend_count=-1)
    with pytest.raises(ValueError):
        p.validate(require_work=False)


def test_transfer_list_carries_the_bend_count(tmp_path):
    (tmp_path/'a.dxf').write_text('x')
    entry = dict(path='a.dxf', source='s', configuration='c', body='b', code='A', material='S235JR',
                 catalog_material='S235JR', format='dxf', thickness_mm=2, quantity=1, assembly_quantity=1,
                 sha256=transfer_list.sha256(tmp_path/'a.dxf'), bend_count=3)
    transfer_list.write(tmp_path, [entry])
    assert transfer_list.read(tmp_path)['a.dxf']['bend_count'] == 3
    with pytest.raises(ValueError):
        transfer_list.write(tmp_path, [dict(entry, bend_count=-2)])
    from modules.nesting.materials import new_project
    from modules.nesting.transfer_import import listed_values
    _, _, bends, _ = listed_values([str(tmp_path/'a.dxf')], new_project())
    assert bends == {str(tmp_path/'a.dxf'): 3}
