"""K3: springback per press-brake step only from user material data."""
import pytest

from core.unfolding.forming.mechanics import springback
from modules.press_brake.cards import CARD
from modules.press_brake.coverage import COVERAGE
from modules.press_brake.demo import load_demo
from modules.press_brake.springback import Material, step_springback, describe
from gui_qt.coverage import PARTIAL
from .test_workbench import window, finish  # noqa: F401

STEEL = Material(210000, 300, 0, 'Sertifika 123')


def test_without_data_nothing_is_estimated():
    plan = load_demo('box')
    assert step_springback(plan, plan.steps[0], None) is None
    assert 'nominal' in describe(None)
    assert Material.parse('', '', '', '') is None


def test_estimate_matches_the_forming_model_and_overbends():
    plan = load_demo('box'); step = plan.steps[0]; bend = plan.bend(step.bend)
    value = step_springback(plan, step, STEEL)
    reference = springback(90, bend.radius, 2, dict(process='air_bending', springback='analytic', material=dict(
        grade='x', source='y', young_modulus_mpa=210000, yield_strength_mpa=300, hardening_modulus_mpa=0)))
    assert value.springback_deg == pytest.approx(reference['overbend_deg']) and value.springback_deg > 0
    assert value.loaded_inside_deg == pytest.approx(90-value.springback_deg) and value.target_inside_deg == 90
    assert 'Sertifika 123' in describe(value) and 'bükerken iç açı' in describe(value)


def test_partial_or_invalid_material_input_is_rejected():
    for args in (('210000', '', '0', 'x'), ('210000', '300', '0', ''), ('210000', '300', '300000', 'x'),
                 ('abc', '300', '0', 'x'), ('0', '300', '0', 'x')):
        with pytest.raises(ValueError):
            Material.parse(*args)
    assert Material.parse('210000', '300,5', '0', ' S1 ') == Material(210000, 300.5, 0, 'S1')


def test_coverage_is_partial_and_says_data_is_required():
    row = next(r for r in COVERAGE if r[0] == 'Geri yaylanma')
    assert row[1] == PARTIAL and 'girdiği' in row[2]


def test_page_shows_the_punch_angle_after_data_is_applied(window, qtbot):
    page = window.pages['press_brake']; page.load_demo('box'); finish(window, qtbot)
    assert 'yaylanma' not in page.bends.item(0).data(CARD)['detail']
    assert 'malzeme verisi girilmedi' in page.tool_info.text()
    for key, value in zip(('young_modulus_mpa', 'yield_strength_mpa', 'hardening_modulus_mpa', 'source'),
                          ('210000', '300', '0', 'Sertifika 123')):
        page.spring_fields[key].setText(value)
    page.apply_springback.click()
    assert page.springback_material == STEEL
    assert 'yaylanma' in page.bends.item(0).data(CARD)['detail'] and 'bükerken iç açı' in page.tool_info.text()
    page.spring_fields['source'].setText(''); page.apply_springback.click()
    assert page.springback_material == STEEL and 'kaynağını' in page.status_text
