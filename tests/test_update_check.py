"""New-release notice: compares the site's latest EXE with the running one."""
from datetime import datetime, timezone
import json

import pytest

from shared import app_info, update_check

BUILT = datetime(2026, 12, 14, 6, 20, tzinfo=timezone.utc)
SITE = {'tag': 'GOKWORKS 14.12.2026.exe', 'name': 'GOKWORKS 14.12.2026.exe',
        'publishedAt': '2026-12-14T06:25:57.363Z', 'url': '/indir', 'size': 171704603}


def test_the_same_file_uploaded_after_it_was_built_is_not_a_new_release():
    assert update_check.newer_release(SITE, BUILT, 171704603) is None


def test_a_later_different_upload_is_a_new_release_with_its_date():
    found = update_check.newer_release(SITE, datetime(2026, 12, 9, 8, 50, tzinfo=timezone.utc), 171700093)
    assert found['date'] == '14.12.2026' and found['size'] == 171704603
    assert found['name'] == 'GOKWORKS 14.12.2026.exe'


def test_an_exe_built_after_the_site_upload_is_not_told_to_downgrade():
    later = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
    assert update_check.newer_release(SITE, later, 1) is None


@pytest.mark.parametrize('answer', [None, [], {}, {**SITE, 'size': '171704603'}, {**SITE, 'size': 0},
                                    {**SITE, 'publishedAt': 'dün'}, {**SITE, 'publishedAt': '2026-12-14T06:25:57'}])
def test_unexpected_site_answers_show_nothing(answer):
    assert update_check.newer_release(answer, BUILT.replace(day=1), 1) is None


def test_source_runs_and_older_exes_without_a_build_time_never_ask_the_site(monkeypatch):
    monkeypatch.setattr(update_check, 'fetch', lambda *a, **k: pytest.fail('site queried'))
    monkeypatch.delattr(update_check.sys, 'frozen', raising=False)
    assert update_check.check() is None
    monkeypatch.setattr(update_check.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(app_info, '_package_info', lambda: {'schema': 1, 'version': '1.4'})
    assert update_check.check() is None


def test_packaged_exe_reads_its_build_time_and_size_then_asks_once(monkeypatch, tmp_path):
    exe = tmp_path / 'GOKWORKS.exe'; exe.write_bytes(b'MZ' + b'0' * 98)
    monkeypatch.setattr(update_check.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(update_check.sys, 'executable', str(exe))
    monkeypatch.setattr(app_info, '_package_info', lambda: {'built': '2026-12-09T08:50:00+00:00'})
    asked = []
    monkeypatch.setattr(update_check, 'fetch', lambda url, timeout: asked.append((url, timeout)) or SITE)
    assert update_check.check()['date'] == '14.12.2026'
    assert asked == [(update_check.RELEASE_URL, update_check.TIMEOUT)]


@pytest.mark.parametrize('error', [OSError('çevrimdışı'), ValueError('bozuk JSON'), TimeoutError()])
def test_offline_or_broken_site_is_silent(monkeypatch, tmp_path, error):
    exe = tmp_path / 'GOKWORKS.exe'; exe.write_bytes(b'MZ')
    monkeypatch.setattr(update_check.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(update_check.sys, 'executable', str(exe))
    monkeypatch.setattr(app_info, '_package_info', lambda: {'built': '2026-12-09T08:50:00+00:00'})

    def fail(*_):
        raise error
    monkeypatch.setattr(update_check, 'fetch', fail)
    assert update_check.check() is None


def test_request_sends_only_a_generic_client_name_and_reads_a_small_answer(monkeypatch):
    seen = {}

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, limit):
            seen['limit'] = limit
            return json.dumps(SITE).encode()

    def urlopen(request, timeout):
        seen.update(url=request.full_url, headers=dict(request.header_items()), timeout=timeout)
        return Response()
    monkeypatch.setattr(update_check.urllib.request, 'urlopen', urlopen)
    assert update_check.fetch() == SITE
    assert seen['url'] == 'https://gokworks.com/api/release' and seen['timeout'] == update_check.TIMEOUT
    assert seen['headers'] == {'User-agent': 'GOKWORKS', 'Accept': 'application/json'}
    assert seen['limit'] <= 16_384


def test_main_window_shows_the_notice_and_opens_the_download_page(qtbot, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox
    from gui_qt.app import MainWindow
    window = MainWindow(settings_path=tmp_path / 'settings.json'); qtbot.addWidget(window)
    assert window.update_notice.isHidden()
    window.update_available(None)
    assert window.update_notice.isHidden()
    window.update_available(update_check.newer_release(SITE, BUILT.replace(day=9), 1))
    assert not window.update_notice.isHidden()
    assert window.update_notice.text() == 'Yeni sürüm mevcut · 14.12.2026'
    assert 'Yeni GOKWORKS sürümü' in window.global_status.toolTip()

    opened = []
    monkeypatch.setattr('PySide6.QtGui.QDesktopServices.openUrl', lambda url: opened.append(url.toString()))
    chosen = {}

    def exec_(box):
        chosen['text'] = box.text() + ' ' + box.informativeText()
        box_buttons = {b.text(): b for b in box.buttons()}
        chosen['buttons'] = sorted(box_buttons)
        box.clickedButton = lambda: box_buttons['İndirme sayfasını aç']
        return 0
    monkeypatch.setattr(QMessageBox, 'exec', exec_)
    window.update_notice.click()
    assert opened == ['https://gokworks.com/indir']
    assert chosen['buttons'] == ['Daha sonra', 'İndirme sayfasını aç']
    assert '14.12.2026' in chosen['text'] and '172 MB' in chosen['text']


def test_later_keeps_the_notice_for_another_time(qtbot, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox
    from gui_qt.app import MainWindow
    window = MainWindow(settings_path=tmp_path / 'settings.json'); qtbot.addWidget(window)
    window.update_available(update_check.newer_release(SITE, BUILT.replace(day=9), 1))
    opened = []
    monkeypatch.setattr('PySide6.QtGui.QDesktopServices.openUrl', lambda url: opened.append(url))

    def exec_(box):
        later = next(b for b in box.buttons() if b.text() == 'Daha sonra')
        box.clickedButton = lambda: later
        return 0
    monkeypatch.setattr(QMessageBox, 'exec', exec_)
    window.update_notice.click()
    assert opened == [] and not window.update_notice.isHidden()


def test_window_from_source_does_not_schedule_a_check(qtbot, monkeypatch, tmp_path):
    from gui_qt import app as shell
    started = []
    monkeypatch.setattr(shell.MainWindow, 'check_for_update', lambda self: started.append(self))
    monkeypatch.delattr(shell.sys, 'frozen', raising=False)
    window = shell.MainWindow(settings_path=tmp_path / 'settings.json'); qtbot.addWidget(window)
    qtbot.wait(4500)
    assert started == []

