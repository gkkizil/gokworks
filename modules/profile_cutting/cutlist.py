"""Workshop cut list: every profile with its length, quantity and end angles, as Excel or PDF.

The list is what the model (or the parts list) states. Identical pieces (same section,
material, length and both angles) are merged and their quantities added; pieces are
grouped by section + material and sorted longest first, the way a saw operator cuts.
Rows without a readable length or quantity are not guessed: they are listed apart as
"eksik bilgi" with their source, so nothing disappears silently.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from html import escape
from pathlib import Path
from textwrap import wrap

from .models import number, quantity, checkpoint
from .storage import publish


@dataclass
class Line:
    profile: str
    material: str
    length: Decimal
    angle1: str
    angle2: str
    count: int = 0
    parts: list = field(default_factory=list)

    @property
    def total(self):
        return self.length * self.count


@dataclass
class Group:
    profile: str
    material: str
    lines: list

    @property
    def count(self):
        return sum(line.count for line in self.lines)

    @property
    def total(self):
        return sum((line.total for line in self.lines), Decimal(0))


@dataclass
class CutList:
    title: str
    source: str
    groups: list
    missing: list            # (part, reason) rows that had no usable length/quantity
    excluded: int = 0
    created: str = ''

    @property
    def count(self):
        return sum(group.count for group in self.groups)

    @property
    def total(self):
        return sum((group.total for group in self.groups), Decimal(0))


def angle(value):
    """Angle as written in the model; empty when the model has none."""
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        return format(number(text, 'Açı').normalize(), 'f')
    except ValueError:
        return text


def _merge(entries):
    merged = OrderedDict()
    for profile, material, length, a1, a2, count, part in entries:
        key = (profile.strip(), material.strip(), length, a1, a2)
        line = merged.get(key)
        if line is None:
            line = merged[key] = Line(profile.strip(), material.strip(), length, a1, a2)
        line.count += count
        if part and part not in line.parts:
            line.parts.append(part)
    groups = OrderedDict()
    for line in merged.values():
        groups.setdefault((line.profile.upper(), line.material.upper()), []).append(line)
    result = []
    for key in sorted(groups, key=_natural):
        lines = sorted(groups[key], key=lambda l: (-l.length, l.angle1, l.angle2))
        result.append(Group(lines[0].profile, lines[0].material, lines))
    return result


def _natural(key):
    """'40 x 40' before '100 x 50': numbers compare as numbers."""
    import re
    return [tuple((0, Decimal(part.replace(',', '.'))) if re.fullmatch(r'\d+(?:[.,]\d+)?', part) else (1, part)
                  for part in re.split(r'(\d+(?:[.,]\d+)?)', text) if part) for text in key]


def from_scan(scan):
    entries, missing, excluded = [], [], 0
    for row in scan.rows:
        part = f'{Path(row.source).stem} / {row.folder}'
        if row.excluded:
            excluded += 1
            continue
        try:
            if not row.profile.strip():
                raise ValueError('Profil kesiti okunamadı.')
            if not str(row.length).strip():
                raise ValueError('Kesim listesinde boy (LENGTH) yok.')
            length = number(row.length, 'Boy', positive=True)
            count = quantity(row.count)
        except ValueError as error:
            missing.append((part, str(error)))
            continue
        entries.append((row.profile, row.material, length, angle(row.angle1), angle(row.angle2), count, row.folder))
    title = Path(scan.source).name + (f' · {scan.configuration}' if scan.configuration else '')
    return CutList(title, scan.source, _merge(entries), missing, excluded, _now())


def from_project(project, title='Kesim listesi'):
    entries = [(d.profile, d.material, number(d.length, 'Boy', positive=True), angle(d.angle1), angle(d.angle2),
                project.total(d), d.source if d.source != 'Manuel' else '') for d in project.demands]
    return CutList(title, '', _merge(entries), [], 0, _now())


def _now():
    return datetime.now().strftime('%d.%m.%Y %H:%M')


def mm(value):
    text = format(Decimal(value).quantize(Decimal('0.01')).normalize(), 'f')
    return text.replace('.', ',')


def metres(value):
    return format(Decimal(value) / 1000, '.2f').replace('.', ',')


def degrees(value):
    return (value.replace('.', ',') + '°') if value else '—'


# ----------------------------------------------------------------------------- Excel
def _excel_row(sheet, values):
    from shared.report_style import plain

    sheet.append([plain(value) for value in values])
    row = sheet[sheet.max_row]
    for cell in row:
        if isinstance(cell.value, str):
            cell.data_type = 's'
    return row


def _excel_decimals(value):
    decimals = min(2, max(0, -value.normalize().as_tuple().exponent))
    return '0.' + '0' * decimals if decimals else '0'


def _wrapped_lines(value, width):
    return sum(max(1, len(wrap(text, width=width))) for text in value.split('\n'))


def _cut_list_sheet(sheet, cut_list, stop):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from shared.report_style import BAND_FILL, print_setup, style_header

    lines = [line for group in cut_list.groups for line in group.lines]
    show_angles = any(line.angle1 or line.angle2 for line in lines)
    show_parts = any(line.parts for line in lines)
    headers, widths = ['Poz', 'Boy (mm)', 'Adet'], [7, 15, 9]
    if show_angles:
        headers.extend(['Açı 1', 'Açı 2'])
        widths.extend([10, 10])
    total_column = len(headers) + 1
    headers.append('Toplam (m)')
    widths.append(14)
    if show_parts:
        headers.append('Parça')
        widths.append(42)
    last_column = get_column_letter(len(headers))
    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width

    sheet.title = 'Kesim listesi'
    sheet.sheet_view.showGridLines = False
    sheet.sheet_format.defaultRowHeight = 19
    ink, muted = '111827', '4B5563'
    left = Alignment(horizontal='left', vertical='center', indent=1)
    wrapped = Alignment(horizontal='left', vertical='center', indent=1, wrap_text=True)
    right = Alignment(horizontal='right', vertical='center', indent=1)
    bold_number = Font(bold=True, color=ink)
    part_font = Font(color=muted)
    group_fill = PatternFill('solid', fgColor='E8EEF4')
    alternate_fill = PatternFill('solid', fgColor=BAND_FILL)

    def text_row(value, *, size=11, color=muted, bold=False, fill=None):
        cell, *_ = _excel_row(sheet, [value])
        sheet.merge_cells(start_row=cell.row, start_column=1, end_row=cell.row, end_column=len(headers))
        cell.font = Font(size=size, bold=bold, color=color)
        cell.alignment = wrapped
        if fill is not None:
            cell.fill = fill
        line_count = _wrapped_lines(value, sum(widths) * 10 // size - 7)
        sheet.row_dimensions[cell.row].height = min(409, line_count * (size + 4) + 6)

    text_row('Profil kesim listesi', size=20, color=ink, bold=True)
    source = subtitle(cut_list)
    if source:
        text_row(source)
    stats = f'{cut_list.count} parça · {len(cut_list.groups)} profil · toplam {metres(cut_list.total)} m'
    text_row(f'{stats} · {cut_list.created}' if cut_list.created else stats, color=ink, bold=True)
    sheet.freeze_panes = f'A{sheet.max_row + 1}'
    first_header = None
    position = 0

    for group in cut_list.groups:
        checkpoint(stop)
        sheet.row_dimensions[sheet.max_row + 1].height = 8
        sheet.append([])
        material = group.material if group.material not in ('', '<belirli değil>') else 'belirtilmedi'
        text_row(f'{group.profile} · Malzeme {material} · {group.count} adet · {metres(group.total)} m',
                 color=ink, bold=True, fill=group_fill)
        sheet.append(headers)
        header = sheet.max_row
        first_header = first_header or header
        style_header(sheet, header)
        sheet.row_dimensions[header].height = 23
        for cell in sheet[header][:total_column]:
            cell.alignment = right
        if show_parts:
            sheet.cell(header, len(headers)).alignment = left

        for index, line in enumerate(group.lines):
            if index % 256 == 0:
                checkpoint(stop)
            position += 1
            values = [position, line.length, line.count]
            angle_values = []
            if show_angles:
                for value in (line.angle1, line.angle2):
                    try:
                        angle_values.append(number(value))
                    except ValueError:
                        angle_values.append(value or None)
                values.extend(angle_values)
            values.append(line.total / 1000)
            if show_parts:
                values.append(', '.join(line.parts) or None)
            row = _excel_row(sheet, values)
            if index % 2:
                for cell in row:
                    cell.fill = alternate_fill
            for cell in row[:total_column]:
                cell.alignment = right
            row[1].number_format = _excel_decimals(line.length)
            row[2].number_format = '#,##0'
            row[1].font = row[2].font = bold_number
            if show_angles:
                for cell, value in zip(row[3:5], angle_values):
                    if isinstance(value, Decimal):
                        cell.number_format = _excel_decimals(value) + '"°"'
            row[total_column - 1].number_format = '0.00'
            if show_parts:
                part = row[-1]
                part.font = part_font
                part.alignment = wrapped
                if part.value:
                    line_count = _wrapped_lines(part.value, widths[-1] - 8)
                    if line_count > 1:
                        sheet.row_dimensions[part.row].height = min(409, 15 * line_count + 4)
    if not cut_list.groups:
        text_row('Kesilecek profil bulunamadı.')
    if cut_list.missing:
        text_row('Boyu veya adedi okunamayan parçalar “Eksik bilgi” sayfasında listelenir.', size=9)
    note = 'Boylar milimetre, toplam boylar metre cinsindedir.'
    if show_angles:
        note += ' Boş açı hücreleri için kaynakta değer yok.'
    text_row(note, size=9)

    print_setup(sheet, sheet.title, first_header or 1, len(headers))
    if first_header is None:
        sheet.print_title_rows = None
    sheet.oddHeader.left.text = sheet.oddHeader.right.text = None
    sheet.page_margins.top = sheet.page_margins.bottom = 0.48
    sheet.print_area = f'A1:{last_column}{sheet.max_row}'


def export_excel(cut_list, path, *, plan=None, stop=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from shared.report_style import autofit, print_setup, style_header, table

    def write(temporary):
        book = Workbook()
        _cut_list_sheet(book.active, cut_list, stop)

        summary = book.create_sheet('Özet')
        summary.append(['Profil', 'Malzeme', 'Adet', 'Toplam boy (m)'])
        style_header(summary, 1)
        for group in cut_list.groups:
            row = _excel_row(summary, [group.profile, group.material, group.count, group.total / 1000])
            row[3].number_format = '0.00'
        total = _excel_row(summary, ['TOPLAM', '', cut_list.count, cut_list.total / 1000])
        for cell in total:
            cell.font = Font(bold=True)
        total[3].number_format = '0.00'
        autofit(summary); print_setup(summary, 'Profil kesim listesi · özet', 1, 4)

        if cut_list.missing:
            gaps = book.create_sheet('Eksik bilgi')
            gaps.append(['Parça', 'Neden'])
            for part, reason in cut_list.missing:
                _excel_row(gaps, [part, reason])
            style_header(gaps, 1); autofit(gaps); print_setup(gaps, 'Eksik bilgi', 1, 2)

        if plan is not None:
            from .widgets import bar_length
            bars = book.create_sheet('Kesim planı')
            rows = []
            for index, bar in enumerate(plan.bars, 1):
                checkpoint(stop)
                rows.append([index, bar.label_profile, bar.label_material, bar_length(plan, bar),
                             bar.source or 'Satın alınacak', ' + '.join(mm(cut.length) for cut in bar.cuts),
                             Decimal(bar.remaining)])
            table(bars, ['Çubuk', 'Profil', 'Malzeme', 'Çubuk boyu (mm)', 'Nereden', 'Kesimler (mm)', 'Artan (mm)'],
                  rows, formats={'Çubuk boyu (mm)': 'length', 'Artan (mm)': 'length'}, title='Kesim planı')
        checkpoint(stop)
        book.save(temporary)
    return publish(path, write, stop)


def subtitle(cut_list):
    """Source line under the heading; nothing when it would only repeat 'Kesim listesi'."""
    return '' if cut_list.title.strip().casefold() in ('kesim listesi', '') else cut_list.title


# ----------------------------------------------------------------------------- PDF
def html(cut_list):
    """Workshop list: one table per profile; columns that would be empty everywhere are left out."""
    lines = [line for group in cut_list.groups for line in group.lines]
    show_parts = any(line.parts for line in lines)
    show_angles = any(line.angle1 or line.angle2 for line in lines)
    sub = subtitle(cut_list)
    parts = [f'''<html><body style="font-family:Arial; color:#111827">
<h2 style="margin:0">Profil kesim listesi</h2>
<p style="margin:3px 0 0 0; color:#374151">{escape(sub) + '<br>' if sub else ''}<b>{cut_list.count} parça</b> &nbsp;·&nbsp;
{len(cut_list.groups)} profil &nbsp;·&nbsp; toplam {metres(cut_list.total)} m &nbsp;·&nbsp; {cut_list.created}</p>''']
    head = ('<th align="right" width="8%">Poz</th><th align="right" width="16%">Boy (mm)</th>'
            '<th align="right" width="10%">Adet</th>'
            + ('<th align="right" width="12%">Açı 1</th><th align="right" width="12%">Açı 2</th>' if show_angles else '')
            + ('<th align="left">&nbsp;&nbsp;Parça</th>' if show_parts else '<th></th>'))
    position = 0
    for group in cut_list.groups:
        parts.append(f'''<p style="margin:16px 0 4px 0; font-size:12pt"><b>{escape(group.profile)}</b> &nbsp;
<span style="color:#374151">{escape(group.material)} · {group.count} adet · {metres(group.total)} m</span></p>
<table width="100%" cellspacing="0" cellpadding="5" style="border-collapse:collapse">
<tr style="background:#1f2937; color:#ffffff">{head}</tr>''')
        for index, line in enumerate(group.lines):
            position += 1
            shade = ' style="background:#f3f4f6"' if index % 2 else ''
            angles = (f'<td align="right">{degrees(line.angle1)}</td><td align="right">{degrees(line.angle2)}</td>'
                      if show_angles else '')
            parts.append(f'''<tr{shade}><td align="right">{position}</td><td align="right"><b>{mm(line.length)}</b></td>
<td align="right"><b>{line.count}</b></td>{angles}
<td style="color:#4b5563">&nbsp;&nbsp;{escape(', '.join(line.parts))}</td></tr>''')
        parts.append('</table>')
    if cut_list.missing:
        parts.append('<p style="margin:18px 0 4px 0; font-size:12pt"><b>Listeye girmeyen parçalar</b> '
                     '<span style="color:#374151">· boy veya adet okunamadı (Eksik bilgi)</span></p>'
                     '<table width="100%" cellspacing="0" cellpadding="4">')
        for part, reason in cut_list.missing:
            parts.append(f'<tr><td width="45%">{escape(part)}</td><td style="color:#4b5563">{escape(reason)}</td></tr>')
        parts.append('</table>')
    note = 'Boylar mm, toplam boylar metre.' + (' Açı: parça ucundaki kesim açısı; — düz kesim.' if show_angles else '')
    parts.append(f'<p style="margin-top:16px; color:#6b7280; font-size:8pt">{note}</p></body></html>')
    return ''.join(parts)


def export_pdf(cut_list, path, *, stop=None):
    def write(temporary):
        from PySide6.QtCore import QMarginsF, QSizeF
        from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument
        writer = QPdfWriter(str(temporary)); writer.setResolution(96)
        writer.setPageSize(QPageSize(QPageSize.A4))
        writer.setPageMargins(QMarginsF(12, 12, 12, 14), QPageLayout.Millimeter)
        writer.setTitle('Profil kesim listesi · ' + cut_list.title); writer.setCreator('GOKWORKS')
        document = QTextDocument(); document.setDocumentMargin(0)
        font = QFont('Arial'); font.setPointSizeF(9.5); document.setDefaultFont(font)
        document.documentLayout().setPaintDevice(writer)
        document.setPageSize(QSizeF(writer.width(), writer.height()))
        checkpoint(stop)
        document.setHtml(html(cut_list))
        document.print_(writer)
    return publish(path, write, stop)
