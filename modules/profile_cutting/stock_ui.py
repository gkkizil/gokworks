"""Stock, ledger and catalogue tabs of the profile-cutting page (inventory backed by SQLite)."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtGui import QColor, QPalette, QKeySequence, QShortcut
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QTabWidget, QTableView, QSplitter,
                               QLineEdit, QComboBox, QCheckBox, QMenu, QMessageBox, QInputDialog, QFileDialog,
                               QStyledItemDelegate, QAbstractItemView, QDateEdit, QFrame, QLabel, QSizePolicy)

from gui_qt.components import (label, button, card, configure_view, fit_columns, empty_state, StableScrollArea)
from gui_qt.models import TableModel, FilterProxy, Column
from gui_qt.theme import COLORS
from .fmt import tr, money, length_mm
from .inventory.models import IN_STOCK, RESERVED, PURCHASE, CUT_OUT, OFFCUT_CREATED, SCRAP, COUNT, TRANSFER, \
    RESERVE, RELEASE, MIGRATED, REVERSAL
from .inventory.service import InventoryError, ReversalConflict
from .stock_dialogs import PurchaseDialog, ProfileDialog, CountDialog

STATE_TOKENS = {'Normal': 'success', 'Kritik': 'warning', 'Tükendi': 'danger', 'Rezerve': 'accent',
                'Stokta': 'success', 'Eski': 'warning', 'Aktif': 'accent', 'Pasif': 'muted'}
OLD_OFFCUT_DAYS = 180


class StateDelegate(QStyledItemDelegate):
    """Colours the 'state' cell with the theme's semantic tokens (Normal / Kritik / Tükendi …)."""
    def __init__(self, appearance, key='state', parent=None):
        super().__init__(parent); self.appearance, self.key = appearance, key

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        row = index.data(Qt.UserRole) or {}
        column = index.model().sourceModel().columns[index.column()] if hasattr(index.model(), 'sourceModel') else None
        if not isinstance(row, dict) or column is None or column.key != self.key: return
        token = STATE_TOKENS.get(str(row.get(self.key, '')).split(' ')[0])
        if token:
            color = QColor(COLORS[self.appearance()][token])
            for group in (QPalette.Active, QPalette.Inactive):
                option.palette.setColor(group, QPalette.Text, color); option.palette.setColor(group, QPalette.HighlightedText, color)
            option.font.setBold(True)


class Kpi(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setProperty('card', True)
        layout = QVBoxLayout(self); layout.setContentsMargins(10, 6, 10, 6); layout.setSpacing(0)
        self.caption = label(title, 'muted', wrap=False); self.value = label('—', 'result', wrap=False)
        self.detail = label('', 'muted', wrap=False)
        for w in (self.caption, self.value, self.detail): layout.addWidget(w)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setMinimumWidth(110)
        self.appearance = None

    def set(self, value, detail='', *, tone=None, tip=''):
        # The detail line keeps its height when empty so every card in a row stays the same size;
        # long details are elided and shown whole in the tooltip.
        self.value.setText(value)
        self.full_detail = detail
        self._elide()
        self.setToolTip(tip or detail)
        color = COLORS[self.appearance()][tone] if tone and self.appearance else ''
        self.value.setStyleSheet(f'color: {color};' if color else '')

    def _elide(self):
        text = getattr(self, 'full_detail', '') or ' '
        width = max(40, self.width()-22)
        self.detail.setText(self.detail.fontMetrics().elidedText(text, Qt.ElideRight, width))

    def resizeEvent(self, event):
        super().resizeEvent(event); self._elide()


def kpi_row(*titles, appearance=None):
    widget = QWidget(); grid = QGridLayout(widget); grid.setContentsMargins(0, 0, 0, 0); grid.setSpacing(8)
    cards = [Kpi(t) for t in titles]
    for i, c in enumerate(cards):
        c.appearance = appearance
        grid.addWidget(c, 0, i); grid.setColumnStretch(i, 1)
    widget.cards = cards
    return widget


class StockProxy(FilterProxy):
    """Search text plus material / location / state / 'only critical' filters, all in one pass."""
    def __init__(self, parent=None):
        super().__init__(parent); self.extra = {}

    def set_filter(self, key, value):
        self.beginFilterChange(); self.extra[key] = value; self.endFilterChange(self.Direction.Rows)

    def filterAcceptsRow(self, source_row, source_parent):
        if not super().filterAcceptsRow(source_row, source_parent): return False
        row = self.sourceModel().rows[source_row]
        for key, value in self.extra.items():
            if not value: continue
            if key == 'critical':
                if row.get('state', '').split(' ')[0] not in ('Kritik', 'Tükendi'): return False
            elif key == 'location':
                if value.casefold() not in str(row.get('location', '')).casefold(): return False
            elif str(row.get(key, '')) != value:
                return False
        return True


def table(columns, appearance, *, name, state_key='state', sorting=True):
    model = TableModel(columns)
    proxy = StockProxy(); proxy.setSourceModel(model)
    view = configure_view(QTableView()); view.setModel(proxy); view.setSortingEnabled(sorting)
    view.setSelectionMode(QAbstractItemView.ExtendedSelection)
    view.setItemDelegate(StateDelegate(appearance, state_key, view))
    view.setAccessibleName(name)
    return model, proxy, view


def right(value):
    return value


class InventoryTab(QWidget):
    """Stok: KPI cards, filters, full bars / offcuts / reservations, detail panel and actions."""
    def __init__(self, page):
        super().__init__()
        self.page = page
        appearance = lambda: page.context.appearance
        body = QVBoxLayout(self); body.setContentsMargins(0, 8, 0, 0); body.setSpacing(8)
        self.kpis = kpi_row('Stok değeri', 'Toplam ağırlık', 'Artık', 'Kritik stok', 'Rezerve', appearance=appearance)
        body.addWidget(self.kpis)
        # Toolbar: search + filters, then actions.
        bar = QHBoxLayout(); bar.setSpacing(6)
        self.search = QLineEdit(); self.search.setPlaceholderText('Profil, malzeme, konum, artık no ara…  (Ctrl+F)')
        self.search.setClearButtonEnabled(True); self.search.setAccessibleName('Stokta ara')
        self.material = QComboBox(); self.material.setAccessibleName('Malzeme filtresi')
        self.location = QLineEdit(); self.location.setPlaceholderText('Konum'); self.location.setMaximumWidth(110)
        self.location.setAccessibleName('Konum filtresi')
        self.state = QComboBox(); self.state.addItems(['Tüm durumlar', 'Normal', 'Kritik', 'Tükendi'])
        self.state.setAccessibleName('Durum filtresi')
        self.only_critical = QCheckBox('Sadece kritik')
        bar.addWidget(self.search, 3); bar.addWidget(self.material, 1); bar.addWidget(self.location)
        bar.addWidget(self.state); bar.addWidget(self.only_critical)
        body.addLayout(bar)
        actions = QHBoxLayout(); actions.setSpacing(6)
        self.purchase_button = button('Satın alma girişi', self.purchase, primary=True)
        self.count_button = button('Sayım…', self.count)
        self.scrap_button = button('Hurdaya ayır', self.scrap)
        self.transfer_button = button('Transfer…', self.transfer)
        self.label_button = button('Etiket yazdır…', self.labels)
        self.export_button = button('Dışa aktar')
        menu = QMenu(self.export_button)
        for title, kind in (('Stok listesi…', 'stock'), ('Artık listesi…', 'offcuts'),
                            ('Satın alma ihtiyaç listesi…', 'needs'), ('Stok değer raporu…', 'value')):
            menu.addAction(title, lambda k=kind: self.export(k))
        self.export_button.setMenu(menu)
        self.demo_button = button('Stok demosu', self.demo); self.demo_button.setToolTip('Boş stoğa örnek çubuk ve artık ekler.')
        for b in (self.purchase_button, self.count_button, self.scrap_button, self.transfer_button, self.label_button):
            actions.addWidget(b)
        actions.addStretch(); actions.addWidget(self.demo_button); actions.addWidget(self.export_button)
        body.addLayout(actions)
        # Tables and detail panel.
        self.splitter = QSplitter(Qt.Horizontal); self.splitter.setChildrenCollapsible(False)
        self.views = QTabWidget(); self.views.setDocumentMode(True)
        self.bar_model, self.bar_proxy, self.bar_view = table((
            Column('Profil', 'profile'), Column('Malzeme', 'material'), Column('Boy · mm', 'length', length_mm),
            Column('Adet', 'count'), Column('Toplam · m', 'metres', lambda v: tr(v, 2)),
            Column('Ağırlık · kg', 'kg', lambda v: tr(v, 1)), Column('Konum', 'location'),
            Column('Rezerve', 'reserved'), Column('Kullanılabilir', 'available'), Column('Durum', 'state')),
            appearance, name='Tam boy stok: profil, boy, adet, konum, rezerve ve durum')
        fit_columns(self.bar_view, elastic=6, minimum=60, defaults={0: 110, 1: 80}, autofit=(2, 3, 4, 5, 7, 8, 9))
        empty_state(self.bar_view, 'Stokta tam boy çubuk yok', 'Satın alma girişi ile gelen profilleri ekleyin; '
                    'kesim planı önce bu çubukları kullanır.', 'profile_cutting')
        self.offcut_model, self.offcut_proxy, self.offcut_view = table((
            Column('Artık no', 'number'), Column('Profil', 'profile'), Column('Malzeme', 'material'),
            Column('Boy · mm', 'length', length_mm), Column('Konum', 'location'), Column('Kaynak proje', 'source'),
            Column('Yaş · gün', 'age'), Column('Durum', 'state')),
            appearance, name='Artıklar: artık no, boy, konum, kaynak, yaş ve durum')
        fit_columns(self.offcut_view, elastic=5, minimum=70, defaults={0: 130, 1: 110}, autofit=(3, 4, 6, 7))
        empty_state(self.offcut_view, 'Artık yok', 'Kesim onaylandığında sınırdan uzun artanlar burada '
                    'numaralanır (ART-yıl-sıra).')
        self.reservation_model, self.reservation_proxy, self.reservation_view = table((
            Column('İş emri / proje', 'name'), Column('Tarih', 'created'), Column('Kullanıcı', 'user'),
            Column('Çubuk', 'bars'), Column('Artık', 'offcuts'), Column('Durum', 'state')),
            appearance, name='Rezervasyonlar')
        empty_state(self.reservation_view, 'Rezervasyon yok', 'Kesim planında “Rezerve et” dediğinizde malzeme '
                    'burada ayrılır; başka plan kullanamaz.')
        reservations = QWidget(); r_body = QVBoxLayout(reservations); r_body.setContentsMargins(0, 4, 0, 0)
        r_body.addWidget(self.reservation_view, 1)
        r_actions = QHBoxLayout(); self.cancel_reservation_button = button('Rezervasyonu iptal et', self.cancel_reservation)
        r_actions.addStretch(); r_actions.addWidget(self.cancel_reservation_button); r_body.addLayout(r_actions)
        self.views.addTab(self.bar_view, 'Tam boy'); self.views.addTab(self.offcut_view, 'Artıklar')
        self.views.addTab(reservations, 'Rezervasyonlar')
        self.splitter.addWidget(self.views)
        self.detail = QWidget(); d = QVBoxLayout(self.detail); d.setContentsMargins(10, 0, 0, 0); d.setSpacing(6)
        self.detail_title = label('Bir satır seçin', 'section')
        self.detail_card = label('Seçili profilin kartı, artıkları ve son hareketleri burada görünür.', 'muted')
        self.detail_card.setTextInteractionFlags(Qt.TextSelectableByMouse)
        d.addWidget(self.detail_title); d.addWidget(self.detail_card)
        d.addWidget(label('Artıklar', 'section')); self.detail_offcuts = label('—', 'muted'); d.addWidget(self.detail_offcuts)
        d.addWidget(label('Son hareketler', 'section')); self.detail_moves = label('—', 'muted'); d.addWidget(self.detail_moves)
        d.addStretch()
        detail_scroll = StableScrollArea(); detail_scroll.setWidget(self.detail); detail_scroll.setWidgetResizable(True)
        detail_scroll.setMinimumWidth(220)
        self.splitter.addWidget(detail_scroll); self.splitter.setSizes([860, 260])
        body.addWidget(self.splitter, 1)
        self.summary = label('', 'muted'); body.addWidget(self.summary)
        # Wiring
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(120)
        self.timer.timeout.connect(self.apply_search)
        self.search.textChanged.connect(lambda _: self.timer.start())
        self.material.currentTextChanged.connect(lambda v: self.filter('material', '' if v == 'Tüm malzemeler' else v))
        self.location.textChanged.connect(lambda v: self.filter('location', v.strip()))
        self.state.currentTextChanged.connect(lambda v: self.filter('state', '' if v == 'Tüm durumlar' else v))
        self.only_critical.toggled.connect(lambda v: self.filter('critical', v))
        for view in (self.bar_view, self.offcut_view):
            view.selectionModel().selectionChanged.connect(self.show_detail)
            view.selectionModel().selectionChanged.connect(self.update_actions)
        self.reservation_view.selectionModel().selectionChanged.connect(self.update_actions)
        self.views.currentChanged.connect(self.update_actions)
        QShortcut(QKeySequence.Find, self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        QShortcut(QKeySequence(Qt.Key_Delete), self.offcut_view, activated=self.scrap)

    # ---- data --------------------------------------------------------------------------------------
    def refresh(self):
        inv = self.page.inventory
        names = {p.id: p for p in inv.profiles()}
        summary = {r['profile'].id: r for r in inv.summary()}
        rows = []
        for b in inv.bars(include_empty=False):
            p = names[b.profile_id]; metres = Decimal(b.length)*b.count/1000
            rows.append(dict(id=b.id, profile_id=p.id, profile=p.section, material=p.material, length=b.length,
                             count=b.count, metres=metres, kg=metres*Decimal(p.kg_per_m) if p.kg_per_m else None,
                             location=b.location, reserved=b.reserved, available=b.available,
                             state=summary[p.id]['state']))
        self.bar_model.replace(rows)
        today = date.today(); cuts = []
        for c in inv.offcuts(statuses=(IN_STOCK, RESERVED)):
            p = names[c.profile_id]
            age = (today - date.fromisoformat(c.created[:10])).days if c.created else 0
            state = c.status if c.status != IN_STOCK or age < OLD_OFFCUT_DAYS else f'Eski ({c.status})'
            cuts.append(dict(id=c.id, profile_id=p.id, number=c.number, profile=p.section, material=p.material,
                             length=c.length, location=c.location, source=c.source_project, age=age, state=state))
        self.offcut_model.replace(cuts)
        res = []
        for r in inv.reservations():
            items = inv.reservation_items(r['id'])
            res.append(dict(id=r['id'], name=r['name'], created=r['created'][:16].replace('T', ' '), user=r['user'],
                            bars=sum(i['count'] for i in items if i['kind'] == 'bar'),
                            offcuts=sum(1 for i in items if i['kind'] == 'offcut'), state=r['status']))
        self.reservation_model.replace(res)
        materials = sorted({p.material for p in names.values()})
        current = self.material.currentText()
        self.material.blockSignals(True); self.material.clear(); self.material.addItems(['Tüm malzemeler', *materials])
        self.material.setCurrentText(current if current in materials else 'Tüm malzemeler'); self.material.blockSignals(False)
        t = inv.totals()
        k = self.kpis.cards
        k[0].set(money(t['value']) if t['value'] is not None else '—',
                 'Fiyatı girilen profiller' if t['value'] is not None else 'Katalogda fiyat yok')
        k[1].set(f'{tr(t["kg"], 0)} kg' if t['kg'] is not None else '—', f'{tr(t["metres"] or 0, 1)} m profil')
        k[2].set(f'{t["offcuts"]} adet', f'{tr(t["offcut_m"], 2)} m')
        k[3].set(str(t['critical']), 'minimumun altında' if t['critical'] else 'Kritik profil yok',
                 tone='warning' if t['critical'] else None)
        k[4].set(f'{tr(t["reserved_m"] or 0, 2)} m', f'{len(res)} rezervasyon')
        self.summary.setText(f'{len(rows)} çubuk satırı · {sum(r["count"] for r in rows)} çubuk · {len(cuts)} artık')
        self.views.setTabText(1, f'Artıklar ({len(cuts)})'); self.views.setTabText(2, f'Rezervasyonlar ({len(res)})')
        self.update_actions()

    def apply_search(self):
        for proxy in (self.bar_proxy, self.offcut_proxy, self.reservation_proxy): proxy.set_query(self.search.text())

    def filter(self, key, value):
        for proxy in (self.bar_proxy, self.offcut_proxy):
            proxy.set_filter(key, value)

    def selected(self, view):
        model = view.model()
        return [model.data(model.index(i.row(), 0), Qt.UserRole) for i in view.selectionModel().selectedRows()]

    def update_actions(self, *args):
        idle = not self.page.busy
        offcuts = self.selected(self.offcut_view)
        on_offcuts = self.views.currentIndex() == 1
        self.scrap_button.setEnabled(idle and on_offcuts and bool(offcuts) and all(o['state'].endswith(IN_STOCK) or
                                                                                    o['state'] == IN_STOCK for o in offcuts))
        current = self.selected(self.bar_view if self.views.currentIndex() == 0 else self.offcut_view)
        self.transfer_button.setEnabled(idle and self.views.currentIndex() in (0, 1) and bool(current))
        self.label_button.setEnabled(idle and bool(self.offcut_model.rows))
        self.cancel_reservation_button.setEnabled(idle and bool(self.selected(self.reservation_view)))
        for b in (self.purchase_button, self.count_button, self.export_button): b.setEnabled(idle)
        self.demo_button.setVisible(not self.bar_model.rows and not self.offcut_model.rows)

    def show_detail(self, *args):
        view = self.bar_view if self.views.currentIndex() == 0 else self.offcut_view
        rows = self.selected(view)
        if not rows: return
        inv = self.page.inventory; p = inv.profile(rows[0]['profile_id'])
        summary = next(r for r in inv.summary() if r['profile'].id == p.id)
        self.detail_title.setText(p.name + (f' · {p.code}' if p.code else ''))
        lines = [f'Tip: {p.kind} · Yüzey: {p.surface}' + (f' · {p.standard}' if p.standard else ''),
                 f'kg/m: {tr(p.kg_per_m, 3) if p.kg_per_m else "—"} · Satın alma: ' + ', '.join(length_mm(x) for x in p.purchase_lengths),
                 f'Fiyat: {tr(p.price, 2) + " TL/" + p.price_unit if p.price else "—"} · Tedarikçi: {p.supplier or "—"}',
                 f'Stok: {tr(summary["metres"], 2)} m · kullanılabilir {tr(summary["available_m"], 2)} m · {summary["state"]}',
                 f'Minimum: {p.min_level + " " + p.min_unit if p.min_level else "—"} · min. artık: '
                 f'{length_mm(p.min_offcut) + " mm" if p.min_offcut else "genel sınır"}']
        self.detail_card.setText('\n'.join(lines))
        cuts = inv.offcuts(p.id)
        self.detail_offcuts.setText('\n'.join(f'{c.number} · {length_mm(c.length)} mm · {c.location or "—"} · {c.status}'
                                              for c in cuts[:12]) + (f'\n… {len(cuts)-12} daha' if len(cuts) > 12 else '')
                                    if cuts else 'Bu profilde artık yok.')
        moves = inv.ledger(profile_id=p.id, limit=8)
        self.detail_moves.setText('\n'.join(f'{m.time[:16].replace("T", " ")} · {m.kind} · {m.description or m.project}'
                                            for m in moves) if moves else 'Hareket yok.')

    # ---- actions -----------------------------------------------------------------------------------
    def changed(self, message):
        self.page.stock_changed(); self.page.set_status(message)

    def purchase(self):
        rows = self.selected(self.bar_view)
        demands = self.page.project.demands
        dialog = PurchaseDialog(self, self.page.inventory, section=rows[0]['profile'] if rows else '',
                                material=rows[0]['material'] if rows else '',
                                sections=[d.profile for d in demands], materials=[d.material for d in demands])
        if dialog.exec():
            self.changed('Satın alma girişi stoğa eklendi ve hareket defterine yazıldı.')

    def count(self):
        dialog = CountDialog(self, self.page.inventory)
        if dialog.exec():
            self.changed('Sayım farkları düzeltme hareketi olarak işlendi.' if dialog.operation else
                         'Sayımda fark yok; stok değişmedi.')

    def scrap(self):
        rows = [r for r in self.selected(self.offcut_view) if r['state'] in (IN_STOCK, f'Eski ({IN_STOCK})')]
        if not rows: return
        reason, ok = QInputDialog.getText(self, 'Hurdaya ayır', f'{len(rows)} artık hurdaya ayrılacak. Neden? (isteğe bağlı)')
        if not ok: return
        try:
            for r in rows: self.page.inventory.scrap_offcut(r['id'], reason.strip())
        except InventoryError as error:
            self.page.set_status(str(error), True); return
        self.changed(f'{len(rows)} artık hurdaya ayrıldı. Hareketler sekmesinden geri alınabilir.')

    def transfer(self):
        kind = 'bar' if self.views.currentIndex() == 0 else 'offcut'
        rows = self.selected(self.bar_view if kind == 'bar' else self.offcut_view)
        if not rows: return
        location, ok = QInputDialog.getText(self, 'Transfer', 'Yeni konum (raf):', text=rows[0].get('location', ''))
        if not ok: return
        try:
            for r in rows: self.page.inventory.transfer(kind, r['id'], location)
        except InventoryError as error:
            self.page.set_status(str(error), True); return
        self.changed(f'{len(rows)} kayıt “{location.strip() or "—"}” konumuna taşındı.')

    def labels(self):
        rows = self.selected(self.offcut_view) or self.offcut_model.rows
        path, _ = QFileDialog.getSaveFileName(self, 'Artık etiketleri', 'artik-etiketleri.pdf', 'PDF (*.pdf)')
        if not path: return
        from .printing import offcut_labels
        inv = self.page.inventory
        wanted = {r['id'] for r in rows}
        offcuts = [c for c in inv.offcuts() if c.id in wanted]
        offcut_labels(offcuts, {p.id: p for p in inv.profiles()}, path)
        self.page.set_status(f'{len(offcuts)} artık etiketi kaydedildi: {path}')

    def cancel_reservation(self):
        rows = self.selected(self.reservation_view)
        if not rows: return
        if QMessageBox.question(self, 'Rezervasyonu iptal et', f'“{rows[0]["name"]}” rezervasyonu iptal edilsin mi? '
                                'Ayrılan çubuk ve artıklar başka planlara açılır.',
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return
        try: self.page.inventory.cancel_reservation(rows[0]['id'])
        except InventoryError as error: self.page.set_status(str(error), True); return
        self.changed('Rezervasyon iptal edildi; malzeme serbest.')

    def export(self, kind):
        from . import reports
        names = dict(stock=('Stok listesi', 'stok'), offcuts=('Artık listesi', 'artiklar'),
                     needs=('Satın alma ihtiyaç listesi', 'satin-alma'), value=('Stok değer raporu', 'stok-degeri'))
        title, stem = names[kind]
        path, _ = QFileDialog.getSaveFileName(self, title, f'{stem}.xlsx', 'Excel (*.xlsx);;CSV (*.csv)')
        if not path: return
        inv = self.page.inventory
        try:
            if kind == 'stock': reports.stock_list(inv, path)
            elif kind == 'offcuts': reports.offcut_list(inv, path)
            elif kind == 'needs': reports.purchase_needs(inv, path, self.page.plan)
            else: reports.valuation(inv, path)
        except OSError as error:
            self.page.set_status(f'{title} kaydedilemedi: {error}', True); return
        self.page.set_status(f'{title} kaydedildi: {path}')

    def demo(self):
        inv = self.page.inventory
        if inv.bars() or inv.offcuts(): return
        for section, material, length, count, location in (('40x40x2', 'S235JR', '6000', 6, 'A-1'),
                                                            ('40x40x2', 'S235JR', '12000', 2, 'A-2'),
                                                            ('30x30x2', 'S235JR', '6000', 4, 'B-1'),
                                                            ('Ø42,4x2', 'S235JR', '6000', 3, 'C-1')):
            inv.purchase(section, material, length, count, location=location, supplier='Örnek tedarikçi',
                         project='Stok demosu')
        p = inv.find_profile('40x40x2', 'S235JR')
        inv.save_profile(p.id, price='38', price_unit='kg', min_level='60', min_unit='m',
                         purchase_lengths='6000, 12000')
        self.changed('Örnek stok eklendi: 4 profil, 15 çubuk. Hareketler sekmesinden geri alabilirsiniz.')


class LedgerTab(QWidget):
    """Hareketler: the never-deleted ledger, filters, export and reversal of any operation."""
    KINDS = ('Tüm hareketler', PURCHASE, CUT_OUT, OFFCUT_CREATED, SCRAP, COUNT, TRANSFER, RESERVE, RELEASE,
             REVERSAL, MIGRATED)

    def __init__(self, page):
        super().__init__()
        self.page = page
        body = QVBoxLayout(self); body.setContentsMargins(0, 8, 0, 0); body.setSpacing(8)
        bar = QHBoxLayout(); bar.setSpacing(6)
        self.start = QDateEdit(QDate.currentDate().addDays(-90)); self.end = QDateEdit(QDate.currentDate())
        for d, n in ((self.start, 'Başlangıç'), (self.end, 'Bitiş')):
            d.setCalendarPopup(True); d.setDisplayFormat('dd.MM.yyyy'); d.setAccessibleName(n + ' tarihi')
        self.kind = QComboBox(); self.kind.addItems(self.KINDS); self.kind.setAccessibleName('Hareket türü')
        self.search = QLineEdit(); self.search.setPlaceholderText('Proje veya açıklama ara…'); self.search.setClearButtonEnabled(True)
        bar.addWidget(label('Tarih', 'muted', wrap=False)); bar.addWidget(self.start); bar.addWidget(label('–', 'muted', wrap=False))
        bar.addWidget(self.end); bar.addWidget(self.kind); bar.addWidget(self.search, 1)
        self.reverse_button = button('Seçili işlemi geri al', self.reverse)
        self.reverse_button.setToolTip('İşlemin değiştirdiği her kaydı ters kayıtla önceki hâline getirir; defterden hiçbir şey silinmez.')
        self.export_button = button('Dışa aktar…', self.export)
        bar.addWidget(self.reverse_button); bar.addWidget(self.export_button)
        body.addLayout(bar)
        self.model, self.proxy, self.view = table((
            Column('Tarih', 'time'), Column('Kullanıcı', 'user'), Column('Hareket', 'kind'), Column('Proje / iş emri', 'project'),
            Column('Profil', 'profile'), Column('Boy · mm', 'length', length_mm), Column('Miktar', 'quantity'),
            Column('Açıklama', 'description'), Column('Durum', 'state')),
            lambda: page.context.appearance, name='Hareket defteri', sorting=False)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        fit_columns(self.view, elastic=7, minimum=70, defaults={0: 135, 3: 140, 4: 130}, autofit=(1, 2, 5, 6, 8))
        empty_state(self.view, 'Bu aralıkta hareket yok', 'Satın alma, kesim, sayım ve transfer işlemleri '
                    'buraya tarih ve kullanıcıyla yazılır.')
        body.addWidget(self.view, 1)
        self.summary = label('', 'muted'); body.addWidget(self.summary)
        for signal in (self.start.dateChanged, self.end.dateChanged, self.kind.currentTextChanged):
            signal.connect(lambda *_: self.refresh())
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(150)
        self.timer.timeout.connect(self.refresh); self.search.textChanged.connect(lambda _: self.timer.start())
        self.view.selectionModel().selectionChanged.connect(self.update_actions)

    def refresh(self):
        inv = self.page.inventory
        names = {p.id: p.name for p in inv.profiles()}
        reversed_ops = {o['operation'] for o in inv.operations(limit=100000) if o['reversed']}
        kind = self.kind.currentText()
        moves = inv.ledger(start=self.start.date().toString('yyyy-MM-dd'),
                           end=self.end.date().toString('yyyy-MM-dd') + 'T23:59:59',
                           kinds=None if kind == self.KINDS[0] else (kind,), text=self.search.text().strip() or None,
                           limit=5000)
        self.model.replace([dict(operation=m.operation, time=m.time[:16].replace('T', ' '), user=m.user, kind=m.kind,
                                 project=m.project, profile=names.get(m.profile_id, ''), length=m.length,
                                 quantity=m.quantity, description=m.description, reverses=m.reverses,
                                 state='Geri alındı' if m.operation in reversed_ops else ('Ters kayıt' if m.reverses else ''))
                            for m in moves])
        self.summary.setText(f'{len(moves)} hareket' + (' (ilk 5000 gösteriliyor)' if len(moves) == 5000 else ''))
        self.update_actions()

    def update_actions(self, *args):
        rows = [self.view.model().data(i, Qt.UserRole) for i in self.view.selectionModel().selectedRows()]
        self.reverse_button.setEnabled(not self.page.busy and bool(rows) and not rows[0]['reverses']
                                       and rows[0]['state'] != 'Geri alındı')

    def reverse(self):
        rows = [self.view.model().data(i, Qt.UserRole) for i in self.view.selectionModel().selectedRows()]
        if not rows: return
        operation = rows[0]['operation']; inv = self.page.inventory
        moves = inv.ledger(operation=operation)
        text = (f'{rows[0]["time"]} tarihli “{rows[0]["kind"]}” işlemi ({len(moves)} satır) geri alınsın mı?\n\n'
                'Değişen her kayıt önceki hâline döner; işlem ve geri alma defterde kalır.')
        problems = inv.reversal_problems(operation)
        if problems:
            text += '\n\nDikkat, bu işlemden sonra stok değişmiş:\n' + '\n'.join('• ' + p for p in problems[:8]) + \
                    '\n\nDevam ederseniz bu kayıtlar da işlem öncesine döner.'
        if QMessageBox.question(self, 'İşlemi geri al', text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes: return
        try:
            inv.reverse(operation, force=bool(problems))
        except InventoryError as error:
            self.page.set_status(str(error), True); return
        self.page.stock_changed(); self.page.set_status('İşlem ters kayıtla geri alındı.')

    def export(self):
        from .reports import ledger
        path, _ = QFileDialog.getSaveFileName(self, 'Hareket defteri', 'hareketler.xlsx', 'Excel (*.xlsx);;CSV (*.csv)')
        if not path: return
        ledger(self.page.inventory, path, self.start.date().toString('yyyy-MM-dd'),
               self.end.date().toString('yyyy-MM-dd') + 'T23:59:59')
        self.page.set_status(f'Hareket defteri kaydedildi: {path}')


class CatalogTab(QWidget):
    """Katalog: profile cards with kg/m, purchase lengths, price, supplier and minimum levels."""
    def __init__(self, page):
        super().__init__()
        self.page = page
        body = QVBoxLayout(self); body.setContentsMargins(0, 8, 0, 0); body.setSpacing(8)
        bar = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText('Profil kartı ara…'); self.search.setClearButtonEnabled(True)
        self.new_button = button('Yeni profil', self.new, primary=True)
        self.edit_button = button('Düzenle', self.edit)
        self.active_button = button('Pasif yap', self.toggle_active)
        bar.addWidget(self.search, 1); bar.addWidget(self.new_button); bar.addWidget(self.edit_button); bar.addWidget(self.active_button)
        body.addLayout(bar)
        self.model, self.proxy, self.view = table((
            Column('Kod', 'code'), Column('Kesit', 'section'), Column('Tip', 'kind'), Column('Malzeme', 'material'),
            Column('Yüzey', 'surface'), Column('kg/m', 'kg_per_m', lambda v: tr(v, 3) if v else '—'),
            Column('Alış boyları · mm', 'lengths'), Column('Fiyat', 'price'), Column('Tedarikçi', 'supplier'),
            Column('Min. stok', 'minimum'), Column('Min. artık · mm', 'min_offcut', length_mm), Column('Durum', 'state')),
            lambda: page.context.appearance, name='Profil kataloğu')
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        fit_columns(self.view, elastic=8, minimum=60, defaults={1: 110, 3: 90}, autofit=(0, 2, 4, 5, 7, 9, 10, 11))
        empty_state(self.view, 'Katalog boş', 'Satın alma girişi veya kesim planı yeni profil kartlarını '
                    'kendiliğinden açar; Yeni profil ile de ekleyebilirsiniz.')
        self.view.doubleClicked.connect(lambda _: self.edit())
        QShortcut(QKeySequence(Qt.Key_F2), self.view, activated=self.edit)
        body.addWidget(self.view, 1)
        self.search.textChanged.connect(self.proxy.set_query)
        self.view.selectionModel().selectionChanged.connect(self.update_actions)

    def refresh(self):
        rows = []
        for p in self.page.inventory.profiles():
            rows.append(dict(id=p.id, code=p.code, section=p.section, kind=p.kind, material=p.material, surface=p.surface,
                             kg_per_m=p.kg_per_m, lengths=', '.join(length_mm(x) for x in p.purchase_lengths),
                             price=f'{tr(p.price, 2)} TL/{p.price_unit}' if p.price else '—', supplier=p.supplier,
                             minimum=f'{tr(p.min_level, 1)} {p.min_unit}' if p.min_level else '—',
                             min_offcut=p.min_offcut, state='Aktif' if p.active else 'Pasif', active=p.active))
        self.model.replace(rows); self.update_actions()

    def current(self):
        rows = [self.view.model().data(i, Qt.UserRole) for i in self.view.selectionModel().selectedRows()]
        return rows[0] if rows else None

    def update_actions(self, *args):
        row = self.current()
        self.edit_button.setEnabled(row is not None); self.active_button.setEnabled(row is not None)
        self.active_button.setText('Aktif yap' if row and not row['active'] else 'Pasif yap')

    def new(self):
        if ProfileDialog(self, self.page.inventory).exec():
            self.page.stock_changed(); self.page.set_status('Profil kartı eklendi.')

    def edit(self):
        row = self.current()
        if row is None: return
        if ProfileDialog(self, self.page.inventory, self.page.inventory.profile(row['id'])).exec():
            self.page.stock_changed(); self.page.set_status('Profil kartı kaydedildi.')

    def toggle_active(self):
        row = self.current()
        if row is None: return
        self.page.inventory.save_profile(row['id'], active=not row['active'])
        self.page.stock_changed()
