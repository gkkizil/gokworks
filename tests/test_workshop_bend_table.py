"""K1: one workshop bend table written by the K-factor page, read by press brake and sheet unfolding."""
from dataclasses import replace

import pytest

from shared import bend_table
from shared.bend_table import Row
from test_fusion_workbench import window  # noqa: F401


class Memory(dict):
    def set(self, key, value):
        self[key] = value


def row(**values):
    base = dict(material='S235JR', thickness_mm=2, die_opening_mm=16, punch_radius_mm=1, inner_radius_mm=2.6,
                k_factor=.42, bend_deduction_mm=3.9, springback_deg=1.5, measured_by='Ayşe', measured_on='2026-12-01')
    return Row.create(**{**base, **values})


def test_rows_are_validated_replaced_by_key_and_found_with_aliases():
    settings = Memory()
    bend_table.add(settings, row())
    bend_table.add(settings, row(k_factor=.44, measured_on='2026-12-02'))       # same key → replaced
    bend_table.add(settings, row(material='1.4301 (AISI 304)', k_factor=.45))
    rows = bend_table.load(settings)
    assert len(rows) == 2
    assert bend_table.lookup(rows, 'S235', 2, 16, 1).k_factor == .44
    assert bend_table.lookup(rows, 'AISI 304', 2).k_factor == .45
    assert bend_table.lookup(rows, 'S235JR', 2, 24, 1) is None
    for bad in (dict(material=''), dict(k_factor=1.5), dict(thickness_mm=0), dict(measured_on='01.12.2026')):
        with pytest.raises(ValueError):
            row(**bad)
    settings[bend_table.KEY].append({'material': 'x'})                               # a damaged row is skipped
    assert len(bend_table.load(settings)) == 2
    assert 'genel bant' in bend_table.general_band_note('S355JR', 3)


def test_rows_become_forming_bd_table_entries():
    from core.unfolding.forming.mechanics import normalize_options
    entries = bend_table.forming_rows([row(), row(material='S355JR')], 'S235JR')
    assert len(entries) == 1 and entries[0]['deduction_mm'] == 3.9 and entries[0]['tool_id'] == 'V16-R1'
    normalize_options(dict(method='bd_table', table=entries, material=dict(grade='S235JR')))   # accepted by forming


def test_k_factor_page_writes_a_calibrated_coupon_and_then_reads_it(window):
    window.navigate('k_factor'); page = window.pages['k_factor']; h = page.helper
    for key, value in (('grade', 'S235JR'), ('thickness', '2'), ('punch', '1'), ('die', '16'), ('angle', '90'),
                       ('method', 'BA ölçümü'), ('radius', '2.5'), ('ba', '4.9'), ('springback', '1,5'),
                       ('measured_by', 'Ayşe')):
        h.set_value(key, value)
    page.calculate_helper()
    assert page.workshop_button.isEnabled()
    page.workshop_button.click()
    [saved] = bend_table.load(window.settings)
    assert saved.material == 'S235JR' and saved.die_opening_mm == 16 and saved.springback_deg == 1.5
    h.set_value('method', 'Tablo'); h.set_value('radius', ''); page.calculate_helper()
    assert 'atölye ölçümü' in page.calculation_text.text() and 'Atölye tablosu' in page.calculation_notes.text()
    h.set_value('grade', 'S355JR'); page.calculate_helper()
    assert 'genel bant' in page.calculation_notes.text() and not page.workshop_button.isEnabled()


def test_press_brake_and_sheet_unfolding_read_the_table(window, qtbot):
    from modules.press_brake.demo import load_demo
    from modules.press_brake.workshop import step_row, describe
    plan = load_demo('box')
    plan = replace(plan, part=replace(plan.part, material='S235JR'))
    settings = Memory()
    assert 'genel bant' in describe(step_row(plan, plan.steps[0], settings), plan.part)
    bend_table.add(settings, row(die_opening_mm=16, punch_radius_mm=.2))           # demo punch tip R 0.2, V16
    found = step_row(plan, plan.steps[0], settings)
    assert found is not None and 'iç R 2,6' in describe(found, plan.part)
    window.navigate('sheet_unfolding'); page = window.pages['sheet_unfolding']
    bend_table.add(window.settings, row())
    page.forming.grade.setCurrentText('S235JR')
    assert page.forming.fill_from_workshop() and page.forming.boxes['method'].currentData() == 'bd_table'
    assert '"deduction_mm": 3.9' in page.forming.extra.toPlainText()
    page.forming.grade.setCurrentText('AISI 316')
    assert not page.forming.fill_from_workshop() and 'ölçüm yok' in page.forming.error.text()
