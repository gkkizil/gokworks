"""A2: one masked, atomically written bug-report ZIP from the About dialog."""
import json
import zipfile

import pytest

from gui_qt.about import AboutDialog
from shared.error_report import build_report, masker
from test_fusion_workbench import window  # noqa: F401

SECRET = r'Hata: C:\Users\ayse\Desktop\gizli proje\parca.dxf açılamadı' + '\nayse oturumu'


def logs(folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder/'GOKWORKS-ui-1.log').write_text(SECRET, encoding='utf-8')
    (folder/'baska.txt').write_text('alınmaz', encoding='utf-8')
    return folder


def test_masking_hides_user_home_and_paths():
    hide = masker(True, user='ayse', home=r'C:\Users\ayse')
    text = hide(r'C:\Users\ayse\Desktop\a.dxf; D:\İş\Kalıp\b.SLDPRT, kullanıcı ayse')
    assert 'ayse' not in text and 'Kalıp' not in text
    assert '<YOL>/a.dxf;' in text and '<YOL>/b.SLDPRT,' in text and '<KULLANICI>' in text
    assert hide(r'Ev klasörü C:\Users\ayse') == 'Ev klasörü <YOL>/ayse'.replace('ayse', '<KULLANICI>')
    assert masker(False)(r'C:\x\y') == r'C:\x\y'


def test_zip_has_version_page_last_text_and_masked_logs(tmp_path, monkeypatch):
    monkeypatch.setenv('USERNAME', 'ayse')
    path = build_report(tmp_path/'rapor.zip', page='nesting', page_title='Nesting · Sac maliyeti',
                        last_text=r'Durum: C:\Users\ayse\x.dxf okunamadı', log_dir=logs(tmp_path/'logs'))
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        info = json.loads(archive.read('bilgi.json'))
        log = archive.read('gunlukler/GOKWORKS-ui-1.log').decode()
        last = archive.read('son-gunluk.txt').decode()
    assert names == {'bilgi.json', 'son-gunluk.txt', 'gunlukler/GOKWORKS-ui-1.log', 'BENİOKU.txt'}
    assert info['page'] == 'nesting' and info['application'] and info['masked'] is True
    assert 'gizli proje' not in log and 'ayse' not in log and '<YOL>/parca.dxf' in log
    assert 'ayse' not in last and 'x.dxf' in last
    unmasked = build_report(tmp_path/'acik.zip', log_dir=tmp_path/'logs', mask=False)
    with zipfile.ZipFile(unmasked) as archive:
        assert 'gizli proje' in archive.read('gunlukler/GOKWORKS-ui-1.log').decode()


def test_failed_write_keeps_the_existing_file(tmp_path, monkeypatch):
    target = tmp_path/'rapor.zip'; target.write_bytes(b'eski')
    import shared.error_report as module
    monkeypatch.setattr(module, '_publish', lambda *a: (_ for _ in ()).throw(OSError('disk dolu')))
    with pytest.raises(OSError):
        build_report(target, log_dir=tmp_path)
    assert target.read_bytes() == b'eski' and not list(tmp_path.glob('.gokworks-*'))
    with pytest.raises(ValueError):
        build_report(tmp_path/'rapor.txt', log_dir=tmp_path)


def test_about_dialog_writes_the_report_for_the_open_page(window, qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path/'local'))
    window.navigate('profile_cutting')
    window.pages['profile_cutting'].set_status('Son işlem tamamlandı.')
    dialog = AboutDialog(window); qtbot.addWidget(dialog); dialog.show()
    assert dialog.report_button.text() == 'Hata raporu oluştur…' and dialog.mask_report.isChecked()
    output = dialog.create_report(str(tmp_path/'r.zip'))
    with zipfile.ZipFile(output) as archive:
        info = json.loads(archive.read('bilgi.json'))
        assert info['page'] == 'profile_cutting' and info['page_title'] == 'Profil kesim'
        assert 'Son işlem tamamlandı.' in archive.read('son-gunluk.txt').decode()
    assert 'kaydedildi' in dialog.report_status.text()
