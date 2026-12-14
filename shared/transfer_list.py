"""DXF/DWG → Nesting transfer list (S2), without Qt or CAD.

One list per DXF/DWG output folder. Each exported file is one entry with its
source, configuration, body, code, material, thickness, quantity and SHA-256.
Nesting prefers these values over the file name; an entry whose SHA-256 no
longer matches the file is flagged.

The list is kept in the application data folder (``%APPDATA%/GOKWORKS/aktarim``),
one file per output folder, so nothing extra appears next to the drawings
(kullanıcı kararı, 14 Aralık 2026). Lists that older versions wrote into the
output folder as ``GOKWORKS-aktarim.json`` are still read, and are removed
from the output folder when that folder is exported again.

Schema: ``gokworks.sheet_export`` version 1. Paths are relative to the output
folder with forward slashes. Entries may include the optional ``order`` data
used to derive ``quantity`` from ``assembly_quantity``. Older readers ignore it.
"""

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path

from shared.order_quantity import OrderQuantity

NAME = 'GOKWORKS-aktarim.json'   # older versions: list in the output folder itself
STORE = None                     # tests point this at a temporary folder
SCHEMA = 'gokworks.sheet_export'
VERSION = 1
MAX_ENTRIES = 10000
MAX_BYTES = 20*1024*1024
TEXT = ('path', 'source', 'configuration', 'body', 'code', 'material', 'catalog_material', 'format')


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def relative(path, root):
    return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()


def _entry(raw):
    if not isinstance(raw, dict):
        raise ValueError('Aktarım listesi satırı geçersiz.')
    entry = {key: raw.get(key, '') for key in TEXT}
    if any(not isinstance(value, str) for value in entry.values()) or not entry['path']:
        raise ValueError('Aktarım listesi metin alanları geçersiz.')
    if entry['path'].startswith(('/', '\\')) or '..' in Path(entry['path']).parts or ':' in entry['path']:
        raise ValueError('Aktarım listesi yolu listenin klasörü dışında.')
    thickness, quantity = raw.get('thickness_mm'), raw.get('quantity')
    if isinstance(thickness, bool) or not isinstance(thickness, (int, float)) or not math.isfinite(thickness) or thickness <= 0:
        raise ValueError('Aktarım listesinde kalınlık geçersiz.')
    if type(quantity) is not int or not 1 <= quantity <= 10000:
        raise ValueError('Aktarım listesinde adet geçersiz.')
    digest = raw.get('sha256')
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Aktarım listesinde SHA-256 geçersiz.')
    bends = raw.get('bend_count')
    if bends is not None and (type(bends) is not int or not 0 <= bends <= 10000):
        raise ValueError('Aktarım listesinde büküm sayısı geçersiz.')
    assembly = raw.get('assembly_quantity', quantity)
    if type(assembly) is not int or assembly < 0:
        raise ValueError('Aktarım listesinde montaj adedi geçersiz.')
    entry.update(thickness_mm=float(thickness), quantity=quantity, assembly_quantity=assembly,
                 sha256=digest, bend_count=bends)
    if raw.get('order') is not None:
        try:
            order = OrderQuantity.from_data(raw['order'])
        except (ValueError, TypeError, OverflowError):
            raise ValueError('Aktarım listesinde takım/yedek kaydı geçersiz.') from None
        if 'assembly_quantity' not in raw or order.total(assembly) != quantity:
            raise ValueError('Aktarım listesinde montaj adedi, takım/yedek ve toplam adet uyuşmuyor.')
        entry['order'] = order.to_data()
    elif 'order' in raw:
        entry['order'] = None
    return entry


def store_root():
    if STORE is not None:
        return Path(STORE)
    return Path(os.environ.get('APPDATA', str(Path.home())))/'GOKWORKS'/'aktarim'


def _folder_key(folder):
    return os.path.normcase(str(Path(folder).resolve()))


def location(folder):
    """Where the list of ``folder`` is kept, outside the folder itself."""
    digest = hashlib.sha256(_folder_key(folder).encode('utf-8')).hexdigest()[:32]
    return store_root()/f'{digest}.json'


def exists(folder):
    return location(folder).is_file() or (Path(folder)/NAME).is_file()


def _parse(path, folder=None):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('Aktarım listesi 20 MB sınırını aşıyor.')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f'Aktarım listesi okunamadı: {error}') from None
    if not isinstance(data, dict) or data.get('schema') != SCHEMA or data.get('version') != VERSION:
        raise ValueError('Aktarım listesi: şema veya sürüm desteklenmiyor.')
    if folder is not None and (not isinstance(data.get('folder'), str)
                               or os.path.normcase(data['folder']) != _folder_key(folder)):
        return {}                # another folder's list (hash collision): not ours
    files = data.get('files')
    if not isinstance(files, list) or len(files) > MAX_ENTRIES:
        raise ValueError('Aktarım listesi: dosya listesi geçersiz.')
    entries = {}
    for raw in files:
        entry = _entry(raw)
        entries[entry['path'].casefold()] = entry
    return entries


def read(folder):
    """Entries of the list of ``folder`` keyed by relative path; {} when there is none."""
    path = location(folder)
    if path.is_file():
        return _parse(path, folder)
    legacy = Path(folder)/NAME
    return _parse(legacy) if legacy.is_file() else {}


def write(folder, entries, *, now=None):
    """Merge ``entries`` into the list of ``folder`` (same path replaced) and publish it atomically.

    Entries of files that no longer exist are dropped. The list is written to
    the application data folder; an older list inside ``folder`` is taken
    over and removed. Returns the list path.
    """
    from shared.files import write_text_atomic
    folder = Path(folder)
    try:
        current = read(folder)
    except ValueError:
        current = {}             # a damaged list is rebuilt from this export
    for entry in entries:
        entry = _entry(entry)
        current[entry['path'].casefold()] = entry
    kept = [entry for key, entry in sorted(current.items()) if (folder/entry['path']).is_file()]
    payload = dict(schema=SCHEMA, version=VERSION, unit='mm', folder=str(folder.resolve()),
                   created=(now or datetime.now(timezone.utc)).isoformat(), files=kept)
    target = location(folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    written = write_text_atomic(target, json.dumps(payload, ensure_ascii=False, indent=2))
    legacy = folder/NAME
    if legacy.is_file():
        try:
            _parse(legacy)       # remove only a valid list this program wrote
            legacy.unlink()
        except (OSError, ValueError):
            pass
    return written


def changes(folder, entries):
    """Y2: how ``entries`` differ from the list already in ``folder``.

    Returns {'new': [...], 'changed': [...], 'same': [...]} of relative paths: an
    entry is changed when its file's SHA-256, quantity, thickness or material
    differs from the previous export of the same path. An unreadable old list
    counts as no list.
    """
    try:
        current = read(folder)
    except ValueError:
        current = {}
    result = dict(new=[], changed=[], same=[])
    keys = ('sha256', 'quantity', 'assembly_quantity', 'thickness_mm', 'material', 'catalog_material', 'bend_count')
    for entry in entries:
        entry = _entry(entry)
        old = current.get(entry['path'].casefold())
        if old is None:
            result['new'].append(entry['path'])
        elif any(old.get(key) != entry.get(key) for key in keys):
            result['changed'].append(entry['path'])
        else:
            result['same'].append(entry['path'])
    return result


def describe_changes(found, limit=8):
    """Short Turkish log line for ``changes``; '' on a first export."""
    if not found['changed'] and not found['same']:
        return ''
    text = f"Önceki aktarıma göre: {len(found['changed'])} dosya değişti, {len(found['new'])} yeni, {len(found['same'])} aynı."
    if found['changed']:
        names = [Path(path).name for path in found['changed'][:limit]]
        text += ' Değişenler: ' + ', '.join(names) + (' …' if len(found['changed']) > limit else '')
    return text


def lookup(folder, files):
    """For files under ``folder``: ({path: entry} with matching hash, [warnings])."""
    entries = read(folder)
    found, warnings = {}, []
    if not entries:
        return found, warnings
    root = Path(folder).resolve()
    for file in files:
        try:
            key = relative(file, root).casefold()
        except ValueError:
            continue
        entry = entries.get(key)
        if entry is None:
            continue
        try:
            actual = sha256(file)
        except OSError as error:
            warnings.append(f'{Path(file).name}: okunamadı ({error}).'); continue
        if actual != entry['sha256']:
            warnings.append(f'{Path(file).name}: aktarım listesindeki SHA-256 tutmuyor; dosya adından okundu.')
            continue
        found[str(file)] = entry
    return found, warnings
