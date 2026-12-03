"""A2: one atomic writer for every module (shared.files.atomic_write)."""
import threading

import pytest

from shared import files
from shared.files import Cancelled, atomic_write


def test_new_file_refuses_to_clobber_and_overwrite_replaces(tmp_path):
    target = tmp_path/'alt'/'a.txt'
    atomic_write(target, lambda t: t.write_text('bir', encoding='utf-8'))
    with pytest.raises(FileExistsError):
        atomic_write(target, lambda t: t.write_text('iki', encoding='utf-8'))
    atomic_write(target, lambda t: t.write_text('üç', encoding='utf-8'), overwrite=True)
    assert target.read_text(encoding='utf-8') == 'üç' and sorted(p.name for p in target.parent.iterdir()) == ['a.txt']


@pytest.mark.parametrize('overwrite', [False, True])
def test_failed_or_cancelled_write_keeps_the_old_file_and_leaves_no_temporary(tmp_path, overwrite):
    target = tmp_path/'a.txt'
    if overwrite:
        target.write_text('eski', encoding='utf-8')

    def broken(path):
        path.write_text('yarım', encoding='utf-8'); raise OSError('disk dolu')
    with pytest.raises(OSError, match='disk dolu'):
        atomic_write(target, broken, overwrite=overwrite)
    stop = threading.Event(); stop.set()
    with pytest.raises(Cancelled):
        atomic_write(target, lambda p: p.write_text('x', encoding='utf-8'), overwrite=overwrite, stop=stop)
    assert [p.name for p in tmp_path.iterdir()] == (['a.txt'] if overwrite else [])
    if overwrite:
        assert target.read_text(encoding='utf-8') == 'eski'


def test_module_helpers_share_the_writer_and_the_cancel_type(tmp_path, monkeypatch):
    from core.unfolding.storage import atomic_write as unfold_write
    from modules.tolerance_stack.calculator import Cancelled as StackCancelled
    from modules.tolerance_stack.storage import atomic_write as stack_write
    assert StackCancelled is Cancelled
    calls = []
    real = files.atomic_write
    spy = lambda *a, **k: calls.append(k['prefix']) or real(*a, **k)       # noqa: E731
    monkeypatch.setattr(files, 'atomic_write', spy)
    monkeypatch.setattr('modules.tolerance_stack.storage._atomic_write', spy)
    stack_write(tmp_path/'a.txt', lambda p: p.write_text('a'))
    unfold_write(tmp_path/'b.txt', lambda p: p.write_text('b'))
    with pytest.raises(FileExistsError, match='üzerine yazma açık değil'):
        unfold_write(tmp_path/'b.txt', lambda p: p.write_text('b'))
    assert calls[:2] == ['.gokworks-stack-', '.gokworks-unfold-']
