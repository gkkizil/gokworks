"""Bounded retries for transient errors on private native worker files."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from sys import platform
import time


def filesystem_call(operation, *, retry_not_empty=False):
    """Retry Windows sharing errors and delayed directory removal during cleanup.

    A completed child can leave a file briefly locked by Windows file-system
    consumers. This also covers removal of its private TemporaryDirectory.
    This never reruns the native solver or retries invalid JSON/placements.
    """
    delays = (.01, .02, .04, .08, .1)
    for attempt in range(len(delays)+1):
        try:
            return operation()
        except OSError as error:
            # CPython's CRT-backed open/read may expose only errno=EACCES,
            # without winerror. Path/stat and WinAPI operations carry winerror.
            winerror = getattr(error, 'winerror', None)
            sharing_lock = (winerror in (5, 32, 33)
                            or (platform == 'win32' and isinstance(error, PermissionError)))
            pending_removal = retry_not_empty and winerror == 145
            if not (sharing_lock or pending_removal) or attempt == len(delays):
                raise
            time.sleep(delays[attempt])


@contextmanager
def workspace():
    temporary = TemporaryDirectory(prefix='gokworks-sparrow-')
    try:
        yield Path(temporary.name)
    finally:
        filesystem_call(temporary.cleanup, retry_not_empty=True)
