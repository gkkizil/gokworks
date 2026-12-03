"""T2: complementary miter ends are cut next to each other, the second turned over."""
from decimal import Decimal

import pytest

from modules.profile_cutting.miter import section_depth, saving, pair
from modules.profile_cutting.models import Demand, Project
from modules.profile_cutting.optimizer import optimize, validate_plan


def test_depth_is_known_only_for_square_and_round_sections():
    assert section_depth('40×40×2') == Decimal(40) and section_depth('Ø48,3×3') == Decimal('48.3')
    assert section_depth('60x40x3') is None and section_depth('IPE 100') is None
    assert saving(40, 45) == Decimal('40.00') and saving(40, 30) == Decimal('23.09')


def frame(profile='40×40×2', angle='45'):
    return Project([Demand('a', profile, 'S235JR', '800', 2, angle1=angle, angle2=angle),
                    Demand('b', profile, 'S235JR', '500', 2, angle1=angle, angle2=angle)], stock_length='6000', kerf='3')


def test_plan_pairs_miters_turns_pieces_and_keeps_the_saving():
    project = frame()
    plan = optimize(project)
    validate_plan(project, plan)
    [bar] = plan.bars
    turned = [c for c in bar.cuts if c.flip]
    assert len(turned) == 2 and all(c.saving == '40.00' and 'Çevir' in c.note for c in turned)
    # 4 pieces + 4 kerfs = 2612 mm, minus two shared 40 mm miters.
    assert Decimal(bar.remaining) == 6000 - 2612 + 80
    assert 'gönye eşleştirmesi' in plan.method
    for previous, cut in zip(bar.cuts, bar.cuts[1:]):
        if cut.flip:
            assert Decimal(cut.angle1) == Decimal(previous.angle2)


def test_without_depth_or_angles_nothing_is_paired():
    for project in (frame('60x40x3'), frame(angle='')):
        plan = optimize(project)
        assert not any(c.flip for b in plan.bars for c in b.cuts) and 'gönye' not in plan.method


def test_a_tampered_saving_is_rejected():
    project = frame(); plan = optimize(project)
    cut = next(c for c in plan.bars[0].cuts if c.flip)
    cut.saving = '41.00'
    with pytest.raises(ValueError, match='Gönye'):
        validate_plan(project, plan)


def test_pair_leaves_unmatched_pieces_in_order():
    from modules.profile_cutting.optimizer import Cut
    cuts = [Cut('a', '40×40×2', '800', '0', '803', '45', '30'), Cut('b', '40×40×2', '500', '0', '503', '0', '0')]
    ordered, total = pair(cuts)
    assert ordered == cuts and total == 0
