"""M1: cut and piercing prices by material and thickness, with a reported fallback."""
from dataclasses import replace
from decimal import Decimal
import json

import pytest
from shapely.geometry import box, Polygon

from modules.nesting.accounting import calculate, money
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Placement, Result, Sheet, uid, validate_price_table
from modules.nesting.price_table_ui import parse_rows
from modules.nesting.pdf_report import report_html
from modules.nesting.report import summary_rows
from modules.nesting.storage import save_project, load_project
from .test_nesting_gui import window  # noqa: F401


def ring(size, hole):
    outer = box(0, 0, size, size)
    return Polygon(outer.exterior.coords, [box(hole, hole, size-hole, size-hole).exterior.coords])


def project():
    """A 2 mm and a 10 mm part (each with one hole) on matching sheets, placed by hand."""
    p = new_project(); p.sheets = [Sheet(uid(), 'İnce', thickness=2, width=500, height=500, price_kg=40),
                                   Sheet(uid(), 'Kalın', thickness=10, width=500, height=500, price_kg=40)]
    thin = Part.create('İNCE', ring(100, 25), thickness=2, quantity=2)
    thick = Part.create('KALIN', ring(100, 25), thickness=10, quantity=1)
    p.parts = [thin, thick]
    p.operations = replace(p.operations, cut_price_m=5, piercing_price=1)
    placements = [Placement(thin.id, 1, p.sheets[0].id, 1, 50, 50, 0),
                  Placement(thin.id, 2, p.sheets[0].id, 1, 250, 50, 0),
                  Placement(thick.id, 1, p.sheets[1].id, 1, 50, 50, 0)]
    result = Result('x', placements, [], 'test', '1', 0, 0, '2026-12-03T00:00:00+00:00')
    return p, stamp(p, result)


def stamp(p, r):
    """Prices are part of the project digest; a repriced result is re-stamped as the page does."""
    return replace(r, digest=p.fingerprint())


def table(*rows):
    return validate_price_table([dict(material='S235JR', thickness=t, cut_price_m=c, piercing_price=d, speed_m_min=s)
                                 for t, c, d, s in rows])


# Each part: outer 400 mm + hole 200 mm = 0.6 m cut, 2 piercings.
def test_without_a_table_prices_are_unchanged():
    p, r = project()
    r = stamp(p, r); totals = calculate(p, r)
    assert totals['cut_cost'] == pytest.approx(float(money(1.8*5))) and totals['piercing_cost'] == 6
    assert totals['price_fallback'] == [] and totals['cut_minutes'] is None
    assert [row['source'] for row in totals['price_rows']] == ['tek fiyat']


def test_each_thickness_uses_its_own_row_and_speed_gives_plate_time():
    p, r = project()
    p.operations = replace(p.operations, price_table=table((2, 4, .5, 6), (10, 20, 3, 1.5)))
    r = stamp(p, r); totals = calculate(p, r)
    # 2 mm: 1.2 m · 4 = 4.80, 4 piercings · 0.5 = 2; 10 mm: 0.6 m · 20 = 12, 2 · 3 = 6.
    assert totals['cut_cost'] == pytest.approx(16.8) and totals['piercing_cost'] == pytest.approx(8)
    assert totals['price_fallback'] == []
    assert [s['cut_minutes'] for s in totals['sheets']] == pytest.approx([1.2/6, .6/1.5])
    assert totals['cut_minutes'] == pytest.approx(1.2/6+.6/1.5)
    # Per-instance shares add up to the totals exactly.
    assert sum(money(x['cut_cost']) for x in totals['parts']) == money(totals['cut_cost'])
    assert sum(money(x['piercing_cost']) for x in totals['parts']) == money(totals['piercing_cost'])


def test_piercing_time_uses_the_number_of_contours_and_keeps_costs(tmp_path):
    p, r = project()
    rows = table((2, 4, .5, 6), (10, 20, 3, 1.5))
    p.operations.price_table = rows
    baseline = calculate(p, stamp(p, r))
    p.operations.price_table = validate_price_table([
        dict(rows[0], piercing_seconds='1,5'), dict(rows[1], piercing_seconds=3),
    ])
    r = stamp(p, r)
    totals = calculate(p, r)
    # Thin: 12 s travel + 4 × 1.5 s. Thick: 24 s travel + 2 × 3 s.
    assert [sheet['cut_minutes'] for sheet in totals['sheets']] == pytest.approx([18/60, 30/60])
    assert totals['cut_minutes'] == pytest.approx(48/60)
    for key in ('cut_cost', 'piercing_cost', 'total'):
        assert totals[key] == baseline[key]
    assert 'İvmelenme ve boş hareket dahil değil' in dict(summary_rows(p, r, totals))['Süre tahmini']
    html = report_html(p, r, totals)
    assert 'Delme sn' in html and 'İvmelenme ve boş hareket dahil değil' in html
    output = save_project(p, tmp_path/'timed.goknest.json', r)
    assert json.loads(output.read_text(encoding='utf-8'))['version'] == 4
    restored, result = load_project(output)
    assert restored.fingerprint() == p.fingerprint()
    assert calculate(restored, result)['cut_minutes'] == totals['cut_minutes']


def test_missing_speed_keeps_plate_time_unknown_even_when_piercing_time_is_set():
    p, r = project()
    speed, no_speed = table((2, 4, .5, 6), (10, 20, 3, None))
    p.operations.price_table = validate_price_table([speed, dict(no_speed, piercing_seconds=2)])
    totals = calculate(p, stamp(p, r))
    assert totals['sheets'][0]['cut_minutes'] == pytest.approx(1.2/6)
    assert totals['sheets'][1]['cut_minutes'] is None and totals['cut_minutes'] is None


def test_thickness_without_a_row_falls_back_and_the_report_says_so():
    p, r = project()
    p.operations = replace(p.operations, price_table=table((2, 4, .5, None)))
    r = stamp(p, r); totals = calculate(p, r)
    assert totals['cut_cost'] == pytest.approx(4.8+3) and totals['piercing_cost'] == pytest.approx(2+2)
    assert totals['price_fallback'] == ['S235JR · 10 mm'] and totals['cut_minutes'] is None
    rows = dict((k, v) for k, v in summary_rows(p, r, totals))
    assert 'S235JR · 10 mm' in rows['Tek fiyata düşen parçalar'] and 'kesim hızı girilmedi' in rows['Süre tahmini']
    html = report_html(p, r, totals)
    assert 'Tek fiyata düşen parçalar' in html and 'Kalınlığa göre kesim fiyatları' in html


def test_table_validation_and_the_editor_parser():
    with pytest.raises(ValueError, match='iki kez'):
        table((2, 1, 1, None), (2.0, 3, 1, None))
    with pytest.raises(ValueError):
        table((0, 1, 1, None))
    rows = parse_rows([['S235JR', '1,5', '3,25', '0,4', ''], ['', '', '', '', ''], ['AISI 304', '2', '6', '1', '4']])
    assert rows == [dict(material='S235JR', thickness=1.5, cut_price_m=3.25, piercing_price=.4, speed_m_min=None),
                    dict(material='AISI 304', thickness=2., cut_price_m=6., piercing_price=1., speed_m_min=4.)]
    assert parse_rows([['S235JR', '2', '6', '1', '4', '1,25']])[0]['pierce_seconds'] == 1.25
    assert parse_rows([['S235JR', '2', '6', '1', '4', '0']])[0]['pierce_seconds'] == 0
    with pytest.raises(ValueError, match='Delme süresi'):
        parse_rows([['S235JR', '2', '6', '1', '4', '-1']])


def test_table_is_saved_as_version_two_and_old_hashes_stay(tmp_path):
    p, r = project(); before = p.fingerprint()
    save_project(p, tmp_path/'a.json')
    assert json.loads((tmp_path/'a.json').read_text(encoding='utf-8'))['version'] == 1
    p.operations = replace(p.operations, price_table=table((2, 4, .5, 6)))
    assert p.fingerprint() != before
    r = stamp(p, r); save_project(p, tmp_path/'b.json', r)
    data = json.loads((tmp_path/'b.json').read_text(encoding='utf-8'))
    assert data['version'] == 2 and data['project']['operations']['price_table'][0]['thickness'] == 2
    loaded, saved = load_project(tmp_path/'b.json')
    assert loaded.operations.price_table == p.operations.price_table
    assert calculate(loaded, saved)['cut_cost'] == calculate(p, r)['cut_cost']
    assert Decimal(str(calculate(loaded, saved)['total'])) == Decimal(str(calculate(p, r)['total']))


def test_page_dialog_stores_the_table_and_keeps_it_when_single_prices_change(window, monkeypatch):
    from modules.nesting.price_table_ui import PriceTableDialog
    p = window.pages['nesting']
    p.project.parts = [Part.create('A', box(0, 0, 50, 50), thickness=2)]; p.refresh()

    def accept(dialog):
        dialog.add_suggested()
        assert dialog.cell(0, 0) == 'S235JR' and dialog.cell(0, 1) == '2'
        dialog.table.item(0, 2).setText('4,5')
        dialog.table.item(0, 5).setText('1,5')
        dialog.submit()
        return dialog.result()
    monkeypatch.setattr(PriceTableDialog, 'exec', accept)
    p.edit_price_table()
    assert p.project.operations.price_table == [dict(table((2, 4.5, 0, None))[0], pierce_seconds=1.5)]
    assert '1 satır' in p.price_table_button.text()
    p.cost_form.set_value('cut_price_m', '7'); p.read_parameters()
    assert p.project.operations.cut_price_m == 7 and len(p.project.operations.price_table) == 1


# M2 · part unit price
def test_part_columns_add_up_to_the_project_to_the_kurus():
    p, r = project()
    p.operations = replace(p.operations, setup=100, fixed=33.33, profit_percent=17.5, vat_percent=20,
                           price_table=table((2, 4.37, .55, None)))
    r = stamp(p, r); totals = calculate(p, r)
    rows = totals['part_summary']
    assert [x['quantity'] for x in rows] == [2, 1]
    # Setup + fixed by quantity: 133.33 over 3 pieces.
    assert sum(money(x['setup_share']) for x in rows) == money(133.33)
    assert money(rows[0]['setup_share']) in (money(88.88), money(88.89))
    for key, project_key in (('allocation', 'material_cost'), ('cut_cost', 'cut_cost'), ('piercing_cost', 'piercing_cost'),
                             ('profit_share', 'profit'), ('vat_share', 'vat'), ('total', 'total')):
        assert sum(money(x[key]) for x in rows) == money(totals[project_key]), key
    for x in rows:
        assert money(x['total']) == money(x['subtotal'])+money(x['profit_share'])+money(x['vat_share'])
        assert money(x['unit_price']) == money(Decimal(str(x['total']))/x['quantity'])


def test_reports_carry_the_price_columns(tmp_path, qapp):   # the Excel sheet picture draws text with Qt
    from openpyxl import load_workbook
    from modules.nesting.report import export_excel
    p, r = project()
    [row] = table((2, 4, .5, 6))
    p.operations = replace(p.operations, setup=10, vat_percent=20,
                           price_table=[dict(row, piercing_seconds=1.5)])
    r = stamp(p, r)
    totals = calculate(p, r)
    html = report_html(p, r, totals)
    assert 'Birim fiyat TL' in html and 'Hazırlık ve sabit gider payı TL' in html
    path = export_excel(p, r, tmp_path/'rapor.xlsx')
    book = load_workbook(path, read_only=True)
    try:
        rows = list(book['Parça özeti'].iter_rows(values_only=True))
        [prices_header, *prices] = list(book['Kesim fiyatları'].iter_rows(values_only=True))
        assert prices[0][prices_header.index('Delme süresi sn')] == 1.5
        assert 'İvmelenme ve boş hareket dahil değil' in dict(book['Özet'].values)['Süre tahmini']
    finally:
        book.close()
    header = list(rows[0])
    assert 'Birim fiyat TL' in header and rows[-1][0] == 'TOPLAM'
    assert rows[-1][header.index('Toplam TL')] == pytest.approx(totals['total'])


def test_pierce_seconds_add_to_the_plate_time_and_the_report_says_so(tmp_path):
    """H3: each pierce (outer contour + hole) adds the row's seconds; the column is optional."""
    from modules.nesting.report import time_note
    p, r = project()
    rows = table((2, 4, .5, 6), (10, 20, 3, 1.5))
    rows[0]['pierce_seconds'] = 1.5; rows[1]['pierce_seconds'] = 6
    p.operations = replace(p.operations, price_table=validate_price_table(rows))
    r = stamp(p, r); totals = calculate(p, r)
    # 2 mm plate: 1.2 m / 6 + 4 pierces · 1.5 s; 10 mm plate: 0.6 m / 1.5 + 2 · 6 s.
    assert [s['cut_minutes'] for s in totals['sheets']] == pytest.approx([1.2/6+4*1.5/60, .6/1.5+2*6/60])
    assert 'delme sayısı × delme süresi' in time_note(totals)
    save_project(p, tmp_path/'a.json', r)
    loaded, _ = load_project(tmp_path/'a.json')
    assert loaded.operations.price_table[1]['pierce_seconds'] == 6
    assert parse_rows([['S235JR', '2', '4', '0,5', '6', '1,5'], ['S235JR', '3', '4', '0,5', '6', '']]) == [
        dict(material='S235JR', thickness=2., cut_price_m=4., piercing_price=.5, speed_m_min=6., pierce_seconds=1.5),
        dict(material='S235JR', thickness=3., cut_price_m=4., piercing_price=.5, speed_m_min=6.)]
    with pytest.raises(ValueError, match='600'):
        validate_price_table([dict(rows[0], pierce_seconds=601)])


def test_price_table_csv_round_trip_and_bad_header(tmp_path, qapp):
    """Y5: the table is shared between workshops as CSV; the dialog loads it before Uygula."""
    from modules.nesting.price_table_ui import PriceTableDialog, read_csv, write_csv
    cells = [['S235JR', '2', '4,5', '0,5', '6', '1,5'], ['AISI 304', '1', '7', '1', '', '']]
    path = write_csv(tmp_path/'fiyat.csv', cells)
    assert read_csv(path) == cells
    dialog = PriceTableDialog(None, [])
    dialog.import_csv(str(path)); dialog.submit()
    assert dialog.value == parse_rows(cells) and dialog.value[0]['pierce_seconds'] == 1.5
    dialog.export_csv(str(tmp_path/'geri.csv'))
    assert read_csv(tmp_path/'geri.csv') == cells
    (tmp_path/'kotu.csv').write_text('a;b;c\n1;2;3\n', encoding='utf-8')
    dialog.import_csv(str(tmp_path/'kotu.csv'))
    assert 'başlığı' in dialog.error.text()
    with pytest.raises(ValueError):
        write_csv(tmp_path/'x.csv', [['S235JR', '0', '1', '1', '', '']])         # invalid tables are not shared
    dialog.deleteLater()
