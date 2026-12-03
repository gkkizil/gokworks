"""Black-and-white printable outputs: A4 landscape cutting sheet and offcut labels (PDF)."""
from datetime import date
from decimal import Decimal
import getpass

from PySide6.QtCore import Qt, QRectF, QMarginsF
from PySide6.QtGui import QPdfWriter, QPainter, QPageSize, QPageLayout, QFont, QPen, QBrush, QColor

from .patterns import patterns, source_resolver
from .widgets import mm, bar_length, group_name
from .fmt import tr

def _writer(path, landscape=True):
    writer = QPdfWriter(str(path))
    writer.setResolution(300)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4),
                                     QPageLayout.Landscape if landscape else QPageLayout.Portrait,
                                     QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter))
    writer.setCreator('GOKWORKS')
    return writer


def _font(points, bold=False):
    font = QFont('DejaVu Sans'); font.setFamilies(['Segoe UI', 'DejaVu Sans', 'Arial'])
    font.setPointSizeF(points); font.setBold(bold)
    return font


def cutting_sheet(plan, path, *, project='', inventory=None, keep_from=Decimal('500'), user=None):
    """One block per cutting pattern: scaled bar, which bars to take (offcut no. / rack) and the cut order."""
    user = user if user is not None else _user()
    writer = _writer(path)
    page = writer.pageLayout().paintRectPixels(writer.resolution())
    width, height = page.width(), page.height()
    dpmm = writer.resolution()/25.4
    resolve = source_resolver(inventory)
    groups = patterns(plan)
    per_column, column_w, row_h, source_h = 6, 46*dpmm, 5.2*dpmm, 4.5*dpmm
    bar_left, bar_width = 4*dpmm, width*0.62
    top_y, bottom = 25*dpmm, height - 10*dpmm

    def block(entry):
        cut_rows = min(len(entry['cuts']), per_column)
        sources = min(len(entry['bars']), 9)
        body = max(11*dpmm + 4*dpmm + 5.2*dpmm + cut_rows*row_h, sources*source_h)
        return 8*dpmm + body + 6*dpmm

    # Pagination first, so the footer can say "Sayfa 2 / 5".
    pages, y = [[]], top_y
    for entry in groups:
        if pages[-1] and y + block(entry) > bottom:
            pages.append([]); y = top_y
        pages[-1].append(entry); y += block(entry)

    painter = QPainter(writer)

    def footer(number):
        painter.setFont(_font(8)); painter.setPen(QColor('#000000'))
        painter.drawText(QRectF(0, height-6*dpmm, width, 6*dpmm), Qt.AlignLeft | Qt.AlignVCenter,
                         f'{project or "Profil kesim föyü"} · {date.today():%d.%m.%Y}')
        painter.drawText(QRectF(0, height-6*dpmm, width, 6*dpmm), Qt.AlignRight | Qt.AlignVCenter,
                         f'Sayfa {number} / {len(pages)}')

    def header():
        painter.setPen(QColor('#000000'))
        painter.setFont(_font(15, True))
        painter.drawText(QRectF(0, 0, width, 9*dpmm), Qt.AlignLeft | Qt.AlignVCenter, 'Profil kesim föyü')
        painter.setFont(_font(9))
        info = f'Proje / iş emri: {project or "—"}     Tarih: {date.today():%d.%m.%Y}'
        if user: info += f'     Hazırlayan: {user}'
        painter.drawText(QRectF(0, 9*dpmm, width, 6*dpmm), Qt.AlignLeft | Qt.AlignVCenter, info)
        bought = sum(1 for b in plan.bars if not b.stock_id)
        summary = (f'{len(plan.bars)} çubuk · {sum(len(b.cuts) for b in plan.bars)} parça · '
                   f'{len(plan.bars)-bought} stoktan/artıktan' + (f' · {bought} satın alınacak' if bought else '') +
                   f' · testere payı {mm(plan.kerf)} mm' + (f' · uç düzeltme {mm(plan.trim)} mm' if Decimal(plan.trim) else ''))
        painter.drawText(QRectF(0, 15*dpmm, width, 6*dpmm), Qt.AlignLeft | Qt.AlignVCenter, summary)
        painter.setPen(QPen(QColor('#000000'), 0.3*dpmm)); painter.drawLine(0, int(22*dpmm), int(width), int(22*dpmm))

    for number, entries in enumerate(pages, 1):
        if number > 1: writer.newPage()
        header(); y = top_y
        for entry in entries:
            first = plan.bars[entry['bars'][0]]
            repeat = len(entry['bars'])
            painter.setPen(QColor('#000000'))
            painter.setFont(_font(11, True))
            title = (f'Desen {entry["name"]}   ·   {entry["profile"] or group_name(first.group)}   ·   '
                     f'{mm(entry["length"])} mm çubuk   ·   {repeat} adet')
            painter.drawText(QRectF(0, y, width, 7*dpmm), Qt.AlignLeft | Qt.AlignVCenter, title)
            y += 8*dpmm
            # Scaled bar: white parts with black outline, saw lines, offcut hatched, scrap dense grey.
            length = float(bar_length(plan, first)); scale = bar_width/length
            top, tall = y, 11*dpmm
            painter.setPen(QPen(QColor('#000000'), 0.25*dpmm)); painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRectF(bar_left, top, bar_width, tall))
            x = bar_left + float(plan.trim)*scale
            for index, cut in enumerate(first.cuts, 1):
                if getattr(cut, 'saving', ''): x -= float(Decimal(cut.saving))*scale   # shared miter cut
                piece = float(Decimal(cut.length)+Decimal(cut.allowance))*scale
                painter.setBrush(QBrush(QColor('#FFFFFF'))); painter.drawRect(QRectF(x, top, piece, tall))
                turned = 'Çevir ' if getattr(cut, 'flip', False) else ''
                for text, points in ((f'{index}: {turned}{mm(cut.length)}', 8), (turned+mm(cut.length), 8), (mm(cut.length), 6.5)):
                    painter.setFont(_font(points))
                    if painter.fontMetrics().horizontalAdvance(text) + 1.5*dpmm <= piece:
                        painter.drawText(QRectF(x, top, piece, tall), Qt.AlignCenter, text); break
                x += piece
                painter.drawLine(int(x), int(top-1*dpmm), int(x), int(top+tall+1*dpmm))     # saw line
                x += float(plan.kerf)*scale
            leftover = float(entry['remaining'])*scale
            painter.setFont(_font(8))
            if leftover > 0:
                useful = entry['remaining'] >= Decimal(keep_from)
                painter.setBrush(QBrush(QColor('#000000'), Qt.BDiagPattern if useful else Qt.Dense5Pattern))
                painter.drawRect(QRectF(x, top, max(leftover, 0.5*dpmm), tall))
                painter.setBrush(Qt.NoBrush)
                label = ('Artık ' if useful else 'Fire ') + mm(entry['remaining']) + ' mm'
                painter.drawText(QRectF(bar_left+bar_width+2*dpmm, top, 22*dpmm, tall), Qt.AlignLeft | Qt.AlignVCenter, label)
            # Which bars to take: offcut number + rack or stock rack, one tick box each.
            sources = [resolve(plan.bars[i]) for i in entry['bars']]
            text_left = bar_left + bar_width + 26*dpmm
            painter.setFont(_font(8, True))
            painter.drawText(QRectF(text_left, top - 5*dpmm, width-text_left, 4.5*dpmm), Qt.AlignLeft | Qt.AlignVCenter,
                             'Alınacak çubuklar')
            painter.setFont(_font(8))
            line_y = top
            for i, (index, source) in enumerate(zip(entry['bars'], sources)):
                if i >= 8:
                    painter.drawText(QRectF(text_left, line_y, width-text_left, source_h), Qt.AlignLeft | Qt.AlignVCenter,
                                     f'… ve {len(sources)-8} çubuk daha'); line_y += source_h; break
                painter.drawRect(QRectF(text_left, line_y+0.6*dpmm, 3*dpmm, 3*dpmm))
                painter.drawText(QRectF(text_left+5*dpmm, line_y, width-text_left, source_h), Qt.AlignLeft | Qt.AlignVCenter,
                                 f'Çubuk {index+1} · {source}')
                line_y += source_h
            # Cut order with tick boxes, in columns of six.
            y = top + tall + 4*dpmm
            painter.setFont(_font(8, True))
            painter.drawText(QRectF(bar_left, y, 100*dpmm, 5*dpmm), Qt.AlignLeft | Qt.AlignVCenter,
                             'Kesim sırası' + (f' (her çubukta aynı, {repeat} çubuk)' if repeat > 1 else ''))
            y += 5.2*dpmm
            painter.setFont(_font(8))
            for index, cut in enumerate(first.cuts):
                cx = bar_left + (index // per_column)*column_w
                cy = y + (index % per_column)*row_h
                painter.drawRect(QRectF(cx, cy+0.8*dpmm, 3*dpmm, 3*dpmm))
                extra = f'  (+{mm(cut.allowance)} ilave)' if Decimal(cut.allowance) else ''
                painter.drawText(QRectF(cx+5*dpmm, cy, column_w-6*dpmm, row_h), Qt.AlignLeft | Qt.AlignVCenter,
                                 f'{index+1}.  {mm(cut.length)} mm{extra}')
            y = max(y + min(len(first.cuts), per_column)*row_h, line_y) + 4*dpmm
            painter.setPen(QPen(QColor('#888888'), 0.15*dpmm)); painter.drawLine(0, int(y-2*dpmm), int(width), int(y-2*dpmm))
        footer(number)
    painter.end()
    return path


def offcut_labels(offcuts, profiles, path):
    """A4 portrait sheet, 3 × 8 labels: offcut number, profile, length and rack (no QR by request)."""
    writer = _writer(path, landscape=False)
    painter = QPainter(writer)
    page = writer.pageLayout().paintRectPixels(writer.resolution())
    columns, rows = 3, 8
    cell_w, cell_h = page.width()/columns, page.height()/rows
    dpmm = writer.resolution()/25.4
    for i, cut in enumerate(offcuts):
        if i and i % (columns*rows) == 0: writer.newPage()
        slot = i % (columns*rows)
        x, y = (slot % columns)*cell_w, (slot // columns)*cell_h
        frame = QRectF(x+1.5*dpmm, y+1.5*dpmm, cell_w-3*dpmm, cell_h-3*dpmm)
        painter.setPen(QPen(QColor('#000000'), 0.25*dpmm)); painter.drawRect(frame)
        p = profiles.get(cut.profile_id)
        painter.setFont(_font(13, True))
        painter.drawText(frame.adjusted(3*dpmm, 2*dpmm, -3*dpmm, 0), Qt.AlignLeft | Qt.AlignTop, cut.number)
        painter.setFont(_font(10))
        lines = [p.name if p else '', f'Boy: {mm(cut.length)} mm', f'Konum: {cut.location or "—"}',
                 f'Kaynak: {cut.source_project or "—"}']
        painter.drawText(frame.adjusted(3*dpmm, 10*dpmm, -3*dpmm, -2*dpmm), Qt.AlignLeft | Qt.AlignTop, '\n'.join(lines))
    painter.end()
    return path


def _user():
    try: return getpass.getuser()
    except Exception: return ''
