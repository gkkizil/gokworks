"""K2: air-bending force, line load and the tool rating per step."""
from dataclasses import replace

import pytest

from modules.press_brake.coverage import COVERAGE
from modules.press_brake.demo import load_demo
from modules.press_brake.tonnage import bend_force_kn, material_rm, step_tonnage, tool_limit_kn_m, describe
from gui_qt.coverage import PARTIAL
from shared.materials import find
from .test_workbench import window, finish  # noqa: F401


def test_formula_matches_the_hand_value():
    # 1.42 · 450 · 3² · 1000 / (1000 · 24) = 239.625 kN
    assert bend_force_kn(450, 3, 1000, 24) == pytest.approx(239.625)
    with pytest.raises(ValueError):
        bend_force_kn(450, 0, 1000, 24)


def test_rm_comes_from_the_catalog_upper_bound_or_the_user():
    assert material_rm('S235JR') == (510, 'S235JR katalog üst sınırı (EN 10025-2, t < 100 mm)')
    assert material_rm('AISI 304')[0] == find('1.4301').rm_max
    assert material_rm('Demo · S235 (proses verisi yok)')[0] is None
    assert material_rm('Bilinmeyen', 300) == (300, 'kullanıcı girdisi')


def test_tool_rating_units():
    tool = load_demo('L120').tools[0]
    assert tool_limit_kn_m(tool) is None
    assert tool_limit_kn_m(replace(tool, line_load=100, line_load_unit='ton/m')) == pytest.approx(980.665)
    assert tool_limit_kn_m(replace(tool, line_load=500, line_load_unit='kN/m')) == 500
    assert tool_limit_kn_m(replace(tool, line_load=5, line_load_unit='lbf/in')) is None


def test_step_uses_bend_length_v_opening_and_the_lower_rating():
    plan = load_demo('box'); step = plan.steps[0]; bend = plan.bend(step.bend)
    assert step_tonnage(plan, step) is None                     # demo material has no Rm
    value = step_tonnage(plan, step, 510)
    assert value.opening == 16 and value.length == pytest.approx(bend.length)
    assert value.force_kn == pytest.approx(1.42*510*4*bend.length/16000)
    assert value.line_load_kn_m == pytest.approx(value.force_kn/(bend.length/1000))
    assert value.state == 'unknown' and 'bilinmiyor' in describe(value)
    rated = plan.changed(tools=tuple(replace(t, line_load=150, line_load_unit='kN/m') if t.kind == 'die'
                                     else replace(t, line_load=50, line_load_unit='ton/m') for t in plan.tools))
    value = step_tonnage(rated, step, 510)
    assert value.limit_kn_m == 150 and value.exceeded and 'sınır aşıldı' in describe(value)
    assert not step_tonnage(rated, step, 300).exceeded


def test_coverage_says_the_force_is_a_general_estimate():
    row = next(r for r in COVERAGE if r[0] == 'Büküm kuvveti (tonaj)')
    assert row[1] == PARTIAL and '1,42' in row[2]


def test_cards_show_force_and_an_overload_warning(window, qtbot):
    page = window.pages['press_brake']; page.load_demo('box'); finish(window, qtbot)
    assert '≈' not in page.bends.item(0).data(Qt_card())['detail']
    page.plan = page.plan.changed(tools=tuple(replace(t, line_load=50, line_load_unit='kN/m') for t in page.plan.tools))
    page.rm_field.setText('510'); page.rm_changed()
    card = page.bends.item(0).data(Qt_card())
    assert '≈' in card['detail'] and card['overload'] and card['status'] == 'overload'
    assert 'Tonaj takım sınırını aşıyor' in page.bends.item(0).text()
    assert 'Tonaj ≈' in page.tool_info.text() and 'kullanıcı girdisi' in page.tool_info.text()
    page.rm_field.setText('abc'); page.rm_changed()
    assert page.rm_override == 510 and 'Rm' in page.status_text


def Qt_card():
    from modules.press_brake.cards import CARD
    return CARD
