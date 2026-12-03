"""Fixed-length, independent stock pools; exact Decimal conservation checks."""

from dataclasses import dataclass, field
from bisect import bisect_left, insort
from decimal import Decimal, ROUND_CEILING
import time

from .models import number, checkpoint


@dataclass
class Cut:
    demand_id: str
    label: str
    length: str
    allowance: str
    consumption: str
    angle1: str = ''
    angle2: str = ''
    note: str = ''
    flip: bool = False          # T2: turned over to share the previous piece's miter cut
    saving: str = ''            # mm saved by that shared cut ('' = none)


@dataclass
class Bar:
    group: tuple
    cuts: list[Cut] = field(default_factory=list)
    remaining: str = ''
    stock_length: str = ''      # this bar's length; '' = the plan's purchase length
    stock_id: str = ''          # the stock entry it came from; '' = a bar to buy
    source: str = ''            # 'Artık' / 'Stok' / 'Satın alınacak'
    label_profile: str = ''
    label_material: str = ''

    @property
    def length(self):
        return self.stock_length


@dataclass
class Plan:
    bars: list[Bar]
    optimal: bool
    stock_length: str
    kerf: str
    trim: str
    method: str


BUY, STOCK = 'Satın alınacak', 'Stok'


def _with_stock(group, pieces, items, stock, kerf, trim, stop, buy_lengths=None):
    """Best-fit decreasing over bars of different lengths: offcuts, then stock, then bars to buy.

    A new bar is opened only when no open bar fits the piece; it is the shortest
    available bar that fits (offcuts before full stock bars), else a bar to buy at
    the longest purchase length. A local search then empties bars whose pieces fit
    into the others and moves every bar to the shortest free stock or purchase
    length that still holds it. The result is never checked for a proven minimum.
    """
    from .stock import OFFCUT
    buy_lengths = sorted({number(x) for x in (buy_lengths or ())} | {stock})
    longest_buy = buy_lengths[-1]
    available = []                      # [length, kind order, item, remaining count]
    for item in items:
        available.append([number(item.length), 0 if item.kind == OFFCUT else 1, item, item.count])
    available.sort(key=lambda entry: (entry[1], entry[0]))
    bins = []                           # [space, capacity, entry or None, contents]
    for size, row in pieces:
        checkpoint(stop)
        fitting = [b for b in bins if b[0] >= size]
        if fitting:
            target = min(fitting, key=lambda b: b[0])
        else:
            choice = None
            for entry in available:
                if entry[3] > 0 and entry[0]-2*trim >= size:
                    if choice is None or (entry[1], entry[0]) < (choice[1], choice[0]):
                        choice = entry
            if choice is not None:
                choice[3] -= 1
                target = [choice[0]-2*trim, choice[0], choice, []]
            else:
                if longest_buy-2*trim < size:
                    raise ValueError(f'{row.profile} / {row.length} mm: stoktaki çubuklara ve satın alma boyuna sığmıyor.')
                target = [longest_buy-2*trim, longest_buy, None, []]
            bins.append(target)
        target[0] -= size; target[3].append((size, row))
    _improve(bins, available, buy_lengths, trim, stop)
    bars = []
    for space, length, entry, contents in bins:
        first = contents[0][1]
        item = entry[2] if entry else None
        bars.append(Bar(group, [Cut(row.id, row.profile, row.length, row.allowance, str(size), row.angle1, row.angle2, row.note)
                                for size, row in contents], str(space), str(length), item.id if item else '',
                        (item.kind if item.kind != 'Tam boy' else STOCK) if item else BUY, first.profile, first.material))
    return bars


def _improve(bins, available, buy_lengths, trim, stop):
    """Local search on a best-fit result; every move keeps each bar within its own length."""
    def release(b):
        if b[2] is not None: b[2][3] += 1
    def rank(b):                 # offcut 0, stock 1, bought 2: pieces only move to equal or better material
        return b[2][1] if b[2] is not None else 2
    # 1. Empty a bar when all its pieces fit into the free space of the other bars.
    #    Bought bars first, then the emptiest ones: each success saves a bar.
    changed, rounds = True, 0
    while changed and rounds < 50:
        changed, rounds = False, rounds+1
        for victim in sorted(bins, key=lambda b: (-rank(b), -(b[0]/b[1]))):
            checkpoint(stop)
            others = [b for b in bins if b is not victim and rank(b) <= rank(victim)]
            spaces = {id(b): b[0] for b in others}
            moves = []
            for size, row in sorted(victim[3], key=lambda c: c[0], reverse=True):
                fitting = [b for b in others if spaces[id(b)] >= size]
                if not fitting: moves = None; break
                target = min(fitting, key=lambda b: spaces[id(b)])
                spaces[id(target)] -= size; moves.append((target, size, row))
            if moves is None: continue
            for target, size, row in moves:
                target[0] -= size; target[3].append((size, row))
            release(victim); bins.remove(victim); changed = True
            break
    # 2. Move each bar to the shortest length that still holds it: free offcuts and
    #    stock bars before purchase lengths, offcuts first. Longer material stays free.
    for b in sorted(bins, key=lambda b: b[1]-b[0]):
        checkpoint(stop)
        used = b[1]-2*trim-b[0]
        best = None
        for entry in available:
            if entry[3] > 0 and entry[0]-2*trim >= used:
                key = (entry[1], entry[0])
                if best is None or key < best[0]: best = (key, entry)
        current_key = (b[2][1], b[2][0]) if b[2] is not None else (2, b[1])
        if best is not None and best[0] < current_key:
            release(b); best[1][3] -= 1
            b[2], b[1] = best[1], best[1][0]
        elif b[2] is None:
            shortest = next(x for x in buy_lengths if x-2*trim >= used)
            b[1] = shortest
        b[0] = b[1]-2*trim-used


def optimize(project, *, seconds=2, stop=None, stock_items=(), purchase_lengths=None):
    """``purchase_lengths``: {(section, material) match key: [lengths]} bought besides the project stock length."""
    project.validate(require_current=True)
    if not project.demands: raise ValueError('Önce kesim listesine profil ekleyin.')
    if not 0 < float(seconds) <= 30: raise ValueError('Çözüm süresi 0–30 saniye arasında olmalı.')
    stock, kerf, trim = (number(project.stock_length), number(project.kerf), number(project.trim))
    capacity = stock - 2*trim
    groups = {}
    count = sum(project.total(d) for d in project.demands)
    if count > 20000: raise ValueError('Bir planda en fazla 20000 profil desteklenir.')
    from .stock import for_group, group_key
    def buys(group):
        extra = (purchase_lengths or {}).get(group_key(group), ())
        return sorted({number(x) for x in extra} | {stock})
    for row in project.demands:
        checkpoint(stop)
        need = number(row.length) + number(row.allowance) + kerf
        longest = max([number(i.length) for i in for_group(stock_items, row.group)] + buys(row.group)) - 2*trim
        if need > longest:
            raise ValueError(f'{row.profile} / {row.length} mm: ek boy ve kesim payıyla stok boyuna sığmıyor.')
        groups.setdefault(row.group, []).extend((need, row) for _ in range(project.total(row)))
    deadline = time.monotonic()+float(seconds)
    result, all_optimal = [], True
    used_stock = False
    for group, pieces in groups.items():
        checkpoint(stop)
        pieces.sort(key=lambda entry: entry[0], reverse=True)
        items = for_group(stock_items, group)
        if items or len(buys(group)) > 1:
            used_stock = used_stock or bool(items)
            result.extend(_with_stock(group, pieces, items, stock, kerf, trim, stop, buys(group)))
            all_optimal = False
            continue
        bins, free = [], []
        for size, row in pieces:
            checkpoint(stop)
            # Preserve best-fit and index tie-breaking without a Python scan of
            # every opened stock for every piece. Decimal ordering stays exact.
            position = bisect_left(free, (size, -1))
            if position == len(free):
                target, space = len(bins), capacity
                bins.append([])
            else:
                space, target = free.pop(position)
            bins[target].append((size, row))
            insort(free, (space-size, target))
        lower = int((sum((p[0] for p in pieces), Decimal(0))/capacity).to_integral_value(rounding=ROUND_CEILING))
        proven = len(bins) == lower
        if not proven and len(pieces) <= 22:
            def search(target, *, group_pieces=pieces):
                spaces, allocation = [capacity]*target, [[] for _ in range(target)]
                def place(index):
                    checkpoint(stop)
                    if time.monotonic() >= deadline: raise TimeoutError()
                    if index == len(group_pieces): return True
                    size, row = group_pieces[index]
                    tried = set()
                    for b in sorted(range(target), key=lambda i: spaces[i]):
                        if spaces[b] < size or spaces[b] in tried: continue
                        tried.add(spaces[b]); spaces[b] -= size; allocation[b].append((size,row))
                        if place(index+1): return True
                        spaces[b] += size; allocation[b].pop()
                    return False
                return allocation if place(0) else None
            try:
                for target in range(lower, len(bins)):
                    allocation = search(target)
                    if allocation is not None: bins = allocation; break
                proven = True  # Every smaller count was exhausted, or lower bound attained.
            except TimeoutError: proven = False
        all_optimal &= proven
        for contents in bins:
            used = sum((item[0] for item in contents), Decimal(0))
            first = contents[0][1]
            result.append(Bar(group, [Cut(row.id, row.profile, row.length, row.allowance, str(size), row.angle1, row.angle2, row.note)
                                     for size, row in contents], str(capacity-used), source=BUY,
                              label_profile=first.profile, label_material=first.material))
    from .miter import pair
    paired = 0
    for bar in result:
        bar.cuts, gained = pair(bar.cuts)
        if gained:
            bar.remaining = str(Decimal(bar.remaining)+gained); paired += 1
    plan = Plan(result, all_optimal, str(stock), str(kerf), str(trim),
                'Önce elinizdeki artık ve stok çubukları kullanıldı; minimum garanti edilmez' if used_stock else
                'Birden çok satın alma boyu; en kısa uygun boy seçildi, minimum garanti edilmez' if not all_optimal and purchase_lengths else
                'Stok adedi minimumu doğrulandı' if all_optimal else 'Best-fit + sınırlı tam arama; minimum garanti edilmez')
    if paired:
        plan.method += f' · {paired} çubukta gönye eşleştirmesi (çevrilen parçalar işaretli)'
    validate_plan(project, plan)
    return plan


def validate_plan(project, plan):
    """Reject omitted, extra, cross-material, altered-length or overfull cuts."""
    project.validate(require_current=True)
    rows = {row.id: row for row in project.demands}
    actual = {key: 0 for key in rows}
    stock, kerf, trim = (number(plan.stock_length), number(plan.kerf), number(plan.trim))
    if (stock, kerf, trim) != (number(project.stock_length), number(project.kerf), number(project.trim)):
        raise ValueError('Plan stok/kesim ayarları değişmiş; yeniden hesaplayın.')
    for bar in plan.bars:
        used = 2*trim
        length = number(bar.stock_length) if bar.stock_length else stock
        if not bar.cuts: raise ValueError('Boş stok planı geçersiz.')
        from .miter import check
        previous = None
        for cut in bar.cuts:
            row = rows.get(cut.demand_id)
            if row is None or row.group != bar.group:
                raise ValueError('Kesim planında kaynak veya malzeme grubu uyuşmuyor.')
            if number(cut.length) != number(row.length) or number(cut.allowance) != number(row.allowance):
                raise ValueError('Plan boyu değişmiş; yeniden hesaplayın.')
            need = number(row.length)+number(row.allowance)+kerf-check(previous, cut, row.profile)
            if number(cut.consumption) != need: raise ValueError('Plan kesim payı tutarsız.')
            previous = cut
            used += need; actual[row.id] += 1
        if used > length or number(bar.remaining) != length-used:
            raise ValueError('Stok sınırı veya kalan boy hesabı hatalı.')
    if actual != {key: project.total(row) for key, row in rows.items()}:
        raise ValueError('Plan miktarları kesim listesiyle eşleşmiyor.')
