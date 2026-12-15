import re

import pytest
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter

from gui_qt.app import MainWindow, create_application
from modules.power_drive import rules, sketches
from modules.power_drive.ui import num, table_number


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
    page.form.set_value('conveyor__speed', '1.500')
    qtbot.waitUntil(lambda: '1.500' in page.status_text)
    assert 'belirsiz' in page.status_text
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


@pytest.mark.parametrize('app', rules.APPS, ids=lambda app: app.key)
def test_alan_adlari_ve_olcu_yardimi(app):
    for field in app.fields:
        assert field.title.strip() and field.help.strip(), field.key
        assert not re.search(r'η|λ|J·n²|[αβμρφ]|\b(?:i|Fi|d[0-9]|Rm|Cw|Da|Dt|[A-Z])\b', field.title)
        if not field.choices:
            with pytest.raises(ValueError) as error:
                field.parse('abc')
            assert field.title in str(error.value) and field.help not in str(error.value)


def test_sonuc_sutunlari_ve_virgul_hizasi(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    model = page.metrics.model()
    assert model.columnCount() == 3 and model.headerData(2, Qt.Horizontal) == 'Birim'
    assert num(1234.567, 3) == '1 234,567'
    assert [table_number(v) for v in (1400.0, 22.0, 596.801, 89.52, 0.4481, 1234.6)] == \
        ['1 400', '22', '596,8', '89,52', '0,448', '1 235']
    for key in page.gallery.cards:
        page.gallery.select(key)
        assert 'Simgeler' in page.formulas.text()
        for row in range(model.rowCount()):
            value = model.index(row, 1)
            assert value.data(Qt.TextAlignmentRole) & Qt.AlignRight
            assert model.index(row, 0).data(Qt.TextAlignmentRole) & Qt.AlignLeft
            assert not re.fullmatch(r'-?[0-9 ]+,0+', value.data())
        power = next(r for r in model.rows if r['key'] == 'Gereken motor gücü')
        assert power['unit'] == 'kW' and 'kW' not in power['value']
    page.gallery.select('hoist')
    page.form.set_value('motor_power', '0,18')
    qtbot.waitUntil(lambda: page.result is None)
    assert 'Otomatik' in page.status_text and '0,18' in page.status_text


@pytest.mark.parametrize('key', sketches.SKETCHES)
@pytest.mark.parametrize('theme', ('dark', 'light'))
def test_hareketli_kareler(qapp, key, theme):
    def frame(t):
        image = QImage(400, 240, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            sketches.paint(painter, QRectF(0, 0, 400, 240), key, t, theme)
        return image

    assert frame(1.3) != frame(1.34)
    assert frame(0) != frame(2.5)
    if key in ('travel', 'hoist'):
        assert frame(2.7) == frame(2.9)
        assert frame(3.2) != frame(2.9)


def test_load_groups_and_live_dimensions_follow_inputs(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    page.animate_box.setChecked(False)
    assert 'conveyor__capacity' not in visible_fields(page, 'conveyor')
    page.form.set_value('conveyor__angle', '12,5')
    page.form.set_value('conveyor__load', 'Dökme yük')
    qtbot.waitUntil(lambda: '12,5°' in page.sketch.accessibleDescription())
    names = visible_fields(page, 'conveyor')
    assert 'conveyor__capacity' in names and 'conveyor__part_mass' not in names
    assert 'conveyor__middle_l' not in names
    assert 'F  ' in page.sketch.accessibleDescription()
    assert page.cards.items[0][1].text() == table_number(page.result.output.power_kw) + ' kW'
    page.form.set_value('conveyor__trough', 'Üç makaralı oluk')
    qtbot.waitUntil(lambda: 'conveyor__middle_l' in visible_fields(page, 'conveyor'))
    page.form.set_value('conveyor__speed', '0')
    qtbot.waitUntil(lambda: page.cards.isHidden())
    assert page.sketch.parameters is None


@pytest.mark.parametrize('theme', ('dark', 'light'))
def test_annotation_contrast(theme):
    from gui_qt.theme import COLORS
    from PySide6.QtGui import QColor

    def luminance(color):
        def linear(c):
            return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
        r, g, b, _ = color.getRgbF()
        return .2126 * linear(r) + .7152 * linear(g) + .0722 * linear(b)

    lo, hi = sorted((luminance(sketches.Ink(theme).text), luminance(QColor(COLORS[theme]['canvas']))))
    assert (hi + .05) / (lo + .05) >= 4.5


def test_linear_cruise_and_brake_hold():
    position = lambda t: sketches.stroke(t)[0]
    assert position(1.5) - position(1) == pytest.approx(position(2) - position(1.5))
    assert position(2.6) - position(2.5) < position(2.5) - position(2.4)
    assert sketches.stroke(2.7) == (1, 1, 1)
    assert sketches.stroke(5.7) == (0, 1, -1)
