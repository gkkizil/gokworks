from PySide6.QtWidgets import QFileDialog

from gui_qt.app import MainWindow, create_application


def test_weld_navigation_reports_scope_and_clears_invalid_result(qtbot, tmp_path, monkeypatch):
    create_application([])
    window = MainWindow(tmp_path/'settings.json')
    qtbot.addWidget(window)
    window.navigate('weld')
    page = window.pages['weld']
    assert 'Yönsel' in page.headline.text()
    assert 'Standart bütünüyle uygulanmaz' in page.summary.text()
    target = tmp_path/'weld.csv'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(target), 'CSV'))
    page.save_report()
    content = target.read_text(encoding='utf-8-sig')
    assert 'Standart bütünüyle uygulanmaz' in content and 'Fw,Rd' in content
    page.form.set_value('length', '0')
    qtbot.waitUntil(lambda: page.result is None)
    assert not page.report and 'Etkin dikiş boyu' in page.status_text
