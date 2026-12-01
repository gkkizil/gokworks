"""Version identity and cross-installed library selection, without a CAD server."""

from types import SimpleNamespace, ModuleType
import sys

import pytest

from solidworks.compatibility import release, TARGET_YEARS
from modules.cad_converter import api


@pytest.mark.parametrize('adapter', ['legacy', 'parameters'])
def test_old_api_calculation_table_stops_before_any_setter(adapter):
    from modules.k_factor import apply, sheetmetal_parameters
    class OldAllowance:
        Type = 5
        @property
        def BendCalculationTableFile(self):
            raise AttributeError('Not in the 2022-2025 FCS type library')
        def __setattr__(self, key, value):
            pytest.fail('Compatibility discovery must not write CAD')
    reader = apply._read if adapter == 'legacy' else sheetmetal_parameters._get
    with pytest.raises(RuntimeError, match='2025 SP3'):
        reader(OldAllowance(), 'BendCalculationTableFile')


def test_real_com_execution_failure_is_not_disguised_as_a_missing_feature():
    from solidworks.compatibility import explain_missing_capability
    error = RuntimeError('Server disconnected')
    error.hresult = -2147417848
    assert explain_missing_capability('BendCalculationTableFile', error) is None


@pytest.mark.parametrize('year', TARGET_YEARS)
def test_release_identity_for_every_target_year(year):
    value = release(f'{year-1992}.5.0')
    assert value.year == year and value.service_pack == 5
    assert str(year) in value.label


@pytest.mark.parametrize('value', ['', None, True, '2025', '33.bad.0', '33.5.0unexpected'])
def test_invalid_release_is_not_guessed(value):
    with pytest.raises(ValueError):
        release(value)


@pytest.mark.parametrize('year', TARGET_YEARS)
def test_registry_fallback_uses_only_the_running_years_constants(monkeypatch, year):
    major = year-1992
    calls = []
    com = ModuleType('pythoncom')
    def load(clsid, version, minor, locale):
        calls.append(version)
        return SimpleNamespace(GetLibAttr=lambda: (None,0,3,version,minor,0))
    com.LoadRegTypeLib = load
    select = ModuleType('win32com.client.selecttlb')
    select.EnumTlbs = lambda: [SimpleNamespace(desc=f'SOLIDWORKS {v+1992} Constant type library',
        clsid=f'library-{v}', major=f'{v:x}', minor='0', lcid=0) for v in range(30,35)]
    for key, value in [('pythoncom',com), ('win32com',ModuleType('win32com')),
                       ('win32com.client',ModuleType('win32com.client')), ('win32com.client.selecttlb',select)]:
        monkeypatch.setitem(sys.modules,key,value)
    monkeypatch.setattr(api,'enum_values',lambda library: {'swStepAP':75})
    app = SimpleNamespace(RevisionNumber=lambda: f'{major}.0.0')
    assert api.load_constants(app) == {'swStepAP':75}
    assert calls == [major]


def test_missing_running_year_does_not_silently_use_newest_registered_year(monkeypatch):
    com = ModuleType('pythoncom')
    select = ModuleType('win32com.client.selecttlb')
    select.EnumTlbs = lambda: [SimpleNamespace(desc='SOLIDWORKS 2026 Constant type library',
        clsid='other-version', major='22', minor='0', lcid=0)]
    for key,value in [('pythoncom',com),('win32com',ModuleType('win32com')),
                      ('win32com.client',ModuleType('win32com.client')),('win32com.client.selecttlb',select)]:
        monkeypatch.setitem(sys.modules,key,value)
    with pytest.raises(RuntimeError,match='2022'):
        api.load_constants(SimpleNamespace(RevisionNumber=lambda:'30.5.0'))
