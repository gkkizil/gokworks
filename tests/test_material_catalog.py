"""One sheet material catalog (S3 basis, used by K2): names, aliases, density, Rm."""
from modules.weight.materials import MATERIALS
from shared.materials import GRADES, find, canonical, same_material


def test_en_names_are_main_and_old_names_are_aliases():
    assert canonical('304') == canonical('AISI 304') == '1.4301 (AISI 304)'
    assert canonical('DX51D') == 'DX51D+Z' and canonical('5754') == 'EN AW-5754'
    assert canonical('s235jr') == 'S235JR' and canonical('S235JR+AR') == 'S235JR'
    assert canonical('Özel karışım') == 'Özel karışım' and find(None) is None
    assert same_material('AISI 316', '1.4401') and not same_material('S235JR', 'S355JR')
    assert same_material('Özel A', 'özel a')


def test_records_are_complete_and_densities_follow_the_weight_tool():
    names = [name.casefold() for grade in GRADES for name in grade.names]
    assert len(names) == len(set(names))
    for grade in GRADES:
        assert 0 < grade.rm_min < grade.rm_max and grade.source and grade.density > 0
    weight_names = {'S235JR': 'S235JR', 'S355JR': 'S355JR', 'DX51D+Z': 'DX51D+Z', '1.4301 (AISI 304)': '304',
                    '1.4401 (AISI 316)': '316', 'EN AW-5754': '5754'}
    for name, key in weight_names.items():
        assert find(name).density == MATERIALS[key]
    assert '2660' in find('5754').note        # the differing Nesting value is recorded
