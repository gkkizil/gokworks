"""Atomic file publication shared by every module.

A file is written to a hidden temporary file in the destination folder and
moved over the target only when complete. A failed write (full disk, locked
file, encoding error, cancellation) leaves the user's existing file untouched
and no partial file behind. ``atomic_write`` is the single implementation;
module helpers (tolerance stack, unfolding, weight, recovery) call it.
"""

import csv
import io
import os
from pathlib import Path
from tempfile import mkstemp

from shared.settings import _publish


class Cancelled(RuntimeError):
    """The user stopped the job before the file was published."""


def check_cancel(stop=None):
    if stop is not None and stop.is_set():
        raise Cancelled('İşlem durduruldu; sonuç yayımlanmadı.')


def atomic_write(path, writer, *, overwrite=False, stop=None, prefix='.gokworks-',
                 exists_message='Çıktı zaten var; başka bir ad seçin.'):
    """Call ``writer(temporary_path)`` and publish the result at ``path``.

    Without ``overwrite`` an existing target is refused, and a same-volume hard
    link publishes the file without replacing one created meanwhile (NTFS).
    With ``overwrite`` the target is replaced (Windows sharing errors retried).
    ``stop`` (threading.Event) is checked before and after writing.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise FileExistsError(exists_message)
    fd, name = mkstemp(prefix=prefix, suffix=path.suffix or '.tmp', dir=path.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        check_cancel(stop)
        writer(temporary)
        check_cancel(stop)
        with temporary.open('r+b') as stream:
            os.fsync(stream.fileno())
        if overwrite:
            _publish(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def write_text_atomic(path, text, *, encoding='utf-8'):
    data = text.encode(encoding)          # encoding errors fail before touching disk
    return atomic_write(path, lambda temporary: temporary.write_bytes(data), overwrite=True)


def write_csv_atomic(path, header, rows, *, delimiter=';'):
    """Excel-friendly UTF-8 (BOM) CSV, published atomically."""
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, delimiter=delimiter)
    writer.writerow(header)
    writer.writerows(rows)
    return write_text_atomic(path, buffer.getvalue(), encoding='utf-8-sig')
