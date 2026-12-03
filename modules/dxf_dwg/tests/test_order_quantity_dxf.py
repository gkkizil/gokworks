"""S1: sets and spares multiply the DXF/DWG file-name count; the table keeps both counts."""
import csv
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from modules.dxf_dwg.inventory import plan_destinations
from shared.order_quantity import OrderQuantity
from .test_preview_ui import page  # noqa: F401
from .test_sheet_inventory_ui import install


def item(tmp_path, quantity=12):
    return dict(sheet_id='a'*40, source=str(tmp_path/'BRAKET.SLDPRT'), configuration='Default',
                body_name='B', body_index=1, body_count=1, sheet_count=1, thickness_mm=1.5,
                quantity=quantity, material='S235JR', code='BRAKET')


def test_file_name_carries_the_production_count(tmp_path):
    row = item(tmp_path)
    plain = plan_destinations([row], tmp_path, tmp_path/'out', ('dxf',))[row['sheet_id']]
    ordered = plan_destinations([row], tmp_path, tmp_path/'out', ('dxf', 'dwg'),
                                order=OrderQuantity(2, 15, 3))[row['sheet_id']]
    assert [p.name for p in plain] == ['BRAKET - 1.5 mm - 12 adet.dxf']
    # 12 · 2 · 1.15 = 27.6 → 28, +3 → 31; Nesting reads this count from the name.
    assert [p.name for p in ordered] == ['BRAKET - 1.5 mm - 31 adet.dxf', 'BRAKET - 1.5 mm - 31 adet.dwg']
    assert plan_destinations([row], tmp_path, tmp_path/'out', ('dxf',), order=OrderQuantity())[row['sheet_id']] == plain


def test_table_csv_and_export_arguments_use_sets_and_spares(page, tmp_path):
    p, w, files = page
    install(p, files)
    model = p.results.model
    assert model.headerData(5, Qt.Horizontal) == 'Montaj adedi' and model.headerData(8, Qt.Horizontal) == 'Toplam adet'
    assert model.data(model.index(0, 8)) == '3' and p.export_arguments()['order'] is None
    p.options_form.set_value('order_sets', '2'); p.options_form.set_value('order_spare_percent', '10')
    p.options_form.set_value('order_spare_fixed', '1')
    # 3 · 2 · 1.1 = 6.6 → 7, +1 → 8; the assembly count column is unchanged.
    assert model.data(model.index(0, 5)) == 3 and model.data(model.index(0, 8)) == '8'
    assert p.export_arguments()['order'] == OrderQuantity(2, 10, 1)
    assert p.settings.get('dxf_dwg_order_sets') == '2'
    path = tmp_path/'sheets.csv'; p.results.save_csv(path)
    with path.open(encoding='utf-8-sig') as stream:
        rows = list(csv.DictReader(stream, delimiter=';'))
    assert rows[0]['Montaj adedi'] == '3' and rows[0]['Toplam adet'] == '8'


def test_invalid_sets_block_the_export_with_a_turkish_message(page, tmp_path):
    p, w, files = page
    install(p, files)
    p.output.setText(str(tmp_path/'out'))
    p.options_form.set_value('order_sets', '0')
    assert p.results.model.data(p.results.model.index(0, 8)) == '—'
    p.start_export()
    assert not w.jobs.busy and 'Takım adedi' in p.status_text
