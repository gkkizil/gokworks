"""Atomic Excel/PDF exports with live accounting and every sheet's actual layout."""

from collections import defaultdict
from io import BytesIO

from shared.files import atomic_write
from modules.nesting.accounting import calculate, estimate_toolpath, money
from modules.nesting.dxf_import import check_cancel
from modules.nesting.render import sheet_png, draw_sheet
from shared.report_style import autofit, band, local_time, print_setup, style_header


def summary_rows(project, result, totals):
    return [('Proje', project.name), ('Hesap zamanı', local_time(result.timestamp)),
            ('Sonuç', 'Geometri kontrolü geçti; en iyi bulunan yerleşim, optimum garantisi yok.'),
            ('Parça adedi', totals['part_count']), ('Kullanılan levha', totals['sheet_count']),
            ('Brüt ağırlık kg', totals['gross_weight']), ('Net ağırlık kg', totals['net_weight']),
            ('Fire ağırlığı kg', totals['waste_weight']), ('Fire %', 100-totals['efficiency']),
            ('Alan verimi %', totals['efficiency']), ('Malzeme maliyeti TL', totals['material_cost']),
            ('Net malzeme karşılığı TL', totals['net_material_value']), ('Fire malzeme karşılığı TL', totals['waste_material_value']),
            ('Kesim uzunluğu m (nominal kontur)', totals['cut_length_m']), ('Kontur / piercing adedi', totals['piercing_count']),
            ('Kesim TL', totals['cut_cost']), ('Piercing TL', totals['piercing_cost']),
            ('Büküm TL', totals.get('bend_cost', 0)), ('Hazırlık TL', totals['setup']),
            ('Sabit gider TL', totals['fixed']), ('Kâr TL', totals['profit']), ('KDV TL', totals['vat']), ('Genel toplam TL', totals['total']),
            ('Kenar payı mm', project.options.margin), ('Bitmiş parça aralığı mm', project.options.gap), ('Kerf mm', project.options.kerf),
            ('Kerf açıklaması', 'Nominal kontur; CAM kesim yolu telafisi uygulanmadı. Mesafe max(aralık, kerf) + eğri hata payları.'),
            ('Maliyet dağıtımı', 'Her levhanın satın alma bedeli, yerleşen parçaların net alanı oranında dağıtılır; toplam kuruşu kuruşuna korunur.'),
            ('Parça fiyatı', 'Kesim ve delme parçanın kendi kontur ve deliklerinden; hazırlık ve sabit gider yerleşen adet oranında; '
                             'kâr ve KDV parçanın maliyeti oranında dağıtılır. Parça toplamları genel toplama eşittir; birim fiyat yuvarlanmıştır.'),
            ('Kalıntılar', 'Yerleşen parçalar dışındaki alan fire/kalan alanıdır. Deliklere yerleşen parçalar net alana dahildir; hurda kredisi düşülmedi.'),
            ('Süre tahmini', time_note(totals)),
            *fallback_rows(totals),
            *([('Büküm sayısı bilinmeyen parçalar', ', '.join(totals['bend_unknown']) + ' · büküm bedeli eklenmedi.')]
              if totals.get('bend_unknown') else []),
            ('Hadde yönü', 'Sac eksenine hizalı' if project.options.grain_locked else 'Parça ayarına göre'),
            ('Aynalı yerleşen', sum(row.mirrored for row in result.placements)),
            ('Kesim sırası', 'Önce iç içe küçük konturlar; DXF yanındaki KESIM-SIRASI.csv CAM içinde uygulanmalıdır.')]


def time_note(totals):
    """Nominal contour and piercing time, or why the estimate is unavailable."""
    formula = ('Süre = kontur uzunluğu / kesim hızı + delme sayısı × delme süresi. '
               'İvmelenme ve boş hareket dahil değil.')
    if totals.get('cut_minutes') is not None:
        return f"Toplam tahmini kesim süresi {totals['cut_minutes']:.1f} dk. {formula}"
    if any(s.get('cut_minutes') is not None for s in totals['sheets']):
        return f'Yalnız kesim hızı girilen plakalarda hesaplandı. {formula}'
    return 'Hesaplanmaz; kesim hızı girilmedi. Kesim ve piercing bedelleri girilen birim fiyatlardan gelir.'


def fallback_rows(totals):
    if not totals.get('price_fallback'):
        return []
    return [('Tek fiyata düşen parçalar', '; '.join(totals['price_fallback'])
             + ' · kalınlık fiyat tablosunda satırı yok; maliyet formundaki tek fiyat kullanıldı.')]


PART_COLUMNS = [('Parça kodu','code'),('Açıklama','description'),('Örnek','instance'),('Malzeme','material'),
                ('Kalınlık mm','thickness'),('Net alan mm²','area'),('Tek parça kg','weight'),('Levha','sheet'),
                ('Dağıtılmış maliyet TL','allocation'),('Dış çevre mm','outer_perimeter'),('Delik çevresi mm','inner_perimeter'),
                ('Kaynak dosya','source')]
SHEET_COLUMNS = [('Plaka','plate'),('Sac adı','name'),('En mm','width'),('Boy mm','height'),('Kalınlık mm','thickness'),
                 ('Malzeme','material'),('Yoğunluk kg/m³','density'),('Brüt kg','gross_weight'),('Net kg','net_weight'),
                 ('Fire kg','waste_weight'),('Verim %','efficiency'),('Malzeme TL','material_cost'),('Fiyat modeli','pricing'),('Birim fiyat','price'),
                 ('Tahmini kesim süresi dk','cut_minutes')]
# M2: per part type; every column (unit price excepted) sums to the project figures.
PRICE_SUMMARY = [('Malzeme TL','allocation'),('Kesim TL','cut_cost'),('Delme TL','piercing_cost'),('Büküm TL','bend_cost'),
                 ('Hazırlık ve sabit gider payı TL','setup_share'),('Ara toplam TL','subtotal'),('Kâr TL','profit_share'),
                 ('KDV TL','vat_share'),('Toplam TL','total'),('Birim fiyat TL','unit_price')]
PRICE_COLUMNS = [('Malzeme','material'),('Kalınlık mm','thickness'),('Fiyat kaynağı','source'),('Parçalar','parts'),
                 ('Kesim uzunluğu m','cut_length_m'),('Kontur / delme','piercing_count'),('Kesim fiyatı TL/m','cut_price_m'),
                 ('Delme fiyatı TL','piercing_price'),('Kesim hızı m/dk','speed_m_min'),('Delme süresi sn','piercing_seconds'),
                 ('Kesim TL','cut_cost'),('Delme TL','piercing_cost')]


def number_format(title):
    """Number format from the column (or row) title: kg 0.000, mm 0.0, TL 0.00, % 0.0, area whole mm²."""
    t = title.casefold()
    if 'mm²' in t or 'kg/m³' in t: return '#,##0'
    if t.endswith(' tl') or ' tl ' in t or 'fiyat' in t: return '#,##0.00'
    if 'kg' in t: return '0.000'
    if '%' in t: return '0.0'
    if 'mm' in t: return '0.0'
    if t.split()[-1:] == ['m'] or ' m ' in t: return '0.00'
    return '0.####'


def export_excel(project, result, path, *, overwrite=False, stop=None):
    totals = calculate(project, result, stop=stop)
    def write(temporary):
        from openpyxl import Workbook, load_workbook
        from openpyxl.drawing.image import Image
        book = Workbook(); summary = book.active; summary.title = 'Özet'
        summary.append(['Nesting ve sac maliyeti', 'Değer'])
        for row in summary_rows(project, result, totals): summary.append(row)
        overview = book.create_sheet('Parça özeti')
        overview.append(['Parça kodu','Açıklama','Malzeme','Kalınlık mm','Adet','Tek parça kg','Toplam kg','Net alan mm²','X mm','Y mm','Levhalar',
                         *(title for title, _ in PRICE_SUMMARY)])
        for p in totals['part_summary']:
            overview.append([p[k] for k in ('code','description','material','thickness','quantity','weight','total_weight','area','width','height','sheets',
                                            *(key for _, key in PRICE_SUMMARY))])
        if totals['part_summary']:
            overview.append(['TOPLAM','','','','','','','','','','',
                             *(float(sum(money(p[key]) for p in totals['part_summary'])) if key != 'unit_price' else None
                               for _, key in PRICE_SUMMARY)])
        for title, columns, rows in [('Parçalar', PART_COLUMNS, totals['parts']), ('Saclar', SHEET_COLUMNS, totals['sheets']),
                                     ('Kesim fiyatları', PRICE_COLUMNS, totals['price_rows'])]:
            sheet = book.create_sheet(title); sheet.append([c[0] for c in columns])
            for row in rows:
                check_cancel(stop); sheet.append([row[c[1]] for c in columns])
        materials = book.create_sheet('Malzemeler'); materials.append(['Malzeme', 'Yoğunluk kg/m³ (yaklaşık)', 'Kaynak / kullanıcı tanımı'])
        for m in project.materials: materials.append([m.name, m.density, m.source])
        for sheet in book:
            sheet.freeze_panes = 'A2'; sheet.auto_filter.ref = sheet.dimensions
            style_header(sheet, 1); band(sheet, 2, sheet.max_row, sheet.max_column)
            headers = [str(c.value or '') for c in sheet[1]]
            for row in sheet.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str):
                        cell.data_type = 's'
                        if headers[cell.column-1] == 'Kaynak dosya':
                            cell.value = cell.value.replace('\\', '/').rsplit('/', 1)[-1]
                    elif isinstance(cell.value, float):
                        title = headers[cell.column-1] if sheet.title != 'Özet' else str(sheet.cell(cell.row, 1).value or '')
                        cell.number_format = number_format(title)
            autofit(sheet); print_setup(sheet, f'Nesting · {project.name}', 1, sheet.max_column)
        for index, s in enumerate(totals['sheets'], 1):
            check_cancel(stop)
            sheet = book.create_sheet(f'Yerleşim {index:03d}'); sheet['A1'] = f"{s['plate']}. plaka · {s['name']} · {s['material']} · {s['thickness']} mm"
            sheet['A1'].data_type = 's'
            image = Image(BytesIO(sheet_png(project, result, (s['id'], s['number'])))); image.width = 900; image.height = 630
            sheet.add_image(image, 'A3')
        book.save(temporary); book.close()
        check = load_workbook(temporary, read_only=True)
        try:
            if check['Parçalar'].max_row != totals['part_count']+1: raise ValueError('Excel satır sayısı doğrulanamadı.')
        finally: check.close()
    return atomic_write(path, write, overwrite=overwrite, stop=stop)


def export_pdf(project, result, path, *, overwrite=False, stop=None, production_only=False, progress=None):
    totals = calculate(project, result, stop=stop)
    from modules.nesting.production import verified_programs
    cam = {(plate.stock_id,plate.stock_number):estimate_toolpath(
               project, project.sheet(plate.stock_id), plate.toolpath, result.cam_record.settings.rapid_speed)
           for plate in verified_programs(project,result,stop=stop,progress=progress)}
    parts = defaultdict(list)
    for part in totals['parts']:
        parts[part['plate']].append(part)

    def write(temporary):
        from PySide6.QtCore import QRectF, QMarginsF, QSizeF, Qt, QUrl
        from PySide6.QtGui import (QAbstractTextDocumentLayout, QPdfWriter, QPainter, QPageSize,
                                  QPageLayout, QTextDocument, QFont, QFontMetrics, QColor, QPalette, QImage)
        from modules.nesting.pdf_report import plate_html, report_html
        writer = QPdfWriter(str(temporary)); writer.setResolution(96); writer.setPageSize(QPageSize(QPageSize.A4))
        writer.setPageMargins(QMarginsF(12,12,12,12), QPageLayout.Millimeter)
        writer.setTitle(project.name); writer.setCreator('GOKWORKS')
        # Give Qt a real page size before layout so tables wrap and paginate as
        # tables, rather than cutting a single long document at arbitrary rows.
        footer_height = 28
        page_height = writer.height()-footer_height
        body_font = QFont('Arial'); body_font.setPointSizeF(10.5)
        placeholder = QImage(1,1,QImage.Format_ARGB32)
        placeholder.fill(Qt.transparent)
        def text_document(html):
            document = QTextDocument()
            document.setDocumentMargin(0)
            document.setDefaultFont(body_font)
            document.documentLayout().setPaintDevice(writer)
            document.setPageSize(QSizeF(writer.width(),page_height))
            document.addResource(QTextDocument.ImageResource,QUrl('plate-diagram'),placeholder)
            document.setHtml(html)
            return document

        documents = []
        plate_numbers = {}
        if not production_only:
            documents.append((text_document(report_html(project,result,totals)),None,None))
        for sheet in totals['sheets']:
            check_cancel(stop)
            key = sheet['id'],sheet['number']
            plate_numbers[key] = sheet['plate']
            document = text_document(plate_html(sheet,parts[sheet['plate']],cam.get(key),writer.width()-2))
            block = document.begin()
            while block.isValid():
                if block.text() == '\ufffc':
                    diagram = document.documentLayout().blockBoundingRect(block)
                    documents.append((document,diagram,key))
                    break
                block = block.next()
            else:
                raise RuntimeError('Levha çizimi için PDF alanı oluşturulamadı.')
        context = QAbstractTextDocumentLayout.PaintContext()
        for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
            context.palette.setColor(role, QColor('#17212b'))
        pages = sum(doc.pageCount() for doc,_,_ in documents)
        painter = QPainter(writer)
        try:
            def white_page():
                # Paint the actual paper, including margins. QtPdf renders
                # unpainted PDF regions as transparent; PDF consumers should
                # always receive a white production report.
                layout = writer.pageLayout()
                full = layout.fullRectPixels(writer.resolution())
                area = layout.paintRectPixels(writer.resolution())
                painter.fillRect(QRectF(-area.x(), -area.y(), full.width(), full.height()), QColor('#ffffff'))

            def footer(number, key):
                painter.setPen(QColor('#334155')); painter.setFont(QFont('Arial', 9))
                page_number = f'Sayfa {number} / {pages}'
                stamp = f'Levha {plate_numbers[key]:03d} · {project.name}' if key else f'Nesting · {project.name}'
                metrics = QFontMetrics(painter.font(),writer)
                stamp = metrics.elidedText(stamp,Qt.ElideRight,writer.width()-metrics.horizontalAdvance(page_number)-16)
                painter.drawText(QRectF(0, writer.height()-22, writer.width(), 22),
                                 Qt.AlignVCenter | Qt.AlignRight, page_number)
                painter.drawText(QRectF(0, writer.height()-22, writer.width(), 22),
                                 Qt.AlignVCenter | Qt.AlignLeft, stamp)

            number = 0
            for document,diagram,key in documents:
                for index in range(document.pageCount()):
                    check_cancel(stop)
                    if number and not writer.newPage(): raise RuntimeError('PDF sayfası oluşturulamadı.')
                    number += 1
                    white_page()
                    offset = index*page_height
                    painter.save()
                    painter.setClipRect(QRectF(0,0,writer.width(),page_height))
                    painter.translate(0,-offset)
                    context.clip = QRectF(0,offset,writer.width(),page_height)
                    document.documentLayout().draw(painter,context)
                    if diagram is not None and context.clip.intersects(diagram):
                        draw_sheet(painter,diagram,project,result,key)
                    painter.restore()
                    footer(number,key)
        finally: painter.end()
        writer = None  # Release the PDF device before inspecting its completed file.
        content = temporary.read_bytes()
        if not content.startswith(b'%PDF-') or b'%%EOF' not in content[-1024:]: raise ValueError('PDF doğrulanamadı.')
    return atomic_write(path, write, overwrite=overwrite, stop=stop)
