from PySide6.QtCore import Qt

from gui_qt.app import MainWindow, create_application
from modules.power_drive import rules


def open_page(qtbot, tmp_path):
    create_application([])
    window = MainWindow(tmp_path/'settings.json')
    qtbot.addWidget(window)
    window.show()
    window.navigate('power_drive')
    return window, window.pages['power_drive']


def visible_fields(page, app_key):
    return [name for name, widget in page.form.fields.items()
            if name.startswith(app_key + '__') and page.form.form.isRowVisible(widget)]


def test_cards_switch_the_form_and_the_live_sketch(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    assert list(page.gallery.cards) == [app.key for app in rules.APPS]
    assert page.app_key == 'conveyor' and page.gallery.cards['conveyor'].isChecked()
    assert visible_fields(page, 'conveyor') and not visible_fields(page, 'hoist')
    assert not page.form.form.isRowVisible(page.form.fields['brake'])

    qtbot.mouseClick(page.gallery.cards['hoist'], Qt.LeftButton)
    qtbot.waitUntil(lambda: page.app_key == 'hoist')
    assert visible_fields(page, 'hoist') and not visible_fields(page, 'conveyor')
    assert page.form.form.isRowVisible(page.form.fields['brake'])
    assert 'kW' in page.headline.text() and 'Motor 7,5' in page.summary.text().replace('7,50', '7,5')
    assert page.sketch.key == 'hoist' and page.sketch.accessibleName().endswith('Halatlı kaldırıcı')
    assert any(text.startswith('Motor') for text in page.sketch.values)
    assert any(key.startswith('Fren momenti') for key, _ in page.report)
    assert page.diagram_tabs.tabText(page.diagram_tabs.indexOf(page.sketch)) == 'Canlı şema'


def test_motion_toggle_stops_every_timer_and_is_remembered(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    qtbot.waitUntil(lambda: page.sketch.timer.isActive())
    page.animate_box.setChecked(False)
    assert not page.sketch.timer.isActive() and not page.gallery.animate
    page.gallery.wake()
    assert not page.gallery.timer.isActive()
    page.select_app('mixer')
    window.close()

    again = MainWindow(tmp_path/'settings.json')
    qtbot.addWidget(again)
    again.show()
    again.navigate('power_drive')
    restored = again.pages['power_drive']
    assert restored.app_key == 'mixer' and not restored.animate_box.isChecked()
    assert restored.gallery.cards['mixer'].isChecked()


def test_bad_values_show_a_readable_error_and_recover(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    page.form.set_value('conveyor__speed', '0')
    qtbot.waitUntil(lambda: page.result is None)
    assert not page.report and 'Bant hızı' in page.status_text
    page.form.set_value('conveyor__speed', '0,5')
    qtbot.waitUntil(lambda: page.result is not None)
    assert page.report


def test_every_sketch_paints_in_both_themes(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    for appearance in ('dark', 'light'):
        window.set_theme(appearance)
        for key, card in page.gallery.cards.items():
            page.gallery.select(key)
            qtbot.waitUntil(lambda key=key: page.sketch.key == key)
            assert not card.grab().isNull() and not page.sketch.grab().isNull()
