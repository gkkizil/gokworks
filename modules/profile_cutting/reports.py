"""Stock, offcut, ledger, purchase-need, valuation and cut-plan exports (CSV with ; or XLSX).

Only what the reader uses: columns empty in every row are left out, dates are dd.mm.yyyy,
numbers are numbers, and the Excel sheets size their columns to the text they hold.
"""
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from .inventory.models import IN_STOCK, RESERVED
from shared.report_style import day, drop_empty, local_time, table


def _number(value):
    """'6000' / '12.5' -> Decimal; anything else unchanged (ledger values are stored as text)."""
    try:
        return Decimal(str(value)) if str(value).strip() not in ('', 'None') else None
    except Exception:
        return value


def _csv_value(value):
    if isinstance(value, (Decimal, float)):
        text = format(Decimal(str(value)).normalize(), 'f') if isinstance(value, Decimal) else repr(value)
        return text.replace('.', ',')
    return '' if value is None else value


def _write(path, title, headers, rows, *, formats=None, totals=(), keep=(), hidden=()):
    path = Path(path)
    headers, rows, used = drop_empty(headers, rows, keep)
    totals = [[t[i] if i < len(t) else None for i in used] for t in totals]
    if path.suffix.lower() == '.xlsx':
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
        book = Workbook(); sheet = book.active; sheet.title = title[:31]
        table(sheet, headers, rows, formats=formats, totals=totals, title=title)
        for name in hidden:
            if name in headers:
                sheet.column_dimensions[get_column_letter(headers.index(name) + 1)].hidden = True
        temporary = path.with_suffix('.tmp.xlsx'); book.save(temporary); temporary.replace(path)
    else:
        temporary = path.with_suffix(path.suffix+'.tmp')
        with open(temporary, 'w', newline='', encoding='utf-8-sig') as handle:
            writer = csv.writer(handle, delimiter=';')
            writer.writerow(headers)
            for row in [*rows, *totals]:
                writer.writerow([_csv_value(v) for v in row])
        temporary.replace(path)
    return path


def _names(inventory):
    return {p.id: p for p in inventory.profiles()}


def stock_list(inventory, path):
    names = _names(inventory)
    rows = []
    for b in inventory.bars():
        p = names[b.profile_id]
        metres = Decimal(b.length)*b.count/1000
        kg = metres*Decimal(p.kg_per_m) if p.kg_per_m else None
        rows.append([p.code, p.section, p.material, p.surface, Decimal(b.length), b.count, b.reserved, b.available,
                     metres, kg, b.location, b.lot, day(b.received), _number(b.unit_cost) if b.unit_cost else None])
    weights = [r[9] for r in rows if r[9] is not None]
    totals = [['', 'TOPLAM', '', '', None, sum(r[5] for r in rows), sum(r[6] for r in rows), sum(r[7] for r in rows),
               sum((r[8] for r in rows), Decimal(0)), sum(weights, Decimal(0)) if weights else None]] if rows else []
    return _write(path, 'Stok listesi', ['Kod', 'Profil', 'Malzeme', 'Yüzey', 'Boy mm', 'Adet', 'Rezerve', 'Kullanılabilir',
                                         'Toplam m', 'kg', 'Konum', 'Lot / döküm no', 'Giriş tarihi', 'Birim maliyet TL'],
                  rows, totals=totals, formats={'Boy mm': 'length', 'Adet': 'int', 'Rezerve': 'int',
                                                'Kullanılabilir': 'int', 'Toplam m': 'metres', 'kg': 'kg',
                                                'Birim maliyet TL': 'money'})


def offcut_list(inventory, path, today=None):
    names, today = _names(inventory), today or date.today()
    rows = []
    for c in inventory.offcuts(statuses=(IN_STOCK, RESERVED)):
        p = names[c.profile_id]
        age = (today - date.fromisoformat(c.created[:10])).days if c.created else None
        rows.append([c.number, p.section, p.material, Decimal(c.length), c.location, c.source_project,
                     day(c.created[:10]), age, c.status])
    return _write(path, 'Artık listesi', ['Artık no', 'Profil', 'Malzeme', 'Boy mm', 'Konum', 'Kaynak iş emri',
                                          'Oluşma tarihi', 'Yaş (gün)', 'Durum'], rows,
                  formats={'Boy mm': 'length', 'Yaş (gün)': 'int'})


def ledger(inventory, path, start=None, end=None):
    names = _names(inventory)
    rows = []
    for m in reversed(inventory.ledger(start=start, end=end)):
        p = names.get(m.profile_id)
        note = ' · '.join(x for x in (m.description, 'ters kayıt (geri alma)' if m.reverses else '') if x)
        rows.append([day(m.time), m.user, m.kind, m.project, p.name if p else '', _number(m.length),
                     _number(m.quantity), note])
    return _write(path, 'Hareket defteri', ['Tarih', 'Kullanıcı', 'Hareket', 'Proje / iş emri', 'Profil', 'Boy mm',
                                            'Miktar', 'Açıklama'], rows, formats={'Boy mm': 'length'})


SHEET_LEDGER_COLUMNS = (('Tarih', 'time'), ('Kullanıcı', 'user'), ('Hareket', 'kind'),
                        ('Proje / iş emri', 'project'), ('Miktar · adet', 'quantity'), ('Açıklama', 'description'))


def sheet_ledger_rows(movements):
    return [dict(time=local_time(m.time), user=m.user, kind=m.kind, project=m.project,
                 quantity=_number(m.quantity), description=m.description) for m in movements]


def export_sheet_ledger(path, rows):
    """Export the sheet movements shown in Nesting using the stock report formats."""
    headings = [title for title, _ in SHEET_LEDGER_COLUMNS]
    return _write(path, 'Sac stok hareketleri', headings,
                  [[row[key] for _, key in SHEET_LEDGER_COLUMNS] for row in rows],
                  formats={'Miktar · adet': 'int'}, keep=headings)

def purchase_needs(inventory, path, plan=None):
    """Bars to buy for the current plan plus profiles below their minimum stock."""
    from .fmt import tr
    rows = []
    if plan is not None:
        needs = {}
        for bar in plan.bars:
            if not bar.stock_id:
                key = (bar.label_profile, bar.label_material, bar.stock_length or plan.stock_length)
                needs[key] = needs.get(key, 0) + 1
        for (section, material, length), count in sorted(needs.items()):
            p = inventory.find_profile(section, material)
            rows.append(['Kesim planı', section, material, Decimal(length), count, p.supplier if p else '', ''])
    for row in inventory.critical():
        p = row['profile']
        level = row['available_m'] if p.min_unit == 'm' else row['available_pieces']
        rows.append([f'Kritik stok ({row["state"]})', p.section, p.material,
                     Decimal(p.purchase_lengths[0]) if p.purchase_lengths else None, None, p.supplier,
                     f'Mevcut {tr(level, 2)} {p.min_unit} · minimum {tr(p.min_level, 2)} {p.min_unit}'])
    return _write(path, 'Satın alma', ['Neden', 'Profil', 'Malzeme', 'Boy mm', 'Adet', 'Tedarikçi', 'Not'], rows,
                  formats={'Boy mm': 'length', 'Adet': 'int'}, keep=('Neden', 'Profil', 'Malzeme', 'Boy mm', 'Adet'))


def valuation(inventory, path):
    rows = []
    for r in inventory.summary():
        p = r['profile']
        rows.append([p.code, p.section, p.material, r['metres'], r['kg'], r['value'], r['offcuts'], r['state']])
    totals = inventory.totals()
    total = [['', 'TOPLAM', '', totals['metres'] or 0, totals['kg'], totals['value'], totals['offcuts'], '']]
    return _write(path, 'Stok değeri', ['Kod', 'Profil', 'Malzeme', 'Stok m', 'Ağırlık kg', 'Değer TL', 'Artık adedi',
                                        'Durum'], rows, totals=total,
                  formats={'Stok m': 'metres', 'Ağırlık kg': 'kg', 'Değer TL': 'money', 'Artık adedi': 'int'})


def count_sheet(inventory, path):
    """Counting template: fill the 'Sayılan' column and import it back (Tür / Kayıt stay hidden)."""
    names = _names(inventory)
    rows = [['bar', b.id, names[b.profile_id].name, Decimal(b.length), b.location, b.count, '']
            for b in inventory.bars(include_empty=True)]
    rows += [['offcut', c.id, f'{c.number} · {names[c.profile_id].name}', Decimal(c.length), c.location, 1, '']
             for c in inventory.offcuts(statuses=(IN_STOCK,))]
    headers = ['Tür', 'Kayıt', 'Profil', 'Boy mm', 'Konum', 'Kayıtlı', 'Sayılan']
    return _write(path, 'Sayım listesi', headers, rows, keep=headers, hidden=('Tür', 'Kayıt'),
                  formats={'Boy mm': 'length', 'Kayıtlı': 'int'})


def cut_plan(plan, path, inventory=None):
    """The computed plan, one row per cut: which bar, where it comes from, cut order, length, angles."""
    from .patterns import source_resolver
    from .widgets import bar_length
    resolve = source_resolver(inventory)
    rows = []
    for index, bar in enumerate(plan.bars, 1):
        source = resolve(bar)
        for order, cut in enumerate(bar.cuts, 1):
            last = order == len(bar.cuts)
            rows.append([index, bar.label_profile, bar.label_material, bar_length(plan, bar), source, order,
                         Decimal(cut.length), Decimal(cut.allowance) or None,
                         _number(cut.angle1) if cut.angle1 else None, _number(cut.angle2) if cut.angle2 else None,
                         Decimal(bar.remaining) if last else None,
                         'Çevir · ortak gönye' if getattr(cut, 'flip', False) else '',
                         Decimal(cut.saving) if getattr(cut, 'saving', '') else None])
    return _write(path, 'Kesim planı', ['Çubuk', 'Profil', 'Malzeme', 'Çubuk boyu mm', 'Nereden', 'Sıra',
                                        'Parça boyu mm', 'İlave mm', 'Açı 1 °', 'Açı 2 °', 'Artan mm', 'Çevir', 'Gönye kazancı mm'], rows,
                  formats={'Çubuk': 'int', 'Çubuk boyu mm': 'length', 'Sıra': 'int', 'Parça boyu mm': 'length',
                           'İlave mm': 'length', 'Açı 1 °': 'length', 'Açı 2 °': 'length', 'Artan mm': 'length'},
                  keep=('Çubuk', 'Profil', 'Parça boyu mm'))


def read_count_sheet(path):
    """{('bar'|'offcut', id): counted} from a filled count sheet; blank cells are skipped."""
    path = Path(path)
    if path.suffix.lower() == '.xlsx':
        from openpyxl import load_workbook
        rows = list(load_workbook(path, read_only=True, data_only=True).active.iter_rows(values_only=True))
    else:
        with open(path, newline='', encoding='utf-8-sig') as handle:
            rows = list(csv.reader(handle, delimiter=';'))
    if not rows or [str(x or '').strip() for x in rows[0][:7]] != ['Tür', 'Kayıt', 'Profil', 'Boy mm', 'Konum',
                                                                      'Kayıtlı', 'Sayılan']:
        raise ValueError('Bu dosya GOKWORKS sayım listesi değil. Önce “Sayım listesini dışa aktar” ile şablon alın.')
    counted = {}
    for row in rows[1:]:
        if len(row) < 7 or row[6] in (None, ''): continue
        kind, ref = str(row[0]).strip(), row[1]
        if kind not in ('bar', 'offcut'): continue
        try:
            counted[(kind, int(ref))] = int(float(str(row[6]).replace(',', '.')))
        except ValueError:
            raise ValueError(f'Sayılan değer tam sayı olmalı: {row[6]}') from None
    return counted
