from PySide6.QtWidgets import QFileDialog, QGraphicsPolygonItem

from gui_qt.app import MainWindow, create_application


def open_page(qtbot, tmp_path):
    create_application([])
    window = MainWindow(tmp_path/'settings.json')
    qtbot.addWidget(window)
    window.navigate('weld')
    return window, window.pages['weld']


def labels(scene, tag='labels'):
    return ' '.join(item.toPlainText() for item in scene.tagged.get(tag, []))


def test_weld_navigation_reports_scope_and_clears_invalid_result(qtbot, tmp_path, monkeypatch):
    window, page = open_page(qtbot, tmp_path)
    assert page.headline.text() == 'Dikiş yeterli · kullanım %12'
    assert 'kN taşır' in page.summary.text() and 'aISO' not in page.summary.text()
    assert 'Standart bütünüyle uygulanmaz' in page.scope_note.text()
    target = tmp_path/'weld.csv'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(target), 'CSV'))
    page.save_report()
    content = target.read_text(encoding='utf-8-sig')
    assert 'Standart bütünüyle uygulanmaz' in content and 'Fw,Rd' in content and 'Yeterli boğaz' in content
    page.form.set_value('length', '0')
    qtbot.waitUntil(lambda: page.result is None)
    assert not page.report and 'Dikiş boyu' in page.status_text
    assert 'labels' in page.diagrams['weld'].vector.tagged and 'weld_bead' not in page.diagrams['weld'].vector.tagged


def test_sketch_shows_the_weld_and_loads_and_the_verdict_says_what_to_do(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    assert [page.diagram_tabs.tabText(i) for i in range(page.diagram_tabs.count())] == ['Kaynak ve yükler', 'Sonuç']
    weld, verdict = page.diagrams['weld'].vector, page.diagrams['verdict'].vector
    assert {'weld_section', 'throat', 'weld_bead', 'along_load', 'across_load', 'plates'} <= set(weld.tagged)
    assert len(weld.tagged['weld_section']) == 1 and isinstance(weld.tagged['weld_section'][0], QGraphicsPolygonItem)
    assert 'a = 4 mm' in labels(weld) and 'F∥ = 10 kN' in labels(weld)
    assert {'directional_bar', 'simplified_bar', 'limit'} <= set(verdict.tagged)
    assert 'YETERLİ' in labels(verdict, 'verdict')

    page.form.set_value('count', '2'); page.form.set_value('size_kind', 'Bacak z'); page.form.set_value('size', '6')
    page.form.set_value('across_force', '300')
    qtbot.waitUntil(lambda: page.result.count == 2 and page.result.across_n == 300000)
    assert len(weld.tagged['weld_section']) == 2 and 'toplam 200 mm' in labels(weld)
    assert page.headline.text().startswith('Dikiş yetersiz')
    assert '8 mm levhaya en fazla a = 5,66 mm' in page.summary.text()
    page.form.set_value('thin_plate', '12')
    qtbot.waitUntil(lambda: page.result.thin_plate_mm == 12)
    assert page.summary.text().startswith('Boğazı a = 6 mm')
    assert 'YETERSİZ' in labels(verdict, 'verdict') and 'Çözüm' in labels(verdict, 'verdict')


def test_forces_are_typed_in_kn_or_kg_and_converted_when_the_unit_changes(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    caption = page.form.form.labelForField(page.form.fields['along_force'])
    assert page.form.value('force_unit') == 'kN' and caption.text() == 'Boyuna yük F∥ · kN'
    assert page.result.along_n == 10000
    page.form.set_value('force_unit', 'kg')
    qtbot.waitUntil(lambda: page.result.force_unit == 'kg')
    assert page.form.value('along_force') == '1019,72' and caption.text() == 'Boyuna yük F∥ · kg'
    assert abs(page.result.along_n-10000) < .1
    assert 'kg taşır' in page.summary.text()
    assert 'F∥ = 1.020 kg' in labels(page.diagrams['weld'].vector)
    page.form.set_value('force_unit', 'kN')
    qtbot.waitUntil(lambda: page.result.force_unit == 'kN')
    assert page.form.value('along_force') == '10'


def test_process_choice_is_shown_on_the_form_sketch_and_report(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    assert 'ISO 4063 · 135' in page.process_note.text()
    page.form.set_value('process', 'Lazer')
    qtbot.waitUntil(lambda: page.result.process == 'Lazer')
    assert 'ISO 4063 · 52' in page.process_note.text()
    assert 'Lazer · ISO 4063 52' in labels(page.diagrams['weld'].vector, 'process')
    assert ('Kaynak yöntemi', 'Lazer · ISO 4063 52') in page.report
    assert page.headline.text() == 'Dikiş yeterli · kullanım %12'


def test_every_input_explains_itself(qtbot, tmp_path):
    window, page = open_page(qtbot, tmp_path)
    assert all(widget.toolTip() for widget in page.form.fields.values())
    assert 'a ≈ 0,7 × z' in page.form.fields['size_kind'].toolTip()
