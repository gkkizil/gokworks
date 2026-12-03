"""S1: sets and spares multiply the demand; Adet stays the demand count."""
import json

import pytest

from modules.profile_cutting.cutlist import from_project
from modules.profile_cutting.models import Demand, Project
from modules.profile_cutting.optimizer import optimize, validate_plan
from modules.profile_cutting.storage import save, load
from .test_ui import page  # noqa: F401


def project(**order):
    return Project([Demand('a', '40×40×2', 'S235JR', '1200', 4, thickness='2'),
                    Demand('b', '40×40×2', 'S235JR', '800', 3, thickness='2')], **order)


def test_plan_and_cut_list_use_the_total_count():
    p = project(sets='2', spare_percent='10', spare_fixed='1')
    # 4 · 2 · 1.1 = 8.8 → 9, +1 = 10; 3 · 2 · 1.1 = 6.6 → 7, +1 = 8.
    assert [p.total(d) for d in p.demands] == [10, 8]
    plan = optimize(p)
    validate_plan(p, plan)
    cuts = [cut.demand_id for bar in plan.bars for cut in bar.cuts]
    assert cuts.count('a') == 10 and cuts.count('b') == 8
    assert from_project(p).count == 18
    with pytest.raises(ValueError, match='eşleşmiyor'):
        validate_plan(project(), plan)


def test_invalid_order_is_reported_before_planning():
    with pytest.raises(ValueError, match='Takım adedi'):
        optimize(project(sets='0'))


def test_saved_version_follows_the_use_of_sets(tmp_path):
    plain, ordered = tmp_path/'a.gwprofile', tmp_path/'b.gwprofile'
    save(project(), None, plain)
    data = json.loads(plain.read_text(encoding='utf-8'))
    assert data['version'] == 1 and 'sets' not in data['project']
    assert load(plain)[0].order.is_default
    save(project(sets='3', spare_fixed='2'), None, ordered)
    data = json.loads(ordered.read_text(encoding='utf-8'))
    assert data['version'] == 2 and data['project']['sets'] == '3'
    loaded = load(ordered)[0]
    assert [loaded.total(d) for d in loaded.demands] == [14, 11]
    data['version'] = 1; ordered.write_text(json.dumps(data), encoding='utf-8')
    with pytest.raises(ValueError):
        load(ordered)


def test_page_fields_show_total_column_and_are_project_values(page):
    p, w = page
    p.project.demands = project().demands; p.refresh_demands()
    assert p.demands.isColumnHidden(6)
    p.form.set_value('sets', '2')
    assert p.project.sets == '2' and not p.demands.isColumnHidden(6)
    assert p.demand_model.index(0, 6).data() == 8 and p.demand_model.index(0, 3).data() == 4
    assert '14 parça' in p.input_summary.text()
    assert w.settings.get('profile_cutting_sets') is None   # not remembered for new projects
