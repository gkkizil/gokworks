"""T1: sheet plates and remnants in the shared inventory database with a movement ledger."""
from contextlib import closing
from dataclasses import replace
import sqlite3
from types import SimpleNamespace

import pytest

from modules.nesting.materials import new_project
from modules.nesting.models import Sheet
from modules.nesting.sheet_ledger import SheetLedger
from modules.nesting.stock_library import StockLibrary
from modules.profile_cutting.inventory import Inventory
from modules.profile_cutting.inventory import db as database
from .test_stock_library import Settings


def ledger():
    return SheetLedger(Inventory(None, user='test'))


def test_library_edits_are_mirrored_with_movements():
    book = ledger(); project = new_project(); sheet = replace(project.sheets[0], stock=5)
    book.sync([sheet])
    [row] = book.sheets()
    assert row['sheet_key'] == sheet.id and row['stock'] == 5 and row['thickness'] == '2'
    book.sync([replace(sheet, stock=3)]); book.sync([replace(sheet, stock=3)])        # no change → no movement
    assert book.sheets()[0]['stock'] == 3 and len(book.movements()) == 2
    book.sync([])
    assert not book.sheets() and book.sheets(include_empty=True)[0]['stock'] == 0


def test_a_confirmed_cut_debits_plates_and_adds_remnants_once():
    book = ledger(); sheet = replace(new_project().sheets[0], stock=4)
    remnant = Sheet('rem-1', 'Artık 1', 400, 300, 2, sheet.material, 1)
    book.sync([sheet])
    book.record_cut('a'*32, [(sheet, 3)], [remnant], project='İş 1')
    rows = {r['sheet_key']: r for r in book.sheets(include_empty=True)}
    assert rows[sheet.id]['stock'] == 1 and rows['rem-1']['stock'] == 1 and rows['rem-1']['remnant'] == 1
    kinds = [m.kind for m in book.movements()]
    assert 'Çıkış (kesim)' in kinds and 'Artık oluşumu' in kinds
    with pytest.raises(ValueError, match='zaten'):
        book.record_cut('a'*32, [(sheet, 1)], [])
    with pytest.raises(ValueError, match='az'):
        book.record_cut('b'*32, [(sheet, 2)], [])
    assert {r['sheet_key']: r['stock'] for r in book.sheets(include_empty=True)}[sheet.id] == 1   # rolled back


def test_settings_library_is_copied_once_and_left_untouched():
    settings = Settings(); library = StockLibrary(settings); project = new_project()
    project.sheets[0].stock = 7; library.remember(project, sheet=project.sheets[0])
    before = dict(settings.values)
    book = ledger()
    assert book.migrate(library.read()) == 1 and book.migrate(library.read()) is None
    assert book.sheets()[0]['stock'] == 7 and settings.values == before
    assert book.movements()[0].kind == 'Taşınan kayıt'


def test_stock_library_writes_through_and_reports_ledger_failures():
    settings = Settings(); book = ledger()
    library = StockLibrary(settings, ledger=lambda: book); project = new_project()
    library.remember(project, sheet=replace(project.sheets[0], stock=2))
    assert book.sheets()[0]['stock'] == 2 and library.ledger_error == ''
    broken = StockLibrary(settings, ledger=lambda: (_ for _ in ()).throw(OSError('disk yok')))
    broken.remember(project, sheet=replace(project.sheets[0], stock=1))
    assert settings.values and 'disk yok' in broken.ledger_error            # settings saved, failure reported


def test_database_schema_two_upgrades_an_existing_version_one_file(tmp_path):
    path = tmp_path/'profile_stock.db'
    with closing(sqlite3.connect(path, isolation_level=None)) as old:
        old.execute('PRAGMA journal_mode = WAL')
        database._run(old, database._SCHEMA_V1)
        old.execute('INSERT INTO schema_version(version) VALUES (1)')
        old.execute("INSERT INTO sequences VALUES ('from-wal', 12)")
        assert path.with_name(path.name + '-wal').stat().st_size > 0
        for index in (4, 5, 6):
            (tmp_path/f'profile_stock.v{index}.bak.db').write_bytes(b'earlier backup')
        unrelated = tmp_path/'other.v1.bak.db'
        unrelated.write_bytes(b'not a profile stock backup')

        upgraded = Inventory(path)
        try:
            assert database.version(upgraded.db) == 2
            assert upgraded.db.execute("SELECT name FROM sqlite_master WHERE name='sheets'").fetchone()
        finally:
            upgraded.close()

    backup = tmp_path/'profile_stock.v1.bak.db'
    assert backup.is_file() and unrelated.is_file()
    assert len(list(tmp_path.glob('profile_stock.v*.bak.db'))) == 3
    with closing(sqlite3.connect(backup)) as frozen:
        assert database.version(frozen) == 1
        assert frozen.execute("SELECT value FROM sequences WHERE name = 'from-wal'").fetchone() == (12,)
        assert frozen.execute("SELECT name FROM sqlite_master WHERE name='sheets'").fetchone() is None
        assert frozen.execute('PRAGMA quick_check').fetchone() == ('ok',)


def test_schema_upgrade_stops_if_backup_cannot_be_published(tmp_path):
    path = tmp_path/'profile_stock.db'
    with closing(sqlite3.connect(path, isolation_level=None)) as old:
        database._run(old, database._SCHEMA_V1)
        old.execute('INSERT INTO schema_version(version) VALUES (1)')
    (tmp_path/'profile_stock.v1.bak.db').mkdir()

    with pytest.raises(OSError, match='yedeklenemedi'):
        Inventory(path)
    with closing(sqlite3.connect(path)) as original:
        assert database.version(original) == 1
        assert original.execute("SELECT name FROM sqlite_master WHERE name='sheets'").fetchone() is None
