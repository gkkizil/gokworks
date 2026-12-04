"""The exporter still accepts sets and spares; the page no longer offers them."""
import csv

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


def test_page_has_no_sets_or_spares_and_exports_the_assembly_count(page, tmp_path):
    """Takım/yedek is only a Nesting setting; DXF/DWG writes the assembly count."""
    p, w, files = page
    install(p, files)
    model = p.results.model
    assert model.columnCount() == 8 and model.headerData(5, Qt.Horizontal) == 'Adet'
    assert not any(key.startswith('order_') for key in p.form.fields)
    assert 'order' not in p.export_arguments()
    path = tmp_path/'sheets.csv'; p.results.save_csv(path)
    with path.open(encoding='utf-8-sig') as stream:
        rows = list(csv.DictReader(stream, delimiter=';'))
    assert rows[0]['Montaj adedi'] == '3' and 'Toplam adet' not in rows[0]
