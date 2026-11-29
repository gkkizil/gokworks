"""Stock, offcut, ledger, purchase-need and valuation exports (CSV with ; or XLSX)."""
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from .inventory.models import IN_STOCK, RESERVED


def _write(path, title, headers, rows):
    path = Path(path)
    if path.suffix.lower() == '.xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font
        book = Workbook(); sheet = book.active; sheet.title = title[:31]
        sheet.append(headers)
        for cell in sheet[1]: cell.font = Font(bold=True)
        for row in rows:
            sheet.append([float(v) if isinstance(v, Decimal) else v for v in row])
        for column in sheet.columns:
            width = max(len(str(c.value or '')) for c in column)
            sheet.column_dimensions[column[0].column_letter].width = min(48, max(10, width+2))
        sheet.freeze_panes = 'A2'
        temporary = path.with_suffix('.tmp.xlsx'); book.save(temporary); temporary.replace(path)
    else:
        temporary = path.with_suffix(path.suffix+'.tmp')
        with open(temporary, 'w', newline='', encoding='utf-8-sig') as handle:
            writer = csv.writer(handle, delimiter=';')
            writer.writerow(headers)
            for row in rows:
                writer.writerow([str(v).replace('.', ',') if isinstance(v, Decimal) else v for v in row])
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
        kg = metres*Decimal(p.kg_per_m) if p.kg_per_m else ''
        rows.append([p.code, p.section, p.material, p.surface, Decimal(b.length), b.count, b.reserved, b.available,
                     metres, kg, b.location, b.lot, b.received, b.unit_cost])
    return _write(path, 'Stok', ['Kod', 'Profil', 'Malzeme', 'Yüzey', 'Boy mm', 'Adet', 'Rezerve', 'Kullanılabilir',
                                 'Toplam m', 'kg', 'Konum', 'Lot/Heat', 'Giriş', 'Birim maliyet TL'], rows)


def offcut_list(inventory, path, today=None):
    names, today = _names(inventory), today or date.today()
    rows = []
    for c in inventory.offcuts(statuses=(IN_STOCK, RESERVED)):
        p = names[c.profile_id]
        age = (today - date.fromisoformat(c.created[:10])).days if c.created else ''
        rows.append([c.number, p.section, p.material, Decimal(c.length), c.location, c.source_project, c.source_bar,
                     c.created[:10], age, c.status])
    return _write(path, 'Artıklar', ['Artık no', 'Profil', 'Malzeme', 'Boy mm', 'Konum', 'Kaynak proje',
                                     'Kaynak çubuk', 'Oluşma', 'Yaş gün', 'Durum'], rows)


def ledger(inventory, path, start=None, end=None):
    names = _names(inventory)
    rows = []
    for m in reversed(inventory.ledger(start=start, end=end)):
        p = names.get(m.profile_id)
        rows.append([m.time.replace('T', ' '), m.user, m.kind, m.project, p.name if p else '', m.length, m.quantity,
                     m.description, m.operation[:8], 'Evet' if m.reverses else ''])
    return _write(path, 'Hareketler', ['Tarih', 'Kullanıcı', 'Hareket', 'Proje / iş emri', 'Profil', 'Boy mm',
                                       'Miktar', 'Açıklama', 'İşlem', 'Ters kayıt'], rows)


def purchase_needs(inventory, path, plan=None):
    """Bars to buy for the current plan plus profiles below their minimum stock."""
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
                     Decimal(p.purchase_lengths[0]) if p.purchase_lengths else '', '', p.supplier,
                     f'Mevcut {level} {p.min_unit}, minimum {p.min_level} {p.min_unit}'])
    return _write(path, 'Satın alma', ['Neden', 'Profil', 'Malzeme', 'Boy mm', 'Adet', 'Tedarikçi', 'Not'], rows)


def valuation(inventory, path):
    rows = []
    for r in inventory.summary():
        p = r['profile']
        rows.append([p.code, p.section, p.material, r['metres'], r['kg'] if r['kg'] is not None else '',
                     r['value'] if r['value'] is not None else '', r['offcuts'], r['state']])
    totals = inventory.totals()
    rows.append(['', 'TOPLAM', '', totals['metres'] or 0, totals['kg'] if totals['kg'] is not None else '',
                 totals['value'] if totals['value'] is not None else '', totals['offcuts'], ''])
    return _write(path, 'Stok değeri', ['Kod', 'Profil', 'Malzeme', 'Metre', 'kg', 'Değer TL', 'Artık adet', 'Durum'],
                  rows)


def count_sheet(inventory, path):
    """Counting template: fill the 'Sayılan' column and import it back."""
    names = _names(inventory)
    rows = [['bar', b.id, names[b.profile_id].name, Decimal(b.length), b.location, b.count, '']
            for b in inventory.bars(include_empty=True)]
    rows += [['offcut', c.id, f'{c.number} · {names[c.profile_id].name}', Decimal(c.length), c.location, 1, '']
             for c in inventory.offcuts(statuses=(IN_STOCK,))]
    return _write(path, 'Sayım', ['Tür', 'Kayıt', 'Profil', 'Boy mm', 'Konum', 'Kayıtlı', 'Sayılan'], rows)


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
