"""New-release check for the packaged EXE (gokworks.com/api/release).

The site serves the most recently uploaded EXE and reports its name, upload
time and size; it carries no version number. A release counts as newer when
it was uploaded after this EXE was built and is not this same file (its size
differs). Only the release question is sent: no user, machine or usage data.
Running from source never checks.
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
