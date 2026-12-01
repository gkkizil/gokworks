"""The offline matrix must reject incompatible APIs and untrusted references."""

from copy import deepcopy

import pytest

from tools.solidworks_compatibility.verify import YEARS, checked_bytes, compare


def surfaces():
    item = dict(interfaces={'IModelDoc2': dict(guid='model-guid', members={
        'GetTitle': dict(kind='method', returns='System.String', parameters=[])}),
        'ICustomBendAllowance': dict(guid='bend-guid', members={})}, constants={'swDocPART': 1})
    return {year: deepcopy(item) for year in YEARS}


@pytest.mark.parametrize('change', ['missing_method', 'signature', 'guid', 'enum'])
def test_matrix_rejects_a_break_in_any_intermediate_release(change):
    data = surfaces()
    middle = data[2024]
    if change == 'missing_method':
        middle['interfaces']['IModelDoc2']['members'].clear()
    elif change == 'signature':
        middle['interfaces']['IModelDoc2']['members']['GetTitle']['parameters'] = ['System.Int32']
    elif change == 'guid':
        middle['interfaces']['IModelDoc2']['guid'] = 'another-guid'
    else:
        middle['constants']['swDocPART'] = 7
    report = compare(data, {'GetTitle': {'modules/example.py'}}, {'swDocPART': {'modules/example.py'}}, {'model-guid'})
    assert report['errors']


def test_new_optional_api_is_allowed_only_in_the_reviewed_adapter():
    data = surfaces()
    data[2026]['interfaces']['ICustomBendAllowance']['members']['BendCalculationTableFile'] = {'kind': 'property'}
    report = compare(data, {'BendCalculationTableFile': {'modules/k_factor/apply.py'}}, {}, set())
    assert not report['errors'] and report['members'][0]['guarded']
    report = compare(data, {'BendCalculationTableFile': {'modules/new_unguarded.py'}}, {}, set())
    assert report['errors']


def test_modified_reference_bytes_are_rejected_before_loading():
    with pytest.raises(ValueError, match='SHA256'):
        checked_bytes(b'untrusted replacement', '0'*64)
