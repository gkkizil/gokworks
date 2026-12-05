from PySide6.QtWidgets import QFileDialog, QGraphicsEllipseItem, QGraphicsRectItem

from gui_qt.app import MainWindow, create_application


def open_page(qtbot, tmp_path):
    create_application([])
    window = MainWindow(tmp_path/'settings.json')
    qtbot.addWidget(window)
    window.navigate('bearing_life')
    return window, window.pages['bearing_life']


def test_bearing_life_page_keeps_basic_life_when_reliability_changes(qtbot, tmp_path, monkeypatch):
    window, page = open_page(qtbot, tmp_path)
    basic = page.headline.text()
    page.form.set_value('reliability', '95')
    qtbot.waitUntil(lambda: page.result.a1 == .64)
    assert page.headline.text() == basic and 'aISO' in page.scope_note.text()
    assert '%95 güvenilirlikte' in page.summary.text() and 'yıl' in page.summary.text()

    target = tmp_path/'bearing.csv'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(target), 'CSV'))
    page.save_report()
    content = target.read_text(encoding='utf-8-sig')
    assert 'Standart bütünüyle uygulanmaz' in content and 'Katsayı a1;0,64' in content

    page.form.set_value('rpm', '0')
    qtbot.waitUntil(lambda: page.result is None)
    assert not page.report and 'Devir n' in page.status_text


def test_sketches_show_the_loads_the_rolling_element_and_each_reliability(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    assert [page.diagram_tabs.tabText(i) for i in range(page.diagram_tabs.count())] == [
        'Rulman ve yükler', 'Güvenilirlik ve ömür', 'Uygun rulmanlar']
    assert not page.diagram_tabs.isHidden()
    loads, life = page.diagrams['loads'].vector, page.diagrams['life'].vector
    assert {'radial_load', 'axial_load', 'rating_bar', 'load_bar', 'inner_ring', 'outer_ring'} <= set(loads.tagged)
    assert all(isinstance(item, QGraphicsEllipseItem) for item in loads.tagged['rolling_element'])
    texts = ' '.join(item.toPlainText() for item in loads.tagged['labels'])
    assert 'Fr = 2.500 N' in texts and 'C / P = 12,8' in texts

    page.form.set_value('kind', 'Konik makaralı'); page.form.set_value('axial', '800'); page.form.set_value('y', '1,5')
    qtbot.waitUntil(lambda: page.result.kind == 'Konik makaralı' and page.result.y == 1.5)
    assert all(isinstance(item, QGraphicsRectItem) for item in loads.tagged['rolling_element'])
    assert 'P = 3.700 N' in ' '.join(item.toPlainText() for item in loads.tagged['labels'])
    assert len(life.tagged['bars']) == 5 and len(life.tagged['selected_bar']) == 1
    assert '%90' in ' '.join(item.toPlainText() for item in life.tagged['labels'])

    page.form.set_value('daily_hours', '30')
    qtbot.waitUntil(lambda: page.result is None)
    assert '24 saat' in page.status_text and 'labels' in loads.tagged and 'radial_load' not in loads.tagged
    page.form.set_value('daily_hours', '16')
    qtbot.waitUntil(lambda: page.result is not None)
    assert 'günde 16 saatle' in page.summary.text()


def test_every_input_explains_where_its_value_comes_from(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    assert all(widget.toolTip() for widget in page.form.fields.values())
    assert 'üreticisinin' in page.form.fields['dynamic_rating'].toolTip()


def test_selector_lists_catalogue_bearings_and_transfers_the_choice(qtbot, tmp_path, monkeypatch):
    window, page = open_page(qtbot, tmp_path)
    assert list(page.form.fields['kind'].itemText(i) for i in range(page.form.fields['kind'].count())) == [
        'Sabit bilyalı', 'Eğik bilyalı · 40°', 'Oynak bilyalı', 'Silindirik makaralı · NU', 'Konik makaralı',
        'Oynak makaralı', 'Eksenel bilyalı']
    page.form.set_value('axial', '1000')
    page.form.set_value('required_hours', '20000')
    qtbot.waitUntil(lambda: page.selection is not None and page.selection.axial_n == 1000)
    rows = page.selection_model.rows
    assert rows[0]['designation'] == '6208' and rows[0]['state'] == 'Uygun'
    assert '6208' in page.selection_summary.text() and 'uygun rulman' in page.selection_summary.text()
    states = {row['designation']: row['state'] for row in rows}
    assert 'eksenel yük taşımaz' in states['NU 208 ECP'] and states['1208 ETN9'] == 'Ömür yetersiz.'
    assert page.transfer_button.isEnabled()

    page.diagram_tabs.setCurrentIndex(2)
    page.transfer_selected()
    qtbot.waitUntil(lambda: page.result is not None and page.result.dynamic_rating_n == 32500)
    assert page.result.kind == 'Sabit bilyalı' and page.result.x == .56 and page.result.y == 1.692
    assert '6208 hesaba aktarıldı' in page.status_text
    assert page.result.equivalent_load_n == 3092

    target = tmp_path/'selection.csv'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(target), 'CSV'))
    page.save_report()
    content = target.read_text(encoding='utf-8-sig')
    assert 'Seçici · uygun rulmanlar;6208, 7208 BECBP' in content and 'SKF' in content

    page.form.set_value('bore', '41')
    qtbot.waitUntil(lambda: page.selection is None)
    assert 'Kullanılabilir delik çapları' in page.selection_summary.text() and not page.transfer_button.isEnabled()
    assert page.result is not None  # The life calculation itself stays valid.
