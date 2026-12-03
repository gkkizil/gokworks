"""SQLite schema, connection settings and versioned migrations."""
import sqlite3
from contextlib import contextmanager

SCHEMA_VERSION = 2

_SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL DEFAULT '',
    section TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'Özel',
    material TEXT NOT NULL,
    surface TEXT NOT NULL DEFAULT 'Ham',
    standard TEXT NOT NULL DEFAULT '',
    kg_per_m TEXT NOT NULL DEFAULT '',
    purchase_lengths TEXT NOT NULL DEFAULT '6000',
    price TEXT NOT NULL DEFAULT '',
    price_unit TEXT NOT NULL DEFAULT 'kg',
    supplier TEXT NOT NULL DEFAULT '',
    min_level TEXT NOT NULL DEFAULT '',
    min_unit TEXT NOT NULL DEFAULT 'm',
    min_offcut TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    match_section TEXT NOT NULL,
    match_material TEXT NOT NULL,
    UNIQUE (match_section, match_material)
);
CREATE TABLE IF NOT EXISTS bars (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles(id),
    length TEXT NOT NULL,
    count INTEGER NOT NULL CHECK (count >= 0),
    location TEXT NOT NULL DEFAULT '',
    lot TEXT NOT NULL DEFAULT '',
    received TEXT NOT NULL DEFAULT '',
    unit_cost TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS offcuts (
    id INTEGER PRIMARY KEY,
    number TEXT NOT NULL UNIQUE,
    profile_id INTEGER NOT NULL REFERENCES profiles(id),
    length TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    source_project TEXT NOT NULL DEFAULT '',
    source_bar TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Stokta'
);
CREATE TABLE IF NOT EXISTS sequences (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    signature TEXT NOT NULL,
    plan TEXT NOT NULL,
    created TEXT NOT NULL,
    user TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Aktif'
);
CREATE TABLE IF NOT EXISTS reservation_items (
    reservation_id INTEGER NOT NULL REFERENCES reservations(id),
    kind TEXT NOT NULL,
    ref_id INTEGER NOT NULL,
    count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS movements (
    id INTEGER PRIMARY KEY,
    operation TEXT NOT NULL,
    time TEXT NOT NULL,
    user TEXT NOT NULL,
    kind TEXT NOT NULL,
    project TEXT NOT NULL DEFAULT '',
    profile_id INTEGER REFERENCES profiles(id),
    ref_kind TEXT NOT NULL DEFAULT '',
    ref_id INTEGER,
    quantity TEXT NOT NULL DEFAULT '',
    length TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    before TEXT NOT NULL DEFAULT '',
    after TEXT NOT NULL DEFAULT '',
    signature TEXT NOT NULL DEFAULT '',
    reverses TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS movements_operation ON movements(operation);
CREATE INDEX IF NOT EXISTS movements_time ON movements(time);
CREATE INDEX IF NOT EXISTS bars_profile ON bars(profile_id);
CREATE INDEX IF NOT EXISTS offcuts_profile ON offcuts(profile_id, status);
"""

# T1: Nesting sheet plates and remnants share this database and its movement ledger.
_SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS sheets (
    id INTEGER PRIMARY KEY,
    sheet_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    material TEXT NOT NULL,
    thickness TEXT NOT NULL,
    width TEXT NOT NULL,
    height TEXT NOT NULL,
    stock INTEGER NOT NULL CHECK (stock >= 0),
    remnant INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sheets_material ON sheets(material, thickness)
"""

MIGRATIONS = {1: _SCHEMA_V1, 2: _SCHEMA_V2}   # version -> script that brings version-1 to version


def connect(path):
    connection = sqlite3.connect(str(path), timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    if str(path) != ':memory:':
        connection.execute('PRAGMA journal_mode = WAL')
    connection.execute('PRAGMA synchronous = NORMAL')
    migrate(connection)
    return connection


def version(connection):
    try:
        row = connection.execute('SELECT version FROM schema_version').fetchone()
    except sqlite3.OperationalError:
        return 0
    return row[0] if row else 0


def migrate(connection):
    current = version(connection)
    if current > SCHEMA_VERSION:
        raise RuntimeError(f'Stok veritabanı daha yeni bir GOKWORKS sürümüne ait (şema {current}). '
                           'Uygulamayı güncelleyin.')
    with transaction(connection):
        for target in range(current+1, SCHEMA_VERSION+1):
            _run(connection, MIGRATIONS[target])
        if current != SCHEMA_VERSION:
            connection.execute('DELETE FROM schema_version')
            connection.execute('INSERT INTO schema_version(version) VALUES (?)', (SCHEMA_VERSION,))


def _run(connection, script):
    # executescript would COMMIT the surrounding transaction; run statements one by one.
    for statement in script.split(';'):
        if statement.strip():
            connection.execute(statement)


@contextmanager
def transaction(connection):
    """One write = one transaction (BEGIN IMMEDIATE takes the write lock up front)."""
    if connection.in_transaction:
        yield connection
        return
    connection.execute('BEGIN IMMEDIATE')
    try:
        yield connection
    except BaseException:
        connection.execute('ROLLBACK')
        raise
    connection.execute('COMMIT')
