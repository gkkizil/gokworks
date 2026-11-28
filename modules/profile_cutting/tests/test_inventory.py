"""Inventory data layer (no Qt): migration, reservations, cutting, reversal, counting and valuation."""
from datetime import datetime
from decimal import Decimal
import json

import pytest

from modules.profile_cutting.inventory import Inventory, InventoryError
from modules.profile_cutting.inventory.service import AlreadyCut, ReversalConflict, VOIDED
from modules.profile_cutting.inventory.migrate_settings import migrate, describe, already_migrated
from modules.profile_cutting.inventory.models import estimate_kg_per_m, guess_kind, IN_STOCK, RESERVED, USED, SCRAPPED
from modules.profile_cutting.inventory import db as database
from modules.profile_cutting.models import Demand, Project
from modules.profile_cutting.optimizer import optimize, validate_plan
from modules.profile_cutting.stock import Stock, FULL, OFFCUT, SETTINGS_KEY, LOG_KEY


class Settings(dict):
    def set(self, key, value): self[key] = value


def project(*rows, stock='6000', kerf='3', trim='0'):
    return Project([Demand(f'd{i}', p, m, l, c) for i, (p, m, l, c) in enumerate(rows)], stock, kerf, trim)


def clock():
    return datetime(2026, 11, 28, 10, 0, 0)


@pytest.fixture
def inv(tmp_path):
    inventory = Inventory(tmp_path/'stock.db', user='test', clock=clock)
    yield inventory
    inventory.close()


def stock_state(inventory):
    """Everything that decides what can be cut: available bars and offcuts in stock."""
    return sorted((s.id, s.profile, s.material, s.length, s.count, s.kind) for s in inventory.stock_items())


def test_settings_stock_moves_without_loss_and_only_once(tmp_path, inv):
    settings_file = tmp_path/'settings.json'
    old = [dict(id='a', profile='40x40x2', material='S235JR', length='6000', count=3, kind=FULL),
           dict(id='b', profile='40 x 40 x 2', material='s235jr', length='6000', count=2, kind=FULL),
           dict(id='c', profile='40x40x2', material='S235JR', length='1250.5', count=3, kind=OFFCUT),
           dict(id='d', profile='Ø42,4×2', material='S235JR', length='6500', count=1, kind=FULL),
           dict(id='bad', profile='', material='S235JR', length='x', count=1, kind=FULL)]
    log = [dict(time='2026-11-27T09:00:00', project='Şase', used=2, added=1, detail='40x40x2 S235JR: 2 çubuk')]
    settings = Settings({SETTINGS_KEY: old, LOG_KEY: log})
    settings_file.write_text(json.dumps(settings), encoding='utf-8')
    summary = migrate(settings, inv, settings_path=settings_file)
    # Same pieces and the same total length as before, per kind.
    bars = inv.bars(); cuts = inv.offcuts()
    assert sum(b.count for b in bars) == 6 == summary['bars']
    assert len(cuts) == 3 == summary['offcuts'] and len({c.number for c in cuts}) == 3
    old_total = sum(Decimal(r['length'])*r['count'] for r in old[:4])
    new_total = sum(Decimal(b.length)*b.count for b in bars) + sum(Decimal(c.length) for c in cuts)
    assert new_total == old_total == summary['length_mm']
    assert summary['profiles'] == 2 and summary['skipped'] == 1 and summary['history'] == 1
    assert [c.number for c in cuts] == ['ART-2026-00001', 'ART-2026-00002', 'ART-2026-00003']
    assert summary['backup'] and (tmp_path/summary['backup']).is_file()
    assert settings[SETTINGS_KEY] == old              # old keys stay, read-only for one release
    assert '6 tam boy çubuk' in describe(summary) and already_migrated(inv)
    assert migrate(settings, inv) is None and sum(b.count for b in inv.bars()) == 6


def test_database_is_versioned_wal_and_survives_reopen(tmp_path):
    path = tmp_path/'stock.db'
    first = Inventory(path, user='u', clock=clock)
    first.purchase('40x40x2', 'S235JR', '6000', 4, location='A-1')
    assert first.db.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
    assert database.version(first.db) == database.SCHEMA_VERSION
    first.close()
    second = Inventory(path, user='u', clock=clock)
    assert [(b.length, b.count, b.location) for b in second.bars()] == [('6000', 4, 'A-1')]
    second.close()


def test_a_newer_database_is_refused(tmp_path):
    path = tmp_path/'stock.db'
    Inventory(path).close()
    connection = database.connect(path)
    connection.execute('UPDATE schema_version SET version=?', (database.SCHEMA_VERSION+1,)); connection.close()
    with pytest.raises(RuntimeError, match='daha yeni'):
        Inventory(path)


def test_purchase_merges_same_bar_row_and_validates_in_turkish(inv):
    inv.purchase('40x40x2', 'S235JR', '6000', 3, location='A-1', supplier='Tosyalı', waybill='İRS-1')
    inv.purchase('40 X 40 X 2', 's235jr', '6000,0', 2, location='A-1')
    assert [(b.length, b.count) for b in inv.bars()] == [('6000', 5)]
    entry = inv.ledger(kinds=('Giriş',))[-1]
    assert 'Tedarikçi: Tosyalı' in entry.description and 'İrsaliye: İRS-1' in entry.description
    assert entry.before == {'count': 0, 'location': 'A-1'} and entry.after == {'count': 3, 'location': 'A-1'}
    for args, message in ((('40x40x2', 'S235JR', 'abc', 1), 'sayı'), (('40x40x2', 'S235JR', '6000', 0), 'en az 1'),
                          (('', 'S235JR', '6000', 1), 'kesiti girin'), (('40x40x2', 'S235JR', '6000', 'x'), 'tam sayı')):
        with pytest.raises(ValueError, match=message): inv.purchase(*args)


def test_kg_per_m_comes_from_the_weight_module_formulas():
    assert estimate_kg_per_m('40x40x2', 'S235JR') == Decimal('2.306')    # EN 10219 table: 2.31 kg/m
    assert estimate_kg_per_m('Ø42,4×2', 'S235JR') == Decimal('1.993')    # table: 1.99 kg/m
    assert estimate_kg_per_m('50x5', 'S235JR') == Decimal('1.963')
    assert estimate_kg_per_m('40x40x2', '6063') < Decimal('0.8')
    assert estimate_kg_per_m('IPE100', 'S235JR') is None and estimate_kg_per_m('40x40x2', 'Ahşap?') is None
    assert [guess_kind(s) for s in ('40x40x2', 'Ø42,4x2', 'Ø20', 'L50x5', 'UNP 80', '50x5', 'IPE100')] == \
        ['Kutu', 'Boru', 'Dolu yuvarlak', 'L köşebent', 'U profil', 'Lama', 'Özel']


def stocked(inv):
    inv.purchase('40x40x2', 'S235JR', '6000', 2, location='A-1')
    inv.purchase('40x40x2', 'S235JR', '3000', 1, location='A-2')
    return inv


def test_cut_uses_stock_returns_numbered_offcuts_and_scraps_short_ends(inv):
    stocked(inv)
    plan = optimize(project(('40x40x2', 'S235JR', '1000', 7)), stock_items=inv.stock_items())
    validate_plan(project(('40x40x2', 'S235JR', '1000', 7)), plan)
    result = inv.confirm_cut(plan, project='Şase-1', keep_from='500')
    assert result['used'] == len([b for b in plan.bars if b.stock_id]) and result['bought'] == 0
    offcuts = inv.offcuts()
    assert sorted(c.number for c in offcuts) == sorted(result['added']) and all(c.source_project == 'Şase-1' for c in offcuts)
    leftovers = sorted(Decimal(b.remaining) for b in plan.bars)
    assert sorted(Decimal(c.length) for c in offcuts) == [x for x in leftovers if x >= 500]
    assert result['scrapped'] == len([x for x in leftovers if 0 < x < 500])
    with pytest.raises(AlreadyCut, match='zaten stoktan düşüldü'):
        inv.confirm_cut(plan, project='Şase-1')


def test_reversing_a_cut_restores_the_stock_exactly(inv):
    stocked(inv)
    before = stock_state(inv)
    plan = optimize(project(('40x40x2', 'S235JR', '1400', 5)), stock_items=inv.stock_items())
    result = inv.confirm_cut(plan, project='Kapı', keep_from='300')
    assert stock_state(inv) != before
    rows = len(inv.ledger())
    inv.reverse(result['operation'])
    assert stock_state(inv) == before
    assert all(c.status == VOIDED for c in inv.offcuts(statuses=(VOIDED,)))
    assert len(inv.ledger()) > rows                         # history is never deleted
    assert inv.cut_operation(plan) is None                  # a reversed cut can be confirmed again
    with pytest.raises(InventoryError, match='zaten geri'): inv.reverse(result['operation'])


def test_reversal_warns_when_stock_changed_afterwards(inv):
    stocked(inv)
    plan = optimize(project(('40x40x2', 'S235JR', '2500', 2)), stock_items=inv.stock_items())
    result = inv.confirm_cut(plan, keep_from='500')
    cut = inv.offcuts()[0]
    inv.transfer('offcut', cut.id, 'Raf B')
    with pytest.raises(ReversalConflict) as error:
        inv.reverse(result['operation'])
    assert cut.number in str(error.value) and 'Raf B' in str(error.value)
    inv.reverse(result['operation'], force=True)
    assert [c.status for c in inv.offcuts(statuses=None) if c.id == cut.id] == [VOIDED]


def test_reserved_material_is_not_offered_to_a_second_plan(inv):
    stocked(inv)
    migrate_offcut = inv.confirm_cut(optimize(project(('40x40x2', 'S235JR', '4000', 1)),
                                              stock_items=inv.stock_items()), keep_from='500')
    assert migrate_offcut['added']
    first = optimize(project(('40x40x2', 'S235JR', '1000', 4)), stock_items=inv.stock_items())
    reservation = inv.reserve(first, 'İE-101')
    used = {b.stock_id for b in first.bars if b.stock_id}
    offered = inv.stock_items()
    assert not any(s.id in used and s.kind == OFFCUT for s in offered)
    second = optimize(project(('40x40x2', 'S235JR', '1000', 30)), stock_items=offered)
    validate_plan(project(('40x40x2', 'S235JR', '1000', 30)), second)
    total = {s.id: s.count for s in inv.stock_items()}
    taken = {}
    for bar in second.bars:
        if bar.stock_id: taken[bar.stock_id] = taken.get(bar.stock_id, 0) + 1
    assert all(taken[k] <= total.get(k, 0) for k in taken)          # never more than the unreserved stock
    with pytest.raises(InventoryError, match='değişmiş'):
        inv.reserve(first, 'İE-102')                                 # same material twice
    inv.cancel_reservation(reservation)
    released = {s.id for s in inv.stock_items()}
    assert {i for i in used if i.startswith('offcut:')} <= released    # reserved offcuts are offered again
    assert all(o.status == IN_STOCK for o in inv.offcuts())


def test_cutting_a_reservation_and_reversing_it_restores_the_reservation(inv):
    stocked(inv)
    plan = optimize(project(('40x40x2', 'S235JR', '1500', 3)), stock_items=inv.stock_items())
    reservation = inv.reserve(plan, 'İE-7')
    reserved_state = stock_state(inv)
    assert inv.reservations()[0]['name'] == 'İE-7'
    other = optimize(project(('40x40x2', 'S235JR', '900', 1)), stock_items=inv.stock_items())
    with pytest.raises(InventoryError, match='rezerve edilen plan değil'):
        inv.confirm_cut(other, reservation_id=reservation)
    result = inv.confirm_cut(plan, reservation_id=reservation, keep_from='500')
    assert inv.reservations() == [] and inv.reservations(('Kesildi',))[0]['id'] == reservation
    inv.reverse(result['operation'])
    assert inv.reservations()[0]['id'] == reservation and stock_state(inv) == reserved_state


def test_cut_without_reservation_cannot_take_reserved_bars(inv):
    inv.purchase('40x40x2', 'S235JR', '6000', 1)
    plan = optimize(project(('40x40x2', 'S235JR', '2000', 2)), stock_items=inv.stock_items())
    inv.reserve(plan, 'İE-1')
    with pytest.raises(InventoryError, match='kullanılabilir'):
        inv.confirm_cut(plan, allow_repeat=True)


def test_scrap_transfer_and_count_are_ledger_operations(inv):
    stocked(inv)
    inv.confirm_cut(optimize(project(('40x40x2', 'S235JR', '1000', 1)), stock_items=inv.stock_items()), keep_from='500')
    cut = inv.offcuts()[0]
    inv.transfer('offcut', cut.id, 'R-3')
    assert inv.offcuts()[0].location == 'R-3'
    scrap = inv.scrap_offcut(cut.id, 'paslı')
    assert inv.offcuts() == [] and inv.offcuts(statuses=(SCRAPPED,))[0].number == cut.number
    inv.reverse(scrap)
    assert inv.offcuts()[0].status == IN_STOCK
    bar = inv.bars()[0]
    assert inv.count({('bar', bar.id): bar.count}) is None                   # no difference, no operation
    operation = inv.count({('bar', bar.id): bar.count+2, ('offcut', cut.id): 0})
    assert [b.count for b in inv.bars() if b.id == bar.id] == [bar.count+2] and inv.offcuts() == []
    kinds = {m.kind for m in inv.ledger(operation=operation)}
    assert kinds == {'Sayım düzeltmesi'}
    with pytest.raises(InventoryError, match='negatif'): inv.count({('bar', bar.id): -1})


def test_summary_value_and_critical_stock(inv):
    profile = inv.ensure_profile('40x40x2', 'S235JR')
    inv.save_profile(profile.id, price='42,5', price_unit='kg', min_level='20', min_unit='m',
                     purchase_lengths='6000; 12000', supplier='Borusan')
    inv.purchase('40x40x2', 'S235JR', '6000', 3)
    row = inv.summary()[0]
    assert row['metres'] == 18 and row['kg'] == Decimal('2.306')*18
    assert row['value'] == row['kg']*Decimal('42.5') and row['state'] == 'Kritik'
    assert inv.critical()[0]['profile'].id == profile.id
    assert inv.profile(profile.id).purchase_lengths == ('6000', '12000')
    inv.purchase('40x40x2', 'S235JR', '6000', 1)
    assert inv.summary()[0]['state'] == 'Normal' and inv.critical() == []
    totals = inv.totals()
    assert totals['metres'] == 24 and totals['critical'] == 0
    with pytest.raises(InventoryError, match='listeden'): inv.save_profile(profile.id, kind='Yok')


def test_per_profile_minimum_offcut_overrides_the_default(inv):
    profile = inv.ensure_profile('40x40x2', 'S235JR')
    inv.save_profile(profile.id, min_offcut='3000')
    inv.purchase('40x40x2', 'S235JR', '6000', 1)
    result = inv.confirm_cut(optimize(project(('40x40x2', 'S235JR', '3500', 1)), stock_items=inv.stock_items()),
                             keep_from='500')
    assert result['added'] == [] and result['scrapped'] == 1


def test_writes_are_atomic(inv, monkeypatch):
    stocked(inv)
    before = stock_state(inv); rows = len(inv.ledger())
    plan = optimize(project(('40x40x2', 'S235JR', '1000', 3)), stock_items=inv.stock_items())
    import modules.profile_cutting.inventory.repository as repo
    calls = {'n': 0}
    original = repo.insert_offcut
    def failing(*args, **kwargs):
        calls['n'] += 1
        raise OSError('disk full')
    monkeypatch.setattr(repo, 'insert_offcut', failing)
    with pytest.raises(OSError):
        inv.confirm_cut(plan, keep_from='100')
    assert calls['n'] == 1 and stock_state(inv) == before and len(inv.ledger()) == rows


# ---- Phase 2: optimizer integration ----------------------------------------------------------------
import random
from modules.profile_cutting.storage import save as save_project, load as load_project


def test_several_purchase_lengths_buy_the_shortest_that_fits(inv):
    profile = inv.ensure_profile('40x40x2', 'S235JR')
    inv.save_profile(profile.id, purchase_lengths='6000, 12000, 6500')
    rows = (('40x40x2', 'S235JR', '2000', 1),)
    plan = optimize(project(*rows), purchase_lengths=inv.purchase_lengths())
    validate_plan(project(*rows), plan)
    assert [(b.source, b.stock_length) for b in plan.bars] == [('Satın alınacak', '6000')]
    rows = (('40x40x2', 'S235JR', '3900', 3),)                   # 3 × 3903 = 11709: one 12 m bar
    plan = optimize(project(*rows), purchase_lengths=inv.purchase_lengths())
    validate_plan(project(*rows), plan)
    assert [b.stock_length for b in plan.bars] == ['12000'] and not plan.optimal
    rows = (('40x40x2', 'S235JR', '6200', 1),)                    # longer than the project stock length
    plan = optimize(project(*rows), purchase_lengths=inv.purchase_lengths())
    assert [b.stock_length for b in plan.bars] == ['6500']


def test_random_stock_plans_never_overfill_never_overuse_and_keep_the_material_order(inv):
    rng = random.Random(7)
    for round_ in range(40):
        local = Inventory(':memory:', user='t', clock=clock)
        for _ in range(rng.randint(0, 3)):
            local.purchase('40x40x2', 'S235JR', rng.choice(['3000', '6000', '4500']), rng.randint(1, 3))
        for _ in range(rng.randint(0, 3)):
            local.confirm_cut(optimize(project(('40x40x2', 'S235JR', str(rng.randint(300, 5000)), 1), trim='5'),
                                       stock_items=local.stock_items()), keep_from='200', allow_repeat=True)
        rows = tuple(('40x40x2', 'S235JR', str(rng.randint(200, 5800)), rng.randint(1, 4)) for _ in range(rng.randint(1, 4)))
        items = local.stock_items()
        plan = optimize(project(*rows, trim='5', kerf='3'), stock_items=items,
                        purchase_lengths={('40X40X2', 'S235JR'): ['6000', '12000']})
        validate_plan(project(*rows, trim='5', kerf='3'), plan)             # kerf + trim never exceed a bar
        counts = {}
        for bar in plan.bars:
            used = sum(Decimal(c.consumption) for c in bar.cuts) + 10
            assert used <= Decimal(bar.stock_length or '6000')
            if bar.stock_id: counts[bar.stock_id] = counts.get(bar.stock_id, 0) + 1
        available = {s.id: s.count for s in items}
        assert all(counts[k] <= available[k] for k in counts)
        if any(not b.stock_id for b in plan.bars):
            # Buying while a fitting stock item stays unused would break "offcuts, then stock, then buy".
            free = {k: available[k]-counts.get(k, 0) for k in available}
            for bar in (b for b in plan.bars if not b.stock_id):
                used = sum(Decimal(c.consumption) for c in bar.cuts) + 10
                assert not any(free[s.id] > 0 and Decimal(s.length) >= used for s in items), round_
        local.close()


def test_plan_costs_split_stock_purchase_and_scrap(inv):
    profile = inv.ensure_profile('40x40x2', 'S235JR')
    inv.save_profile(profile.id, price='40', price_unit='kg', min_offcut='800')
    inv.purchase('40x40x2', 'S235JR', '6000', 1, unit_cost='600')
    rows = (('40x40x2', 'S235JR', '2000', 5),)
    plan = optimize(project(*rows), stock_items=inv.stock_items())
    costs = inv.plan_costs(plan, keep_from='500')
    assert costs['stock_value'] == Decimal('600')                       # the stock bar's own cost
    bought = [b for b in plan.bars if not b.stock_id]
    expected = sum(Decimal(b.stock_length)/1000*Decimal('2.306')*40 for b in bought)
    assert costs['purchase'] == expected and costs['purchase_m'] == sum(Decimal(b.stock_length) for b in bought)/1000
    assert costs['kerf_mm'] == 5*3 and costs['missing'] == []
    small = [Decimal(b.remaining) for b in plan.bars if 0 < Decimal(b.remaining) < 800]
    assert costs['scrap_mm'] == sum(small, Decimal(0))


def test_an_old_project_file_gives_the_same_plan(tmp_path):
    rows = (('40x40x2', 'S235JR', '1200', 4), ('40x40x2', 'S235JR', '800', 6), ('30x30x2', 'S235JR', '2500', 3))
    original = project(*rows)
    path = tmp_path/'eski.gokprofile'
    save_project(original, None, path)
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data['version'] == 1
    loaded, _ = load_project(path)
    first, second = optimize(original), optimize(loaded)
    shape = lambda plan: [(b.source, b.stock_length, [c.length for c in b.cuts], b.remaining) for b in plan.bars]
    assert shape(first) == shape(second) and first.optimal == second.optimal
