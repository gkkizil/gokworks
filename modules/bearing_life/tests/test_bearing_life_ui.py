from PySide6.QtWidgets import QFileDialog

from gui_qt.app import MainWindow, create_application


def test_bearing_life_page_keeps_basic_life_when_reliability_changes(qtbot, tmp_path, monkeypatch):
    create_application([])
    window = MainWindow(tmp_path/'settings.json')
    qtbot.addWidget(window)
    window.navigate('bearing_life')
    page = window.pages['bearing_life']
    basic = page.headline.text()
    page.form.set_value('reliability', '95')
    qtbot.waitUntil(lambda: page.result.a1 == .64)
    assert page.headline.text() == basic and 'aISO' in page.summary.text()

    target = tmp_path/'bearing.csv'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(target), 'CSV'))
    page.save_report()
    content = target.read_text(encoding='utf-8-sig')
    assert 'Standart bütünüyle uygulanmaz' in content and 'Katsayı a1;0,64' in content

    page.form.set_value('rpm', '0')
    qtbot.waitUntil(lambda: page.result is None)
    assert not page.report and 'Devir n' in page.status_text
