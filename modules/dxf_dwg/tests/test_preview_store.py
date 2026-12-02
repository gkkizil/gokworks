"""Preview snapshots that outlive the session: exact, keyed by revision, never executed."""
from dataclasses import replace
from pathlib import Path

import pytest

from modules.dxf_dwg.preview.models import PreviewCache, Request
from modules.dxf_dwg.preview.store import SnapshotStore
from .test_preview_ui import page as page, payload


def key_for(path, configuration='Bent', stamp=(14, 1)):
    return Request(str(path), configuration, 'body-1', thickness_mm=2.0), stamp, None


@pytest.fixture
def source(tmp_path):
    path = tmp_path / 'Part.SLDPRT'
    path.write_text('source fixture')
    return path


def test_snapshot_round_trip_is_exact(tmp_path, source):
    store, key, original = SnapshotStore(tmp_path / 'cache'), key_for(source), payload(source)
    store.save(key, original)
    assert store.load(key) == original


def test_other_revision_or_request_never_matches(tmp_path, source):
    store = SnapshotStore(tmp_path / 'cache')
    store.save(key_for(source), payload(source))
    assert store.load(key_for(source, stamp=(14, 2))) is None          # re-saved part
    assert store.load(key_for(source, configuration='Other')) is None


@pytest.mark.parametrize('damage', ['foreign', 'truncated', 'other_key'])
def test_damaged_or_foreign_file_is_ignored_and_removed(tmp_path, source, damage):
    store, key = SnapshotStore(tmp_path / 'cache'), key_for(source)
    store.save(key, payload(source))
    target = store.path(key)
    data = target.read_bytes()
    if damage == 'foreign':
        target.write_bytes(b'\x80\x04 not a preview')
    elif damage == 'truncated':
        target.write_bytes(data[:-5])
    else:                                           # another entry's file under this name
        other = key_for(source, 'X')
        store.save(other, payload(source))
        target.write_bytes(store.path(other).read_bytes())
    assert store.load(key) is None and not target.exists()


def test_size_limit_drops_least_recently_used_entries(tmp_path, source):
    store = SnapshotStore(tmp_path / 'cache')
    store.save(key_for(source, stamp=(1, 1)), payload(source))
    entry = store.path(key_for(source, stamp=(1, 1))).stat().st_size
    store.maximum = int(entry * 2.5)
    for stamp in range(2, 6):
        store.save(key_for(source, stamp=(stamp, 1)), payload(source))
    files = list((tmp_path / 'cache').glob('*.gwp'))
    assert sum(f.stat().st_size for f in files) <= store.maximum
    assert store.load(key_for(source, stamp=(5, 1))) is not None        # newest kept
    assert store.load(key_for(source, stamp=(1, 1))) is None


def test_memory_cache_reloads_from_disk_and_refresh_discards_the_source(tmp_path, source):
    store = SnapshotStore(tmp_path / 'cache')
    cache, key, original = PreviewCache(store=store), key_for(source), payload(source)
    cache.put(key, original)
    cache.clear()                                   # e.g. the application was closed
    assert cache.get(key) == original and cache.items
    cache.invalidate_source(str(source))            # forced refresh
    cache.clear()
    assert cache.get(key) is None and not list((tmp_path / 'cache').glob('*.gwp'))


def test_payload_without_a_flat_is_not_stored(tmp_path, source):
    store = SnapshotStore(tmp_path / 'cache')
    cache = PreviewCache(store=store)
    cache.put(key_for(source), replace(payload(source), flat=None))
    assert not (tmp_path / 'cache').exists() or not list((tmp_path / 'cache').glob('*.gwp'))


def test_part_seen_in_an_earlier_session_shows_without_a_solidworks_read(page, qtbot):
    p, window, files = page
    calls = []
    def capture(request, cache, stop):
        calls.append(request.source)
        return payload(request.source)
    p._capture = capture
    p.results.table.selectRow(0)
    qtbot.waitUntil(lambda: p.preview_payload is not None and not window.jobs.busy, timeout=6000)
    assert calls == [str(files[0])]
    store_files = list(p.preview_snapshots.store.folder.glob('*.gwp'))
    assert len(store_files) == 1 and Path(window.settings.path).parent in store_files[0].parents
    p.results.table.selectRow(1)
    qtbot.waitUntil(lambda: calls == [str(files[0]), str(files[1])] and p.preview_payload is not None
                    and not window.jobs.busy, timeout=6000)
    p.preview_snapshots.clear()                     # memory gone, as after a restart
    p.results.table.selectRow(0)
    qtbot.waitUntil(lambda: p.preview_payload is not None and p.preview_payload.source == str(files[0]), timeout=6000)
    assert calls == [str(files[0]), str(files[1])] and p.preview_snapshot_cached
    assert p.preview.flat_view.scene().items() and p.preview.mesh_view.mesh is not None
