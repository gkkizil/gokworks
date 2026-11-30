"""Unicode PDF and XLSX reports with source provenance and explicit assumptions."""

from html import escape
from pathlib import Path

from modules.tolerance_stack.calculator import check_cancel
from modules.tolerance_stack.models import fmt, serializable
from modules.tolerance_stack.storage import atomic_write, check_sources
from shared.report_style import (autofit, band, drop_empty, local_time, pdf_heading, pdf_note, pdf_pairs, pdf_table,
                                 print_setup, style_header, yes_no, PDF_CSS, pdf_document)


CODES={'linear':'Doğrusal','horizontal':'Yatay','vertical':'Dikey','ordinate':'Ordinat','diameter':'Çap',
       'radius':'Yarıçap','angle':'Açı','reference':'Referans','basic':'Temel (BASIC)','arc':'Yay','chamfer':'Pah',
       'gdt':'Geometrik tolerans','unknown':'Bilinmiyor','manual':'Elle girildi','manual_override':'Elle düzeltildi',
       'solidworks':'SolidWorks çizimi','iso_286':'ISO 286','normal':'Normal','uniform':'Düzgün','triangular':'Üçgensel',
       'inherit':'Varsayılan','worst_case':'Worst-Case','rss':'Worst-Case + RSS','all':'Worst-Case + RSS + Monte Carlo'}


def readable(value):
    """Internal codes ('linear', 'manual', 'rss' …) as the words the UI shows."""
    return CODES.get(value, value) if isinstance(value, str) else value


def verdict(value):
    return 'Kriter girilmedi' if value is None else 'Uygun' if value else 'Uygun değil'


def assert_current(project,result,*,stop=None):
    if result is None or result.project_digest!=project.fingerprint() or project.confirmed_digest!=project.fingerprint():
        raise ValueError('Sonuç güncel değil; zinciri doğrulayıp yeniden hesaplayın.')
    check_sources(project,stop=stop)


def summary_rows(project,result):
    rows=[('Analiz',project.name),('Kritik ölçü',project.critical),('Zincir başlangıcı / bitişi',project.start+' → '+project.end),
        ('Eksen / ortak datum',project.axis+' / '+project.datum),('Nominal sonuç (mm)',fmt(result.nominal)),
        ('Worst-Case minimum (mm)',fmt(result.minimum)),('Worst-Case maksimum (mm)',fmt(result.maximum)),
        ('Worst-Case değerlendirmesi',verdict(result.worst_case_pass)),('Boşluk / sıkılık',result.kind),
        ('Dağılım merkezi (mm)',fmt(result.mean)),('RSS σ (mm)',fmt(result.sigma)),
        ('RSS minimum (mm)',fmt(result.rss_minimum)),('RSS maksimum (mm)',fmt(result.rss_maximum)),
        ('RSS değerlendirmesi',verdict(result.rss_pass)),
        ('Kabul alt sınırı (mm)','Yok' if project.acceptance_min is None else fmt(project.acceptance_min)),
        ('Kabul üst sınırı (mm)','Yok' if project.acceptance_max is None else fmt(project.acceptance_max)),
        ('Yöntem',readable(project.method)),('Varsayılan dağılım',readable(project.distribution)),('Normal dağılım kesildi',yes_no(project.truncate_normal)),
        ('Giriş / sonuç σ katsayısı',f'{project.input_sigma} / {project.output_sigma}'),
        ('Hesap zamanı',local_time(result.timestamp))]
    if result.monte_carlo:
        mc=result.monte_carlo
        for title,key in [('MC ortalama (mm)','mean'),('MC σ (mm)','sigma'),('MC örnek minimum (mm)','sample_minimum'),
            ('MC örnek maksimum (mm)','sample_maximum'),('Uygunluk oranı','acceptance_rate'),('Tahmini uygunsuzluk (PPM)','ppm'),
            ('Varsayımsal Cp','cp'),('Varsayımsal Cpk','cpk'),('Örnek sayısı','samples'),('Tekrar üretim tohumu','seed')]:
            rows.append((title,mc[key]))
        rows += [('PPM %95 güven aralığı',str(mc['ppm_confidence_95'])),('Kabiliyet yorumu',mc['capability_basis'])]
        rows.extend((f'MC yüzdelik %{p} (mm)',fmt(v)) for p,v in mc['percentiles'].items())
    rows += [('Varsayım',text) for text in result.assumptions]
    return rows


def dimension_rows(project):
    dimensions={d.id:d for d in project.dimensions}
    for index,term in enumerate(project.terms,1):
        d=dimensions[term.dimension_id]
        yield (f'L{index}',d.name,term.direction,fmt(term.factor),term.start,term.end,fmt(d.nominal),fmt(d.lower),fmt(d.upper),
               fmt(d.minimum),fmt(d.maximum),d.tolerance_type,d.kind,term.relation,
               project.distribution if term.distribution=='inherit' else term.distribution,
               '' if term.mean is None else fmt(term.mean),'' if term.sigma is None else fmt(term.sigma),
               '' if term.mode is None else fmt(term.mode),d.source,d.sheet,d.view,d.model,d.configuration,d.api_name or d.id,d.provenance,d.note,
               'Kullanıcı doğruladı' if term.alignment_confirmed else 'İlişki açıklamasında' if term.relation else 'Manuel ölçü')


HEADERS=('Etiket','Ölçü','Yön','Katsayı','Başlangıç','Bitiş','Nominal mm','Alt sapma mm','Üst sapma mm',
         'Minimum mm','Maksimum mm','Tolerans tipi','Tür','Fonksiyonel ilişki','Dağılım','Merkez mm','σ mm','Tepe mm',
         'Kaynak çizim','Sayfa','Görünüm','Model','Konfigürasyon','Ölçü kimliği','Veri kaynağı','Not','Ortak doğrultu / referans kontrolü')


HIDDEN_HEADERS={'Ölçü kimliği'}          # internal API name: not for the reader


def chain_table(project):
    """Dimension-chain headers and rows without internal ids or columns empty in every row."""
    keep=[i for i,h in enumerate(HEADERS) if h not in HIDDEN_HEADERS]
    headers=[HEADERS[i] for i in keep]
    rows=[[readable(row[i]) for i in keep] for row in dimension_rows(project)]
    headers,rows,_=drop_empty(headers,rows,keep=headers[:11])
    return headers,rows


def export_excel(project,result,path,*,overwrite=False,stop=None):
    assert_current(project,result,stop=stop)
    def write(temporary):
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Alignment
        book=Workbook();summary=book.active;summary.title='Analiz sonucu'
        summary.append(('Alan','Değer'))
        for key,value in summary_rows(project,result):
            check_cancel(stop);summary.append((key,value))
        dimensions=book.create_sheet('Ölçü zinciri')
        headers,rows=chain_table(project);dimensions.append(headers)
        for row in rows:
            check_cancel(stop);dimensions.append(row)
        contributions=book.create_sheet('Tolerans katkıları');contributions.append(('Ölçü','Worst-Case %','Varyans %'))
        for c in result.contributions: contributions.append((c.name,c.worst_case_percent,c.variance_percent))
        sources=book.create_sheet('Kaynak çizimler');sources.append(('Dosya','Son değişiklik','Kaydedilmemiş değişiklik','Çizim notları'))
        for source in project.sources:
            sources.append((Path(source.path).name,local_time(source.modified_ns),yes_no(source.dirty),'\n'.join(source.notes)))
        if result.monte_carlo:
            histogram=book.create_sheet('MC histogramı');histogram.append(('Aralık alt mm','Aralık üst mm','Örnek sayısı'))
            h=result.monte_carlo['histogram'];width=(h['maximum']-h['minimum'])/len(h['counts'])
            for i,count in enumerate(h['counts']): histogram.append((h['minimum']+i*width,h['minimum']+(i+1)*width,count))
            for row in histogram.iter_rows(min_row=2,max_col=2):
                for cell in row: cell.number_format='0.0000'
        for row in contributions.iter_rows(min_row=2,min_col=2):
            for cell in row: cell.number_format='0.0'
        for sheet in book:
            sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
            style_header(sheet,1);band(sheet,2,sheet.max_row,sheet.max_column)
            for row in sheet.iter_rows(min_row=2):
                for cell in row:
                    # CAD labels and filenames must remain text, never formulas.
                    if isinstance(cell.value,str): cell.data_type='s'
                    cell.alignment=Alignment(vertical='top',wrap_text=isinstance(cell.value,str) and '\n' in cell.value)
            autofit(sheet);print_setup(sheet,f'Tolerans yığılması · {project.name}',1,sheet.max_column)
        book.save(temporary);book.close()
        check=load_workbook(temporary,read_only=True,data_only=False)
        try:
            if check['Ölçü zinciri'].max_row!=len(project.terms)+1: raise RuntimeError('Excel satır doğrulaması başarısız.')
        finally: check.close()
    return atomic_write(path,write,overwrite=overwrite,stop=stop)


def report_html(project,result,stop=None):
    rows=summary_rows(project,result)
    facts=[(k,v) for k,v in rows if k!='Varsayım']
    assumptions=[v for k,v in rows if k=='Varsayım']
    verdicts=[verdict(result.worst_case_pass),verdict(result.rss_pass)]
    html=[pdf_heading('Tolerans yığılması',project.name,project.critical,local_time(result.timestamp)),
          f'<p class="verdict">Worst-Case: {verdicts[0]} &nbsp;·&nbsp; RSS: {verdicts[1]}</p>',
          '<h2>Sonuç</h2>',pdf_pairs(facts,columns=2),'<h2>Ölçü zinciri · mm</h2>']
    chain=[]
    for row in dimension_rows(project):
        check_cancel(stop)
        chain.append((row[0],row[1],f'{row[2]:+d}',row[3],row[6],row[7],row[8],readable(row[12]),
                       ' · '.join(x for x in (row[18],row[19],row[20]) if x),row[26]))
    html.append(pdf_table(('Etiket','Ölçü','Yön','Katsayı','Nominal','Alt sapma','Üst sapma','Tür','Kaynak','Doğrultu kontrolü'),chain,
                          align=('left','left','right','right','right','right','right','left','left','left')))
    if result.contributions:
        html.append('<h2>Tolerans katkıları</h2>')
        html.append(pdf_table(('Ölçü','Worst-Case %','Varyans %'),
                              [(c.name,f'{c.worst_case_percent:.1f}'.replace('.',','),f'{c.variance_percent:.1f}'.replace('.',','))
                               for c in result.contributions],align=('left','right','right'),widths=(60,20,20)))
    if assumptions:
        html.append('<h2>Varsayımlar</h2>'+''.join(pdf_note(text) for text in assumptions))
    return ''.join(html)


def export_pdf(project,result,path,*,overwrite=False,stop=None):
    assert_current(project,result,stop=stop)
    def write(temporary):
        from PySide6.QtCore import QRectF, QMarginsF, QSizeF, Qt
        from PySide6.QtGui import QPdfWriter,QPageSize,QPainter,QTextDocument,QPageLayout,QFont
        html=report_html(project,result,stop)
        writer=QPdfWriter(str(temporary));writer.setResolution(96);writer.setPageSize(QPageSize(QPageSize.A4))
        writer.setPageMargins(QMarginsF(14,14,14,14),QPageLayout.Millimeter)
        writer.setTitle(project.name);writer.setCreator('GOKWORKS')
        footer_height=24;page_height=writer.height()-footer_height
        document=pdf_document()
        document.documentLayout().setPaintDevice(writer)
        document.setPageSize(QSizeF(writer.width(),page_height))
        document.setHtml(html)
        pages=max(1,document.pageCount())
        painter=QPainter(writer)
        try:
            for index in range(pages):
                check_cancel(stop)
                if index and not writer.newPage(): raise RuntimeError('PDF sayfası oluşturulamadı.')
                offset=index*page_height
                painter.save();painter.setClipRect(QRectF(0,0,writer.width(),page_height));painter.translate(0,-offset)
                # Print colours are fixed: the app's dark-theme palette (light text) must not reach the page.
                from PySide6.QtGui import QAbstractTextDocumentLayout,QColor,QPalette
                context=QAbstractTextDocumentLayout.PaintContext();context.clip=QRectF(0,offset,writer.width(),page_height)
                for role in (QPalette.Text,QPalette.WindowText):context.palette.setColor(role,QColor('#111827'))
                document.documentLayout().draw(painter,context);painter.restore()
                painter.setPen(QColor('#4b5563'));painter.setFont(QFont('Segoe UI',8))
                painter.drawText(QRectF(0,writer.height()-18,writer.width(),18),Qt.AlignLeft|Qt.AlignVCenter,
                                 f'Tolerans yığılması · {project.name}')
                painter.drawText(QRectF(0,writer.height()-18,writer.width(),18),Qt.AlignRight|Qt.AlignVCenter,
                                 f'Sayfa {index+1} / {pages}')
        finally:
            painter.end()
        del writer
        content=temporary.read_bytes()
        if not content.startswith(b'%PDF-') or b'%%EOF' not in content[-1024:]: raise RuntimeError('PDF doğrulanamadı.')
    return atomic_write(path,write,overwrite=overwrite,stop=stop)
