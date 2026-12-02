"""Finite rectangular stock selection using a relaxation of the area constraint."""

from dataclasses import dataclass
from itertools import product
import math

from .validation import EPS


@dataclass(frozen=True)
class StockPlan:
    count: int
    area: float
    copies: tuple[int, ...]
    largest_first: tuple[int, ...]


def _relaxed_area_demand(options, parts, quantity):
    try:
        net = math.fsum(part.area * part.quantity for part in parts)
    except OverflowError:
        return None
    if not math.isfinite(net):
        return None
    # The verifier allows tiny intersections when the required distance is
    # itself within EPS. Subtract an upper bound on those intersections.
    overlap = quantity * (quantity - 1) / 2 * EPS if max(options.gap, options.kerf) <= EPS else 0.
    return net - overlap - max(EPS, net * 1e-12)


def _rectangular_capacity(options, sheet):
    edge = options.margin + options.kerf / 2 - EPS
    return max(0., sheet.width - 2 * edge) * max(0., sheet.height - 2 * edge)


def single_sheet_area_shortage(options, parts, sheet):
    """Prove that the parts cannot all fit, using an optimistic area bound."""
    demand = _relaxed_area_demand(options, parts, sum(part.quantity for part in parts))
    capacity = sheet.area if sheet.geometry is not None else _rectangular_capacity(options, sheet)
    return demand is not None and math.isfinite(capacity) and demand > capacity


def minimum_stock_plan(options, parts, stocks, checkpoint=lambda: None):
    """Return a count and area bound, with stock quantities in input order.

    Each entry in stocks groups sheets with identical dimensions. Exact geometry
    still decides whether the quantities in the bound can be used.
    """
    if len(stocks) < 2 or any(s.geometry is not None for group in stocks for s in group):
        return None
    quantity = sum(part.quantity for part in parts)
    demand = _relaxed_area_demand(options, parts, quantity)
    if demand is None or demand <= 0:
        return None

    capacities = []
    for group in stocks:
        checkpoint()
        sheet = group[0]
        usable = _rectangular_capacity(options, sheet)
        if not math.isfinite(usable):
            return None
        available = min(quantity, sum(s.stock for s in group))
        capacities.append((available, sheet.area, usable))

    # The fewest sheets that can cover the area always take the largest usable
    # areas first. Within that sheet count, minimize gross stock area.
    capacity = 0.
    count = 0
    largest_first = [0] * len(stocks)
    for index, (available, _, usable) in sorted(enumerate(capacities), key=lambda row: row[1][2], reverse=True):
        if usable <= 0:
            break
        remaining = demand - capacity
        take = available if available * usable < remaining else min(available, math.ceil(remaining / usable))
        largest_first[index] = take
        capacity += take * usable
        count += take
        if capacity >= demand:
            break
    if capacity < demand:
        return None
    largest_first = tuple(largest_first)

    # Derive the largest dimension of the enumeration from the fixed total.
    # A large stock library still receives the normal unrestricted search.
    fixed = max(range(len(stocks)), key=lambda i: capacities[i][0])
    indices = [i for i in range(len(stocks)) if i != fixed]
    ranges = [range(min(capacities[i][0], count) + 1) for i in indices]
    if math.prod(len(r) for r in ranges) > 20_000:
        return None
    best = None
    best_usable = 0.
    for step, copies in enumerate(product(*ranges)):
        if step % 128 == 0:
            checkpoint()
        balance = count - sum(copies)
        if not 0 <= balance <= capacities[fixed][0]:
            continue
        selected = [(fixed, balance), *zip(indices, copies)]
        usable = math.fsum(capacities[i][2] * n for i, n in selected)
        if usable < demand:
            continue
        gross = math.fsum(capacities[i][1] * n for i, n in selected)
        if best is not None and (gross, -usable) >= (best.area, -best_usable):
            continue
        amounts = [0] * len(stocks)
        for i, n in selected:
            amounts[i] = n
        best = StockPlan(count, gross, tuple(amounts), largest_first)
        best_usable = usable
    return best
