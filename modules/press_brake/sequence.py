"""Bend sequence suggestion (K4): cheap screening, then the full solid check of the best three.

Screening never decides alone; it only ranks orders by things that are known
without solids (tool changes, re-orientations, bending an inner bend before the
flanges hanging on it). The three best orders are run through the same OCCT
motion check as "Hareketi kontrol et"; the first clear one is suggested. The
suggestion only reorders the steps; the user can change it afterwards. No Qt.
"""

from dataclasses import dataclass
from itertools import permutations

from modules.cad_converter.models import checkpoint

MAX_EXHAUSTIVE = 7        # 7! = 5040 orders are screened exhaustively
MAX_ORDERS = 5040
TOP = 3


@dataclass(frozen=True)
class Candidate:
    order: tuple            # bend ids
    score: float
    status: str = ''        # '' = not checked; clear / collision / unknown after the solid check
    collisions: int = 0


def _descendants(plan):
    children = {}
    for bend in plan.part.bends:
        children.setdefault(bend.parent, []).append(bend)
    def below(flange):
        found = []
        for bend in children.get(flange, ()):
            found.append(bend.id); found.extend(below(bend.child))
        return found
    return {bend.id: set(below(bend.child)) for bend in plan.part.bends}


def score(plan, order):
    """Lower is better: tool changes, re-orientations, inner bends bent before their outer flanges."""
    steps = {step.bend: step for step in plan.steps}
    return _score(steps, _descendants(plan), order)


def _score(steps, outer, order):
    value, done, previous = 0., set(), None
    for bend in order:
        step = steps[bend]
        if previous is not None:
            if (step.punch, step.die, step.channel) != (previous.punch, previous.die, previous.channel):
                value += 10
            if step.orientation != previous.orientation:
                value += 3
        # Bending a bend first lifts every flange beyond it: those should already be bent.
        value += 5*len(outer[bend]-done)
        done.add(bend); previous = step
    return value


def _single_moves(order):
    for index, bend in enumerate(order):
        remaining = order[:index] + order[index+1:]
        for target in range(len(order)):
            if target != index:
                yield remaining[:target] + (bend,) + remaining[target:]


def _local_candidates(plan, current, stop=None):
    steps = {step.bend: step for step in plan.steps}
    outer = _descendants(plan)
    checkpoint(stop)
    best = Candidate(current, _score(steps, outer, current))
    candidates = {current: best}
    while len(candidates) < MAX_ORDERS:
        next_best = best
        for order in _single_moves(best.order):
            if order in candidates:
                continue
            checkpoint(stop)
            candidate = Candidate(order, _score(steps, outer, order))
            candidates[order] = candidate
            if (candidate.score, candidate.order) < (next_best.score, next_best.order):
                next_best = candidate
            if len(candidates) == MAX_ORDERS:
                break
        if next_best.score >= best.score:
            break
        best = next_best
    return list(candidates.values())


def orders(plan):
    current = tuple(step.bend for step in plan.steps)
    if len(current) <= MAX_EXHAUSTIVE:
        return list(permutations(current))
    return [candidate.order for candidate in _local_candidates(plan, current)]


def screen(plan, stop=None):
    current = tuple(step.bend for step in plan.steps)
    if len(current) <= MAX_EXHAUSTIVE:
        ranked = []
        for order in permutations(current):
            checkpoint(stop)
            ranked.append(Candidate(order, score(plan, order)))
    else:
        ranked = _local_candidates(plan, current, stop)
    # Ties keep the user's current order first, then a stable text order.
    ranked.sort(key=lambda c: (c.score, c.order != current, c.order))
    return ranked


def reordered(plan, order):
    steps = {step.bend: step for step in plan.steps}
    return plan.changed(steps=tuple(steps[bend] for bend in order))


def suggest(plan, stop=None, progress=None, *, check=None):
    """(best Candidate, checked candidates). ``check(plan, stop)`` is the solid motion check."""
    if check is None:
        from .service import run
        check = lambda candidate_plan, halt: run(candidate_plan, halt)
    checked = []
    for index, candidate in enumerate(screen(plan, stop)[:TOP], 1):
        checkpoint(stop)
        if progress:
            progress(index, TOP)
        result = check(reordered(plan, candidate.order), stop)
        collisions = sum(step.status == 'collision' for step in result.steps)
        checked.append(Candidate(candidate.order, candidate.score, result.status, collisions))
        if result.status == 'clear':
            break
    rank = {'clear': 0, 'unknown': 1, 'collision': 2}
    best = min(checked, key=lambda c: (rank.get(c.status, 3), c.collisions, c.score))
    return best, checked


def describe(best, checked):
    words = {'clear': 'kontrol edilen hareketlerde çarpışma yok', 'unknown': 'bazı adımlar kontrol edilemedi',
             'collision': f'{best.collisions} adımda çarpışma'}
    return (f'Önerilen sıra: {" → ".join(best.order)} · {words.get(best.status, best.status)} · '
            f'{len(checked)} aday tam katı kontrolünden geçti. Öneridir; sırayı elle değiştirebilirsiniz.')
