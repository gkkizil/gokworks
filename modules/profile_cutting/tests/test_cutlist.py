"""Workshop cut list export: every profile with length, quantity and angles (PDF / Excel)."""
import shutil
import subprocess
from decimal import Decimal

import pytest
from openpyxl import load_workbook
from PySide6.QtWidgets import QFileDialog

from modules.profile_cutting.cutlist import export_excel, export_pdf, from_project, from_scan
from modules.profile_cutting.models import Demand, Project, ScanResult, ScanRow
from .test_ui import page  # noqa: F401  (window fixture)


def scan_result():
    rows = [ScanRow(str(i), 'C:/m/PLATFORM.SLDPRT', 'Varsayılan', folder, profile, 'ST-37', length, count, a1, a2)
            for i, (folder, profile, length, count, a1, a2) in enumerate((
                ('60 x 40 x 5.0<55>', '60 x 40 x 5.0', '152.9', 4, '45', '0'),
                ('60 x 40 x 5.0<57>', '60 x 40 x 5.0', '152.9', 2, '45', '0'),      # same piece: merged
                ('60 x 40 x 5.0<52>', '60 x 40 x 5.0', '857.32', 2, '45', '45'),
                ('100 x 50 x 4.0<3>', '100 x 50 x 4.0', '255', 2, '30', ''),
                ('40 x 40 x 3.2<1>', '40 x 40 x 3.2', '861.76', 2, '', ''),
                ('60 x 40 x 5.0<9>', '60 x 40 x 5.0', '', 1, '', '')))]          # no length: listed apart
    rows.append(ScanRow('plate', 'C:/m/PLATFORM.SLDPRT', 'Varsayılan', 'Kesim Listesi Öğesi45', '', 'S235', '', 2,
                        excluded=True))
    return ScanResult('C:/m/PLATFORM.SLDPRT', 'Varsayılan', rows)


def test_cut_list_merges_identical_pieces_groups_by_section_and_sorts_longest_first():
    cut = from_scan(scan_result())
    assert [g.profile for g in cut.groups] == ['40 x 40 x 3.2', '60 x 40 x 5.0', '100 x 50 x 4.0']
    sixty = cut.groups[1]
    assert [(str(l.length), l.count, l.angle1, l.angle2) for l in sixty.lines] == [
        ('857.32', 2, '45', '45'), ('152.9', 6, '45', '0')]
    assert sixty.count == 8 and sixty.total == Decimal('857.32')*2 + Decimal('152.9')*6
    assert cut.count == 12 and cut.excluded == 1
    assert cut.missing and 'PLATFORM / 60 x 40 x 5.0<9>' == cut.missing[0][0]


def test_excel_groups_pieces_for_printing_and_keeps_numeric_values(tmp_path):
    path = tmp_path/'kesim.xlsx'
    export_excel(from_scan(scan_result()), path)
    book = load_workbook(path)
    assert book.sheetnames == ['Kesim listesi', 'Özet', 'Eksik bilgi']
    sheet = book['Kesim listesi']
    assert sheet['A1'].value == 'Profil kesim listesi'
    assert sheet['A2'].value == 'PLATFORM.SLDPRT · Varsayılan'
    rows = list(sheet.values)
    headers = [row for row in rows if row[0] == 'Poz']
    assert headers == [('Poz', 'Boy (mm)', 'Adet', 'Açı 1', 'Açı 2', 'Toplam (m)', 'Parça')] * 3
    assert [row[0] for row in rows if isinstance(row[0], str) and 'Malzeme' in row[0]] == [
        '40 x 40 x 3.2 · Malzeme ST-37 · 2 adet · 1,72 m',
        '60 x 40 x 5.0 · Malzeme ST-37 · 8 adet · 2,63 m',
        '100 x 50 x 4.0 · Malzeme ST-37 · 2 adet · 0,51 m',
    ]
    parts = [row for row in rows if isinstance(row[0], int)]
    assert [row[:5] for row in parts] == [
        (1, 861.76, 2, None, None), (2, 857.32, 2, 45, 45),
        (3, 152.9, 6, 45, 0), (4, 255, 2, 30, None),
    ]
    assert [row[5] for row in parts] == pytest.approx([1.72352, 1.71464, 0.9174, 0.51])
    assert parts[2][6] == '60 x 40 x 5.0<55>, 60 x 40 x 5.0<57>'
    assert sheet['E12'].number_format == '0"°"'
    assert sheet['B12'].number_format == '0.0'
    assert sheet['B12'].font.bold and sheet['A12'].fill.fgColor.rgb.endswith('F3F4F6')
    assert sheet['A6'].fill.fgColor.rgb.endswith('1F2937')
    assert sheet.print_title_rows == '$6:$6'
    assert sheet.page_setup.orientation == 'portrait'
    assert sheet.page_setup.paperSize == int(sheet.PAPERSIZE_A4)
    assert sheet.page_setup.fitToWidth == 1
    summary = list(book['Özet'].iter_rows(values_only=True))
    assert summary[2][:3] == ('60 x 40 x 5.0', 'ST-37', 8)
    assert summary[-1][2:] == pytest.approx((12, 4.86556))
    assert book['Eksik bilgi']['A2'].value == 'PLATFORM / 60 x 40 x 5.0<9>'


def test_excel_omits_empty_columns_for_a_manual_cut_list(tmp_path):
    path = tmp_path/'manuel.xlsx'
    project = Project([Demand('a', '40×40×2', 'S235JR', '1200', 4)])
    export_excel(from_project(project), path)
    sheet = load_workbook(path).active
    assert sheet.max_column == 4
    assert [row for row in sheet.values if isinstance(row[0], int)] == [(1, 1200, 4, 4.8)]
    assert ('Poz', 'Boy (mm)', 'Adet', 'Toplam (m)') in list(sheet.values)


def test_excel_wraps_long_part_names_without_interpreting_them_as_formulas(tmp_path):
    path = tmp_path/'parca.xlsx'
    label = '=Konsol ' + 'takviye profili ' * 8
    rows = [ScanRow('1', 'C:/m/PLATFORM.SLDPRT', '', label, '60 x 40', 'S235', '255', 2, '', '0')]
    export_excel(from_scan(ScanResult('C:/m/PLATFORM.SLDPRT', '', rows)), path)
    sheet = load_workbook(path).active
    assert sheet['D6'].value == 'Açı 1' and sheet['E6'].value == 'Açı 2'
    assert sheet['D7'].value is None and sheet['E7'].value == 0
    part = sheet['G7']
    assert part.value == label and part.data_type == 's' and part.alignment.wrap_text
    assert sheet.row_dimensions[part.row].height > sheet.sheet_format.defaultRowHeight


@pytest.mark.skipif(not shutil.which('pdftotext'), reason='pdftotext not installed')
def test_pdf_lists_each_profile_with_length_quantity_and_angles(qtbot, tmp_path):
    path = tmp_path/'kesim.pdf'
    export_pdf(from_scan(scan_result()), path)
    assert path.read_bytes().startswith(b'%PDF-')
    # Bytes + explicit UTF-8: on Windows the console code page cannot decode 'ç', '°'.
    output = subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(path), '-'], capture_output=True, check=True)
    text = output.stdout.decode('utf-8')
    for expected in ('Profil kesim listesi', '60 x 40 x 5.0', '857,32', '152,9', '45°', '30°', 'Eksik bilgi', '12 parça'):
        assert expected in text, expected


def test_parts_list_export_uses_the_entered_parts():
    project = Project([Demand('a', '40×40×2', 'S235JR', '1200', 4, angle1='45'), Demand('b', '40×40×2', 'S235JR', '1200', 2, angle1='45')])
    cut = from_project(project)
    assert len(cut.groups) == 1 and cut.groups[0].lines[0].count == 6


def test_solidworks_tab_buttons_save_the_scanned_cut_list(page, qtbot, tmp_path, monkeypatch):  # noqa: F811
    p, w = page
    p.handle_events([('weldment_scan', scan_result())])
    assert p.scan_pdf_button.isEnabled() and p.scan_excel_button.isEnabled()
    assert p.scan_proxy.rowCount() == 6                                 # profiles shown; the plate is filtered
    target = tmp_path/'liste'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **k: (str(target), ''))
    p.scan_excel_button.click(); qtbot.waitUntil(lambda: not w.jobs.busy, timeout=10000)
    assert (tmp_path/'liste.xlsx').is_file() and 'Kesim listesi kaydedildi' in p.status_text
    sheet = load_workbook(tmp_path/'liste.xlsx').active
    assert [row[0] for row in sheet.values].count('Poz') == 3
    p.scan_pdf_button.click(); qtbot.waitUntil(lambda: not w.jobs.busy, timeout=10000)
    assert (tmp_path/'liste.pdf').read_bytes().startswith(b'%PDF-')
