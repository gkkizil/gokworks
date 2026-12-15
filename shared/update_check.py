"""New-release check for the packaged EXE (gokworks.com/api/release).

The site serves the most recently uploaded EXE and reports its name, upload
time and size; it carries no version number. A release counts as newer when
it was uploaded after this EXE was built and is not this same file (its size
differs). Only the release question is sent: no user, machine or usage data.
Running from source never checks.

Updating in place (download -> swap -> relaunch): the new EXE is downloaded next to the
running one, checked (size, 'MZ' header), then swapped in. Windows lets a running EXE be
renamed but not overwritten, so the old file becomes '<name>.eski' and is deleted at the
next start. Any failure puts the old EXE back.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import urllib.request

RELEASE_URL = 'https://gokworks.com/api/release'
DOWNLOAD_URL = 'https://gokworks.com/indir'
TIMEOUT = 8
_LIMIT = 16_384             # the answer is a few hundred bytes


def _moment(value):
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None
    return moment if moment.tzinfo else None


def built_at():
    """UTC build time embedded in this EXE, or None (source run or an older EXE)."""
    if not getattr(sys, 'frozen', False):
        return None
    from shared.app_info import _package_info
    return _moment((_package_info() or {}).get('built'))


def executable_size():
    try:
        return os.path.getsize(sys.executable) if getattr(sys, 'frozen', False) else None
    except OSError:
        return None


def fetch(url=RELEASE_URL, timeout=TIMEOUT):
    request = urllib.request.Request(url, headers={'User-Agent': 'GOKWORKS', 'Accept': 'application/json'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read(_LIMIT).decode('utf-8'))
    return data if isinstance(data, dict) else None


def release_date(name):
    """'GOKWORKS 14.12.2026.exe' -> '14.12.2026'."""
    found = re.search(r'(\d{2}\.\d{2}\.\d{4})', Path(str(name)).name)
    return found.group(1) if found else None


def newer_release(release, built, size):
    """The site's release if it is newer than this EXE, else None."""
    if not isinstance(release, dict) or built is None or not isinstance(size, int):
        return None
    published, other = _moment(release.get('publishedAt')), release.get('size')
    if published is None or type(other) is not int or other <= 0:
        return None
    if published <= built.astimezone(timezone.utc) or other == size:
        return None
    return dict(name=str(release.get('name') or ''), date=release_date(release.get('name')),
                published=published, size=other)


def check(url=RELEASE_URL, timeout=TIMEOUT):
    """Newer release on the site, or None (also when offline or not packaged)."""
    built, size = built_at(), executable_size()
    if built is None or size is None:
        return None
    try:
        return newer_release(fetch(url, timeout), built, size)
    except (OSError, ValueError, UnicodeError):
        return None


PART_SUFFIX = '.indiriliyor'
OLD_SUFFIX = '.eski'
_CHUNK = 1 << 20


class Cancelled(Exception):
    pass


def running_executable():
    """Path of the packaged EXE, or None when running from source."""
    return Path(sys.executable) if getattr(sys, 'frozen', False) else None


def download(target, expected_size, url=DOWNLOAD_URL, progress=None, cancelled=None, timeout=30, opener=None):
    """Download the release to '<target>.indiriliyor' and return that path once it is verified."""
    target = Path(target)
    part = target.with_name(target.name + PART_SUFFIX)
    request = urllib.request.Request(url, headers={'User-Agent': 'GOKWORKS'})
    done = 0
    try:
        with (opener or urllib.request.urlopen)(request, timeout=timeout) as response, open(part, 'wb') as out:
            total = int(response.headers.get('Content-Length') or 0) or expected_size
            if isinstance(expected_size, int) and total and total != expected_size:
                raise ValueError('Sitedeki dosya değişmiş. Biraz sonra yeniden deneyin.')
            while True:
                if cancelled is not None and cancelled():
                    raise Cancelled()
                chunk = response.read(_CHUNK)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if progress is not None:
                    progress(done, total)
        if isinstance(expected_size, int) and done != expected_size:
            raise ValueError('İndirme eksik kaldı. Bağlantıyı denetleyip yeniden deneyin.')
        with open(part, 'rb') as check:
            if check.read(2) != b'MZ':
                raise ValueError('İnen dosya bir Windows programı değil.')
    except BaseException:
        try:
            part.unlink()
        except OSError:
            pass
        raise
    return part


def install(new_file, exe):
    """Swap the verified download in place of 'exe'; the running file is kept as '<exe>.eski'."""
    exe, new_file = Path(exe), Path(new_file)
    old = exe.with_name(exe.name + OLD_SUFFIX)
    try:
        old.unlink()
    except FileNotFoundError:
        pass
    os.replace(exe, old)
    try:
        os.replace(new_file, exe)
    except OSError:
        os.replace(old, exe)
        raise
    return old


def cleanup(exe=None):
    """Remove the previous EXE and an interrupted download left beside this one."""
    exe = exe or running_executable()
    if exe is None:
        return
    exe = Path(exe)
    for suffix in (OLD_SUFFIX, PART_SUFFIX):
        try:
            exe.with_name(exe.name + suffix).unlink()
        except OSError:
            pass


def relaunch_environment(environ=None):
    """Environment for starting the new EXE as a fresh PyInstaller instance."""
    env = dict(os.environ if environ is None else environ)
    for key in list(env):
        if key.startswith('_PYI_') or key == '_MEIPASS2':
            env.pop(key)
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    return env
