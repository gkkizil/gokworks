"""Sheet and remnant stock in the shared inventory database (T1), without Qt.

Nesting keeps its sheet library in the settings (the page reads it as before);
every library change and every confirmed cut is mirrored here as a ledger
movement, so plates and remnants have the same auditable history as profile
bars. The settings library is copied in once (``migrate``); the settings key
itself is never changed by this module.
"""

from pathlib import Path

from modules.profile_cutting.inventory import db as database, repository as repo
from modules.profile_cutting.inventory.models import CUT_OUT, OFFCUT_CREATED, MIGRATED, COUNT

MARKER = 'migrated:nesting_stock_library'
SHEET_FIELDS = ('name', 'material', 'thickness', 'width', 'height', 'stock', 'remnant', 'source')


def _number(value):
    return format(float(value), 'g')


def _values(sheet, *, remnant=False, source=''):
    return dict(name=sheet.name, material=sheet.material, thickness=_number(sheet.thickness),
                width=_number(sheet.width), height=_number(sheet.height), stock=int(sheet.stock),
                remnant=1 if (remnant or sheet.geometry is not None) else 0, source=source)


class SheetLedger:
    def __init__(self, inventory):
        self.inventory = inventory

    @classmethod
    def beside(cls, settings):
        """The profile stock database next to settings.json (same file as Profile cutting)."""
        from modules.profile_cutting.inventory import Inventory
        from modules.profile_cutting.inventory.service import default_path
        path = getattr(settings, 'path', None)
        folder = Path(path).parent if path else default_path().parent
        return cls(Inventory(folder/'profile_stock.db'))

    @property
    def db(self):
        return self.inventory.db

    def sheets(self, *, include_empty=False):
        rows = self.db.execute('SELECT * FROM sheets' + ('' if include_empty else ' WHERE stock > 0') + ' ORDER BY id').fetchall()
        return [dict(row) for row in rows]

    def movements(self):
        return [m for m in self.inventory.ledger() if m.ref_kind == 'sheet']

    def _row(self, key):
        return self.db.execute('SELECT * FROM sheets WHERE sheet_key=?', (key,)).fetchone()

    def _upsert(self, operation, sheet, kind, description, *, remnant=False, source=''):
        values = _values(sheet, remnant=remnant, source=source)
        row = self._row(sheet.id)
        if row is None:
            sheet_id = repo.insert_sheet(self.db, sheet.id, values, self.inventory._now())
            self.inventory._record(operation, kind, ref_kind='sheet', ref_id=sheet_id, quantity=values['stock'],
                                   before={'stock': None}, after=repo.state(self.db, 'sheet', sheet_id),
                                   description=f'{sheet.name} · {description}')
            return
        if {k: row[k] for k in SHEET_FIELDS} == values:
            return
        self.inventory._change(operation, kind, 'sheet', row['id'], values,
                               quantity=values['stock']-row['stock'], description=f'{sheet.name} · {description}')

    def sync(self, sheets):
        """Mirror the library: new/changed sheets are recorded, removed ones go to stock 0."""
        operation = self.inventory._operation()
        keys = {sheet.id for sheet in sheets}
        with database.transaction(self.db):
            for sheet in sheets:
                self._upsert(operation, sheet, COUNT, 'sac stoğu güncellendi')
            for row in self.sheets():
                if row['sheet_key'] not in keys:
                    self.inventory._change(operation, COUNT, 'sheet', row['id'], dict(stock=0), quantity=-row['stock'],
                                           description=f"{row['name']} · sac kütüphaneden kaldırıldı")

    def record_cut(self, key, consumed, remnants, *, project=''):
        """One operation per confirmed plan: plates out, chosen remnants in; never twice."""
        if self.db.execute('SELECT 1 FROM movements WHERE signature=? AND ref_kind=?', (key, 'sheet')).fetchone():
            raise ValueError('Bu yerleşim sac defterine zaten işlendi.')
        operation = self.inventory._operation()
        with database.transaction(self.db):
            for sheet, quantity in consumed:
                row = self._row(sheet.id)
                if row is None:
                    self._upsert(operation, sheet, MIGRATED, 'kesimden önce deftere alındı')
                    row = self._row(sheet.id)
                if row['stock'] < quantity:
                    raise ValueError(f'{sheet.name} · defterdeki stok ({row["stock"]}) kesim adedinden az.')
                self.inventory._change(operation, CUT_OUT, 'sheet', row['id'], dict(stock=row['stock']-quantity),
                                       quantity=-quantity, project=project, signature=key,
                                       description=f'{sheet.name} · {quantity} plaka kesildi')
            for sheet in remnants:
                self._upsert(operation, sheet, OFFCUT_CREATED, 'artık sac stoğa eklendi', remnant=True, source=project)
                self.db.execute('UPDATE movements SET signature=? WHERE operation=? AND signature=?', (key, operation, ''))
        return operation

    def migrate(self, library):
        """Copy the settings sheet library in once; returns the number of sheets copied, or None."""
        if self.db.execute('SELECT 1 FROM sequences WHERE name=?', (MARKER,)).fetchone():
            return None
        operation = self.inventory._operation()
        with database.transaction(self.db):
            count = 0
            for sheet in (library.sheets if library is not None else ()):
                if self._row(sheet.id) is None:
                    self._upsert(operation, sheet, MIGRATED, 'ayarlardaki sac kütüphanesinden taşındı')
                    count += 1
            self.db.execute('INSERT OR REPLACE INTO sequences(name, value) VALUES (?, 1)', (MARKER,))
        return count

    def close(self):
        self.inventory.close()
