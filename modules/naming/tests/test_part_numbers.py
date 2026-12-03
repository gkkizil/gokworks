"""B2: BOM-position part numbers and the "Parça No" property on the new files (COM doubles)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules.naming.exporter import Document, Snapshot, Rules, Entry, plan_names, path_key
from modules.naming.part_numbers import numbers, stamp, validate_template, DEFAULT_TEMPLATE, PROPERTY

ROOT = r'C:\iş\Ana.SLDASM'


def snapshot():
    def doc(path, *deps):
        return Document(path, tuple(deps), (0, 0))
    docs = (doc(ROOT, r'C:\iş\Şase.SLDASM', r'C:\iş\Kapak.SLDPRT', r'C:\SOLIDWORKS Data\Toolbox\M8.SLDPRT'),
            doc(r'C:\iş\Şase.SLDASM', r'C:\iş\Profil.SLDPRT', r'C:\iş\Ayak.SLDPRT', r'C:\iş\Kapak.SLDPRT'),
            doc(r'C:\iş\Kapak.SLDPRT'), doc(r'C:\iş\Profil.SLDPRT'), doc(r'C:\iş\Ayak.SLDPRT'),
            doc(r'C:\SOLIDWORKS Data\Toolbox\M8.SLDPRT'), doc(r'C:\iş\Kapak.SLDDRW', r'C:\iş\Kapak.SLDPRT'))
    return Snapshot(ROOT, docs)


def test_numbers_follow_assembly_position_and_skip_purchased_parts():
    found = numbers(snapshot(), DEFAULT_TEMPLATE, 'P26')
    # Top assembly 0: sub-assembly Şase first, then Kapak; the Toolbox bolt is skipped.
    assert found[path_key(r'C:\iş\Şase.SLDASM')] == 'P26-00-001'
    assert found[path_key(r'C:\iş\Kapak.SLDPRT')] == 'P26-00-002'            # first position wins
    assert found[path_key(r'C:\iş\Ayak.SLDPRT')] == 'P26-01-001'
    assert found[path_key(r'C:\iş\Profil.SLDPRT')] == 'P26-01-002'
    assert path_key(r'C:\SOLIDWORKS Data\Toolbox\M8.SLDPRT') not in found and path_key(ROOT) not in found


def test_template_is_validated():
    for bad in ('{proje}-{x}', '{montaj}', '{sira', ''):
        with pytest.raises(ValueError):
            validate_template(bad)
    assert validate_template('{sira:04}') == '{sira:04}'


def test_plan_names_uses_the_numbers_and_pairs_the_drawing(tmp_path):
    entries = plan_names(snapshot(), tmp_path/'paket', Rules(template=DEFAULT_TEMPLATE, project='P26'))
    names = {Path(e.source).name: Path(e.destination).name for e in entries}
    assert names['Kapak.SLDPRT'] == 'P26-00-002.SLDPRT' and names['Kapak.SLDDRW'] == 'P26-00-002.SLDDRW'
    assert names['M8.SLDPRT'] == 'M8.SLDPRT' and names['Ana.SLDASM'] == 'Ana.SLDASM'


class Model:
    def __init__(self):
        self.properties = {}
        self.Extension = SimpleNamespace(CustomPropertyManager=lambda scope: SimpleNamespace(
            Add3=lambda name, kind, value, option: self.properties.__setitem__(name, (kind, value, option))))

    def Save3(self, options, errors, warnings):
        return (True, 0, 0)


class App:
    def __init__(self):
        self.models, self.closed = {}, []

    def OpenDoc6(self, path, kind, options, configuration, errors, warnings):
        assert options == 1 and kind in (1, 2)
        return self.models.setdefault(path, Model())

    def CloseDoc(self, title):
        self.closed.append(title)


def test_stamp_writes_only_new_model_files():
    app = App()
    entries = (Entry(r'C:\iş\Kapak.SLDPRT', r'D:\paket\P26-00-002.SLDPRT'),
               Entry(r'C:\iş\Kapak.SLDDRW', r'D:\paket\P26-00-002.SLDDRW'),
               Entry(r'C:\iş\Ayak.SLDPRT', r'D:\paket\Ayak.SLDPRT'))
    written, errors = stamp(app, entries, {path_key(r'C:\iş\Kapak.SLDPRT'): 'P26-00-002'})
    assert written == 1 and not errors
    assert list(app.models) == [r'D:\paket\P26-00-002.SLDPRT']                # never a source file
    assert app.models[r'D:\paket\P26-00-002.SLDPRT'].properties[PROPERTY] == (30, 'P26-00-002', 2)
    assert app.closed == ['P26-00-002.SLDPRT']
