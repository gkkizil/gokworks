"""Stock on hand: offcuts first, then stock bars, then bars to buy; cutting updates the stock."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from modules.profile_cutting.models import Demand, Project
from modules.profile_cutting.optimizer import BUY, optimize, validate_plan
from modules.profile_cutting.stock import FULL, OFFCUT, Stock, apply_plan, load, match_key
from .test_ui import page  # noqa: F401


def project(*rows, stock='6000'):
    return Project([Demand(f'd{i}', p, m, l, c) for i, (p, m, l, c) in enumerate(rows)], stock, '3', '0')


def test_match_ignores_spacing_case_and_x_spelling():
    assert match_key('40 x 40 x 2', 's235jr') == match_key('40X40X2', 'S235JR') == match_key('40×40×2', 'S235JR')


def test_offcut_is_used_first_then_stock_then_bars_to_buy():
    plan = optimize(project(('40x40x2', 'S235JR', '1000', 7)),
                    stock_items=[Stock('bar', '40 x 40 x 2', 'S235JR', '3000', 1, FULL),
                                 Stock('cut', '40x40x2', 'S235JR', '1100', 1, OFFCUT)])
    validate_plan(project(('40x40x2', 'S235JR', '1000', 7)), plan)
    origins = [(b.source, b.stock_length, len(b.cuts)) for b in plan.bars]
    # 1003 mm each: the 3000 bar takes 2 (it opens first; the 1100 offcut is too short for 2 but holds 1).
    assert sorted(origins) == sorted([('Stok', '3000', 2), (OFFCUT, '1100', 1), (BUY, '6000', 4)])
    assert sum(len(b.cuts) for b in plan.bars) == 7


def test_without_matching_stock_the_proven_minimum_path_is_unchanged():
    rows = (('40x40x2', 'S235JR', '1000', 6),)
    plain = optimize(project(*rows))
    other = optimize(project(*rows), stock_items=[Stock('x', '50x50x3', 'S235JR', '6000', 5)])
    assert len(plain.bars) == len(other.bars) == 2 and plain.optimal and other.optimal
    assert all(b.source == BUY for b in other.bars)


def test_cutting_removes_used_bars_and_keeps_long_leftovers():
    items = [Stock('bar', '40x40x2', 'S235JR', '3000', 2, FULL)]
    plan = optimize(project(('40x40x2', 'S235JR', '1000', 2)), stock_items=items)
    used, added = apply_plan(items, plan, keep_from='500')
    assert used == 1 and added == 1
    assert [(i.kind, i.length, i.count) for i in items] == [(FULL, '3000', 1), (OFFCUT, '994', 1)]


class Settings(dict):
    def set(self, key, value): self[key] = value


def test_deduct_records_a_movement_that_undo_restores():
    from modules.profile_cutting.stock import deduct, load_log, undo_last, already_deducted, changed_since
    settings = Settings()
    items = [Stock('bar', '40x40x2', 'S235JR', '3000', 2, FULL)]
    plan = optimize(project(('40x40x2', 'S235JR', '1000', 2)), stock_items=items)
    assert already_deducted(settings, plan) is None
    entry = deduct(settings, items, plan, keep_from='500', project='Şase.SLDASM')
    assert entry['used'] == 1 and entry['added'] == 1 and entry['bought'] == 0 and entry['project'] == 'Şase.SLDASM'
    assert '40x40x2 S235JR: 1 çubuk, 1 artık' in entry['detail']
    assert [(i.kind, i.count) for i in load(settings)] == [(FULL, 1), (OFFCUT, 1)]
    assert already_deducted(settings, plan)['id'] == entry['id'] and not changed_since(entry, items)
    items[0].count = 9
    assert changed_since(entry, items)
    restored, undone = undo_last(settings)
    assert undone['id'] == entry['id'] and not load_log(settings)
    assert [(i.kind, i.length, i.count) for i in restored] == [(FULL, '3000', 2)] == [(i.kind, i.length, i.count) for i in load(settings)]
    assert undo_last(settings) is None


def test_bars_to_buy_are_counted_and_their_leftovers_return_to_stock():
    from modules.profile_cutting.stock import deduct
    settings, items = Settings(), []
    plan = optimize(project(('40x40x2', 'S235JR', '2000', 2)), stock_items=items)
    entry = deduct(settings, items, plan, keep_from='500')
    assert entry['used'] == 0 and entry['bought'] == 1 and entry['added'] == 1
    assert [(i.kind, i.length) for i in items] == [(OFFCUT, '1994')]


