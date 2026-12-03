"""Stock, ledger and catalogue tabs of the profile-cutting page (inventory backed by SQLite)."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtGui import QColor, QPalette, QKeySequence, QShortcut
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QTabWidget, QTableView, QSplitter,
                               QLineEdit, QComboBox, QCheckBox, QMenu, QMessageBox, QInputDialog, QFileDialog,
                               QStyledItemDelegate, QAbstractItemView, QDateEdit, QFrame, QLabel, QSizePolicy, QSpinBox)

from gui_qt.components import (label, button, card, configure_view, fit_columns, empty_state, StableScrollArea)
from gui_qt.models import TableModel, FilterProxy, Column
from gui_qt.theme import COLORS
from .fmt import tr, money, length_mm
from .inventory.models import IN_STOCK, RESERVED, PURCHASE, CUT_OUT, OFFCUT_CREATED, SCRAP, COUNT, TRANSFER, \
    RESERVE, RELEASE, MIGRATED, REVERSAL
from .inventory.service import InventoryError, ReversalConflict
from .stock_dialogs import PurchaseDialog, ProfileDialog, CountDialog
from .design import (Kpi, kpi_row, StateDelegate, STATE_TOKENS, KeyValues, ItemList, caption, frame, rule,  # noqa: F401
                     vrule, headline, count_chip, badge, set_badge, state_token, tab_header)

OLD_OFFCUT_DAYS = 180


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


COMMON_SECTIONS = ('40x40x2', '40x40x3', '30x30x2', '50x50x3', '60x60x3', '80x80x4', '40x20x2', '60x40x3',
                   '80x40x3', '100x50x3', 'Ø42,4x2', 'Ø48,3x3', 'Ø60,3x3')
from shared.materials import GRADES
# Catalog main names first (S3), then common profile grades not in the sheet catalog.
COMMON_MATERIALS = (*(grade.name for grade in GRADES), 'S355J2', '6063-T5')
BAR, PIECE = 'Tam boy çubuk', 'Artık parça'
GUIDE_STEPS = (('Stoğa ekle', 'Gelen çubukları ve elinizdeki artıkları yukarıdaki satırdan girin.'),
               ('Kesim planı', 'Önce artıklar, sonra stoktaki çubuklar kullanılır; eksikler “satın al” olarak yazılır.'),
               ('Stoktan düş', 'Kesim bitince Kesim planı sekmesindeki düğmeye basın; kullanılanlar düşer, '
                               'uzun artanlar numaralı artık olarak eklenir.'))
GUIDE = ('<table cellspacing="0" cellpadding="0">' + ''.join(
    f'<tr><td valign="top" style="padding:0 10px 10px 0"><b>{i}</b></td>'
    f'<td style="padding-bottom:10px"><b>{title}</b><br>{text}</td></tr>'
    for i, (title, text) in enumerate(GUIDE_STEPS, 1)) + '</table>'
    '<p>Her işlem Hareketler sekmesine yazılır ve oradan geri alınabilir. '
    'Bir satır seçince ayrıntısı burada görünür.</p>')


class QuickEntry(QFrame):
    """One-line stock receipt: type, profile, material, length, count, location -> Enter adds it."""
    def __init__(self, tab):
        super().__init__()
        self.tab = tab
        self.setProperty('pcEntry', True); self.setObjectName('stockQuickEntry')
        body = QVBoxLayout(self); body.setContentsMargins(14, 10, 14, 12); body.setSpacing(8)
        head = QHBoxLayout(); head.setSpacing(10)
        head.addWidget(label('Stoğa ekle', 'section', wrap=False))
        hint = label('Gelen çubukları veya elinizdeki artıkları tek satırda girin · Enter ile eklenir', 'muted',
                     wrap=False)
        hint.setMinimumWidth(0); hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        head.addWidget(hint, 1)
        self.head = head
        body.addLayout(head)
        grid = QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(3)
        self.kind = QComboBox(); self.kind.addItems([BAR, PIECE])
        self.section = QComboBox(); self.section.setEditable(True); self.section.setInsertPolicy(QComboBox.NoInsert)
        self.section.lineEdit().setPlaceholderText('ör. 40x40x2')
        self.material = QComboBox(); self.material.setEditable(True); self.material.setInsertPolicy(QComboBox.NoInsert)
        self.length = QComboBox(); self.length.setEditable(True); self.length.setInsertPolicy(QComboBox.NoInsert)
        self.count = QSpinBox(); self.count.setRange(1, 10000); self.count.setValue(1)
        self.location = QLineEdit(); self.location.setPlaceholderText('ör. A-3')
        self.add_button = button('Stoğa ekle', self.add, primary=True)
        fields = (('Tür', self.kind, 0), ('Profil kesiti', self.section, 3), ('Malzeme', self.material, 2),
                  ('Boy · mm', self.length, 2), ('Adet', self.count, 1), ('Konum (isteğe bağlı)', self.location, 2))
        for column, (title, widget, stretch) in enumerate(fields):
            head_label = caption(title); head_label.setBuddy(widget)
            widget.setAccessibleName('Stoğa ekle: ' + title.lower())
            grid.addWidget(head_label, 0, column); grid.addWidget(widget, 1, column); grid.setColumnStretch(column, stretch)
        grid.addWidget(self.add_button, 1, len(fields))
        self.count.setMinimumWidth(70); self.kind.setMinimumWidth(130)
        body.addLayout(grid)
        self.feedback = label('', 'muted'); self.feedback.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(self.feedback); self.feedback.hide()
        self.kind.currentTextChanged.connect(self.kind_changed)
        self.section.currentTextChanged.connect(self.suggest)
        for line in (self.section.lineEdit(), self.material.lineEdit(), self.length.lineEdit(), self.location):
            line.returnPressed.connect(self.add)
        self.count.lineEdit().returnPressed.connect(self.add)
        self.kind_changed(BAR)

    def fill(self):
        """Suggestions: catalogue first, then the current cut list, then common sizes."""
        inv = self.tab.page.inventory
        profiles = inv.profiles(active_only=True)
        demands = self.tab.page.project.demands
        for box, values, default in (
                (self.section, [*[p.section for p in profiles], *[d.profile for d in demands], *COMMON_SECTIONS], ''),
                (self.material, [*[p.material for p in profiles], *[d.material for d in demands], *COMMON_MATERIALS],
                 'S235JR')):
            current = box.currentText() or default
            box.blockSignals(True); box.clear(); box.addItems([v for v in dict.fromkeys(values) if v])
            box.setCurrentText(current); box.blockSignals(False)
            completer = box.completer()
            if completer is not None:
                completer.setFilterMode(Qt.MatchContains); completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.suggest()

    def kind_changed(self, kind):
        bar = kind == BAR
        self.length.lineEdit().setPlaceholderText('6000' if bar else 'ör. 1450')
        self.length.setToolTip('Satın alınan çubuğun boyu.' if bar else
                               'Artığın ölçülen boyu. Her artık ayrı numara (ART-yıl-sıra) alır.')
        self.add_button.setText('Stoğa ekle' if bar else 'Artık ekle')
        if not bar: self.length.setEditText('')
        self.suggest()

    def suggest(self, *args):
        if self.kind.currentText() != BAR: self.length.clear(); return
        section = self.section.currentText().strip()
        material = self.material.currentText().strip()
        lengths = ['6000', '12000']
        if section and material:
            profile = self.tab.page.inventory.find_profile(section, material)
            if profile and profile.purchase_lengths:
                lengths = list(profile.purchase_lengths)
        current = self.length.currentText()
        self.length.blockSignals(True); self.length.clear(); self.length.addItems(lengths)
        self.length.setEditText(current if current else lengths[0]); self.length.blockSignals(False)

    def say(self, text, role='muted'):
        self.feedback.setText(text); self.feedback.setProperty('role', role); self.feedback.setVisible(bool(text))
        self.feedback.style().unpolish(self.feedback); self.feedback.style().polish(self.feedback)

    def add(self):
        inv = self.tab.page.inventory
        section, material = self.section.currentText().strip(), self.material.currentText().strip()
        length, count, location = self.length.currentText().strip(), self.count.value(), self.location.text().strip()
        if not section:
            self.say('Profil kesitini yazın, ör. 40x40x2.', 'error'); self.section.setFocus(); return
        if not material:
            self.say('Malzemeyi yazın, ör. S235JR.', 'error'); self.material.setFocus(); return
        try:
            if self.kind.currentText() == BAR:
                inv.purchase(section, material, length or '6000', count, location=location, project='Stok girişi')
                done = f'Eklendi: {count} × {section} {material} · {length_mm(length or "6000")} mm' + \
                       (f' · {location}' if location else '')
                numbers = []
            else:
                _, numbers = inv.add_offcuts(section, material, length, count, location=location)
                done = f'Eklendi: {count} artık {section} {material} · {length_mm(length)} mm · ' + \
                       (numbers[0] if len(numbers) == 1 else f'{numbers[0]} … {numbers[-1]}')
        except (InventoryError, ValueError) as error:
            self.say(str(error), 'error'); self.length.setFocus(); return
        self.say(done + '  ·  Yanlışsa Hareketler sekmesinden geri alın.', 'success')
        self.tab.changed(done + '.')
        self.tab.reveal(section, material, length or '6000', location, numbers)
        self.count.setValue(1); self.count.setFocus(); self.count.selectAll()


class InventoryTab(QWidget):
    """Stok: KPI cards, filters, full bars / offcuts / reservations, detail panel and actions."""
    def __init__(self, page):
        super().__init__()
        self.page = page
        appearance = lambda: page.context.appearance
        body = QVBoxLayout(self); body.setContentsMargins(0, 8, 0, 0); body.setSpacing(8)
        self.quick = QuickEntry(self); body.addWidget(self.quick)
        self.kpis = kpi_row('Stok değeri', 'Toplam ağırlık', 'Artık', 'Kritik stok', 'Rezerve', appearance=appearance)
        body.addWidget(self.kpis)
        # List panel: one toolbar (search + filters left, less frequent actions right), segmented views, summary.
        panel, panel_body = frame('pcPanel', margins=(12, 10, 12, 8), spacing=8)
        bar = QHBoxLayout(); bar.setSpacing(6)
        self.search = QLineEdit(); self.search.setPlaceholderText('Profil, malzeme, konum, artık no ara…  (Ctrl+F)')
        self.search.setClearButtonEnabled(True); self.search.setAccessibleName('Stokta ara')
        from gui_qt.icons import icon
        from gui_qt.theme import ICON_NEUTRAL
        self.search.addAction(icon('search', ICON_NEUTRAL), QLineEdit.LeadingPosition)
        self.material = QComboBox(); self.material.setAccessibleName('Malzeme filtresi')
        self.location = QLineEdit(); self.location.setPlaceholderText('Konum'); self.location.setMaximumWidth(110)
        self.location.setAccessibleName('Konum filtresi')
        self.state = QComboBox(); self.state.addItems(['Tüm durumlar', 'Normal', 'Kritik', 'Tükendi'])
        self.state.setAccessibleName('Durum filtresi')
        self.only_critical = QCheckBox('Sadece kritik'); self.only_critical.hide()   # same as state = Kritik
        self.location.hide()                     # the search box already matches locations
        bar.addWidget(self.search, 4); bar.addWidget(self.material, 1); bar.addWidget(self.state, 1)
        self.purchase_button = button('İrsaliyeli giriş…', self.purchase)
        self.purchase_button.setToolTip('Tedarikçi, irsaliye no, birim maliyet ve lot ile ayrıntılı satın alma girişi.')
        self.count_button = button('Sayım…', self.count)
        self.count_button.setToolTip('Rafta sayılan adetleri girin; farklar düzeltme hareketi olarak yazılır.')
        self.selection_button = button('Seçili kayıt')
        selection = QMenu(self.selection_button)
        self.scrap_button = selection.addAction('Hurdaya ayır', self.scrap)
        self.transfer_button = selection.addAction('Konumunu değiştir…', self.transfer)
        selection.addSeparator()
        self.label_button = selection.addAction('Artık etiketi yazdır…', self.labels)
        self.selection_button.setMenu(selection)
        self.selection_button.setToolTip('Tabloda seçili çubuk veya artık için işlemler. Artık seçiliyken Delete: hurdaya ayır.')
        self.export_button = button('Dışa aktar')
        menu = QMenu(self.export_button)
        for title, kind in (('Stok listesi…', 'stock'), ('Artık listesi…', 'offcuts'),
                            ('Satın alma ihtiyaç listesi…', 'needs'), ('Stok değer raporu…', 'value')):
            menu.addAction(title, lambda k=kind: self.export(k))
        self.export_button.setMenu(menu)
        self.demo_button = button('Stok demosu', self.demo, flat=True)
        self.demo_button.setToolTip('Boş stoğa örnek çubuk ve artık ekler.')
        for b in (self.purchase_button, self.count_button):
            b.setProperty('flat', True); self.quick.head.addWidget(b)
        for combo in (self.material, self.state):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); combo.setMinimumContentsLength(9)
        self.search.setMinimumWidth(140)
        bar.addSpacing(10); bar.addWidget(vrule()); bar.addSpacing(4)
        for b in (self.demo_button, self.selection_button, self.export_button):
            bar.addWidget(b)
        panel_body.addLayout(bar)
        # Tables and detail panel.
        self.splitter = QSplitter(Qt.Horizontal); self.splitter.setChildrenCollapsible(False)
        self.views = QTabWidget(); self.views.setDocumentMode(True); self.views.setProperty('segmented', True)
        self.bar_model, self.bar_proxy, self.bar_view = table((
            Column('Profil', 'profile'), Column('Malzeme', 'material'), Column('Boy · mm', 'length', length_mm),
            Column('Adet', 'count'), Column('Toplam · m', 'metres', lambda v: tr(v, 2)),
            Column('Ağırlık · kg', 'kg', lambda v: tr(v, 1)), Column('Konum', 'location'),
            Column('Rezerve', 'reserved'), Column('Kullanılabilir', 'available'), Column('Durum', 'state')),
            appearance, name='Tam boy stok: profil, boy, adet, konum, rezerve ve durum')
        fit_columns(self.bar_view, elastic=6, minimum=60, defaults={0: 110, 1: 80}, autofit=(2, 3, 4, 5, 7, 8, 9))
        empty_state(self.bar_view, 'Stokta tam boy çubuk yok', 'Yukarıdaki “Stoğa ekle” satırına profil, boy ve adedi '
                    'yazıp Enter’a basın. Kesim planı önce bu çubukları kullanır.', 'profile_cutting')
        self.offcut_model, self.offcut_proxy, self.offcut_view = table((
            Column('Artık no', 'number'), Column('Profil', 'profile'), Column('Malzeme', 'material'),
            Column('Boy · mm', 'length', length_mm), Column('Konum', 'location'), Column('Kaynak proje', 'source'),
            Column('Yaş · gün', 'age'), Column('Durum', 'state')),
            appearance, name='Artıklar: artık no, boy, konum, kaynak, yaş ve durum')
        fit_columns(self.offcut_view, elastic=5, minimum=70, defaults={0: 130, 1: 110}, autofit=(3, 4, 6, 7))
        empty_state(self.offcut_view, 'Artık yok', 'Stoktan düşülen her kesimde sınırdan uzun artanlar burada '
                    'numaralanır. Elinizdeki artıkları “Stoğa ekle” satırında Tür: Artık parça seçerek girin.')
        self.reservation_model, self.reservation_proxy, self.reservation_view = table((
            Column('İş emri / proje', 'name'), Column('Tarih', 'created'), Column('Kullanıcı', 'user'),
            Column('Çubuk', 'bars'), Column('Artık', 'offcuts'), Column('Durum', 'state')),
            appearance, name='Rezervasyonlar')
        empty_state(self.reservation_view, 'Rezervasyon yok', 'Kesim planında “Rezerve et” dediğinizde malzeme '
                    'burada ayrılır; başka plan kullanamaz.')
        reservations = QWidget(); r_body = QVBoxLayout(reservations); r_body.setContentsMargins(0, 0, 0, 0)
        r_body.setSpacing(6); r_body.addWidget(self.reservation_view, 1)
        r_actions = QHBoxLayout()
        self.cancel_reservation_button = button('Rezervasyonu iptal et', self.cancel_reservation, destructive=True)
        r_actions.addStretch(); r_actions.addWidget(self.cancel_reservation_button); r_body.addLayout(r_actions)
        self.views.addTab(self.bar_view, 'Tam boy'); self.views.addTab(self.offcut_view, 'Artıklar')
        self.views.addTab(reservations, 'Rezervasyonlar')
        panel_body.addWidget(self.views, 1)
        self.summary = label('', 'muted'); panel_body.addWidget(self.summary)
        self.splitter.addWidget(panel)
        # Inspector: guide when nothing is selected; profile card, offcuts and recent moves otherwise.
        self.detail, d = frame('pcPanel', margins=(14, 12, 14, 12), spacing=6)
        self.detail_eyebrow = caption('Rehber'); d.addWidget(self.detail_eyebrow)
        title_row = QHBoxLayout(); title_row.setSpacing(8)
        self.detail_title = headline('Stok nasıl işler?'); title_row.addWidget(self.detail_title, 1)
        self.detail_state = badge(''); self.detail_state.hide(); title_row.addWidget(self.detail_state, 0, Qt.AlignTop)
        d.addLayout(title_row)
        self.detail_card = label(GUIDE, 'muted'); self.detail_card.setTextFormat(Qt.RichText)
        self.detail_card.setTextInteractionFlags(Qt.TextSelectableByMouse)
        d.addWidget(self.detail_card)
        self.detail_props = KeyValues(); d.addWidget(self.detail_props)
        self.detail_rule = rule(); d.addSpacing(4); d.addWidget(self.detail_rule); d.addSpacing(4)
        self.detail_offcuts_title = caption('Artıklar'); d.addWidget(self.detail_offcuts_title)
        self.detail_offcuts = ItemList(); d.addWidget(self.detail_offcuts)
        d.addSpacing(6)
        self.detail_moves_title = caption('Son hareketler'); d.addWidget(self.detail_moves_title)
        self.detail_moves = ItemList(stacked=True); d.addWidget(self.detail_moves)
        for widget in (self.detail_props, self.detail_rule, self.detail_offcuts_title, self.detail_offcuts,
                       self.detail_moves_title, self.detail_moves):
            widget.hide()
        d.addStretch()
        detail_scroll = StableScrollArea(); detail_scroll.setWidget(self.detail); detail_scroll.setWidgetResizable(True)
        detail_scroll.setMinimumWidth(240)
        self.splitter.addWidget(detail_scroll); self.splitter.setSizes([860, 300])
        body.addWidget(self.splitter, 1)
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
        self.quick.fill()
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
        self.selection_button.setEnabled(any(x.isEnabled() for x in (self.scrap_button, self.transfer_button, self.label_button)))
        self.cancel_reservation_button.setEnabled(idle and bool(self.selected(self.reservation_view)))
        for b in (self.purchase_button, self.count_button, self.export_button, self.quick.add_button): b.setEnabled(idle)
        self.demo_button.setVisible(not self.bar_model.rows and not self.offcut_model.rows)

    def show_detail(self, *args):
        view = self.bar_view if self.views.currentIndex() == 0 else self.offcut_view
        rows = self.selected(view)
        extras = (self.detail_props, self.detail_rule, self.detail_offcuts_title, self.detail_offcuts,
                  self.detail_moves_title, self.detail_moves)
        if not rows:
            self.detail_eyebrow.setText('Rehber'); self.detail_title.setText('Stok nasıl işler?')
            self.detail_card.setText(GUIDE); self.detail_card.show(); set_badge(self.detail_state, '', 'muted')
            for widget in extras: widget.hide()
            return
        self.detail_card.hide()
        for widget in extras: widget.show()
        inv = self.page.inventory; p = inv.profile(rows[0]['profile_id'])
        summary = next(r for r in inv.summary() if r['profile'].id == p.id)
        self.detail_eyebrow.setText('Seçili profil' + (f' · {p.code}' if p.code else ''))
        self.detail_title.setText(p.name)
        set_badge(self.detail_state, summary['state'], state_token(summary['state']) or 'muted')
        self.detail_props.set_rows((
            ('Stok', f'{tr(summary["metres"], 2)} m'),
            ('Kullanılabilir', f'{tr(summary["available_m"], 2)} m'),
            ('Tip · yüzey', f'{p.kind} · {p.surface}' + (f' · {p.standard}' if p.standard else '')),
            ('kg/m', tr(p.kg_per_m, 3) if p.kg_per_m else ''),
            ('Satın alma boyu', ', '.join(length_mm(x) for x in p.purchase_lengths) + ' mm' if p.purchase_lengths else ''),
            ('Fiyat', f'{tr(p.price, 2)} TL/{p.price_unit}' if p.price else ''),
            ('Tedarikçi', p.supplier),
            ('Minimum stok', f'{p.min_level} {p.min_unit}' if p.min_level else ''),
            ('Min. artık', f'{length_mm(p.min_offcut)} mm' if p.min_offcut else 'genel sınır')))
        cuts = inv.offcuts(p.id)
        self.detail_offcuts_title.setText(f'Artıklar · {len(cuts)}' if cuts else 'Artıklar')
        items = [(c.number, f'{length_mm(c.length)} mm · {c.location or "—"} · {c.status}') for c in cuts[:12]]
        if len(cuts) > 12: items.append((f'… {len(cuts) - 12} daha', ''))
        self.detail_offcuts.set_items(items, 'Bu profilde artık yok.')
        moves = inv.ledger(profile_id=p.id, limit=8)
        self.detail_moves.set_items([(m.kind, f'{m.time[:16].replace("T", " ")} · {m.description or m.project}')
                                     for m in moves], 'Hareket yok.')

    def reveal(self, section, material, length, location, numbers=()):
        """Select the row a quick entry just created so the user sees where it went."""
        from .stock import match_key
        key = match_key(section, material)
        if numbers:
            self.views.setCurrentIndex(1); model, view = self.offcut_model, self.offcut_view
            found = [i for i, r in enumerate(model.rows) if r['number'] in numbers]
        else:
            self.views.setCurrentIndex(0); model, view = self.bar_model, self.bar_view
            try: wanted = Decimal(str(length))
            except Exception: wanted = None
            found = [i for i, r in enumerate(model.rows) if match_key(r['profile'], r['material']) == key
                     and r['location'] == location and wanted is not None and Decimal(str(r['length'])) == wanted]
        if not found: return
        proxy = view.model()
        index = proxy.mapFromSource(model.index(found[0], 0))
        if index.isValid(): view.selectRow(index.row()); view.scrollTo(index)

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
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 8, 0, 0); outer.setSpacing(8)
        outer.addWidget(tab_header('Hareket defteri', 'Her işlem tarih ve kullanıcıyla yazılır, hiçbir kayıt silinmez; '
                                   'seçili işlemi ters kayıtla geri alabilirsiniz.'))
        panel, body = frame('pcPanel', margins=(12, 10, 12, 8), spacing=8); outer.addWidget(panel, 1)
        bar = QHBoxLayout(); bar.setSpacing(6)
        self.start = QDateEdit(QDate.currentDate().addDays(-90)); self.end = QDateEdit(QDate.currentDate())
        for d, n in ((self.start, 'Başlangıç'), (self.end, 'Bitiş')):
            d.setCalendarPopup(True); d.setDisplayFormat('dd.MM.yyyy'); d.setAccessibleName(n + ' tarihi')
        self.kind = QComboBox(); self.kind.addItems(self.KINDS); self.kind.setAccessibleName('Hareket türü')
        self.search = QLineEdit(); self.search.setPlaceholderText('Proje veya açıklama ara…'); self.search.setClearButtonEnabled(True)
        from gui_qt.icons import icon
        from gui_qt.theme import ICON_NEUTRAL
        self.search.addAction(icon('search', ICON_NEUTRAL), QLineEdit.LeadingPosition)
        bar.addWidget(self.search, 1); bar.addWidget(self.kind)
        bar.addSpacing(6); bar.addWidget(caption('Tarih')); bar.addWidget(self.start)
        bar.addWidget(label('–', 'muted', wrap=False)); bar.addWidget(self.end)
        self.reverse_button = button('Seçili işlemi geri al', self.reverse)
        self.reverse_button.setToolTip('İşlemin değiştirdiği her kaydı ters kayıtla önceki hâline getirir; defterden hiçbir şey silinmez.')
        self.export_button = button('Dışa aktar…', self.export)
        bar.addSpacing(10); bar.addWidget(vrule()); bar.addSpacing(4)
        bar.addWidget(self.export_button); bar.addWidget(self.reverse_button)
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
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 8, 0, 0); outer.setSpacing(8)
        self.new_button = button('Yeni profil', self.new, primary=True)
        outer.addWidget(tab_header('Profil kataloğu', 'kg/m, satın alma boyları, fiyat ve minimum seviyeler; '
                                   'kesim planı, maliyet ve raporlar bu kartları kullanır.', self.new_button))
        panel, body = frame('pcPanel', margins=(12, 10, 12, 8), spacing=8); outer.addWidget(panel, 1)
        bar = QHBoxLayout(); bar.setSpacing(6)
        self.search = QLineEdit(); self.search.setPlaceholderText('Profil kartı ara…'); self.search.setClearButtonEnabled(True)
        from gui_qt.icons import icon
        from gui_qt.theme import ICON_NEUTRAL
        self.search.addAction(icon('search', ICON_NEUTRAL), QLineEdit.LeadingPosition)
        self.edit_button = button('Düzenle', self.edit)
        self.active_button = button('Pasif yap', self.toggle_active)
        bar.addWidget(self.search, 1); bar.addWidget(self.edit_button); bar.addWidget(self.active_button)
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
        self.summary = label('', 'muted'); body.addWidget(self.summary)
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
        self.model.replace(rows)
        active = sum(1 for r in rows if r['active'])
        self.summary.setText(f'{len(rows)} profil kartı · {active} aktif' + (f' · {len(rows) - active} pasif' if len(rows) > active else ''))
        self.update_actions()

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
