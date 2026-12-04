"""K4: screened bend orders, solid check of the best three, a suggestion the user may change."""
from dataclasses import replace
from types import SimpleNamespace

from modules.press_brake.demo import load_demo
from modules.press_brake import sequence
from modules.press_brake.sequence import screen, score, suggest, describe, orders, TOP
from .test_workbench import window, finish  # noqa: F401


def fake_check(statuses):
    calls = []
    def check(plan, stop):
        order = tuple(step.bend for step in plan.steps)
        calls.append(order)
        status = statuses.get(order, 'collision')
        return SimpleNamespace(status=status, steps=[SimpleNamespace(status=status)])
    return check, calls


def test_screening_ranks_all_orders_and_prefers_fewer_tool_changes():
    plan = load_demo('box')
    ranked = screen(plan)
    assert len(ranked) == len(orders(plan)) == 24
    assert ranked[0].score <= ranked[-1].score
    # A different die on one bend makes every order that splits the same tools worse.
    steps = list(plan.steps); steps[1] = replace(steps[1], channel='V24')
    mixed = plan.changed(steps=tuple(steps))
    together = score(mixed, ('B01', 'B03', 'B04', 'B02'))
    split = score(mixed, ('B01', 'B02', 'B03', 'B04'))
    assert together < split


def test_nine_bends_rescreen_the_best_neighbours_until_tools_are_grouped(monkeypatch):
    current = tuple(f'B{i}' for i in range(9))
    bends = tuple(SimpleNamespace(id=bend, parent='base', child=f'F{i}')
                  for i, bend in enumerate(current))
    steps = tuple(SimpleNamespace(bend=bend, punch=f'P{i % 2}', die='D', channel='V16', orientation=0)
                  for i, bend in enumerate(current))
    plan = SimpleNamespace(steps=steps, part=SimpleNamespace(bends=bends))
    one_move = min(score(plan, order) for order in sequence._single_moves(current))
    ranked = screen(plan)
    assert ranked[0].score == 10 < one_move < score(plan, current) == 80
    assert len(ranked) == len({candidate.order for candidate in ranked}) <= sequence.MAX_ORDERS

    monkeypatch.setattr(sequence, 'MAX_ORDERS', 20)
    bounded = screen(plan)
    assert len(bounded) == 20
    assert current in {candidate.order for candidate in bounded}


def test_only_the_best_three_get_the_solid_check_and_the_first_clear_one_wins():
    plan = load_demo('box')
    ranked = screen(plan)
    check, calls = fake_check({ranked[1].order: 'clear'})
    best, checked = suggest(plan, check=check)
    assert calls == [ranked[0].order, ranked[1].order] and best.order == ranked[1].order and best.status == 'clear'
    check, calls = fake_check({})
    best, checked = suggest(plan, check=check)
    assert len(calls) == TOP and best.status == 'collision' and 'çarpışma' in describe(best, checked)


def test_page_applies_the_suggestion_and_keeps_manual_reordering(window, qtbot, monkeypatch):
    page = window.pages['press_brake']; page.load_demo('U'); finish(window, qtbot)
    order = [step.bend for step in page.plan.steps]
    monkeypatch.setattr('modules.press_brake.sequence.suggest',
                        lambda plan, stop, progress: (SimpleNamespace(order=tuple(reversed(order)), status='clear', collisions=0, score=0), []))
    page.suggest_button.click(); finish(window, qtbot)
    assert [step.bend for step in page.plan.steps] == list(reversed(order)) and 'Önerilen sıra' in page.status_text
    page.bends.setCurrentRow(0); page.reorder(1)
    assert [step.bend for step in page.plan.steps] == order
    finish(window, qtbot)                    # the step preview started by the reorder
