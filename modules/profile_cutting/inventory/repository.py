"""SQL for the inventory tables. Every function works inside the caller's transaction."""
import json

from .models import Profile, Bar, Offcut, Movement, IN_STOCK, RESERVED, ACTIVE

PROFILE_FIELDS = ('code', 'section', 'kind', 'material', 'surface', 'standard', 'kg_per_m', 'purchase_lengths',
                  'price', 'price_unit', 'supplier', 'min_level', 'min_unit', 'min_offcut', 'note', 'active')
# Entities whose state a movement records and a reversal restores: table -> stored columns.
STATEFUL = {'bar': ('bars', ('count', 'location')), 'offcut': ('offcuts', ('status', 'location', 'length')),
            'reservation': ('reservations', ('status',)),
            'sheet': ('sheets', ('name', 'material', 'thickness', 'width', 'height', 'stock', 'remnant', 'source'))}


def profile_by_key(db, key):
    row = db.execute('SELECT * FROM profiles WHERE match_section=? AND match_material=?', key).fetchone()
    return Profile.from_row(row) if row else None


def profile(db, profile_id):
    row = db.execute('SELECT * FROM profiles WHERE id=?', (profile_id,)).fetchone()
    return Profile.from_row(row) if row else None


def profiles(db, active_only=False):
    sql = 'SELECT * FROM profiles' + (' WHERE active=1' if active_only else '') + ' ORDER BY section, material'
    return [Profile.from_row(r) for r in db.execute(sql)]


def insert_profile(db, key, values):
    values = dict(values)
    values['purchase_lengths'] = json.dumps(list(values.get('purchase_lengths') or ('6000',)))
    values['active'] = int(values.get('active', True))
    columns = [c for c in PROFILE_FIELDS if c in values]
    cursor = db.execute(f'INSERT INTO profiles ({", ".join(columns)}, match_section, match_material) '
                        f'VALUES ({", ".join("?"*len(columns))}, ?, ?)', [values[c] for c in columns] + list(key))
    return cursor.lastrowid


def update_profile(db, profile_id, values, key=None):
    values = dict(values)
    if 'purchase_lengths' in values: values['purchase_lengths'] = json.dumps(list(values['purchase_lengths']))
    if 'active' in values: values['active'] = int(values['active'])
    columns = [c for c in PROFILE_FIELDS if c in values]
    assignments = [f'{c}=?' for c in columns]
    params = [values[c] for c in columns]
    if key is not None:
        assignments += ['match_section=?', 'match_material=?']; params += list(key)
    if assignments:
        db.execute(f'UPDATE profiles SET {", ".join(assignments)} WHERE id=?', params + [profile_id])


def reserved_counts(db):
    rows = db.execute("SELECT i.ref_id, SUM(i.count) FROM reservation_items i JOIN reservations r ON r.id=i.reservation_id "
                      "WHERE r.status=? AND i.kind='bar' GROUP BY i.ref_id", (ACTIVE,))
    return {ref: total for ref, total in rows}


def bars(db, profile_id=None, include_empty=False):
    sql, params = 'SELECT * FROM bars WHERE 1=1', []
    if profile_id is not None: sql += ' AND profile_id=?'; params.append(profile_id)
    if not include_empty: sql += ' AND count>0'
    reserved = reserved_counts(db)
    result = []
    for row in db.execute(sql + ' ORDER BY profile_id, CAST(length AS REAL), id', params):
        bar = Bar(**dict(row)); bar.reserved = reserved.get(bar.id, 0); result.append(bar)
    return result


def bar(db, bar_id):
    row = db.execute('SELECT * FROM bars WHERE id=?', (bar_id,)).fetchone()
    if not row: return None
    item = Bar(**dict(row)); item.reserved = reserved_counts(db).get(item.id, 0)
    return item


def find_bar(db, profile_id, length, location, unit_cost, lot=''):
    row = db.execute('SELECT id FROM bars WHERE profile_id=? AND length=? AND location=? AND unit_cost=? AND lot=?',
                     (profile_id, length, location, unit_cost, lot)).fetchone()
    return row[0] if row else None


def insert_bar(db, profile_id, length, count, location='', lot='', received='', unit_cost=''):
    return db.execute('INSERT INTO bars (profile_id, length, count, location, lot, received, unit_cost) '
                      'VALUES (?,?,?,?,?,?,?)', (profile_id, length, 0, location, lot, received, unit_cost)).lastrowid


def offcuts(db, profile_id=None, statuses=(IN_STOCK, RESERVED)):
    sql, params = 'SELECT * FROM offcuts WHERE 1=1', []
    if profile_id is not None: sql += ' AND profile_id=?'; params.append(profile_id)
    if statuses: sql += f' AND status IN ({",".join("?"*len(statuses))})'; params += list(statuses)
    return [Offcut(**dict(r)) for r in db.execute(sql + ' ORDER BY profile_id, CAST(length AS REAL), id', params)]


def offcut(db, offcut_id):
    row = db.execute('SELECT * FROM offcuts WHERE id=?', (offcut_id,)).fetchone()
    return Offcut(**dict(row)) if row else None


def next_number(db, prefix, year):
    name = f'{prefix}-{year}'
    row = db.execute('SELECT value FROM sequences WHERE name=?', (name,)).fetchone()
    value = (row[0] if row else 0) + 1
    db.execute('INSERT INTO sequences(name, value) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET value=excluded.value',
               (name, value))
    return f'{name}-{value:05d}'


def insert_offcut(db, number, profile_id, length, location, source_project, source_bar, created):
    return db.execute('INSERT INTO offcuts (number, profile_id, length, location, source_project, source_bar, created, status) '
                      'VALUES (?,?,?,?,?,?,?,?)', (number, profile_id, length, location, source_project, source_bar,
                                                   created, IN_STOCK)).lastrowid


def state(db, ref_kind, ref_id):
    table, columns = STATEFUL[ref_kind]
    row = db.execute(f'SELECT {", ".join(columns)} FROM {table} WHERE id=?', (ref_id,)).fetchone()
    return dict(row) if row else None


def set_state(db, ref_kind, ref_id, values):
    table, columns = STATEFUL[ref_kind]
    values = {k: v for k, v in values.items() if k in columns}
    if values:
        db.execute(f'UPDATE {table} SET {", ".join(f"{k}=?" for k in values)} WHERE id=?', list(values.values()) + [ref_id])


def insert_sheet(db, key, values, created):
    columns = ('sheet_key', *values, 'created')
    cursor = db.execute(f'INSERT INTO sheets({", ".join(columns)}) VALUES ({", ".join("?"*len(columns))})',
                        (key, *values.values(), created))
    return cursor.lastrowid


def insert_movement(db, **values):
    for key in ('before', 'after'):
        values[key] = json.dumps(values.get(key) or {}, ensure_ascii=False, sort_keys=True)
    columns = list(values)
    return db.execute(f'INSERT INTO movements ({", ".join(columns)}) VALUES ({", ".join("?"*len(columns))})',
                      [values[c] for c in columns]).lastrowid


def movements(db, operation=None, start=None, end=None, kinds=None, profile_id=None, text=None, limit=None,
              *, ref_kind=None):
    sql, params = 'SELECT * FROM movements WHERE 1=1', []
    if operation: sql += ' AND operation=?'; params.append(operation)
    if start: sql += ' AND time>=?'; params.append(start)
    if end: sql += ' AND time<=?'; params.append(end)
    if kinds: sql += f' AND kind IN ({",".join("?"*len(kinds))})'; params += list(kinds)
    if profile_id is not None: sql += ' AND profile_id=?'; params.append(profile_id)
    if ref_kind is not None: sql += ' AND ref_kind=?'; params.append(ref_kind)
    if text: sql += ' AND (project LIKE ? OR description LIKE ?)'; params += [f'%{text}%']*2
    sql += ' ORDER BY id DESC' + (f' LIMIT {int(limit)}' if limit else '')
    return [Movement.from_row(r) for r in db.execute(sql, params)]


def reversed_operations(db):
    return {r[0] for r in db.execute("SELECT DISTINCT reverses FROM movements WHERE reverses!=''")}
