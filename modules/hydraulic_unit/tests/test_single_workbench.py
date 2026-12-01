"""End-to-end checks for one project shared by the form and detailed editors."""

from dataclasses import replace

import pytest
from PySide6.QtWidgets import QFileDialog

from gui_qt import projects
from modules.hydraulic_unit.core.models import Project
from modules.hydraulic_unit.core.service import calculate_project
from modules.hydraulic_unit.serialization import load, save
from modules.hydraulic_unit.view_parts import show, text_number

from .test_practical import edit, page as page


def test_numbers_use_a_decimal_comma_and_do_not_drop_whole_digit():
    assert text_number(1000.) == '1000'
    assert text_number(12.35) == '12,35'
    assert show(110., 'bar') == '110 bar'


def test_uncalculated_draft_prompts_before_open_and_recovers_the_typed_value(page, tmp_path, monkeypatch):
    page.mark_project_saved()
    edit(page, bore='80')
    assert page.has_unsaved_changes() and page.project.cylinders[0].bore == .063

    opened = []
    monkeypatch.setattr(projects, 'ask', lambda *_: projects.CANCEL)
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *_: opened.append(True))
    page.open_project()
    assert not opened and page.quick.inputs['bore'].text() == '80'

    recovered = tmp_path/'taslak.gwhyd'
    page.write_recovery(recovered)
    assert load(recovered).cylinders[0].bore == .08


def test_save_from_unsaved_dialog_calculates_the_draft_before_continuing(page, tmp_path, monkeypatch):
    page.mark_project_saved()
    edit(page, bore='80')
    target = tmp_path/'silindir.gwhyd'
    monkeypatch.setattr(projects, 'ask', lambda *_: projects.SAVE)
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *_: (str(target), ''))
    page.load_example()
    assert load(target).cylinders[0].bore == .08
    assert page.project.cylinders[0].bore == .063 and not page.has_unsaved_changes()


def test_invalid_recovery_does_not_detach_or_dirty_the_open_project(page, tmp_path):
    saved = tmp_path/'asıl.gwhyd'
    save(page.project, saved)
    page.load_path(saved)
    project = page.project
    result = page.result
    broken = tmp_path/'bozuk.gwhyd'
    broken.write_text('{broken', encoding='utf-8')

    with pytest.raises(ValueError):
        page.restore_recovery(broken)

    assert page.path == saved and page.project == project and page.result == result
    assert not page.has_unsaved_changes()


def test_advanced_pump_input_and_uncalculated_stroke_keep_both_values(page):
    edit(page, stroke='400')
    page.open_detailed(2)
    pump = page.fields['pump.displacement'][0]
    pump.setText('21'); pump.textEdited.emit('21')

    assert not page.quick.auto_pump.isChecked()
    assert not page.timer.isActive() and page.result is None
    assert not page.tabs.isTabEnabled(1)
    page.quick.calculate()

    assert page.project.cylinders[0].stroke == .4
    assert page.project.pump.displacement == pytest.approx(21e-6)
    assert page.tabs.isTabEnabled(1)
    assert page.cylinder_table.item(0, 3).text() == '400'
    assert page.quick.ready


def test_project_units_and_name_do_not_rewrite_a_speed_based_movement(page, tmp_path):
    page.quick.calculate()
    original = page.project
    phases = tuple(replace(phase, speed=original.cylinders[0].stroke / phase.duration, duration=None)
                   for phase in original.phases)
    saved = replace(original, phases=phases)
    path = tmp_path/'hizla.gwhyd'
    save(saved, path)
    page.load_path(path)

    page.units.setCurrentIndex(page.units.findData('us'))
    page.name.setText('Pres 2'); page.name.textEdited.emit('Pres 2')
    page.recalculate()
    page.quick.calculate()

    assert page.project == replace(saved, name='Pres 2', display_units='us')


def test_opening_and_recalculating_keep_exact_unedited_pipe_loss_coefficients(page, tmp_path):
    zeta = (0.12345678912345, 1.23456789987654)
    source = replace(page.project, pipe=replace(page.project.pipe, zeta=zeta))
    path = tmp_path/'detayli-kayip.gwhyd'
    save(source, path)
    page.load_path(path)

    assert page.project == source
    assert page.result.input_fingerprint == calculate_project(source).input_fingerprint
    page.units.setCurrentIndex(page.units.findData('us'))
    page.quick.calculate()
    assert page.project.pipe.zeta == zeta
    assert load(path) == source

    field = page.fields['pipe.zeta'][0]
    field.setText('0,75; 2')
    field.textEdited.emit(field.text())
    page.quick.calculate()
    assert page.project.pipe.zeta == (0.75, 2.0)


def test_detail_section_preserves_independent_cylinder_check_inputs(page):
    page.open_detailed()
    widget = page.fields['point.force'][0]
    widget.setText('42')
    page.details.set_expanded(False)
    edit(page, bore='80')
    page.quick.calculate()
    page.open_detailed()
    assert widget.text() == '42'


def test_change_one_detailed_movement_and_keep_the_remaining_rows(page, tmp_path):
    from modules.hydraulic_unit.ui import PHASE_COLUMNS

    custom = Project()
    path = tmp_path/'ozel.gwhyd'
    save(custom, path)
    page.load_path(path)
    page.quick.open_plan()
    columns = [name for name, *_ in PHASE_COLUMNS]
    page.phase_table.selectRow(0)
    page.phase_input_method.setCurrentIndex(page.phase_input_method.findData('duration'))
    page.phase_table.item(0, columns.index('duration')).setText('5')
    page.recalculate()

    assert not page.quick.allowed and page.quick.ready
    assert page.result.cycle['phases'][0].speed == pytest.approx(.25/5)
    assert page.project.phases[1:] == custom.phases[1:]


def test_pump_recommendation_changes_volume_without_raising_pressure_limit(page):
    page.quick.auto_pump.setChecked(False)
    edit(page, bore='80', stroke='400', extend_time='2', return_time='3')
    page.quick.calculate()
    before = page.project.pump
    nominal = page.result.cycle['displacement']['nominal']
    assert nominal is not None

    page.open_detailed(2)
    page.recommended_pump.click()
    assert page.project.pump == replace(before, displacement=nominal)
