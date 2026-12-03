"""B1: custom properties, material and production type with evidence (COM doubles; live check needed)."""
from pathlib import Path
from types import SimpleNamespace

from openpyxl import load_workbook
import pytest

from modules.bom import exporter as bom
from modules.bom.attributes import (read, parse_names, SHEET, PROFILE, PURCHASED, MACHINED, UNKNOWN)
from shared.order_quantity import OrderQuantity
from support.solidworks import FakeAssembly, FakeApp, FakeComponent


class Manager:
    def __init__(self, values):
        self.values = values

    def Get6(self, name, cached, raw, resolved, was_resolved, linked):
        assert cached is False
        if name not in self.values:
            return (0, '', '', False, False)
        return (2, '$PRP:"x"', self.values[name], True, False)


class Model:
    def __init__(self, material='S235JR', file_props=None, config_props=None, sheet=False, weldment=False, toolbox=0):
        self.material, self.sheet, self.weldment = material, sheet, weldment
        managers = {'': Manager(file_props or {}), 'Default': Manager(config_props or {})}
        self.Extension = SimpleNamespace(CustomPropertyManager=lambda scope: managers[scope], ToolboxPartType=toolbox)

    def GetMaterialPropertyName2(self, configuration, database):
        assert configuration == 'Default'
        return (self.material, 'SOLIDWORKS Materials')

    def GetBodies2(self, kind, visible_only):
        return [SimpleNamespace(IsSheetMetal=lambda: self.sheet)]

    def IsWeldment(self):
        return self.weldment


def component(name, model):
    item = FakeComponent(rf'C:\İmalat\{name}.SLDPRT')
    item.Name2, item.model, item.ExcludeFromBOM = name+'-1', model, False
    return item


def test_types_come_with_their_evidence():
    assert read(component('a', Model(sheet=True)), 'Default').kind == SHEET
    assert read(component('b', Model(weldment=True)), 'Default').kind == PROFILE
    toolbox = read(component('c', Model(toolbox=2)), 'Default')
    assert toolbox.kind == PURCHASED and 'Toolbox' in toolbox.evidence
    bought = read(component('d', Model(file_props={'Tedarik': 'Satınalma'})), 'Default')
    assert bought.kind == PURCHASED and 'Tedarik = Satınalma' in bought.evidence
    plain = read(component('e', Model()), 'Default')
    assert plain.kind == MACHINED and 'varsayıldı' in plain.evidence
    missing = component('f', None); missing.model = None
    assert read(missing, 'Default').kind == UNKNOWN and 'lightweight' in read(missing, 'Default').note


def test_configuration_property_wins_then_file_property_and_material():
    found = read(component('a', Model(material='AISI 304', file_props={'Tedarikçi': 'Dosya', 'Kod': 'K-1'},
                                      config_props={'Tedarikçi': 'Konfig'})), 'Default', ('Tedarikçi', 'Kod', 'Yok'))
    assert found.material == 'AISI 304'
    assert found.properties == (('Tedarikçi', 'Konfig'), ('Kod', 'K-1'), ('Yok', ''))


def test_names_are_parsed_without_duplicates():
    assert parse_names(' Kod; Tedarikçi;kod ;; ') == ('Kod', 'Tedarikçi')
    with pytest.raises(ValueError):
        parse_names(';'.join(f'P{i}' for i in range(31)))


def test_collect_and_excel_have_columns_type_sheets_and_set_totals(tmp_path):
    parts = [component('Sac', Model(sheet=True, file_props={'Kod': 'S-1'})),
             component('Mil', Model(material='C45', file_props={'Kod': 'M-1'})),
             component('Cıvata', Model(toolbox=1))]
    assembly = FakeAssembly(r'C:\İmalat\Ana.SLDASM', [*parts, parts[0]])
    result = bom.collect(FakeApp(assembly), include_mass=False, read_attributes=True, property_names=('Kod',))
    by_name = {p.name: p for p in result.parts}
    assert by_name['Sac'].part_type == SHEET and by_name['Sac'].quantity == 2 and by_name['Mil'].material == 'C45'
    assert by_name['Cıvata'].part_type == PURCHASED and result.property_names == ('Kod',)
    path = tmp_path/'bom.xlsx'
    bom.export_excel(result, path, order=OrderQuantity(3, 0, 1))
    book = load_workbook(path, read_only=True)
    try:
        assert book.sheetnames == ['Parça listesi', SHEET, PURCHASED.replace('/', '-'), MACHINED, 'Ürün ağacı']
        rows = list(book['Parça listesi'].iter_rows(values_only=True))
        header = list(rows[3])
        sac = next(r for r in rows[4:] if r[1] == 'Sac')
        assert sac[header.index('Toplam adet')] == 7                      # 2 · 3 + 1
        assert sac[header.index('Üretim türü')] == SHEET and sac[header.index('Kod')] == 'S-1'
        assert 'Sac metal' in sac[header.index('Tür kanıtı')]
        sheet_rows = list(book[SHEET].iter_rows(values_only=True))
        assert [r[1] for r in sheet_rows[4:]] == ['Sac']
    finally:
        book.close()


def test_default_reading_is_unchanged():
    assembly = FakeAssembly(r'C:\İmalat\Ana.SLDASM', [component('Mil', Model())])
    result = bom.collect(FakeApp(assembly), include_mass=False)
    assert result.parts[0].part_type == '' and result.property_names == ()


def test_page_passes_attribute_and_set_options_only_when_used(qtbot, tmp_path, monkeypatch):
    from gui_qt.app import MainWindow, create_application
    from modules.bom import ui
    create_application([]); w = MainWindow(tmp_path/'settings.json'); qtbot.addWidget(w); w.navigate('bom')
    page = w.pages['bom']; calls = []
    monkeypatch.setattr(ui, 'scan_worker', lambda sink, stop, **options: calls.append(options))
    page.form.set_value('read_attributes', True); page.form.set_value('property_names', 'Kod; Tedarikçi')
    page.scan(); qtbot.waitUntil(lambda: not w.jobs.busy)
    assert calls[-1]['read_attributes'] is True and calls[-1]['property_names'] == ('Kod', 'Tedarikçi')
    page.export_form.set_value('order_sets', '0'); page.result = object()
    page.export()
    assert 'Takım adedi' in page.status_text
    w.close()
