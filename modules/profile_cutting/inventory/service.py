"""Inventory business rules. Each public write is one SQLite transaction and one ledger operation."""
from datetime import datetime, date
from decimal import Decimal
import getpass
import json
import os
from pathlib import Path
import uuid

from . import db as database, repository as repo
from .models import (dec, text, estimate_kg_per_m, guess_kind, KINDS, SURFACES, PRICE_UNITS, MIN_UNITS,
                     IN_STOCK, RESERVED, USED, SCRAPPED, ACTIVE, CUT, CANCELLED,
                     PURCHASE, CUT_OUT, OFFCUT_CREATED, SCRAP, COUNT, TRANSFER, RESERVE, RELEASE, REVERSAL)

VOIDED = 'Geri alındı'           # an offcut created by an operation that was later reversed
DEFAULT_KEEP_OFFCUT = Decimal('500')


class InventoryError(ValueError):
    """A rule the user must resolve (message is shown as-is, in Turkish)."""


class ReversalConflict(InventoryError):
    def __init__(self, problems):
        self.problems = problems
        super().__init__('Bu işlemden sonra stok değişmiş:\n' + '\n'.join('• ' + p for p in problems))


class AlreadyCut(InventoryError):
    def __init__(self, movement):
        self.movement = movement
        super().__init__(f'Bu kesim planı {movement.time[:16].replace("T", " ")} tarihinde zaten stoktan düşüldü.')


def default_path():
    base = Path(os.environ.get('APPDATA', str(Path.home()))) / 'GOKWORKS'
    return base / 'profile_stock.db'


def match_key(section, material):
    from ..stock import match_key as key   # one matching rule for optimizer groups and the catalogue
    return key(section, material)


def _user():
    try:
        return getpass.getuser()
    except Exception:
        return ''


class Inventory:
    def __init__(self, path=None, *, user=None, clock=None):
        self.path = Path(path) if path not in (None, ':memory:') else path
        if isinstance(self.path, Path): self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = database.connect(':memory:' if self.path in (None, ':memory:') else self.path)
        self.user = user if user is not None else _user()
        self.clock = clock or (lambda: datetime.now().replace(microsecond=0))

    def close(self):
        try:
            # Fold the WAL back into the database file so no -wal/-shm files stay behind.
            self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        except Exception:
            pass
        self.db.close()

    # ---- helpers --------------------------------------------------------------------------
    def _now(self):
        return self.clock().isoformat(timespec='seconds')

    def _operation(self):
        return uuid.uuid4().hex

    def _record(self, operation, kind, *, project='', profile_id=None, ref_kind='', ref_id=None, quantity='',
                length='', description='', before=None, after=None, signature='', reverses=''):
        repo.insert_movement(self.db, operation=operation, time=self._now(), user=self.user, kind=kind, project=project,
                             profile_id=profile_id, ref_kind=ref_kind, ref_id=ref_id, quantity=str(quantity),
                             length=str(length), description=description, before=before, after=after,
                             signature=signature, reverses=reverses)

    def _change(self, operation, kind, ref_kind, ref_id, values, **movement):
        """Apply a state change and record before/after so the operation can be reversed exactly."""
        before = repo.state(self.db, ref_kind, ref_id)
        repo.set_state(self.db, ref_kind, ref_id, values)
        after = repo.state(self.db, ref_kind, ref_id)
        self._record(operation, kind, ref_kind=ref_kind, ref_id=ref_id, before=before, after=after, **movement)

    # ---- catalogue -------------------------------------------------------------------------
    def profiles(self, active_only=False):
        return repo.profiles(self.db, active_only)

    def profile(self, profile_id):
        return repo.profile(self.db, profile_id)

    def find_profile(self, section, material):
        return repo.profile_by_key(self.db, match_key(section, material))

    def ensure_profile(self, section, material, **values):
        section, material = str(section).strip(), str(material).strip()
        if not section: raise InventoryError('Profil kesiti girin (ör. 40x40x2).')
        if not material: raise InventoryError('Malzeme girin (ör. S235JR).')
        with database.transaction(self.db):
            found = self.find_profile(section, material)
            if found: return found
            values = self._clean_profile(dict(values, section=section, material=material))
            values.setdefault('kind', guess_kind(section))
            if not values.get('kg_per_m'):
                estimate = estimate_kg_per_m(section, material)
                values['kg_per_m'] = text(estimate) if estimate else ''
            profile_id = repo.insert_profile(self.db, match_key(section, material), values)
            return repo.profile(self.db, profile_id)

    def save_profile(self, profile_id, **values):
        with database.transaction(self.db):
            current = repo.profile(self.db, profile_id)
            if current is None: raise InventoryError('Profil kartı bulunamadı.')
            merged = self._clean_profile(dict({k: getattr(current, k) for k in repo.PROFILE_FIELDS}, **values))
            key = match_key(merged['section'], merged['material'])
            other = repo.profile_by_key(self.db, key)
            if other and other.id != profile_id:
                raise InventoryError(f'{other.name} için zaten bir profil kartı var.')
            repo.update_profile(self.db, profile_id, merged, key)
            return repo.profile(self.db, profile_id)

    @staticmethod
    def _clean_profile(values):
        if values.get('kind', 'Özel') not in KINDS: raise InventoryError('Profil tipi listeden seçilmeli.')
        if values.get('surface', 'Ham') not in SURFACES: raise InventoryError('Yüzey listeden seçilmeli.')
        if values.get('price_unit', 'kg') not in PRICE_UNITS: raise InventoryError('Fiyat birimi kg veya m olmalı.')
        if values.get('min_unit', 'm') not in MIN_UNITS: raise InventoryError('Minimum stok birimi m veya adet olmalı.')
        for key, name in (('kg_per_m', 'kg/m'), ('price', 'Birim fiyat'), ('min_level', 'Minimum stok'),
                          ('min_offcut', 'Minimum artık boyu')):
            if key in values:
                values[key] = text(dec(values[key], name, allow_empty=True)) if str(values[key]).strip() else ''
        if 'purchase_lengths' in values:
            lengths = values['purchase_lengths']
            if isinstance(lengths, str): lengths = [x for x in lengths.replace(';', ',').split(',')]
            cleaned = sorted({text(dec(x, 'Satın alma boyu', positive=True)) for x in lengths if str(x).strip()},
                             key=Decimal)
            if not cleaned: raise InventoryError('En az bir satın alma boyu girin (ör. 6000).')
            values['purchase_lengths'] = tuple(cleaned)
        return values

    # ---- stock reads ------------------------------------------------------------------------
    def bars(self, profile_id=None, include_empty=False):
        return repo.bars(self.db, profile_id, include_empty)

    def offcuts(self, profile_id=None, statuses=(IN_STOCK, RESERVED)):
        return repo.offcuts(self.db, profile_id, statuses)

    def stock_items(self):
        """Available (unreserved) stock as ``stock.Stock`` items for ``optimize(stock_items=...)``."""
        from ..stock import Stock, FULL, OFFCUT
        names = {p.id: p for p in self.profiles()}
        items = []
        for bar in self.bars():
            if bar.available > 0:
                p = names[bar.profile_id]
                items.append(Stock(f'bar:{bar.id}', p.section, p.material, bar.length, bar.available, FULL))
        for cut in self.offcuts(statuses=(IN_STOCK,)):
            p = names[cut.profile_id]
            items.append(Stock(f'offcut:{cut.id}', p.section, p.material, cut.length, 1, OFFCUT))
        return items

    # ---- purchase ----------------------------------------------------------------------------
    def purchase(self, section, material, length, count, *, location='', supplier='', waybill='', unit_cost='',
                 lot='', project=''):
        length = text(dec(length, 'Çubuk boyu', positive=True))
        try:
            count = int(str(count).strip())
        except ValueError:
            raise InventoryError('Adet tam sayı olmalı.') from None
        if count <= 0: raise InventoryError('Adet en az 1 olmalı.')
        unit_cost = text(dec(unit_cost, 'Birim maliyet', allow_empty=True)) if str(unit_cost).strip() else ''
        profile = self.ensure_profile(section, material)
        operation = self._operation()
        with database.transaction(self.db):
            bar_id = repo.find_bar(self.db, profile.id, length, location.strip(), unit_cost, lot.strip()) or \
                repo.insert_bar(self.db, profile.id, length, 0, location.strip(), lot.strip(),
                                date.today().isoformat(), unit_cost)
            current = repo.state(self.db, 'bar', bar_id)['count']
            note = ', '.join(x for x in (f'Tedarikçi: {supplier}' if supplier else '',
                                         f'İrsaliye: {waybill}' if waybill else '') if x)
            self._change(operation, PURCHASE, 'bar', bar_id, dict(count=current+count), project=project,
                         profile_id=profile.id, quantity=count, length=length, description=note)
        return operation

    def add_offcuts(self, section, material, length, count=1, *, location='', project='Elle giriş'):
        """Offcuts already lying in the shop: each piece gets its own ART number. Returns (operation, numbers)."""
        length = text(dec(length, 'Artık boyu', positive=True))
        try:
            count = int(str(count).strip())
        except ValueError:
            raise InventoryError('Adet tam sayı olmalı.') from None
        if count <= 0: raise InventoryError('Adet en az 1 olmalı.')
        if count > 500: raise InventoryError('Tek seferde en çok 500 artık girilebilir.')
        profile = self.ensure_profile(section, material)
        operation, numbers = self._operation(), []
        with database.transaction(self.db):
            for _ in range(count):
                number = repo.next_number(self.db, 'ART', self.clock().year)
                cut_id = repo.insert_offcut(self.db, number, profile.id, length, location.strip(), project, 'Elle giriş',
                                            self._now())
                self._record(operation, OFFCUT_CREATED, project=project, profile_id=profile.id, ref_kind='offcut',
                             ref_id=cut_id, quantity=1, length=length,
                             before={'status': None, 'location': None, 'length': None},
                             after=repo.state(self.db, 'offcut', cut_id), description=f'{number} elle girildi')
                numbers.append(number)
        return operation, numbers

    # ---- reservations --------------------------------------------------------------------------
    def _parse(self, stock_id):
        kind, _, number = str(stock_id).partition(':')
        if kind not in ('bar', 'offcut') or not number.isdigit():
            raise InventoryError('Plan bu stok listesiyle hesaplanmamış; planı yeniden hesaplayın.')
        return kind, int(number)

    def _needs(self, plan):
        bars, cuts = {}, []
        for item in plan.bars:
            if getattr(item, 'stock_id', ''):
                kind, ref = self._parse(item.stock_id)
                if kind == 'bar': bars[ref] = bars.get(ref, 0) + 1
                else: cuts.append(ref)
        if len(set(cuts)) != len(cuts): raise InventoryError('Aynı artık planda iki kez kullanılmış.')
        return bars, cuts

    def reservations(self, statuses=(ACTIVE,)):
        sql = f'SELECT * FROM reservations WHERE status IN ({",".join("?"*len(statuses))}) ORDER BY id DESC'
        return [dict(r) for r in self.db.execute(sql, list(statuses))]

    def reservation_items(self, reservation_id):
        return [dict(r) for r in self.db.execute('SELECT * FROM reservation_items WHERE reservation_id=?',
                                                  (reservation_id,))]

    def reserve(self, plan, name, *, project=''):
        from ..stock import plan_signature
        name = str(name).strip() or project or 'Kesim planı'
        bars, cuts = self._needs(plan)
        operation = self._operation()
        with database.transaction(self.db):
            self._check_available(bars, cuts)
            reservation = self.db.execute(
                'INSERT INTO reservations (name, signature, plan, created, user, status) VALUES (?,?,?,?,?,?)',
                (name, plan_signature(plan), json.dumps(_plan_dict(plan), ensure_ascii=False), self._now(),
                 self.user, ACTIVE)).lastrowid
            self._record(operation, RESERVE, project=project or name, ref_kind='reservation', ref_id=reservation,
                         before={'status': None}, after={'status': ACTIVE}, description=name)
            for bar_id, count in bars.items():
                self.db.execute('INSERT INTO reservation_items VALUES (?,?,?,?)', (reservation, 'bar', bar_id, count))
                b = repo.bar(self.db, bar_id)
                self._record(operation, RESERVE, project=project or name, profile_id=b.profile_id, ref_kind='bar',
                             ref_id=bar_id, quantity=count, length=b.length, description=f'{name}: {count} çubuk')
            for cut_id in cuts:
                self.db.execute('INSERT INTO reservation_items VALUES (?,?,?,?)', (reservation, 'offcut', cut_id, 1))
                c = repo.offcut(self.db, cut_id)
                self._change(operation, RESERVE, 'offcut', cut_id, dict(status=RESERVED), project=project or name,
                             profile_id=c.profile_id, quantity=1, length=c.length, description=f'{name}: {c.number}')
        return reservation

    def cancel_reservation(self, reservation_id):
        operation = self._operation()
        with database.transaction(self.db):
            row = self.db.execute('SELECT * FROM reservations WHERE id=?', (reservation_id,)).fetchone()
            if row is None or row['status'] != ACTIVE: raise InventoryError('Etkin bir rezervasyon bulunamadı.')
            for item in self.reservation_items(reservation_id):
                if item['kind'] == 'offcut':
                    c = repo.offcut(self.db, item['ref_id'])
                    if c.status == RESERVED:
                        self._change(operation, RELEASE, 'offcut', c.id, dict(status=IN_STOCK), project=row['name'],
                                     profile_id=c.profile_id, quantity=1, length=c.length, description=c.number)
            self._change(operation, RELEASE, 'reservation', reservation_id, dict(status=CANCELLED),
                         project=row['name'], description=row['name'])
        return operation

    def _check_available(self, bars, cuts, reservation_id=None):
        own = {}
        if reservation_id is not None:
            for item in self.reservation_items(reservation_id):
                if item['kind'] == 'bar': own[item['ref_id']] = own.get(item['ref_id'], 0) + item['count']
        problems = []
        for bar_id, count in bars.items():
            b = repo.bar(self.db, bar_id)
            if b is None: problems.append('Plandaki bir stok çubuğu artık yok.'); continue
            free = b.count - b.reserved + own.get(bar_id, 0)
            if free < count:
                p = repo.profile(self.db, b.profile_id)
                problems.append(f'{p.name} {b.length} mm: {count} gerekli, {max(free, 0)} kullanılabilir.')
        for cut_id in cuts:
            c = repo.offcut(self.db, cut_id)
            allowed = (IN_STOCK, RESERVED) if reservation_id is not None else (IN_STOCK,)
            if c is None or c.status not in allowed:
                problems.append(f'{c.number if c else "Bir artık"} kullanılamaz ({c.status if c else "yok"}).')
        if problems:
            raise InventoryError('Stok plan hesaplandıktan sonra değişmiş; planı yeniden hesaplayın.\n' +
                                 '\n'.join('• ' + p for p in problems))

    # ---- cutting -------------------------------------------------------------------------------
    def cut_operation(self, plan):
        from ..stock import plan_signature
        signature, reversed_ops = plan_signature(plan), repo.reversed_operations(self.db)
        for m in repo.movements(self.db, kinds=(CUT_OUT, OFFCUT_CREATED, SCRAP)):
            if m.signature == signature and m.operation not in reversed_ops:
                return m
        return None

    def confirm_cut(self, plan, *, project='', keep_from=None, reservation_id=None, allow_repeat=False):
        """Stock used by a cut plan leaves the stock; useful leftovers become numbered offcuts."""
        from ..stock import plan_signature
        previous = self.cut_operation(plan)
        if previous is not None and not allow_repeat: raise AlreadyCut(previous)
        default_keep = dec(keep_from, 'Artık sınırı', allow_empty=True) if keep_from is not None else DEFAULT_KEEP_OFFCUT
        bars, cuts = self._needs(plan)
        signature, operation = plan_signature(plan), self._operation()
        summary = dict(operation=operation, used=0, offcuts_used=0, bought=0, added=[], scrapped=0)
        with database.transaction(self.db):
            if reservation_id is not None:
                row = self.db.execute('SELECT * FROM reservations WHERE id=?', (reservation_id,)).fetchone()
                if row is None or row['status'] != ACTIVE: raise InventoryError('Etkin bir rezervasyon bulunamadı.')
                if row['signature'] != signature:
                    raise InventoryError('Bu plan rezerve edilen plan değil; rezerve edilen planı açın veya rezervasyonu iptal edin.')
                project = project or row['name']
            self._check_available(bars, cuts, reservation_id)
            if reservation_id is not None:
                self._change(operation, CUT_OUT, 'reservation', reservation_id, dict(status=CUT), project=project,
                             signature=signature, description='Rezervasyon kesildi')
            profiles = {}
            for item in plan.bars:
                p = self.find_profile(item.label_profile, item.label_material) or \
                    self._ensure_in_tx(item.label_profile, item.label_material)
                profiles[id(item)] = p
                length = item.stock_length or plan.stock_length
                if getattr(item, 'stock_id', ''):
                    kind, ref = self._parse(item.stock_id)
                    if kind == 'bar':
                        count = repo.state(self.db, 'bar', ref)['count']
                        self._change(operation, CUT_OUT, 'bar', ref, dict(count=count-1), project=project,
                                     profile_id=p.id, quantity=1, length=length, signature=signature,
                                     description='Kesimde kullanıldı')
                        summary['used'] += 1
                    else:
                        c = repo.offcut(self.db, ref)
                        self._change(operation, CUT_OUT, 'offcut', ref, dict(status=USED), project=project,
                                     profile_id=p.id, quantity=1, length=c.length, signature=signature,
                                     description=f'{c.number} kesimde kullanıldı')
                        summary['offcuts_used'] += 1
                else:
                    summary['bought'] += 1
                leftover = dec(item.remaining, 'Artan boy')
                threshold = dec(p.min_offcut, 'Minimum artık', allow_empty=True) if p.min_offcut else default_keep
                if leftover > 0 and threshold is not None and leftover >= threshold:
                    number = repo.next_number(self.db, 'ART', self.clock().year)
                    source = item.stock_id or f'Satın alma {length} mm'
                    cut_id = repo.insert_offcut(self.db, number, p.id, text(leftover), '', project, source, self._now())
                    self._record(operation, OFFCUT_CREATED, project=project, profile_id=p.id, ref_kind='offcut',
                                 ref_id=cut_id, quantity=1, length=text(leftover), signature=signature,
                                 before={'status': None, 'location': None, 'length': None},
                                 after=repo.state(self.db, 'offcut', cut_id), description=number)
                    summary['added'].append(number)
                elif leftover > 0:
                    self._record(operation, SCRAP, project=project, profile_id=p.id, quantity=1,
                                 length=text(leftover), signature=signature,
                                 description=f'Artan {text(leftover)} mm, artık sınırının altında')
                    summary['scrapped'] += 1
        return summary

    def _ensure_in_tx(self, section, material):
        values = self._clean_profile(dict(section=section, material=material, kind=guess_kind(section)))
        estimate = estimate_kg_per_m(section, material)
        values['kg_per_m'] = text(estimate) if estimate else ''
        return repo.profile(self.db, repo.insert_profile(self.db, match_key(section, material), values))

    # ---- corrections ------------------------------------------------------------------------------
    def scrap_offcut(self, offcut_id, reason=''):
        operation = self._operation()
        with database.transaction(self.db):
            c = repo.offcut(self.db, offcut_id)
            if c is None or c.status != IN_STOCK: raise InventoryError('Yalnız stoktaki bir artık hurdaya ayrılabilir.')
            self._change(operation, SCRAP, 'offcut', offcut_id, dict(status=SCRAPPED), profile_id=c.profile_id,
                         quantity=1, length=c.length, description=(f'{c.number}: {reason}' if reason else c.number))
        return operation

    def transfer(self, ref_kind, ref_id, location):
        if ref_kind not in ('bar', 'offcut'): raise InventoryError('Yalnız çubuk veya artık taşınabilir.')
        operation = self._operation()
        with database.transaction(self.db):
            current = repo.state(self.db, ref_kind, ref_id)
            if current is None: raise InventoryError('Kayıt bulunamadı.')
            item = repo.bar(self.db, ref_id) if ref_kind == 'bar' else repo.offcut(self.db, ref_id)
            self._change(operation, TRANSFER, ref_kind, ref_id, dict(location=str(location).strip()),
                         profile_id=item.profile_id, length=item.length,
                         description=f'{current["location"] or "—"} → {str(location).strip() or "—"}')
        return operation

    def count(self, counted, *, project='Sayım'):
        """``counted``: {('bar', id): new_count, ('offcut', id): 0 or 1}. Differences become count corrections."""
        operation, changes = self._operation(), 0
        with database.transaction(self.db):
            for (ref_kind, ref_id), value in counted.items():
                try:
                    value = int(str(value).strip())
                except ValueError:
                    raise InventoryError('Sayılan adet tam sayı olmalı.') from None
                if value < 0: raise InventoryError('Sayılan adet negatif olamaz.')
                if ref_kind == 'bar':
                    b = repo.bar(self.db, ref_id)
                    if b is None: raise InventoryError('Sayımdaki bir çubuk satırı bulunamadı.')
                    if value < b.reserved:
                        raise InventoryError(f'{b.length} mm çubuk: {b.reserved} adet rezerve, sayım daha az olamaz.')
                    if value != b.count:
                        self._change(operation, COUNT, 'bar', ref_id, dict(count=value), project=project,
                                     profile_id=b.profile_id, quantity=value-b.count, length=b.length,
                                     description=f'Sayım: {b.count} → {value}')
                        changes += 1
                elif ref_kind == 'offcut':
                    c = repo.offcut(self.db, ref_id)
                    if c is None: raise InventoryError('Sayımdaki bir artık bulunamadı.')
                    if value not in (0, 1): raise InventoryError(f'{c.number}: artık sayımı 0 veya 1 olmalı.')
                    target = IN_STOCK if value else SCRAPPED
                    if c.status == RESERVED and not value:
                        raise InventoryError(f'{c.number} rezerve; önce rezervasyonu iptal edin.')
                    if c.status in (IN_STOCK, SCRAPPED) and c.status != target:
                        self._change(operation, COUNT, 'offcut', ref_id, dict(status=target), project=project,
                                     profile_id=c.profile_id, quantity=value, length=c.length,
                                     description=f'Sayım: {c.number} {"bulundu" if value else "bulunamadı"}')
                        changes += 1
        return operation if changes else None

    # ---- ledger and reversal ----------------------------------------------------------------------
    def ledger(self, **filters):
        return repo.movements(self.db, **filters)

    def operations(self, limit=200):
        """One row per operation (newest first) for the history/undo list."""
        reversed_ops = repo.reversed_operations(self.db)
        seen, result = {}, []
        for m in repo.movements(self.db, limit=limit*20):
            entry = seen.get(m.operation)
            if entry is None:
                entry = seen[m.operation] = dict(operation=m.operation, time=m.time, user=m.user, kind=m.kind,
                                                 project=m.project, rows=0, reversed=m.operation in reversed_ops,
                                                 is_reversal=bool(m.reverses), signature=m.signature)
                result.append(entry)
            entry['rows'] += 1
            if m.kind in (CUT_OUT, PURCHASE, COUNT, SCRAP, TRANSFER, RESERVE, RELEASE): entry['kind'] = m.kind
        return result[:limit]

    def reversal_problems(self, operation):
        problems = []
        for m in repo.movements(self.db, operation=operation):
            if m.ref_kind in repo.STATEFUL and m.ref_id is not None and m.after:
                now = repo.state(self.db, m.ref_kind, m.ref_id)
                if now != m.after:
                    label = m.description or f'{m.ref_kind} {m.ref_id}'
                    problems.append(f'{label}: şimdiki durum {_brief(now)}, işlem sonrası {_brief(m.after)}')
        return problems

    def reverse(self, operation, *, force=False):
        """Restore every entity the operation changed by appending reversing ledger rows."""
        rows = repo.movements(self.db, operation=operation)
        if not rows: raise InventoryError('İşlem bulunamadı.')
        if any(m.reverses for m in rows): raise InventoryError('Bir ters kaydı geri alamazsınız; işlemi yeniden yapın.')
        if operation in repo.reversed_operations(self.db): raise InventoryError('Bu işlem zaten geri alınmış.')
        problems = self.reversal_problems(operation)
        if problems and not force: raise ReversalConflict(problems)
        new = self._operation()
        with database.transaction(self.db):
            for m in rows:            # newest first: undo in reverse order
                if m.ref_kind in repo.STATEFUL and m.ref_id is not None and m.before:
                    before = dict(m.before)
                    if m.ref_kind == 'offcut' and before.get('status') is None:
                        before = dict(status=VOIDED)
                    elif m.ref_kind == 'reservation' and before.get('status') is None:
                        before = dict(status=CANCELLED)
                    current = repo.state(self.db, m.ref_kind, m.ref_id)
                    repo.set_state(self.db, m.ref_kind, m.ref_id, before)
                    self._record(new, REVERSAL, project=m.project, profile_id=m.profile_id, ref_kind=m.ref_kind,
                                 ref_id=m.ref_id, quantity=m.quantity, length=m.length,
                                 description=f'Geri alındı: {m.kind} · {m.description}'.strip(' ·'),
                                 before=current, after=repo.state(self.db, m.ref_kind, m.ref_id), reverses=operation)
                else:
                    self._record(new, REVERSAL, project=m.project, profile_id=m.profile_id, quantity=m.quantity,
                                 length=m.length, description=f'Geri alındı: {m.kind} · {m.description}'.strip(' ·'),
                                 reverses=operation)
        return new

    # ---- optimizer feed ---------------------------------------------------------------------------
    def purchase_lengths(self):
        """{match key: [lengths]} from the catalogue, for ``optimize(purchase_lengths=...)``."""
        return {match_key(p.section, p.material): list(p.purchase_lengths) for p in self.profiles(active_only=True)
                if p.purchase_lengths}

    def plan_costs(self, plan, *, keep_from=None):
        """Money and weight of a plan: stock used, purchases, scrap. ``None`` where a price/kg is missing."""
        keep = dec(keep_from, 'Artık sınırı', allow_empty=True) if keep_from is not None else DEFAULT_KEEP_OFFCUT
        result = dict(stock_value=Decimal(0), purchase=Decimal(0), scrap_kg=Decimal(0), scrap_value=Decimal(0),
                      kerf_mm=Decimal(0), scrap_mm=Decimal(0), purchase_m=Decimal(0), missing=set())
        for bar in plan.bars:
            p = self.find_profile(bar.label_profile, bar.label_material)
            length = Decimal(bar.stock_length or plan.stock_length)
            kg_m = Decimal(p.kg_per_m) if p and p.kg_per_m else None
            def money(mm, unit_cost='', *, kg_m=kg_m, length=length, p=p):
                if unit_cost: return Decimal(unit_cost)*mm/length
                if p is None or not p.price: return None
                if p.price_unit == 'm': return Decimal(p.price)*mm/1000
                return Decimal(p.price)*kg_m*mm/1000 if kg_m is not None else None
            unit_cost = ''
            if bar.stock_id.startswith('bar:'):
                row = repo.bar(self.db, int(bar.stock_id[4:]))
                unit_cost = row.unit_cost if row else ''
            value = money(length, unit_cost)
            key = 'purchase' if not bar.stock_id else 'stock_value'
            if value is None: result['missing'].add(f'{bar.label_profile} {bar.label_material}')
            else: result[key] += value
            if not bar.stock_id: result['purchase_m'] += length/1000
            result['kerf_mm'] += sum((Decimal(c.consumption)-Decimal(c.length)-Decimal(c.allowance)
                                      for c in bar.cuts), Decimal(0)) + 2*Decimal(plan.trim)
            leftover = Decimal(bar.remaining)
            threshold = Decimal(p.min_offcut) if p and p.min_offcut else keep
            if 0 < leftover < (threshold if threshold is not None else Decimal('Infinity')):
                result['scrap_mm'] += leftover
                if kg_m is not None: result['scrap_kg'] += kg_m*leftover/1000
                scrap = money(leftover, unit_cost)
                if scrap is not None: result['scrap_value'] += scrap
        result['missing'] = sorted(result['missing'])
        return result

    # ---- reports ---------------------------------------------------------------------------------
    def summary(self):
        """Per active profile: available metres/count, offcuts, reserved, kg, value and critical state."""
        rows = []
        for p in self.profiles():
            bars, cuts = self.bars(p.id), self.offcuts(p.id, statuses=(IN_STOCK, RESERVED))
            metres = sum((Decimal(b.length)*b.count for b in bars), Decimal(0))/1000
            metres += sum((Decimal(c.length) for c in cuts), Decimal(0))/1000
            available_m = (sum((Decimal(b.length)*b.available for b in bars), Decimal(0)) +
                           sum((Decimal(c.length) for c in cuts if c.status == IN_STOCK), Decimal(0)))/1000
            pieces = sum(b.count for b in bars)
            available_pieces = sum(b.available for b in bars)
            reserved_m = metres - available_m
            kg = metres*Decimal(p.kg_per_m) if p.kg_per_m else None
            value = None
            if p.price:
                value = (kg*Decimal(p.price) if p.price_unit == 'kg' and kg is not None else
                         metres*Decimal(p.price) if p.price_unit == 'm' else None)
            costed = [b for b in bars if b.unit_cost]
            if costed and value is None:
                value = sum((Decimal(b.unit_cost)*b.count for b in costed), Decimal(0))
            state = 'Normal'
            if available_m == 0 and not cuts: state = 'Tükendi'
            if p.min_level:
                level = available_m if p.min_unit == 'm' else Decimal(available_pieces)
                if level < Decimal(p.min_level): state = 'Kritik' if level > 0 else 'Tükendi'
            rows.append(dict(profile=p, metres=metres, available_m=available_m, reserved_m=reserved_m,
                             pieces=pieces, available_pieces=available_pieces, offcuts=len(cuts), kg=kg,
                             value=value, state=state))
        return rows

    def critical(self):
        return [r for r in self.summary() if r['profile'].min_level and r['state'] in ('Kritik', 'Tükendi')]

    def totals(self):
        rows = self.summary()
        def total(key):
            values = [r[key] for r in rows if r[key] is not None]
            return sum(values, Decimal(0)) if values else None
        return dict(value=total('value'), kg=total('kg'), metres=total('metres'), reserved_m=total('reserved_m'),
                    offcuts=sum(r['offcuts'] for r in rows),
                    offcut_m=sum((Decimal(c.length) for c in self.offcuts(statuses=(IN_STOCK, RESERVED))),
                                 Decimal(0))/1000,
                    critical=sum(1 for r in rows if r['profile'].min_level and r['state'] in ('Kritik', 'Tükendi')))


def _brief(state):
    if not state: return '—'
    return ', '.join(f'{k}={v}' for k, v in state.items() if v not in (None, ''))


def _plan_dict(plan):
    return dict(stock_length=plan.stock_length, kerf=plan.kerf, trim=plan.trim,
                bars=[dict(stock_id=b.stock_id, stock_length=b.stock_length, remaining=b.remaining,
                           profile=b.label_profile, material=b.label_material,
                           cuts=[c.length for c in b.cuts]) for b in plan.bars])
