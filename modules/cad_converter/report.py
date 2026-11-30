"""CSV/XLSX reports use the same rows and publish only complete files.

Only what the user acts on: source, configuration, format, outcome, explanation, output file,
size and duration. Internal SOLIDWORKS error/warning codes stay in the log, not the report.
"""

import csv
import os
from pathlib import Path
from uuid import uuid4

from shared.report_style import drop_empty, table

STATUS = {'success': 'Başarılı', 'partial': 'Kısmen tamamlandı', 'skipped': 'Atlandı', 'error': 'Hata'}
HEADERS = (
    ('Kaynak dosya', 'source'), ('Konfigürasyon', 'configuration'), ('Format', 'format'),
    ('STEP protokolü', 'protocol'), ('Durum', 'status'), ('Açıklama', 'detail'),
    ('Çıktı dosyası', 'output'), ('Boyut', 'size'), ('Süre (sn)', 'seconds'),
)


def csv_value(value):
    # File/configuration names are untrusted text, never spreadsheet formulas.
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'" + value
    return value


def size_text(value):
    try:
        size = float(value)
    except (TypeError, ValueError):
        return value or ''
    for unit in ('bayt', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            return f'{size:.0f} {unit}' if unit == 'bayt' else f'{size:.1f} {unit}'.replace('.', ',')
        size /= 1024


def values(row):
    out = []
    for _, key in HEADERS:
        value = row.get(key, '')
        if key == 'status': value = STATUS.get(value, value)
        elif key == 'size': value = size_text(value) if value not in (None, '') else ''
        elif key == 'seconds' and isinstance(value, (int, float)): value = round(float(value), 1)
        elif key == 'output' and value: value = Path(str(value)).name
        out.append(value)
    return out


def write_report(rows, path):
    path = Path(path)
    if path.suffix.casefold() not in ('.csv', '.xlsx'):
        raise ValueError('Rapor uzantısı CSV veya XLSX olmalı.')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name('.gokworks-' + uuid4().hex + path.suffix)
    counts = {k: sum(row['status'] == k for row in rows) for k in STATUS}
    headers, body, _ = drop_empty([title for title, _ in HEADERS], [values(row) for row in rows],
                                  keep=('Kaynak dosya', 'Durum'))
    try:
        if path.suffix.casefold() == '.csv':
            with temporary.open('w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.writer(stream, delimiter=';')
                writer.writerow(headers)
                for row in body: writer.writerow([str(v).replace('.', ',') if isinstance(v, float) else csv_value(v) for v in row])
                writer.writerow([]); writer.writerow(['Özet', *[f'{STATUS[key]}={value}' for key, value in counts.items()]])
        else:
            from openpyxl import Workbook
            workbook = Workbook(); sheet = workbook.active; sheet.title = 'CAD aktarımı'
            table(sheet, headers, body, title='CAD aktarım raporu')
            # CAD names are data; never execute formula-like file/configuration names.
            for row in sheet:
                for cell in row:
                    if isinstance(cell.value, str): cell.data_type = 's'
            from openpyxl.styles import Font
            from shared.report_style import autofit
            summary = workbook.create_sheet('Özet')        # result / file count from row 1
            for key, value in counts.items():
                summary.append([STATUS[key], value]); summary.cell(summary.max_row, 1).font = Font(bold=True)
            autofit(summary)
            workbook.save(temporary); workbook.close()
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
