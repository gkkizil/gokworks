"""Identical bars of a plan grouped as cutting patterns ("Desen A × 14"), and bar source labels."""
from decimal import Decimal
from string import ascii_uppercase

from .widgets import bar_length, mm


def letters(index):
    name = ''
    index += 1
    while index:
        index, rest = divmod(index-1, 26)
        name = ascii_uppercase[rest] + name
    return name


def patterns(plan):
    """[{'name', 'bars': [indices], 'length', 'source', 'cuts', 'remaining', 'profile'}] in plan order."""
    groups, order = {}, []
    for index, bar in enumerate(plan.bars):
        kind = 'buy' if not bar.stock_id else bar.source
        key = (bar.label_profile, bar.label_material, str(bar_length(plan, bar)), kind,
               tuple((c.length, c.allowance) for c in bar.cuts))
        if key not in groups:
            groups[key] = dict(name='', bars=[], length=bar_length(plan, bar), source=bar.source or 'Satın alınacak',
                               cuts=bar.cuts, remaining=Decimal(bar.remaining),
                               profile=f'{bar.label_profile} {bar.label_material}'.strip())
            order.append(key)
        groups[key]['bars'].append(index)
    result = [groups[k] for k in order]
    for i, entry in enumerate(result): entry['name'] = letters(i)
    return result


def source_resolver(inventory):
    """bar -> short label: 'ART-2026-00042 · R-3', 'Stok · A-1', 'Satın al'."""
    cache = {}
    def resolve(bar):
        stock_id = getattr(bar, 'stock_id', '')
        if not stock_id: return 'Satın al'
        if stock_id in cache: return cache[stock_id]
        kind, _, ref = stock_id.partition(':')
        text = 'Stok'
        if inventory is not None and ref.isdigit():
            from .inventory import repository as repo
            if kind == 'offcut':
                item = repo.offcut(inventory.db, int(ref))
                text = item.number + (f' · {item.location}' if item and item.location else '') if item else 'Artık'
            elif kind == 'bar':
                item = repo.bar(inventory.db, int(ref))
                text = 'Stok' + (f' · {item.location}' if item and item.location else '')
        elif getattr(bar, 'source', '') == 'Artık':
            text = 'Artık'
        cache[stock_id] = text
        return text
    return resolve


def describe(entry):
    return ' + '.join(f'{mm(c.length)}' for c in entry['cuts'])
