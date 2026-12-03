"""One ZIP for a bug report: version, revision, open page, last log text, log files (A2).

No Qt. The archive is written to a temporary file next to the target and moved
over it only when complete. Optional masking replaces the Windows user name,
the home folder and absolute file paths (only the file name is kept).
"""

from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import platform
import re
import sys
from tempfile import mkstemp
import zipfile

from shared.app_info import version_text, revision_text, source_revision
from shared.settings import _publish

MAX_LOG_FILES = 10
MAX_LOG_BYTES = 1024*1024
MAX_TEXT = 200_000
# Folder names may contain spaces (they end at a separator); the last part ends
# at a file extension or at a delimiter.
_PATH = re.compile(r'(?:[A-Za-z]:|\\\\)[\\/](?:[^\\/:*?"<>|\r\n]+[\\/])*'
                   r'(?:[^\\/:*?"<>|\r\n\s]*?\.[A-Za-z0-9]{1,8}\b|[^\\/:*?"<>|\r\n\s,;)]*)')


def default_log_directory():
    from solidworks.diagnostics import log_directory
    return log_directory()


def masker(enabled, *, user=None, home=None):
    """Text filter hiding the user name, home folder and absolute paths."""
    if not enabled:
        return lambda text: text
    user = user if user is not None else (os.environ.get('USERNAME') or os.environ.get('USER') or '')
    home = str(home if home is not None else Path.home())

    def path(match):
        value = match.group(0)
        name = re.split(r'[\\/]', value.rstrip('\\/'))[-1]
        return f'<YOL>/{name}' if name and not re.fullmatch(r'[A-Za-z]:', name) else '<YOL>'

    def mask(text):
        # Whole paths first (only the file name stays), then a bare home folder, then the user name.
        text = _PATH.sub(path, str(text))
        for value in (home, home.replace('\\', '/')):
            if value and len(value) > 3:
                text = re.sub(re.escape(value), '<EV>', text, flags=re.I)
        if user and len(user) > 1:
            text = re.sub(rf'(?<![\w]){re.escape(user)}(?![\w])', '<KULLANICI>', text, flags=re.I)
        return text
    return mask


def _logs(folder):
    try:
        files = [p for p in Path(folder).glob('GOKWORKS-*.log') if p.is_file()]
    except OSError:
        return []
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:MAX_LOG_FILES]


def _read_tail(path):
    with open(path, 'rb') as stream:
        size = stream.seek(0, 2)
        stream.seek(max(0, size-MAX_LOG_BYTES))
        data = stream.read()
    return data.decode('utf-8', errors='replace')


def build_report(path, *, page='', page_title='', last_text='', log_dir=None, mask=True, now=None):
    """Write the report ZIP atomically to ``path`` and return the path."""
    path = Path(path)
    if path.suffix.lower() != '.zip':
        raise ValueError('Hata raporu .zip uzantılı olmalı.')
    hide = masker(mask)
    moment = (now or datetime.now(timezone.utc)).isoformat()
    folder = Path(log_dir) if log_dir is not None else default_log_directory()
    logs = _logs(folder)
    info = dict(format='GOKWORKS-HATA-RAPORU', version=1, created=moment, application=version_text(),
                revision=revision_text(), source_revision=source_revision(), page=page, page_title=page_title,
                python=sys.version.split()[0], platform=platform.platform(), frozen=bool(getattr(sys, 'frozen', False)),
                masked=bool(mask), log_files=[p.name for p in logs])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('bilgi.json', hide(json.dumps(info, ensure_ascii=False, indent=2)))
        archive.writestr('son-gunluk.txt', hide(str(last_text)[-MAX_TEXT:]) or 'Günlük metni yok.')
        for log in logs:
            try:
                archive.writestr('gunlukler/'+log.name, hide(_read_tail(log)))
            except OSError as error:
                archive.writestr('gunlukler/'+log.name+'.okunamadi.txt', hide(str(error)))
        archive.writestr('BENİOKU.txt', 'Bu dosyayı hata bildirimiyle birlikte gönderin. '
                         + ('Kullanıcı adı ve dosya yolları maskelendi.' if mask else 'Maskeleme kapalıydı.'))
    data = buffer.getvalue()
    fd, name = mkstemp(prefix='.gokworks-', suffix='.zip', dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        _publish(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path
