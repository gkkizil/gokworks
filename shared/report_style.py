"""One look for every GOKWORKS report (Excel and PDF), written for the person who uses it.

Excel: columns are sized to what is written in them (long text wraps instead of stretching
the sheet), headers are styled and frozen, numbers get a fixed format, columns that are empty
in every row are left out, and the sheet prints on A4 with its title, date and page numbers.

PDF (Qt rich text): one print stylesheet, a heading with a short meta line, key/value and
data tables with light zebra rows. Print colours are fixed, never the app theme.

Rules for content: no internal identifiers, hashes, raw timestamps or engine names; dates
are local ``dd.mm.yyyy HH:MM``; branding stays out of titles.
"""
from datetime import date, datetime
from decimal import Decimal
from html import escape

HEAD_FILL, HEAD_TEXT = '1F2937', 'FFFFFF'
BAND_FILL, RULE = 'F3F4F6', 'D1D5DB'
MAX_WIDTH = 50

# Number formats by kind; the reader's Excel locale supplies the separators.
FORMATS = dict(int='0', length='0.##', metres='0.00', kg='#,##0.0', money='#,##0.00', ratio='0.0')


def plain(value):
    """Decimal -> float/int so Excel stores numbers, not text."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def day(value):
    """'2026-11-30' / '2026-11-30T08:09:10' -> '30.11.2026' (and ' 08:09' when a time is given)."""
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        stamp = datetime.fromisoformat(text.replace(' ', 'T'))
    except ValueError:
        return text
    return stamp.strftime('%d.%m.%Y %H:%M') if ('T' in text or ' ' in text) and len(text) > 10 else stamp.strftime('%d.%m.%Y')


def drop_empty(headers, rows, keep=()):
    """Leave out columns that are empty in every row (except those named in ``keep``)."""
    used = [i for i, h in enumerate(headers)
            if h in keep or any(r[i] not in (None, '') for r in rows if i < len(r))]
    return [headers[i] for i in used], [[r[i] if i < len(r) else None for i in used] for r in rows], used


def _shown(value, number_format):
    if value is None:
        return ''
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        decimals = 0
        if number_format and '.' in number_format:
            decimals = len(number_format.split('.')[1].split(' ')[0].replace('#', '0'))
        text = f'{value:,.{decimals}f}'
        return text.rstrip('0').rstrip('.') if number_format and '#' in number_format.split('.')[-1] else text
    if isinstance(value, (date, datetime)):
        return '00.00.0000 00:00' if isinstance(value, datetime) else '00.00.0000'
    return str(value)


def autofit(sheet, *, first_row=1, max_width=MAX_WIDTH, min_width=6):
    """Size every column to its longest value from ``first_row`` on; wrap what is longer than max_width."""
    from openpyxl.styles import Alignment
    widths = {}
    for row in sheet.iter_rows(min_row=first_row):
        for cell in row:
            if cell.value is None or not hasattr(cell, 'column_letter'):
                continue
            lines = _shown(cell.value, cell.number_format).split('\n')
            width = max(len(line) for line in lines) * (1.12 if cell.font and cell.font.b else 1.0)
            widths[cell.column_letter] = max(widths.get(cell.column_letter, 0), width)
    for letter, width in widths.items():
        fitted = min(max_width, max(min_width, width + 3))
        sheet.column_dimensions[letter].width = fitted
        if width + 3 > max_width:
            for cell in sheet[letter][first_row - 1:]:
                current = cell.alignment
                cell.alignment = Alignment(horizontal=current.horizontal, vertical='top', wrap_text=True)


def style_header(sheet, row):
    from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
    for cell in sheet[row]:
        if cell.value is None:
            continue
        cell.font = Font(bold=True, color=HEAD_TEXT)
        cell.fill = PatternFill('solid', fgColor=HEAD_FILL)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = Border(bottom=Side(style='thin', color=HEAD_FILL))


def band(sheet, first_row, last_row, columns):
    """Light zebra rows and a hairline under each row: easier to follow a long line across."""
    from openpyxl.styles import PatternFill, Border, Side
    fill, rule = PatternFill('solid', fgColor=BAND_FILL), Border(bottom=Side(style='hair', color=RULE))
    for index, row in enumerate(sheet.iter_rows(min_row=first_row, max_row=last_row, max_col=columns)):
        for cell in row:
            cell.border = rule
            if index % 2:
                cell.fill = fill


def print_setup(sheet, title, header_row, columns):
    sheet.print_options.gridLines = False
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.orientation = 'landscape' if columns > 7 else 'portrait'
    sheet.page_setup.fitToWidth = 1; sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = f'{header_row}:{header_row}'
    sheet.oddHeader.left.text = title
    sheet.oddHeader.right.text = date.today().strftime('%d.%m.%Y')
    sheet.oddFooter.right.text = 'Sayfa &P / &N'
    sheet.page_margins.left = sheet.page_margins.right = 0.5


def table(sheet, headers, rows, *, formats=None, header_row=1, totals=(), title=''):
    """Write a styled table: header, rows, optional bold totals rows; returns the last row number."""
    from openpyxl.styles import Font, Alignment
    from openpyxl.utils import get_column_letter
    formats = formats or {}
    for column, text in enumerate(headers, 1):
        sheet.cell(row=header_row, column=column, value=text)
    style_header(sheet, header_row)
    row_no = header_row
    for values in rows:
        row_no += 1
        for column, value in enumerate(values, 1):
            cell = sheet.cell(row=row_no, column=column, value=plain(value))
            kind = formats.get(headers[column - 1])
            if kind and isinstance(cell.value, (int, float)):
                cell.number_format = FORMATS[kind]
            if isinstance(cell.value, (int, float)):
                cell.alignment = Alignment(horizontal='right')
    last_data = row_no
    band(sheet, header_row + 1, last_data, len(headers))
    for values in totals:
        row_no += 1
        for column, value in enumerate(values, 1):
            cell = sheet.cell(row=row_no, column=column, value=plain(value))
            cell.font = Font(bold=True)
            kind = formats.get(headers[column - 1])
            if kind and isinstance(cell.value, (int, float)):
                cell.number_format = FORMATS[kind]; cell.alignment = Alignment(horizontal='right')
    sheet.freeze_panes = sheet.cell(row=header_row + 1, column=1)
    if last_data > header_row:
        sheet.auto_filter.ref = f'A{header_row}:{get_column_letter(len(headers))}{last_data}'
    autofit(sheet, first_row=header_row)
    sheet.row_dimensions[header_row].height = 20
    print_setup(sheet, title or sheet.title, header_row, len(headers))
    return row_no


def local_time(value=None):
    """Local 'dd.mm.yyyy HH:MM' for now, a datetime, an ISO text (UTC 'Z' allowed) or epoch ns."""
    if value is None:
        stamp = datetime.now()
    elif isinstance(value, datetime):
        stamp = value.astimezone() if value.tzinfo else value
    elif isinstance(value, (int, float)) or str(value).isdigit():
        number = float(value)
        stamp = datetime.fromtimestamp(number / 1e9 if number > 1e14 else number)
    else:
        text = str(value).strip().replace('Z', '+00:00')
        try:
            stamp = datetime.fromisoformat(text)
        except ValueError:
            return str(value)
        if stamp.tzinfo:
            stamp = stamp.astimezone()
    return stamp.strftime('%d.%m.%Y %H:%M')


def yes_no(value):
    return 'Evet' if value else 'Hayır'


# ----------------------------------------------------------------------------------------- PDF
PDF_CSS = '''
body { font-family: Arial, "DejaVu Sans"; font-size: 9.5pt; color: #111827; background: #ffffff; }
h1 { font-size: 17pt; font-weight: bold; margin: 0 0 2px 0; color: #111827; }
h2 { font-size: 12pt; font-weight: bold; margin: 16px 0 5px 0; color: #111827; }
h3 { font-size: 10.5pt; font-weight: bold; margin: 10px 0 3px 0; color: #111827; }
p { margin: 3px 0 5px 0; }
p.meta { color: #4b5563; margin: 0 0 10px 0; }
p.note { color: #6b7280; font-size: 8pt; }
p.verdict { font-size: 11pt; font-weight: bold; }
table.data { border-collapse: collapse; }
table.data th { background-color: #1f2937; color: #ffffff; font-weight: bold; }
table.kv td.k { color: #4b5563; }
table.kv td.v { font-weight: bold; }
td, th { vertical-align: top; }
'''
ZEBRA = '#f3f4f6'


def pdf_document():
    """QTextDocument with the print font and stylesheet (set before setHtml)."""
    from PySide6.QtGui import QFont, QTextDocument
    document = QTextDocument(); document.setDocumentMargin(0)
    font = QFont('Arial'); font.setPointSizeF(9.5); document.setDefaultFont(font)
    document.setDefaultStyleSheet(PDF_CSS)
    return document


def pdf_heading(title, *meta):
    """<h1>title</h1> and one muted line of meta parts joined by middle dots (empty parts skipped)."""
    parts = [escape(str(m)) for m in meta if m not in (None, '')]
    return f'<h1>{escape(title)}</h1>' + (f'<p class="meta">{" &nbsp;·&nbsp; ".join(parts)}</p>' if parts else '')


def pdf_cell(value):
    if value is None or value == '':
        return '—'
    if isinstance(value, float):
        return f'{value:.6g}'.replace('.', ',')
    return escape(str(value)).replace('\n', '<br>')


def pdf_table(headers, rows, *, align=None, widths=None, keep_empty=False):
    """Data table: dark header row, zebra body; ``align`` per column ('left'/'right').

    Columns empty in every row are left out unless ``keep_empty``.
    """
    rows = [list(r) for r in rows]
    align = list(align or ['left'] * len(headers))
    widths = list(widths or [None] * len(headers))
    if not keep_empty and rows:
        used = [i for i in range(len(headers)) if any(r[i] not in (None, '', '—') for r in rows)] or [0]
        headers, align, widths = [headers[i] for i in used], [align[i] for i in used], [widths[i] for i in used]
        rows = [[r[i] for i in used] for r in rows]
    head = ''.join(f'<th align="{a}"' + (f' width="{w}%"' if w else '') + f'>{escape(str(h))}</th>'
                   for h, a, w in zip(headers, align, widths))
    body = ''.join(f'<tr{" bgcolor=" + chr(34) + ZEBRA + chr(34) if i % 2 else ""}>' +
                   ''.join(f'<td align="{a}">{pdf_cell(v)}</td>' for v, a in zip(row, align)) + '</tr>'
                   for i, row in enumerate(rows))
    return (f'<table class="data" width="100%" cellspacing="0" cellpadding="4">'
            f'<thead><tr>{head}</tr></thead>{body}</table>')


def pdf_pairs(rows, *, columns=1):
    """Key/value table; ``columns=2`` puts two pairs per line for compact summaries."""
    rows = list(rows)
    cells, width = [], int(100 / columns)
    for index in range(0, len(rows), columns):
        pair = rows[index:index + columns]
        cells.append('<tr>' + ''.join(f'<td class="k" width="{int(width * .55)}%">{escape(str(k))}</td>'
                                      f'<td class="v" width="{width - int(width * .55)}%">{pdf_cell(v)}</td>'
                                      for k, v in pair) + '<td></td><td></td>' * (columns - len(pair)) + '</tr>')
    return '<table class="kv" width="100%" cellspacing="0" cellpadding="3">' + ''.join(cells) + '</table>'


def pdf_note(text):
    return f'<p class="note">{escape(text)}</p>'
