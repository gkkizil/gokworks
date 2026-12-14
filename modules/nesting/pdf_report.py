"""Print-only document layout; application palettes never define PDF colors."""

from collections import defaultdict
from html import escape
import re

from shared.report_style import local_time
from modules.nesting.report import time_note


def _text(value):
    # Qt's rich-text tables do not break long identifiers at arbitrary letters.
    # Give hashes/codes safe wrapping points without changing the saved project.
    value = re.sub(r'\S{25,}', lambda m: '\u200b'.join(
        m[0][i:i+16] for i in range(0, len(m[0]), 16)), str(value))
    return escape(value).replace('\n', '<br>')


def _number(value, places=3):
    return f'{value:.{places}f}'.rstrip('0').rstrip('.')


def _table(headers, widths, rows):
    head = ''.join(f'<th width="{width}%">{_text(title)}</th>' for title, width in zip(headers, widths))
    body = ''.join('<tr>'+''.join(f'<td>{_text(cell)}</td>' for cell in row)+'</tr>' for row in rows)
    return f'<table width="100%" cellspacing="0" cellpadding="4"><thead><tr>{head}</tr></thead>{body}</table>'


def _metrics(rows):
    cells = []
    for index in range(0, len(rows), 2):
        pair = rows[index:index+2]
        cells.append('<tr>'+''.join(f'<td width="32%">{_text(key)}</td><td width="18%"><b>{_text(value)}</b></td>'
                                   for key, value in pair)+('</tr>' if len(pair) == 2 else '<td colspan="2"></td></tr>'))
    return '<table width="100%" cellspacing="0" cellpadding="5">'+''.join(cells)+'</table>'


def plate_html(sheet, parts, cam, diagram_width):
    """One printable production card, with a reserved area for vector contours."""
    name = f"{sheet['name']} · {sheet['material']} · {sheet['width']:g} × {sheet['height']:g} × {sheet['thickness']:g} mm"
    source = 'Doğrulanmış telafili takım yolu' if cam is not None else 'Nominal kontur hesabı'
    if cam is None:
        length = sum(part['perimeter'] for part in parts)
        pierces = sum(part['piercings'] for part in parts)
        cut_cost = sum(part['cut_cost'] for part in parts)
        pierce_cost = sum(part['piercing_cost'] for part in parts)
        duration = sheet['cut_minutes']
        duration = f'{duration*60:.1f} sn' if duration is not None else '—'
        length_note = f"{length/1000:.3f} m kesim · {pierces} delme · Tahmini süre {duration}"
    else:
        cut_cost, pierce_cost = cam['cut_cost'], cam['pierce_cost']
        seconds = cam['total_seconds']
        duration = f'{seconds:.1f} sn' if seconds is not None else '—'
        length_note = (f"{cam['cut_mm']/1000:.3f} m kesim · {cam['rapid_mm']/1000:.3f} m boş hareket"
                       f" · {cam['pierces']} delme · Tahmini süre {duration}")

    groups = defaultdict(list)
    for part in parts:
        groups[part['id']].append(part)
    stock_cost = sheet['material_cost']
    text = ['''<html><head><style>
        body { color:#17212b; font-family:Arial; font-size:10.5pt; }
        h1 { font-size:21pt; margin:0 0 7px 0; color:#132b40; }
        h2 { font-size:12pt; margin:11px 0 6px 0; color:#132b40; }
        p { margin:5px 0; }
        th { background-color:#183348; color:#ffffff; text-align:left; }
        td { border:1px solid #d4dce4; vertical-align:top; }
        .secondary { color:#405266; }
        </style></head><body>''',
        f"<h1>Levha {sheet['plate']:03d} · Üretim föyü</h1>",
        f"<p class='secondary'>{_text(name)} · Stok no {sheet['number']}</p>",
        f'<p><img src="plate-diagram" width="{diagram_width}" height="330"></p>',
        _metrics([
            ('Parça adedi', len(parts)), ('Alan verimi', f"%{sheet['efficiency']:.2f}"),
            ('Brüt alan', f"{sheet['gross_area']/1e6:.4f} m²"), ('Net parça alanı', f"{sheet['net_area']/1e6:.4f} m²"),
            ('Fire alanı', f"{sheet['waste_area']/1e6:.4f} m²"), ('Fire ağırlığı', f"{sheet['waste_weight']:.3f} kg"),
            ('Levha malzemesi', f"{stock_cost:.2f} TL"), ('Kesim', f'{cut_cost:.2f} TL'),
            ('Delme', f'{pierce_cost:.2f} TL'), ('Doğrudan levha maliyeti', f"{stock_cost+float(cut_cost+pierce_cost):.2f} TL"),
        ]),
        f"<p><b>{source}</b> · {length_note}</p>",
        '<h2>Levha parça listesi</h2>',
        _table(('Parça kodu','Adet','Net alan mm²','Net ağırlık kg'), (49,11,20,20),
               ((rows[0]['code'], len(rows), f"{sum(p['area'] for p in rows):.1f}", f"{sum(p['weight'] for p in rows):.3f}")
                for rows in groups.values())),
        '<p class="secondary">Çizim nominal konturları gösterir. Fire alanı, net parça alanı dışında kalan '
        'levha alanıdır. Doğrudan maliyet malzeme, kesim ve delmeyi kapsar.</p>',
        '</body></html>']
    return ''.join(text)


def report_html(project, result, totals):
    """A concise production report; full provenance remains in JSON and Excel."""
    text = ['''<html><head><style>
        body, p, h1, h2, h3, table, th, td { color: #17212b; }
        body { background-color: #ffffff; font-family: Arial; font-size: 10.5pt; }
        h1 { font-size: 19pt; margin-bottom: 8px; }
        h2 { font-size: 13pt; margin-top: 18px; margin-bottom: 8px; page-break-after: avoid; }
        h3 { font-size: 11pt; margin-bottom: 6px; page-break-after: avoid; }
        p { margin-top: 5px; margin-bottom: 7px; }
        table { border-collapse: collapse; font-size: 10.5pt; }
        th { background-color: #e8edf2; font-weight: bold; text-align: left; }
        td, th { border: 1px solid #bac3cd; vertical-align: top; }
        .page { page-break-before: always; }
        .total { font-size: 14pt; font-weight: bold; }
        </style></head><body><h1>Nesting ve sac maliyeti</h1>''',
        f'<p><b>Proje:</b> {_text(project.name)}<br><b>Hesap zamanı:</b> {_text(local_time(result.timestamp))}</p>',
        '<p>Geometri kontrolü geçti. En iyi bulunan yerleşimdir; optimum garantisi yoktur.</p>',
        '<p><b>Delik içi yerleşim:</b> Otomatik. '
        'Delik içindeki küçük parçalar çevrelerindeki delik kesilmeden önce kesilmelidir. '
        'DXF yanındaki KESIM-SIRASI.csv sırasını CAM içinde uygulayın.</p>',
        '<h2>Üretim özeti</h2>']
    text.append(_metrics([
        ('Parça adedi', totals['part_count']), ('Kullanılan levha', totals['sheet_count']),
        ('Brüt ağırlık kg', _number(totals['gross_weight'])), ('Net ağırlık kg', _number(totals['net_weight'])),
        ('Fire ağırlığı kg', _number(totals['waste_weight'])), ('Fire %', f"{100-totals['efficiency']:.2f}"),
        ('Alan verimi %', f"{totals['efficiency']:.2f}"), ('Kontur / piercing adedi', totals['piercing_count']),
        ('Kesim uzunluğu m', _number(totals['cut_length_m']))]))
    text.append('<h2>Maliyet özeti</h2>')
    if result.cam_record is not None:
        text.append('<p>Bu teklif özeti nominal konturları esas alır. '
                    'Telafili takım yoluna ait kesim ve delme tahmini levha föylerindedir.</p>')
    text.append(_metrics([(title, f'{totals[key]:.2f}') for title, key in [
        ('Malzeme maliyeti TL', 'material_cost'), ('Net malzeme karşılığı TL', 'net_material_value'),
        ('Fire malzeme karşılığı TL', 'waste_material_value'), ('Kesim TL', 'cut_cost'),
        ('Piercing TL', 'piercing_cost'), ('Büküm TL', 'bend_cost'), ('Hazırlık TL', 'setup'), ('Sabit gider TL', 'fixed'),
        ('Kâr TL', 'profit'), ('KDV TL', 'vat')]]))
    text.append(f'<p class="total">Genel toplam TL: {totals["total"]:.2f}</p>')
    if any(r['source'] == 'tablo' for r in totals['price_rows']):
        text.append('<h3>Kalınlığa göre kesim fiyatları</h3>')
        text.append(_table(['Malzeme / kalınlık', 'Kaynak', 'Kesim m', 'Kontur', 'TL/m', 'TL/delme',
                            'Delme sn', 'Kesim TL', 'Delme TL'],
                           [20, 10, 10, 8, 9, 10, 9, 12, 12],
                           [(r['parts'] if r['source'] != 'tablo' else f"{r['material']} · {r['thickness']:g} mm",
                             r['source'], _number(r['cut_length_m'], 2), r['piercing_count'], _number(r['cut_price_m'], 2),
                             _number(r['piercing_price'], 2),
                             _number(r['piercing_seconds'], 2) if r['piercing_seconds'] is not None else '—',
                             f"{r['cut_cost']:.2f}", f"{r['piercing_cost']:.2f}")
                            for r in totals['price_rows']]))
    if totals.get('price_fallback'):
        text.append('<p><b>Tek fiyata düşen parçalar:</b> ' + _text('; '.join(totals['price_fallback']))
                    + '. Kalınlık fiyat tablosunda satırı olmadığı için maliyet formundaki tek fiyat kullanıldı.</p>')

    text.append('<h2 class="page">Parça özeti</h2>')
    for p in totals['part_summary']:
        text.append(f'<h3>{_text(p["code"])}</h3>')
        if p['description']:
            text.append(f'<p>{_text(p["description"])}</p>')
        text.append(_metrics([
            ('Malzeme / kalınlık', f"{p['material']} / {p['thickness']:g} mm"), ('Adet', p['quantity']),
            ('Tek parça kg', f"{p['weight']:.3f}"), ('Toplam kg', f"{p['total_weight']:.3f}"),
            ('Net alan mm² / adet', f"{p['area']:.0f}"), ('Dağıtılmış malzeme TL', f"{p['allocation']:.2f}"),
            ('Kesim TL', f"{p['cut_cost']:.2f}"), ('Delme TL', f"{p['piercing_cost']:.2f}"),
            ('Büküm TL' + (f" · {p['bend_count']} büküm" if p.get('bend_count') is not None else ''), f"{p['bend_cost']:.2f}"),
            ('Hazırlık ve sabit gider payı TL', f"{p['setup_share']:.2f}"), ('Kâr + KDV TL', f"{p['profit_share']+p['vat_share']:.2f}"),
            ('Toplam TL', f"{p['total']:.2f}"), ('Birim fiyat TL', f"{p['unit_price']:.2f}")]))
        text.append(f'<p><b>Levhalar:</b> {_text(p["sheets"])}</p>')

    text.append('<h2>Yerleşim ayarları ve hesap notları</h2>')
    text.append(_metrics([
        ('Kenar payı mm', _number(project.options.margin)), ('Bitmiş parça aralığı mm', _number(project.options.gap)),
        ('Kerf mm', _number(project.options.kerf)),
        ('Hadde yönü', 'Sac eksenine hizalı' if project.options.grain_locked else 'Parça ayarına göre'),
        ('Aynalı yerleşen', str(sum(row.mirrored for row in result.placements)))]))
    text.append('<p><b>Kerf:</b> Nominal kontur; CAM kesim yolu telafisi uygulanmadı. '
                'Mesafe max(aralık, kerf) + eğri hata payları. Uygun delik içleri otomatik kullanılır.</p>'
                '<p><b>Maliyet dağıtımı:</b> Her levhanın satın alma bedeli, yerleşen parçaların net alanı '
                'oranında dağıtılır; toplam kuruşu kuruşuna korunur.</p>'
                '<p><b>Kalıntılar:</b> Delikler dahil bütün boş alan fire/kalan alanıdır. '
                'Yeniden kullanım veya hurda kredisi düşülmedi.</p>'
                f'<p><b>Süre tahmini:</b> {_text(time_note(totals))}</p>')
    timed = [s for s in totals['sheets'] if s.get('cut_minutes') is not None]
    if timed:
        text.append(_table(['Plaka', 'Tahmini kesim süresi dk'], [50, 50],
                           [(f"{s['plate']}. plaka", f"{s['cut_minutes']:.1f}") for s in timed]))

    text.append('<h2>Malzeme yoğunlukları</h2>')
    used_materials = {project.part(p.part_id).material for p in result.placements}
    text.append(_table(['Malzeme', 'Yoğunluk kg/m³'], [65, 35],
                       [(m.name, _number(m.density)) for m in project.materials if m.id in used_materials]))
    text.append('<p>Yoğunluklar yaklaşık başlangıç değerleridir. Kaynak kayıtları proje dosyasında '
                've Excel raporunun Malzemeler sayfasında korunur.</p>')
    text.append('<h2 class="page">Yerleşen örnekler</h2>')
    text.append('<p>Malzeme ve kalınlık parça özetindedir. Plaka numaraları çizim sayfalarıyla aynıdır. '
                'Maliyet, levha malzeme bedelinin örneğe ayrılan payıdır.</p>')
    text.append(_table(['Parça / örnek', 'Plaka', 'Net kg', 'Net alan mm²', 'Malzeme TL'],
                       [35, 10, 18, 20, 17],
                       [(f"{p['code']} #{p['instance']}", p['plate'], f"{p['weight']:.3f}",
                         f"{p['area']:.0f}", f"{p['allocation']:.2f}") for p in totals['parts']]))
    text.append('</body></html>')
    return ''.join(text)
