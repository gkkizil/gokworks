"""Atomic file publication for user-chosen paths.

A report is written to a hidden temporary file in the destination folder and
moved over the target only when complete. A failed write (full disk, locked
file, encoding error) leaves the user's existing file untouched and no partial
file behind.
"""

import csv
from contextlib import contextmanager
import io
import os
from pathlib import Path
from tempfile import mkstemp
from threading import Lock
import time

_publish_lock = Lock()


class AtomicWriteCancelled(InterruptedError):
    pass


def _publish(temporary, path):
    # Windows readers can hold newly closed files briefly. Serialize local
    # replacements and retry only the sharing/access errors.
    with _publish_lock:
        for attempt in range(5):
            try:
                os.replace(temporary, path)
                return
            except PermissionError as error:
                if getattr(error, 'winerror', None) not in (5, 32, 33) or attempt == 4:
                    raise
                time.sleep(.01*(attempt+1))


def publish_atomic(temporary, path, *, overwrite=False):
    """Publish an already validated sibling file; the caller owns cleanup."""
    if overwrite:
        _publish(temporary, path)
    elif os.name == 'nt':
        os.rename(temporary, path)
    else:
        os.link(temporary, path)


def _checkpoint(stop):
    if callable(stop):
        stop()
    elif stop is not None and stop.is_set():
        raise AtomicWriteCancelled('İşlem durduruldu; sonuç yayımlanmadı.')


@contextmanager
def atomic_output(path, *, overwrite=False, stop=None):
    """Stage a file beside its target and publish it only after the writer returns."""
    path = Path(path)
    _checkpoint(stop)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite and path.exists():
        raise FileExistsError('Çıktı zaten var; başka bir ad seçin.')
    fd, name = mkstemp(prefix='.gokworks-', suffix=path.suffix or '.tmp', dir=path.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        yield temporary
        with temporary.open('r+b') as stream:
            os.fsync(stream.fileno())
        _checkpoint(stop)
        publish_atomic(temporary, path, overwrite=overwrite)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_write(path, writer, *, overwrite=False, stop=None):
    """Run writer(temp_path) and atomically publish unless cancelled or failed."""
    path = Path(path)
    with atomic_output(path, overwrite=overwrite, stop=stop) as temporary:
        writer(temporary)
    return path


def write_text_atomic(path, text, *, encoding='utf-8'):
    data = text.encode(encoding)
    return atomic_write(path, lambda temporary: temporary.write_bytes(data), overwrite=True)


def write_csv_atomic(path, header, rows, *, delimiter=';'):
    """Excel-friendly UTF-8 (BOM) CSV, published atomically."""
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, delimiter=delimiter)
    writer.writerow(header)
    writer.writerows(rows)
    return write_text_atomic(path, buffer.getvalue(), encoding='utf-8-sig')
