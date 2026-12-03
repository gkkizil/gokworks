from PySide6.QtWidgets import QFileDialog

from gui_qt.app import MainWindow, create_application


def test_optional_preload_section_preserves_static_results_and_adds_report_rows(qtbot, tmp_path, monkeypatch):
    create_application([])
    window = MainWindow(tmp_path/'settings.json')
    qtbot.addWidget(window)
    window.navigate('bolt')
    page = window.pages['bolt']
    old_result, old_report = page.result, list(page.report)
    assert not page.preload_section.is_expanded()
    page.preload_section.set_expanded(True)
    assert page.result == old_result and page.report[:len(old_report)] == old_report
    assert 'Sıkma momenti' in page.preload_summary.text()

    target = tmp_path/'preload.csv'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(target), 'CSV'))
    page.save_report()
    content = target.read_text(encoding='utf-8-sig')
    assert 'VDI 2230 Blatt 1' in content and 'Hızlı tork, aynı ön yük' in content

    page.preload_form.set_value('mu_bearing', 'nan')
    qtbot.waitUntil(lambda: 'sonlu' in page.preload_summary.text())
    assert page.result == old_result and page.report == old_report
