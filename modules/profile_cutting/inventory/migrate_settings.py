"""One-time move of the settings.json stock (``profile_cutting_stock`` / ``_log``) into the database.

The old keys stay untouched (read-only for one release); a timestamped copy of
settings.json is written first. A ``migrated`` marker prevents a second import.
"""
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import shutil

from . import db as database, repository as repo
from .models import MIGRATED, text, dec
from ..stock import SETTINGS_KEY, LOG_KEY, FULL, OFFCUT

MARKER = 'settings_json_stock'


def already_migrated(inventory):
    return inventory.db.execute("SELECT 1 FROM sequences WHERE name=?", (f'migrated:{MARKER}',)).fetchone() is not None


def backup(settings_path):
    path = Path(settings_path)
    if not path.is_file(): return None
    target = path.with_name(f'{path.name}.bak-{datetime.now():%Y%m%d-%H%M%S}')
    shutil.copy2(path, target)
    return target


def migrate(settings, inventory, *, settings_path=None):
    """Returns a summary dict, or None when there was nothing to do (already moved or no stock)."""
    if already_migrated(inventory): return None
    raw = settings.get(SETTINGS_KEY, []) or []
    log = settings.get(LOG_KEY, []) or []
    rows = [r for r in raw if isinstance(r, dict)]
    summary = dict(profiles=0, bars=0, bar_rows=0, offcuts=0, length_mm=Decimal(0), skipped=0, history=0, backup=None)
    if not rows and not log:
        with database.transaction(inventory.db):
            _mark(inventory)
        return None
    if settings_path is not None:
        summary['backup'] = str(backup(settings_path) or '')
    operation = inventory._operation()
    with database.transaction(inventory.db):
        known = {p.id for p in inventory.profiles()}
        for item in rows:
            try:
                section, material = str(item['profile']).strip(), str(item['material']).strip()
                length = text(dec(item['length'], 'Boy', positive=True))
                count = int(item.get('count', 1))
                kind = item.get('kind', FULL)
                if count <= 0 or kind not in (FULL, OFFCUT) or not section or not material: raise ValueError
            except (KeyError, TypeError, ValueError):
                summary['skipped'] += 1
                continue
            profile = inventory.find_profile(section, material) or inventory._ensure_in_tx(section, material)
            if profile.id not in known: known.add(profile.id); summary['profiles'] += 1
            if kind == FULL:
                bar_id = repo.find_bar(inventory.db, profile.id, length, '', '') or \
                    repo.insert_bar(inventory.db, profile.id, length, 0)
                current = repo.state(inventory.db, 'bar', bar_id)['count']
                inventory._change(operation, MIGRATED, 'bar', bar_id, dict(count=current+count),
                                  profile_id=profile.id, quantity=count, length=length,
                                  description='settings.json stoğundan taşındı')
                summary['bars'] += count; summary['bar_rows'] += 1
            else:
                for _ in range(count):      # every offcut is tracked on its own from now on
                    number = repo.next_number(inventory.db, 'ART', inventory.clock().year)
                    cut_id = repo.insert_offcut(inventory.db, number, profile.id, length, '', '',
                                                'Önceki stok listesi', inventory._now())
                    inventory._record(operation, MIGRATED, profile_id=profile.id, ref_kind='offcut', ref_id=cut_id,
                                      quantity=1, length=length, before={'status': None, 'location': None, 'length': None},
                                      after=repo.state(inventory.db, 'offcut', cut_id),
                                      description=f'{number} · settings.json stoğundan taşındı')
                    summary['offcuts'] += 1
            summary['length_mm'] += Decimal(length)*count
        for entry in reversed([e for e in log if isinstance(e, dict)]):   # oldest first
            inventory._record(operation, MIGRATED, project=str(entry.get('project', '')),
                              quantity=str(entry.get('used', '')),
                              description=('Önceki stok hareketi ' + str(entry.get('time', '')) + ': ' +
                                           str(entry.get('detail', '')) +
                                           f' · {entry.get("used", 0)} çubuk düşüldü, {entry.get("added", 0)} artık eklendi'))
            summary['history'] += 1
        _mark(inventory)
    return summary


def _mark(inventory):
    inventory.db.execute('INSERT OR REPLACE INTO sequences(name, value) VALUES (?, 1)', (f'migrated:{MARKER}',))


def describe(summary):
    if not summary: return ''
    text_ = (f'Stok yeni veritabanına taşındı: {summary["profiles"]} profil kartı, {summary["bars"]} tam boy çubuk, '
             f'{summary["offcuts"]} artık (toplam {summary["length_mm"]/1000:.3f} m), {summary["history"]} eski hareket.')
    if summary['skipped']: text_ += f' Okunamayan {summary["skipped"]} satır atlandı.'
    if summary.get('backup'): text_ += f' Yedek: {Path(summary["backup"]).name}'
    return text_
