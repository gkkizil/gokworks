"""Settings publication must preserve complete files and unrelated user data."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from threading import Barrier

import pytest

from shared.settings import save_settings


def test_settings_store_merges_unrelated_writers_and_keeps_a_json_baseline(qapp,tmp_path):
    from gui_qt.settings import SettingsStore

    path = tmp_path/'settings.json'
    first = SettingsStore(path)
    second = SettingsStore(path)
    first.set('outline',((0,0),(10,10)))
    second.set('appearance','light')
    assert first.flush() and second.flush()
    first.set('outline',((0,0),(20,10)))
    assert first.flush()
    assert second.current('outline')==[[0,0],[20,10]]
    assert json.loads(path.read_text())=={'outline':[[0,0],[20,10]],'appearance':'light'}


@pytest.mark.parametrize('value',['1e309','-1e999'])
def test_overflowing_json_number_is_backed_up_and_does_not_break_future_saves(qtbot,tmp_path,value):
    from gui_qt.settings import SettingsStore
    path=tmp_path/'settings.json';original='{"custom":{"mass":'+value+'}}'
    path.write_text(original)
    store=SettingsStore(path);store.set('appearance','light')
    assert store.flush(),store.last_error
    assert json.loads(path.read_text())=={'appearance':'light'}
    backups=list(tmp_path.glob('settings.invalid-*.json'))
    assert len(backups)==1 and backups[0].read_text()==original


def test_deeply_nested_corrupt_settings_do_not_crash_loading_or_block_recovery(qtbot,tmp_path):
    from gui_qt.settings import SettingsStore
    from shared.settings import load_settings
    path=tmp_path/'settings.json';original='{"custom":'+'['*3000+'0'+']'*3000+'}'
    path.write_text(original)
    assert load_settings(path)=={}
    store=SettingsStore(path);store.set('appearance','dark');assert store.flush()
    backups=list(tmp_path.glob('settings.invalid-*.json'))
    assert len(backups)==1 and backups[0].read_text()==original


def test_unique_temporary_preserves_unrelated_file_and_cleans_up_on_failure(tmp_path, monkeypatch):
    path = tmp_path/'settings.json'; path.write_text('{"old":true}')
    unrelated = path.with_suffix('.tmp'); unrelated.write_text('user data')
    def fail(*args): raise OSError('disk unavailable')
    monkeypatch.setattr('shared.settings.os.replace', fail)
    with pytest.raises(OSError): save_settings({'new': 'İmalat'}, path)
    assert json.loads(path.read_text()) == {'old': True}
    assert unrelated.read_text() == 'user data'
    assert not list(tmp_path.glob('.gokworks-settings-*'))


def test_concurrent_writers_publish_only_complete_independent_files(tmp_path, monkeypatch):
    path = tmp_path/'settings.json'; gate = Barrier(2); replace = os.replace; fsync = os.fsync
    paths = []
    def publish(source, target):
        paths.append(source)
        replace(source, target)
    def flush(fd):
        # Both writes must coexist before serialized publication. Forcing two
        # MoveFileEx calls simultaneously is itself invalid on Windows.
        gate.wait(timeout=5)
        fsync(fd)
    monkeypatch.setattr('shared.settings.os.fsync', flush)
    monkeypatch.setattr('shared.settings.os.replace', publish)
    values = [{'value': 'A'*10000}, {'value': 'B'*10000}]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda data: save_settings(data, path), values))
    assert json.loads(path.read_text()) in values
    assert len(set(paths)) == 2 and not any(p.exists() for p in paths)


@pytest.mark.parametrize('winerror', [5,32,33])
def test_windows_transient_sharing_error_retries_complete_settings(tmp_path, monkeypatch, winerror):
    path=tmp_path/'settings.json';save_settings({'old':1},path)
    replace=os.replace;calls=[]
    def publish(source,target):
        calls.append(source)
        if len(calls)<3:
            error=PermissionError('sharing violation');error.winerror=winerror;raise error
        replace(source,target)
    monkeypatch.setattr('shared.settings.os.replace',publish)
    monkeypatch.setattr('shared.settings.time.sleep',lambda _:None)
    save_settings({'new':'İmalat'},path)
    assert len(calls)==3 and json.loads(path.read_text())=={'new':'İmalat'}


def test_permanent_windows_denial_is_bounded_and_preserves_existing_settings(tmp_path, monkeypatch):
    path=tmp_path/'settings.json';save_settings({'old':1},path);calls=[]
    def fail(*args):
        calls.append(1);error=PermissionError('denied');error.winerror=5;raise error
    monkeypatch.setattr('shared.settings.os.replace',fail)
    monkeypatch.setattr('shared.settings.time.sleep',lambda _:None)
    with pytest.raises(PermissionError):save_settings({'new':2},path)
    assert len(calls)==5 and json.loads(path.read_text())=={'old':1}
    assert not list(tmp_path.glob('.gokworks-settings-*'))


def test_nonfinite_settings_never_replace_a_valid_file(tmp_path):
    path = tmp_path/'settings.json'; save_settings({'old': 1}, path)
    with pytest.raises(ValueError): save_settings({'value': float('nan')}, path)
    assert json.loads(path.read_text()) == {'old': 1}
