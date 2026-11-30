"""Connecting to a running SolidWorks whatever version registered the generic ProgID (no live COM)."""
import sys
import types

import pytest

from solidworks import connection

UNAVAILABLE = -2147221021          # MK_E_UNAVAILABLE: 'İşlem kullanılamıyor'


class Active:
    def QueryInterface(self, iid):
        return 'dispatch'


class ComError(Exception):
    pass


def fake_pythoncom(monkeypatch, available, rot=()):
    """pythoncom stand-in: GetActiveObject finds only the ProgIDs in ``available``; ``rot`` = [(display name, object)]."""
    module = types.SimpleNamespace(IID_IDispatch='IDispatch', com_error=ComError)

    def get_active(progid):
        if progid in available:
            return Active()
        raise ComError(UNAVAILABLE, 'İşlem kullanılamıyor', None, None)

    class Moniker:
        def __init__(self, name): self.name = name
        def GetDisplayName(self, context, other): return self.name

    class Table:
        def EnumRunning(self): return [Moniker(name) for name, _ in rot]
        def GetObject(self, moniker): return dict(rot)[moniker.name]

    module.GetActiveObject = get_active
    module.GetRunningObjectTable = lambda: Table()
    module.CreateBindCtx = lambda flags: object()
    monkeypatch.setitem(sys.modules, 'pythoncom', module)
    return module


def test_generic_progid_is_tried_first(monkeypatch):
    fake_pythoncom(monkeypatch, {'SldWorks.Application'})
    assert connection.connect_to_solidworks(raw=True) == 'dispatch'


def test_running_object_table_finds_any_solidworks_class(monkeypatch):
    clsid = '{11111111-2222-3333-4444-555555555555}'
    fake_pythoncom(monkeypatch, set(), rot=[('!{00000000-0000-0000-0000-000000000000}', None), ('!' + clsid, Active())])
    monkeypatch.setattr(connection, '_progid_of', lambda value: 'SldWorks.Application.31' if value == clsid else 'Other.App')
    assert connection.connect_to_solidworks(raw=True) == 'dispatch'


@pytest.mark.parametrize('pids, self_admin, other_admin, expected', [
    ([], False, None, 'SolidWorks çalışmıyor'),
    ([42], False, True, 'SolidWorks yönetici olarak, GOKWORKS normal'),
    ([42], True, False, 'GOKWORKS yönetici olarak, SolidWorks normal'),
    ([42], False, False, 'bağlantıyı kabul etmedi'),
])
def test_failure_says_why_in_turkish(monkeypatch, pids, self_admin, other_admin, expected):
    fake_pythoncom(monkeypatch, set())
    monkeypatch.setattr(connection, '_progid_of', lambda value: '')
    monkeypatch.setattr(connection, '_solidworks_pids', lambda: pids)
    monkeypatch.setattr(connection, '_is_elevated', lambda: self_admin)
    monkeypatch.setattr(connection, '_process_elevated', lambda pid: other_admin)
    with pytest.raises(RuntimeError, match=expected):
        connection.connect_to_solidworks(raw=True)


# ---- choosing one of several running sessions ------------------------------------------------
class Session:
    def __init__(self, name): self.name = name
    def QueryInterface(self, iid): return self.name


@pytest.fixture
def two_sessions(monkeypatch):
    rot = [('!{A5CBFA81-EEA3-43FE-8624-CEA25D868080}', Session('first')),
           ('SolidWorks_PID_100', Session('first')), ('SolidWorks_PID_200', Session('second'))]
    fake_pythoncom(monkeypatch, {'SldWorks.Application'}, rot=rot)
    monkeypatch.setattr(connection, '_solidworks_pids', lambda: [100, 200])
    yield
    connection.choose_session(None)


def test_chosen_session_is_used_instead_of_the_first_registered(two_sessions):
    connection.choose_session(200)
    assert connection.connect_to_solidworks(raw=True) == 'second'
    connection.choose_session(None)
    assert connection.connect_to_solidworks(raw=True) == 'dispatch'       # automatic: the generic ProgID


def test_closed_choice_with_others_still_open_is_an_error_not_a_silent_switch(two_sessions):
    connection.choose_session(300)
    with pytest.raises(RuntimeError, match='oturumu kapanmış'):
        connection.connect_to_solidworks(raw=True)


def test_closed_choice_with_one_session_left_falls_back_to_it(two_sessions, monkeypatch):
    monkeypatch.setattr(connection, '_solidworks_pids', lambda: [100])
    connection.choose_session(200)
    assert connection.connect_to_solidworks(raw=True) == 'dispatch'
    assert connection.chosen_session() is None


@pytest.mark.parametrize('title, document, version', [
    ('SOLIDWORKS Professional 2023 SP1.0 - [BDKF40-20A-EC190.SLDASM *]', 'BDKF40-20A-EC190.SLDASM', '2023'),
    ('SOLIDWORKS Premium 2025 SP5.0 - [Blok [Salt-okunur]]', 'Blok [Salt-okunur]', '2025'),
    ('SOLIDWORKS Premium 2025', '', '2025'),
])
def test_window_title_names_the_open_document(title, document, version):
    assert connection._describe(title) == dict(document=document, version=version)
