"""Integrated, asynchronous profile cut-list and Weldments workflow."""

from gui_qt.components import empty_state, fit_columns
from copy import deepcopy
from dataclasses import asdict

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QSizePolicy, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QTabWidget, QTableView, QFileDialog, QAbstractItemView, QDialog, QLineEdit, QComboBox,
    QSplitter, QStackedWidget, QMenu, QHeaderView, QMessageBox, QLabel)

from gui_qt.components import AdaptiveRow, BasePage, ValueForm, Disclosure, label, button, card, configure_view, show_details, scroll
from gui_qt.models import TableModel, FilterProxy, Column
from gui_qt.services import check_connection
from .models import Project, Demand, quantity, number, transfer, reconcile, checkpoint, ORDER_KEYS


class _Memory(dict):
    """Form values kept only in the project (not in the settings file)."""
    def set(self, key, value):
        self[key] = value

from .properties import DEFAULT_MAPPING, validate_mapping, section_thickness
from .scanner import scan, Options, Cancelled
from .optimizer import optimize
from .dialogs import MappingDialog, RowDialog
from .storage import save, load, export_report
from .widgets import CutOrder, mm, source_name, group_name, bar_name, cut_pattern, plan_totals, bar_length
from . import stock as stock_store
from .inventory.service import default_path
from pathlib import Path
from decimal import Decimal


def display(value): return str(value).replace('.', ',')


class ProfileTableModel(TableModel):
    def data(self,index,role=Qt.DisplayRole):
        if role == Qt.ToolTipRole and index.isValid():
            row = self.rows[index.row()]
            if self.columns[index.column()].key == 'source' and row.get('source_detail'):
                return row['source_detail']
            if self.columns[index.column()].key == 'group':
                return str(row.get('group','')) + '\n' + str(row.get('cuts',''))
        if role == Qt.TextAlignmentRole and index.isValid() and self.columns[index.column()].key in ('length','count','allowance','angle1','angle2','remaining','bar'):
            return Qt.AlignRight | Qt.AlignVCenter
        return super().data(index,role)


class ProfileCuttingPage(BasePage):
    project_title = 'Profil kesim projesi'
    recovery_suffix = '.gokprofile'

    def project_snapshot(self):
        return dict(project=asdict(self.project), scan=asdict(self.scan_result) if self.scan_result is not None else None)

    def write_recovery(self, path):
        save(self.project, self.scan_result, path)

    def restore_recovery(self, path):
        self.handle_events([('profile_project', load(path))])
        from gui_qt.projects import mark_recovered; mark_recovered(self)
        self.set_status('Önceki oturumdan kurtarılan kesim listesi açıldı; henüz kaydedilmedi.', tone='warning')

    def __init__(self, context):
        super().__init__(context, 'Profil kesim optimizasyonu',
                         'Kesim listesini girin veya SolidWorks’ten okuyun, stoktan plan yapın, kesince stoktan düşün.')
        self.project, self.scan_result, self.plan = Project(), None, None
        self.last_path = None
        self.scan_current = False
        self._ready_rows = 0
        try: self.mapping = validate_mapping(deepcopy(self.settings.get('profile_property_mapping', DEFAULT_MAPPING)))
        except ValueError: self.mapping = deepcopy(DEFAULT_MAPPING)
        self.run_button = self.action('Kesim planını hesapla', self.calculate, primary=True)
        self.project_button = self.action('Proje', lambda: None)
        project_menu = QMenu(self.project_button)
        project_menu.addAction('Proje aç…', self.open_project)
        project_menu.addAction('Projeyi kaydet…', self.save_project)
        self.pdf_action = project_menu.addAction('Kesim listesi PDF…', lambda: self.export_cut_list('pdf'))
        self.excel_action = project_menu.addAction('Kesim listesi Excel…', lambda: self.export_cut_list('xlsx'))
        self.csv_action = project_menu.addAction('Teknik okuma raporu (CSV)…', self.report)
        project_menu.addSeparator()
        project_menu.addAction('Örnekle dene', self.load_example)
        self.project_button.setMenu(project_menu)
        self.stop_button = self.action('Durdur', self.jobs.cancel, locked=False)
        self.tabs = QTabWidget(); self.tabs.setObjectName('profileTabs'); self.layout.addWidget(self.tabs, 1)
        self._build_cut_page()
        self._build_scan_page()
        self._build_plan_page()
        self._build_inventory_tabs()
        self.plan_reservation = None
        self.controls.extend((self.form, self.stock_extra, self.scan_options, self.demands,
                              self.scan_view, self.report_button))
        self.form.changed.connect(self.options_changed)
        self.finish_layout(); self.refresh_demands()
        from PySide6.QtGui import QKeySequence, QShortcut
        for keys in ('Ctrl+Return', 'Ctrl+Enter'):
            QShortcut(QKeySequence(keys), self, activated=lambda: self.run_button.isEnabled() and self.calculate())
        QShortcut(QKeySequence(Qt.Key_Delete), self.demands, activated=self.remove)

    def _build_cut_page(self):
        from .design import Stepper, frame, caption, big, count_chip, vrule, rule
        cut_page = QWidget(); cut_layout = QVBoxLayout(cut_page)
        cut_layout.setContentsMargins(0, 8, 0, 0); cut_layout.setSpacing(8)
        band, band_body = frame('pcBand', margins=(14, 4, 14, 4), horizontal=True)
        self.stepper = Stepper((('Kesim listesi', 'parçaları girin'), ('Kesim planı', 'hesaplayın'),
                                ('Stoktan düş', 'kesince onaylayın')), lambda: self.context.appearance)
        self.stepper.stepClicked.connect(lambda step: self.tabs.setCurrentIndex(0 if step == 0 else 2))
        band_body.addWidget(self.stepper, 1)
        cut_layout.addWidget(band)
        tools = QHBoxLayout(); tools.setSpacing(6)
        self.add_button = button('Parça ekle', self.add_manual)
        self.from_sw_button = button('SolidWorks’ten al', lambda: self.tabs.setCurrentIndex(1))
        self.edit_button = button('Düzenle', self.edit_selected)
        self.remove_button = button('Kaldır', self.remove, destructive=True)
        tools.addWidget(label('Kesilecek parçalar', 'section', wrap=False))
        self.demand_count = count_chip('0'); tools.addWidget(self.demand_count)
        view_button = button('Görünüm')
        view_menu = QMenu(view_button)
        self.detail_columns = view_menu.addAction('Kaynak ve ilave boy sütunlarını göster')
        self.detail_columns.setCheckable(True)
        self.detail_columns.toggled.connect(self.update_demand_columns)
        view_button.setMenu(view_menu)
        # Same commands and order; in a narrow window the row stacks instead of cutting the labels.
        tools.addWidget(AdaptiveRow(self.add_button, self.from_sw_button, vrule(), self.edit_button,
                                    self.remove_button, view_button, align_right=True), 1)
        self.controls.extend((self.add_button, self.from_sw_button, self.edit_button, self.remove_button, view_button))

        self.cut_splitter = QSplitter(Qt.Horizontal); self.cut_splitter.setChildrenCollapsible(False)
        cut_layout.addWidget(self.cut_splitter, 1)
        listing, body = frame('pcPanel', margins=(12, 10, 12, 8), spacing=8); listing.setMinimumWidth(180)
        body.addLayout(tools)
        self.demand_model = ProfileTableModel((Column('Profil', 'profile'), Column('Malzeme', 'material'),
            Column('Parça boyu · mm','length',display), Column('Adet','count'), Column('İlave boy · mm','allowance',display),
            Column('Kaynak','source'), Column('Toplam','total')), editable=('profile','material','length','count','allowance'))
        self.demands = configure_view(QTableView()); self.demands.setModel(self.demand_model)
        self.demands.setSortingEnabled(False)
        self.demands.setAccessibleName('Kesilecek parçalar: profil, malzeme, parça boyu ve adet')
        self.demands.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.demands.setEditTriggers(QAbstractItemView.EditKeyPressed)
        self.demands.doubleClicked.connect(lambda _: self.edit_selected())
        fit_columns(self.demands, elastic=0, minimum=120, defaults={1: 100, 4: 120, 5: 240}, autofit=(2, 3),
                    settings=self.settings, key='profile_cutting.demands')
        self.demands.selectionModel().selectionChanged.connect(self.update_actions)
        self.demand_model.edited.connect(self.edit_demand_cell)
        self.demand_stack = QStackedWidget(); self.demand_stack.addWidget(self.demands)
        empty = QWidget(); empty_body = QVBoxLayout(empty); empty_body.setSpacing(8)
        empty_body.addStretch()
        from gui_qt.icons import icon
        from gui_qt.theme import COLORS
        glyph = QLabel(); glyph.setPixmap(icon('profile_cutting', COLORS[self.context.appearance]['muted']).pixmap(40, 40))
        glyph.setAlignment(Qt.AlignCenter); empty_body.addWidget(glyph)
        self.empty_title = label('Hangi parçalar kesilecek?', 'section')
        self.empty_title.setProperty('pcHeadline', True)
        self.empty_title.setAlignment(Qt.AlignCenter)
        empty_body.addWidget(self.empty_title)
        intro = label('Örneğin: 40×40×2 profilden 1200 mm boyunda 4 parça.\n'
                      'Parçaları elle ekleyin ya da SolidWorks montajındaki kesim listesini okuyun.', 'muted')
        intro.setAlignment(Qt.AlignCenter); empty_body.addWidget(intro)
        starts = QHBoxLayout(); starts.setSpacing(8); starts.addStretch()
        first = button('Parça ekle', self.add_manual, primary=True)
        read = button('SolidWorks’ten oku', lambda: self.tabs.setCurrentIndex(1))
        example = button('Örnekle dene', self.load_example)
        self.controls.extend((first, read, example))
        start_row = AdaptiveRow(first, read, example, spacing=8)      # stacks in a narrow pane, never cuts
        start_row.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        starts.addWidget(start_row); starts.addStretch(); empty_body.addLayout(starts)
        empty_body.addStretch(); self.demand_stack.addWidget(empty)
        body.addWidget(self.demand_stack, 1)
        self.demand_summary = label('Henüz parça eklenmedi.', 'muted'); body.addWidget(self.demand_summary)
        self.cut_splitter.addWidget(listing)

        stock, stock_body = frame('pcPanel', margins=(14, 12, 14, 12), spacing=6)
        stock.setObjectName('cutStockCard')
        stock_body.addWidget(caption('Stok'))
        self.stock_note = big(''); stock_body.addWidget(self.stock_note)
        self.stock_hint = label('Plan önce elinizdeki artıkları, sonra stoktaki çubukları kullanır.', 'muted')
        stock_body.addWidget(self.stock_hint)
        stock_actions = QHBoxLayout(); stock_actions.setSpacing(6)
        self.stock_add_button = button('Stoğa ekle', self.open_stock_entry)
        self.stock_open_button = button('Stoğu gör', lambda: self.tabs.setCurrentWidget(self.stock_tab), flat=True)
        stock_actions.addWidget(self.stock_add_button); stock_actions.addWidget(self.stock_open_button)
        stock_actions.addStretch(); stock_body.addLayout(stock_actions)
        stock_body.addSpacing(6); stock_body.addWidget(rule()); stock_body.addSpacing(6)
        stock_body.addWidget(caption('Ham çubuk ve kesim payı'))
        stock_body.addWidget(label('Stok yetmezse eksik çubuklar bu boyda satın alınacak sayılır. 6 m = 6000 mm.', 'muted'))
        self.form = ValueForm(self.settings, 'profile_cutting_')
        self.form.text('stock_length', 'Ham çubuk boyu · mm', '6000').setToolTip('Bir adet satın alınan profilin uzunluğu; 6 m = 6000 mm.')
        self.form.text('kerf', 'Testere kesim payı · mm', '3').setToolTip('Her parçada testerenin kaybettirdiği boy; parça boyundan ayrıdır.')
        self.form.stack_fields(); stock_body.addWidget(self.form)
        for field in self.form.fields.values():
            self.form.form.labelForField(field).setWordWrap(False)
        self.stock_extra = ValueForm(self.settings, 'profile_cutting_')
        self.stock_extra.text('trim', 'Uç düzeltme · mm / bir uç', '0')
        self.stock_extra.form.addRow(label('Girilen değer çubuğun iki ucundan da düşülür. Her parçada boy + ilave boy + testere payı tüketilir.', 'muted'))
        self.stock_extra.stack_fields()
        self.stock_disclosure = Disclosure('Uç düzeltme ve hesap bilgisi', self.stock_extra)
        stock_body.addWidget(self.stock_disclosure)
        self.form.fields.update(self.stock_extra.fields)
        self.stock_extra.changed.connect(self.form.changed)
        for key in ('stock_length','kerf','trim'): setattr(self.project, key, self.form.value(key))
        stock_body.addSpacing(6); stock_body.addWidget(rule()); stock_body.addSpacing(6)
        stock_body.addWidget(caption('Takım ve yedek'))
        # Project values, not remembered settings: a new project starts with 1 set and no spares.
        self.order_form = ValueForm(_Memory(), 'profile_cutting_')
        self.order_form.text('sets', 'Takım adedi', '1').setToolTip('Listedeki Adet bu sayıyla çarpılır.')
        self.order_form.text('spare_percent', 'Yedek · %', '0').setToolTip('Takım adedinden sonra eklenir; sonuç yukarı yuvarlanır.')
        self.order_form.text('spare_fixed', 'Yedek · adet', '0').setToolTip('Her satıra eklenen sabit yedek adet.')
        self.order_form.form.addRow(label('Adet sütunu talep adedidir; plan Toplam sütunundaki adetle kurulur.', 'muted'))
        self.order_form.stack_fields(); stock_body.addWidget(self.order_form)
        self.form.fields.update(self.order_form.fields)
        self.order_form.changed.connect(self.form.changed)
        stock_body.addSpacing(6); stock_body.addWidget(rule()); stock_body.addSpacing(6)
        stock_body.addWidget(caption('Özet'))
        self.input_summary = label('', 'section'); stock_body.addWidget(self.input_summary)
        self.next_step = label('Önce kesilecek parçaları ekleyin.', 'muted'); stock_body.addWidget(self.next_step)
        stock_body.addStretch()
        stock_scroll = scroll(stock); stock_scroll.setMinimumWidth(240)
        stock_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cut_splitter.addWidget(stock_scroll); self.cut_splitter.setSizes([780,300])
        self.tabs.addTab(cut_page, 'Kesim listesi')

    def _build_scan_page(self):
        from .design import frame, caption
        sw_page = QWidget(); page_layout = QVBoxLayout(sw_page); page_layout.setContentsMargins(0,8,0,0)
        page_layout.setSpacing(8)
        source_panel, sw_layout = frame('pcPanel', margins=(14, 10, 14, 10), spacing=8)
        page_layout.addWidget(source_panel)
        sw_layout.addWidget(caption('Kaynak model'))
        grid = self.source_grid = QGridLayout(); grid.setSpacing(6)
        self.connect_button = button('Bağlantıyı kontrol et', self.connect)
        self.scan_button = button('Açık modeli oku', lambda: self.start_scan(None))
        self.file_button = button('Dosya seç…', self.choose_source)
        self.refresh_button = button('Verileri yenile', self.refresh_scan)
        self.transfer_button = button('Hazır satırları listeye ekle', self.import_scan, primary=True)
        self.mapping_button = button('Alan adlarını eşleştir', self.edit_mapping)
        self.source_actions = (self.scan_button, self.file_button, self.refresh_button)
        self.controls.extend((*self.source_actions, self.connect_button, self.transfer_button, self.mapping_button))
        self.source_columns = 0
        self.reflow_source()
        self.source_label = label('Açık modeli okuyun veya bir SLDPRT / SLDASM dosyası seçin.', 'muted')
        sw_layout.addWidget(self.source_label)
        sw_layout.addLayout(grid)
        advanced = QWidget(); advanced_body = QVBoxLayout(advanced); advanced_body.setContentsMargins(0,0,0,0)
        row = QHBoxLayout(); row.addWidget(self.connect_button); row.addWidget(self.mapping_button); row.addStretch()
        advanced_body.addLayout(row)
        self.scan_options = ValueForm(self.settings, 'weldment_')
        self.scan_options.check('update_cut_list', 'Okumadan önce kesim listesini güncelle', False).setToolTip('SolidWorks Cut List güncellenir; kaynak dosya kaydedilmez.')
        self.scan_options.check('geometry_length', 'Boy bilgisi eksikse doğrulanmış geometriden al', False).setToolTip('Yalnız doğrusal olduğu doğrulanan profiller için; bounding box boyu kullanılmaz.')
        advanced_body.addWidget(self.scan_options)
        advanced_body.addWidget(label('Açılar SolidWorks kesim listesindeki ANGLE1 / ANGLE2 değerleridir.', 'muted'))
        self.scan_disclosure = Disclosure('SolidWorks seçenekleri', advanced)
        sw_layout.addWidget(self.scan_disclosure)
        results_panel, sw_layout = frame('pcPanel', margins=(12, 10, 12, 8), spacing=8)
        page_layout.addWidget(results_panel, 1)
        self.search = QLineEdit(); self.search.setPlaceholderText('Parça, profil veya malzeme ara…')
        self.search.setClearButtonEnabled(True)
        from gui_qt.icons import icon
        from gui_qt.theme import ICON_NEUTRAL
        self.search.addAction(icon('search', ICON_NEUTRAL), QLineEdit.LeadingPosition)
        self.status_filter = QComboBox()
        for text, value in (('Profiller','!Hariç'),('Tüm satırlar',None),('Hazır','Hazır'),('Eksik bilgi','Eksik bilgi'),('Hariç','Hariç')):
            self.status_filter.addItem(text, value)
        search_row = QHBoxLayout(); search_row.setSpacing(6)
        search_row.addWidget(label('Okunan kesim listesi', 'section', wrap=False)); search_row.addSpacing(8)
        search_row.addWidget(self.search,1); search_row.addWidget(self.status_filter)
        sw_layout.addLayout(search_row)
        self.scan_model = ProfileTableModel((Column('Parça / kesim grubu','source'), Column('Profil kesiti','profile'),
            Column('Malzeme','material'), Column('Boy · mm','length',display), Column('Adet','count'),
            Column('Açı 1 · °','angle1',display), Column('Açı 2 · °','angle2',display), Column('Durum','status')),
            editable=('profile','material','length','count','angle1','angle2'))
        self.scan_proxy = FilterProxy(self); self.scan_proxy.setSourceModel(self.scan_model)
        self.scan_proxy.set_status('!Hariç')                       # profiles first; plates/sheets on request
        self.status_filter.currentIndexChanged.connect(lambda _:self.scan_proxy.set_status(self.status_filter.currentData()))
        self.scan_view = configure_view(QTableView()); self.scan_view.setModel(self.scan_proxy)
        empty_state(self.scan_view, 'Model henüz okunmadı', 'SolidWorks’te kaynak modeli açıp Açık modeli oku’ya basın; kesim listesi burada görünür.', 'profile_cutting')
        self.scan_view.setMinimumHeight(180)
        for i,width in enumerate((270,160,95,90,60,70,70,140)): self.scan_view.setColumnWidth(i,width)
        self.scan_view.doubleClicked.connect(lambda _: self.review_selected())
        self.scan_view.setEditTriggers(QAbstractItemView.EditKeyPressed)
        self.scan_view.selectionModel().selectionChanged.connect(self.update_actions)
        self.scan_model.edited.connect(self.edit_scan_cell)
        self.search.textChanged.connect(self.scan_proxy.set_query)
        sw_layout.addWidget(self.scan_view, 1)
        self.scan_summary = label('Henüz tarama yapılmadı.', 'muted'); sw_layout.addWidget(self.scan_summary)
        row = QHBoxLayout(); row.setSpacing(6)
        self.review_button = button('Satırı kontrol et', self.review_selected)
        row.addWidget(self.review_button); self.controls.append(self.review_button)
        more = button('Ayrıntılar'); menu = QMenu(more)
        menu.addAction('Okuma ayrıntıları…', self.scan_details); menu.addAction('Teknik okuma raporu (CSV)…', self.report)
        more.setMenu(menu); row.addWidget(more); self.controls.append(more)
        row.addStretch()
        self.scan_pdf_button = button('PDF kaydet', lambda: self.export_cut_list('pdf', scan=True))
        self.scan_excel_button = button('Excel kaydet', lambda: self.export_cut_list('xlsx', scan=True))
        for control in (self.scan_pdf_button, self.scan_excel_button):
            control.setToolTip('Kesim listesi: her profil için boy, adet ve açılar; aynı parçalar birleştirilir.')
            row.addWidget(control); self.controls.append(control)
        sw_layout.addLayout(row)
        action_bar, bar = frame('pcActionBar', margins=(12, 8, 12, 8), spacing=10, horizontal=True)
        note = label('Hazır satırlar kesim planı için listeye eklenir. Elle girdiğiniz parçalar korunur; '
                     'aynı tarama iki kez eklenmez.', 'muted')
        bar.addWidget(note, 1); bar.addWidget(self.transfer_button)
        page_layout.addWidget(action_bar)
        sw_scroll = scroll(sw_page)
        sw_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabs.addTab(sw_scroll, 'SolidWorks’ten al')

    def _build_plan_page(self):
        from .stock_ui import kpi_row
        from .cutmap import CutMap
        from .design import frame, caption, headline, vrule
        plan_page = QWidget(); plan_layout = QVBoxLayout(plan_page); plan_layout.setContentsMargins(0,8,0,0)
        plan_layout.setSpacing(8)
        self.plan_kpis = kpi_row('Çubuk', 'Kullanım', 'Fire', 'Dönecek artık', 'Maliyet', 'Doğrulama',
                                 appearance=lambda: self.context.appearance)
        plan_layout.addWidget(self.plan_kpis)
        result_band, band = frame('pcBand', margins=(14, 9, 14, 9), spacing=2)
        self.plan_summary = headline('Önce parçaları ekleyip kesim planını hesaplayın.')
        band.addWidget(self.plan_summary)
        self.plan_numbers = label('', 'muted'); band.addWidget(self.plan_numbers)
        self.plan_proof = label('', 'muted'); band.addWidget(self.plan_proof)
        plan_layout.addWidget(result_band)
        self.plan_stack = QStackedWidget(); plan_layout.addWidget(self.plan_stack,1)
        self.plan_splitter = QSplitter(Qt.Horizontal); self.plan_splitter.setChildrenCollapsible(False)
        left = QTabWidget(); left.setDocumentMode(True); left.setProperty('segmented', True)
        self.plan_list_panel = left
        self.cut_map = CutMap(lambda: self.context.appearance)
        self.cut_map.barSelected.connect(lambda index: self.plan_view.selectRow(index))
        map_scroll = scroll(self.cut_map); map_scroll.setWidgetResizable(True)
        map_scroll.setToolTip('Ctrl + tekerlek: yakınlaştır · satıra tıklayın: kesim sırasını görün')
        left.addTab(map_scroll, 'Kesim haritası')
        listing = QWidget(); layout = QVBoxLayout(listing); layout.setContentsMargins(0,4,0,0)
        self.plan_model = ProfileTableModel((Column('Çubuk','bar'), Column('Profil / malzeme','group'),
            Column('Kesilecek parçalar','cuts'), Column('Artan · mm','remaining',display), Column('Çubuk nereden','origin')))
        self.plan_view = configure_view(QTableView()); self.plan_view.setModel(self.plan_model)
        self.plan_view.setSortingEnabled(False); self.plan_view.setMinimumHeight(100)
        self.plan_view.setColumnHidden(2,True)
        fit_columns(self.plan_view, elastic=1, minimum=100, autofit=(0, 3))
        self.plan_view.selectionModel().currentRowChanged.connect(lambda index, _: self.draw_bar(index.row()))
        layout.addWidget(self.plan_view,1); left.addTab(listing, 'Çubuk listesi')
        self.plan_splitter.addWidget(left)
        self.cut_order = CutOrder(self.context); self.diagram = self.cut_order.diagram
        self.plan_splitter.addWidget(self.cut_order); self.plan_splitter.setSizes([620,460])
        plan_panel, plan_panel_body = frame('pcPanel', margins=(10, 8, 10, 10), spacing=0)
        plan_panel_body.addWidget(self.plan_splitter)
        self.plan_stack.addWidget(plan_panel)
        empty, layout = frame('pcPanel', margins=(24, 24, 24, 24), spacing=8); layout.addStretch()
        from gui_qt.icons import icon
        from gui_qt.theme import COLORS
        glyph = QLabel(); glyph.setPixmap(icon('profile_cutting', COLORS[self.context.appearance]['muted']).pixmap(40, 40))
        glyph.setAlignment(Qt.AlignCenter); layout.addWidget(glyph)
        title = headline('Kesim planı burada görünecek'); title.setAlignment(Qt.AlignCenter); layout.addWidget(title)
        hint = label('Kesim listesine parçaları ekleyip “Kesim planını hesapla”ya basın. Plan önce artıkları, '
                     'sonra stoktaki çubukları kullanır; kalan ihtiyaç satın alınacak olarak yazılır.', 'muted')
        hint.setAlignment(Qt.AlignCenter); hint.setMaximumWidth(520); layout.addWidget(hint, 0, Qt.AlignHCenter)
        back = button('Kesim listesine dön',lambda:self.tabs.setCurrentIndex(0))
        layout.addSpacing(4); layout.addWidget(back,alignment=Qt.AlignHCenter); layout.addStretch()
        self.plan_stack.addWidget(empty)
        self.plan_stack.setCurrentIndex(1)
        action_bar, footer = frame('pcActionBar', margins=(12, 8, 12, 8), spacing=6, horizontal=True)
        footer.addWidget(caption('İş emri'))
        self.job_name = QLineEdit(); self.job_name.setPlaceholderText('ör. İE-2026-014'); self.job_name.setMaximumWidth(170)
        self.job_name.setAccessibleName('İş emri veya proje adı'); footer.addWidget(self.job_name)
        footer.addSpacing(8); footer.addWidget(caption('Artık sınırı · mm'))
        self.keep_offcut = QLineEdit(str(self.settings.get('profile_cutting_keep_offcut', '500')))
        self.keep_offcut.setMaximumWidth(70); self.keep_offcut.setAccessibleName('Stoğa eklenecek en kısa artık · mm')
        self.keep_offcut.setToolTip('Bundan kısa artanlar fire sayılır; profil kartında ayrı sınır varsa o kullanılır.')
        self.keep_offcut.editingFinished.connect(self.keep_offcut_changed)
        footer.addWidget(self.keep_offcut); footer.addStretch(1)
        self.reserve_button = button('Rezerve et', self.reserve_plan)
        self.reserve_button.setToolTip('Plandaki stok çubuklarını ve artıkları bu iş emrine ayırır; başka plan kullanamaz.')
        self.cut_button = button('Stoktan düş', self.confirm_cut, primary=True)
        self.cut_button.setAccessibleName('Kesilen planı stoktan düş')
        self.cut_button.setToolTip('Kesimden sonra: kullanılan çubuk/artıkları stoktan düşer, uzun artanları numaralı artık '
                                   'olarak ekler. Hareketler sekmesinden geri alınabilir.')
        self.sheet_button = button('Atölye föyü PDF', self.cutting_sheet)
        self.report_button = button('Planı dışa aktar…', self.export_plan)
        self.report_button.setToolTip('Kesim planını Excel veya CSV olarak kaydet: çubuk, nereden alınacağı, '
                                      'kesim sırası, boylar, açılar ve artan.')
        self.report_button.setAccessibleName('Kesim planını Excel veya CSV olarak kaydet')
        for control in (self.report_button, self.sheet_button):
            footer.addWidget(control)
        footer.addSpacing(6); footer.addWidget(vrule()); footer.addSpacing(2)
        for control in (self.reserve_button, self.cut_button):
            footer.addWidget(control)
        plan_layout.addWidget(action_bar)
        plan_scroll = scroll(plan_page); plan_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabs.addTab(plan_scroll, 'Kesim planı')

    def keep_offcut_changed(self):
        self.settings.set('profile_cutting_keep_offcut', self.keep_offcut.text().strip())
        if self.plan is not None: self.show_plan_figures(self.plan)

    def show_plan_figures(self, plan):
        """KPI strip: bar sources, usage, scrap mm/kg/TL, offcuts returning, cost and the proof badge."""
        from .fmt import tr, money
        totals = plan_totals(plan)
        try: keep = self.keep_threshold()
        except ValueError: keep = Decimal('500')
        offcut = sum(1 for b in plan.bars if b.stock_id and b.source == 'Artık')
        stock = sum(1 for b in plan.bars if b.stock_id and b.source != 'Artık')
        buy = sum(1 for b in plan.bars if not b.stock_id)
        costs = self.inventory.plan_costs(plan, keep_from=keep)
        returning = sum(1 for b in plan.bars if number(b.remaining) >= keep and number(b.remaining) > 0)
        k = self.plan_kpis.cards
        k[0].set(str(len(plan.bars)), f'{stock} stok · {offcut} artık · {buy} satın al')
        k[1].set('%' + tr(totals['usage'], 1), f'{totals["count"]} parça')
        k[2].set(f'{tr(costs["scrap_mm"])} mm', f'{tr(costs["scrap_kg"], 1)} kg · {money(costs["scrap_value"])}',
                 tip=f'Artık sınırının altında kalan uçlar. Ayrıca testere kaybı {tr(costs["kerf_mm"])} mm.')
        k[3].set(f'{returning} adet', f'{mm(keep)} mm ve üstü stoğa döner')
        total = costs['stock_value'] + costs['purchase']
        if costs['missing']:
            k[4].set('—', 'Katalogda fiyat eksik', tip='Fiyatı eksik profiller: ' + ', '.join(costs['missing']))
        else:
            k[4].set(money(total), f'satın alma {money(costs["purchase"])}',
                     tip=f'Kullanılan stok {money(costs["stock_value"])} · satın alınacak {tr(costs["purchase_m"], 1)} m')
        k[5].set('Minimum' if plan.optimal else 'Garanti yok',
                 'en az çubuk doğrulandı' if plan.optimal else 'daha az çubuk olabilir',
                 tone='success' if plan.optimal else 'warning', tip=plan.method)

    # ----------------------------------------------------------------- stock
    @property
    def inventory(self):
        """SQLite stock next to settings.json; the old settings stock is moved in once."""
        if getattr(self, '_inventory', None) is None:
            from .inventory import Inventory
            from .inventory.migrate_settings import migrate, describe
            path = getattr(self.settings, 'path', None)
            folder = Path(path).parent if path else default_path().parent
            self._inventory = Inventory(folder/'profile_stock.db')
            try:
                summary = migrate(self.settings, self._inventory, settings_path=path)
            except Exception as error:      # never block the page on an old, damaged settings entry
                summary = None
                self.set_status(f'Eski stok listesi taşınamadı: {error}', True)
            if summary:
                self.set_status(describe(summary))
        return self._inventory

    def showEvent(self, event):
        super().showEvent(event)
        if getattr(self, '_inventory', None) is None and not getattr(self, '_stock_load_queued', False):
            self._stock_load_queued = True        # open the database after the first paint
            QTimer.singleShot(0, self._load_stock_note)

    def _load_stock_note(self):
        self._stock_load_queued = False
        if self.isVisible(): self.inventory; self.refresh_stock_note()

    def release_resources(self):
        """Close the stock database when the window closes (Windows keeps open files locked)."""
        inventory, self._inventory = getattr(self, '_inventory', None), None
        if inventory is not None: inventory.close()

    def _build_inventory_tabs(self):
        from .stock_ui import InventoryTab, LedgerTab, CatalogTab
        self.stock_tab, self.ledger_tab, self.catalog_tab = InventoryTab(self), LedgerTab(self), CatalogTab(self)
        self.tabs.addTab(self.stock_tab, 'Stok')
        self.tabs.addTab(self.ledger_tab, 'Hareketler')
        self.tabs.addTab(self.catalog_tab, 'Katalog')
        self.tabs.currentChanged.connect(self.refresh_inventory_tab)

    def refresh_inventory_tab(self, *args):
        widget = self.tabs.currentWidget()
        if widget in (getattr(self, 'stock_tab', None), getattr(self, 'ledger_tab', None), getattr(self, 'catalog_tab', None)):
            widget.refresh()

    def stock_changed(self):
        """Stock moved: a computed plan may no longer match it; refresh every stock view."""
        if self.plan is not None and any(b.stock_id for b in self.plan.bars):
            self.invalidate()
            self.plan_summary.setText('Stok değişti; kesim planını yeniden hesaplayın.')
        for tab in ('stock_tab', 'ledger_tab', 'catalog_tab'):
            if hasattr(self, tab): getattr(self, tab).refresh()
        self.refresh_stock_note()

    def refresh_stock_note(self):
        if not hasattr(self, 'stock_note') or getattr(self, '_inventory', None) is None: return
        totals = self._inventory.totals()
        bars = sum(b.count for b in self._inventory.bars())
        if bars or totals['offcuts']:
            self.stock_note.setText(f'{bars} çubuk · {totals["offcuts"]} artık')
            self.stock_hint.setText((f'{totals["critical"]} profil minimum seviyenin altında. ' if totals['critical'] else '')
                                    + 'Plan önce elinizdeki artıkları, sonra stoktaki çubukları kullanır.')
        else:
            self.stock_note.setText('Stok boş')
            self.stock_hint.setText('Elinizdeki çubukları ve artıkları girin; plan önce onları kullanır. '
                                    'Girmezseniz tüm çubuklar satın alınacak sayılır.')

    def open_stock_entry(self):
        self.tabs.setCurrentWidget(self.stock_tab)
        quick = self.stock_tab.quick
        quick.section.setFocus(); quick.section.lineEdit().selectAll()

    def keep_threshold(self):
        return number(self.keep_offcut.text() or '0', 'Artık sınırı')

    def plan_project_name(self):
        name = self.job_name.text().strip()
        if name: return name
        source = self.scan_result.source if self.scan_result is not None else ''
        return source.replace('\\', '/').rsplit('/', 1)[-1] if source else f'{len(self.project.demands)} satırlık liste'

    def reserve_plan(self):
        if self.plan is None: return
        try:
            reservation = self.inventory.reserve(self.plan, self.plan_project_name())
        except ValueError as error:
            self.set_status(str(error), True); return
        self.plan_reservation = reservation
        self.stock_changed_keep_plan()
        self.set_status('Plan rezerve edildi: kullanılan çubuk ve artıklar başka planlara verilmez. '
                        'Kesim bitince “Stoktan düş” düğmesine basın.')

    def stock_changed_keep_plan(self):
        for tab in ('stock_tab', 'ledger_tab', 'catalog_tab'):
            if hasattr(self, tab): getattr(self, tab).refresh()
        self.refresh_stock_note(); self.update_actions()

    def confirm_cut(self):
        if self.plan is None: return
        try: keep = self.keep_threshold()
        except ValueError as error: self.set_status(str(error), True); return
        from .stock import preview
        rows = preview(self.plan, keep)
        lines = '\n'.join(f'• {name}: {used} stok/artık çubuğu kullanılacak' + (f', {buy} satın alınmış çubuk' if buy else '')
                          + (f', {back} artık stoğa dönecek' if back else '') for name, (used, buy, back) in rows.items())
        reservation = getattr(self, 'plan_reservation', None)
        text = (f'Bu plan kesildi mi?\n\n{lines}\n\n{mm(keep)} mm ve daha uzun artanlar numaralı artık olarak '
                'stoğa eklenir; kısa olanlar fire kaydı olur. Hareketler sekmesinden geri alınabilir.')
        previous = self.inventory.cut_operation(self.plan)
        if previous is not None:
            text = (f'Bu plan {previous.time[:16].replace("T", " ")} tarihinde zaten kesildi olarak onaylandı.\n'
                    'Aynı kesimi ikinci kez yaptıysanız devam edin.\n\n') + text
        if QMessageBox.question(self, 'Kesildi olarak onayla', text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            result = self.inventory.confirm_cut(self.plan, project=self.plan_project_name(), keep_from=keep,
                                                reservation_id=reservation, allow_repeat=previous is not None)
        except ValueError as error:
            self.set_status(str(error), True); return
        self.plan_reservation = None
        self.invalidate(); self.stock_changed()
        added = result['added']
        self.set_status(f'Kesim stoktan düşüldü: {result["used"]} çubuk, {result["offcuts_used"]} artık kullanıldı; '
                        f'{len(added)} yeni artık' + (f' ({", ".join(added[:3])}{"…" if len(added) > 3 else ""})' if added else '')
                        + '. Geri almak için Hareketler sekmesi.')

    def cutting_sheet(self):
        if self.plan is None: return
        path, _ = QFileDialog.getSaveFileName(self, 'Atölye kesim föyü', 'kesim-foyu.pdf', 'PDF (*.pdf)')
        if not path: return
        from .printing import cutting_sheet
        try:
            cutting_sheet(self.plan, path, project=self.plan_project_name(), inventory=self.inventory,
                          keep_from=self.keep_threshold())
        except (OSError, ValueError) as error:
            self.set_status(f'Kesim föyü kaydedilemedi: {error}', True); return
        self.set_status(f'Atölye kesim föyü kaydedildi: {path}')

    def reflow_source(self):
        columns = 3 if self.width()-32 >= 800 else 2
        if columns == self.source_columns: return
        for control in self.source_actions: self.source_grid.removeWidget(control)
        for i,control in enumerate(self.source_actions): self.source_grid.addWidget(control,i//columns,i%columns,Qt.AlignLeft)
        for i in range(4): self.source_grid.setColumnStretch(i,1 if i==columns else 0)
        self.source_columns = columns

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'source_actions'): self.reflow_source()
        if hasattr(self,'plan_splitter'):
            orientation = Qt.Horizontal if self.width() >= 950 else Qt.Vertical
            if self.plan_splitter.orientation() != orientation:
                self.plan_splitter.setOrientation(orientation)
                self.plan_splitter.setSizes([240,450] if orientation == Qt.Vertical else [370,700])
            self.plan_list_panel.setMaximumHeight(160 if orientation == Qt.Vertical else 16777215)

    def set_busy(self, busy):
        super().set_busy(busy)
        if hasattr(self, 'report_button'): self.update_actions()

    def update_actions(self, *args):
        if not hasattr(self, 'report_button'): return
        idle = not self.busy
        has_parts = bool(self.project.demands)
        self.run_button.setEnabled(idle and has_parts)
        self.run_button.setToolTip('Hesapla: kaç çubuk alınacak ve her çubuktan hangi parçalar kesilecek.' if has_parts
                                  else 'Önce Parça ekle veya SolidWorks’ten al ile kesilecek parçaları ekleyin.')
        selected = bool(self.demands.selectionModel().selectedRows())
        self.edit_button.setEnabled(idle and selected)
        self.remove_button.setEnabled(idle and selected)
        self.transfer_button.setText(f'{self._ready_rows} hazır satırı listeye ekle' if self._ready_rows else 'Hazır satırları listeye ekle')
        self.transfer_button.setEnabled(idle and self.scan_current and self._ready_rows > 0)
        self.review_button.setEnabled(idle and self.scan_result is not None and self.scan_view.currentIndex().isValid())
        self.refresh_button.setEnabled(idle and (self.scan_result is not None or self.last_path is not None))
        self.report_button.setEnabled(idle and self.plan is not None)
        if hasattr(self, 'reserve_button'):
            reserved = getattr(self, 'plan_reservation', None) is not None
            uses_stock = self.plan is not None and any(b.stock_id for b in self.plan.bars)
            self.reserve_button.setEnabled(idle and uses_stock and not reserved)
            self.reserve_button.setText('Rezerve edildi' if reserved else 'Rezerve et')
            self.cut_button.setEnabled(idle and self.plan is not None)
            self.sheet_button.setEnabled(idle and self.plan is not None)
        for tab in ('stock_tab', 'ledger_tab', 'catalog_tab'):
            if hasattr(self, tab) and getattr(self, '_inventory', None) is not None: getattr(self, tab).update_actions()
        self.csv_action.setEnabled(idle and (has_parts or self.scan_result is not None))
        for action in (self.pdf_action, self.excel_action):
            action.setEnabled(idle and (has_parts or self.scan_result is not None))
        for control in (self.scan_pdf_button, self.scan_excel_button):
            control.setEnabled(idle and self.scan_result is not None)
        if hasattr(self, 'stepper'):
            done = ({0} if has_parts else set()) | ({1} if self.plan is not None else set())
            self.stepper.set_state(2 if self.plan is not None else 1 if has_parts else 0, done)

    def update_demand_columns(self, *args):
        detail = self.detail_columns.isChecked()
        self.demands.setColumnHidden(5, not detail)
        self.demands.setColumnHidden(4, not (detail or any(number(r.allowance) for r in self.project.demands)))

    def update_input_summary(self):
        rows = self.project.demands
        try: totals = [self.project.total(r) for r in rows]
        except ValueError: totals = [r.count for r in rows]
        count = sum(totals)
        length = sum((number(r.length) * total for r, total in zip(rows, totals)), number('0'))
        groups = len({r.group for r in rows})
        self.input_summary.setText(f'{count} parça · {groups} profil grubu\nToplam parça boyu: {mm(length)} mm' if rows else '')
        stale = any(r.source_changed for r in rows)
        self.next_step.setText('Kaynağı değişen satırları güncelleyip tekrar aktarın.' if stale else
            'Ham boyu ve testere payını kontrol edin; ardından Kesim planını hesapla’ya basın.' if rows else
            'Önce kesilecek parçaları ekleyin.')

    def invalidate(self):
        self.plan = None; self.plan_model.replace([]); self.cut_order.clear()
        if hasattr(self, 'cut_map'): self.cut_map.clear()
        for card in getattr(self, 'plan_kpis', None).cards if hasattr(self, 'plan_kpis') else ():
            card.set('—')
        self.plan_reservation = None
        self.plan_stack.setCurrentIndex(1)
        self.plan_summary.setText('Liste veya ayarlar değişti; kesim planını yeniden hesaplayın.')
        self.plan_numbers.clear(); self.plan_proof.clear()
        self.update_actions()

    def options_changed(self, key):
        setattr(self.project, key, self.form.value(key)); self.invalidate()
        if key in ORDER_KEYS: self.refresh_demands()

    def refresh_demands(self):
        try: order = self.project.order
        except ValueError: order = None
        self.demand_model.replace([dict(asdict(row), source=(row.source_changed+' '+row.source if row.source_changed else row.source),
                                       total='—' if order is None else order.total(row.count),
                                       status='error' if row.source_changed else '') for row in self.project.demands])
        self.demands.setColumnHidden(6, order is not None and order.is_default)
        stale = sum(bool(row.source_changed) for row in self.project.demands)
        self.demand_summary.setText(f'{len(self.project.demands)} satır · {sum(row.count for row in self.project.demands)} parça'
            + (f' · {stale} değişmiş kaynak: güncel satırları yeniden aktarın.' if stale else ''))
        self.demand_stack.setCurrentIndex(0 if self.project.demands else 1)
        self.demand_count.setText(str(sum(row.count for row in self.project.demands)))
        self.demand_count.setToolTip(f'{len(self.project.demands)} satır · {sum(row.count for row in self.project.demands)} parça')
        self.update_demand_columns(); self.update_input_summary(); self.update_actions()
        self.refresh_stock_note()

    def add_manual(self):
        dialog = RowDialog(self)
        if dialog.exec() == QDialog.Accepted:
            self.project.demands.append(dialog.value); self.invalidate(); self.refresh_demands()

    def edit_selected(self):
        index = self.demands.currentIndex()
        if not index.isValid() or not self.can_start(): return
        dialog = RowDialog(self, self.project.demands[index.row()])
        if dialog.exec() == QDialog.Accepted:
            self.project.demands[index.row()] = dialog.value
            self.invalidate(); self.refresh_demands()

    def load_example(self):
        if not self.can_start(): return
        self.guard_unsaved('Örnek listeyi açmadan', self._load_example)

    def _load_example(self):
        self.project = Project([Demand('example-1','40×40×2','S235JR','1200',4,thickness='2'),
                                Demand('example-2','40×40×2','S235JR','800',6,thickness='2')])
        for key in ('stock_length','kerf','trim',*ORDER_KEYS): self.form.set_value(key,getattr(self.project,key))
        self.scan_result = None; self.scan_current = False; self._ready_rows = 0; self.last_path = None
        self.scan_model.replace([]); self.scan_summary.setText('Henüz tarama yapılmadı.')
        self.source_label.setText('Açık modeli okuyun veya bir SLDPRT / SLDASM dosyası seçin.')
        self.invalidate(); self.refresh_demands(); self.tabs.setCurrentIndex(0)
        self.set_status('Örnek liste: 1200 mm × 4 ve 800 mm × 6. Ham profil 6000 mm; hesaplayarak kesim planını görün.')
        self.mark_project_saved()

    def edit_demand_cell(self, index, key, value):
        row = self.project.demands[index]; previous = getattr(row, key)
        try:
            if key == 'profile' and row.thickness:
                inferred = section_thickness(str(value))
                if inferred is not None and number(row.thickness) != inferred:
                    raise ValueError('Profil kesiti et kalınlığıyla uyuşmuyor. Düzenle ile kesiti ve et kalınlığını birlikte değiştirin.')
            setattr(row, key, quantity(value) if key == 'count' else str(value))
            row.validate(); self.invalidate()
        except ValueError as error:
            setattr(row, key, previous); self.set_status(str(error), True)
        self.refresh_demands()

    def remove(self):
        selected = {index.row() for index in self.demands.selectionModel().selectedRows()}
        self.project.demands = [row for i,row in enumerate(self.project.demands) if i not in selected]
        self.invalidate(); self.refresh_demands()

    def connect(self):
        if self.can_start(): self.jobs.start(self, check_connection)

    def choose_source(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Kaynak SolidWorks parçası veya montajı seç', '',
                                             'SolidWorks (*.sldprt *.SLDPRT *.sldasm *.SLDASM)')
        if path: self.start_scan(path)

    def refresh_scan(self):
        self.start_scan(self.scan_result.source if self.scan_result else self.last_path)

    def start_scan(self, path):
        if not self.can_start(): return
        self.last_path = path
        self.scan_current = False
        self.update_actions(); self.tabs.setCurrentIndex(1)
        options = Options(self.scan_options.value('update_cut_list'), self.scan_options.value('geometry_length'))
        mapping = deepcopy(self.mapping)
        self.jobs.start(self, lambda events, stop: scan(path, options, mapping, events, stop))

    def refresh_scan_table(self):
        if not self.scan_result:
            self._ready_rows = 0; self.update_actions(); return
        self.scan_model.replace([dict(source=f'{source_name(row.source)} / {row.folder}',
            source_detail=f'{row.source}\nKonfigürasyon: {row.configuration}\nKesim grubu: {row.folder}',
            profile=row.profile, material=row.material, length=row.length, count=row.count,
            angle1=row.angle1, angle2=row.angle2, status=row.status) for row in self.scan_result.rows])
        s = self.scan_result.summary
        self._ready_rows = sum(r.ready for r in self.scan_result.rows)
        self.scan_summary.setText(f'{s["profiles"]} profil parçası · toplam {display(round(number(s["length"])/1000, 2))} m · '
            f'{self._ready_rows} satır hazır'
            + (f' · {s["review"]} eksik bilgi' if s['review'] else '')
            + (f' · {s["excluded"]} hariç (levha, sac, boş grup)' if s['excluded'] else '')
            + (f' · {s["unscanned"]} model okunamadı' if s['unscanned'] else ''))
        self.scan_summary.setToolTip(f'{s["parts"]} parça örneği · {s["weldments"]} Weldment · '
            f'Bilinen toplam boy {display(s["length"])} mm · {s["property_errors"]} özellik alanı sorunlu')
        self.update_actions()

    def edit_scan_cell(self, index, key, value):
        row = self.scan_result.rows[index]
        try:
            parsed = quantity(value) if key == 'count' else str(value)
            if key == 'length': number(parsed, 'Boy', positive=True)
            if key in ('angle1','angle2') and parsed and number(parsed, 'Açı') > 180:
                raise ValueError('Açı 0–180° olmalı.')
            setattr(row, key, parsed); row.reviewed = False; row.geometry_verified = False
            if 'Analiz verisi elle düzenlendi; kaynak/ham boy doğrulaması gerekir.' not in row.issues:
                row.issues.append('Analiz verisi elle düzenlendi; kaynak/ham boy doğrulaması gerekir.')
        except ValueError as error: self.set_status(str(error), True)
        self.refresh_scan_table()

    def review_selected(self):
        index = self.scan_view.currentIndex()
        if not index.isValid() or not self.scan_result: return
        position = self.scan_proxy.mapToSource(index).row(); row = self.scan_result.rows[position]
        if row.excluded:
            show_details(self, 'Profil kesimine uygun olmayan gövde', '\n'.join(row.issues)); return
        dialog = RowDialog(self, row)
        if dialog.exec() == QDialog.Accepted:
            self.scan_result.rows[position] = dialog.value; self.refresh_scan_table()

    def edit_mapping(self):
        dialog = MappingDialog(self)
        if dialog.exec() == QDialog.Accepted:
            self.mapping = dialog.mapping; self.settings.set('profile_property_mapping', deepcopy(self.mapping))
            self.set_status('Property eşleştirmesi kaydedildi. Yeni eşleştirme için verileri yenileyin.')

    def import_scan(self):
        if self.scan_result is None:
            self.set_status('Önce açık modeli veya bir SolidWorks dosyasını tarayın.', True); return
        if not self.scan_current:
            self.set_status('Bu tarama kaydedilmiş projeden geldi. Yeni aktarım için Verileri yenile düğmesini kullanın.', True); return
        stats = transfer(self.project, self.scan_result)
        if stats['added'] or stats['changed']: self.invalidate(); self.refresh_demands(); self.tabs.setCurrentIndex(0)
        self.set_status(f'{stats["added"]} satır eklendi · {stats["duplicate"]} tekrar aktarılmadı · '
            f'{stats["changed"]} değişmiş kaynak · {stats["blocked"]} inceleme/hariç. '
            + ('Değişmiş kaynağın önceki aktarımı korundu; yenisi için ilgili eski satırı seçip kaldırın.' if stats['changed'] else 'Manuel kayıtlar korundu.'),
            bool(stats['changed'] or stats['blocked']))

    def calculate(self):
        if not self.can_start(): return
        snapshot = deepcopy(self.project)
        try: snapshot.validate(require_current=True)
        except ValueError as error:
            self.tabs.setCurrentIndex(0)
            focused = False
            for key in ('stock_length','kerf','trim'):
                try: number(getattr(snapshot,key), positive=key=='stock_length')
                except ValueError:
                    if key == 'trim': self.stock_disclosure.set_expanded(True)
                    self.form.fields[key].setFocus(); focused = True; break
            if not focused and 2*number(snapshot.trim) >= number(snapshot.stock_length):
                self.stock_disclosure.set_expanded(True); self.form.fields['trim'].setFocus()
            self.set_status(str(error), True); return
        stocks, lengths = self.inventory.stock_items(), self.inventory.purchase_lengths()
        self.plan_reservation = None
        def operation(events, stop):
            try: events.put(('profile_plan', optimize(snapshot, stop=stop, stock_items=stocks, purchase_lengths=lengths)))
            except Cancelled: events.put(('phase', 'Planlama durduruldu.'))
            except ValueError as error: events.put(('profile_plan_error', str(error)))
        self.jobs.start(self, operation)
        self.set_status('Kesim planı hesaplanıyor…')

    def handle_events(self, events):
        super().handle_events(events)
        for kind, value in events:
            if kind == 'phase': self.set_status(value)
            elif kind == 'profile_plan_error':
                self.tabs.setCurrentIndex(0); self.set_status(value, True)
            elif kind == 'connection_done':
                self.set_status('SolidWorks bağlantısı hazır · ' + value.get('revision','') if value['connected'] else value['error'], not value['connected'])
            elif kind == 'weldment_scan':
                self.scan_result = value; self.scan_current = True
                if reconcile(self.project, value): self.invalidate(); self.refresh_demands()
                self.refresh_scan_table(); self.tabs.setCurrentIndex(1)
                self.source_label.setText(f'{source_name(value.source)} · {value.configuration}')
                self.source_label.setToolTip(value.source)
                if value.unscanned:
                    failures=[d for d in value.diagnostics if d.get('configuration')]
                    detail=next((d.get('detail','') for d in failures or value.diagnostics),'Tarama ayrıntılarını açın.')
                    self.set_status(f'{value.unscanned} belge okunamadı. {detail}', True)
                elif not value.rows:
                    self.set_status('Bu konfigürasyonda Cut List bulunamadı. SolidWorks’te kesim listesini '
                                    'oluşturup/güncelleyip tekrar tarayın.', True)
                else:
                    self.set_status('Tarama tamamlandı. Kesim listesini PDF / Excel kaydedebilir veya hazır satırları kesim planına ekleyebilirsiniz.')
            elif kind == 'profile_plan':
                self.plan = value
                self.plan_model.replace([dict(bar=i+1, group=bar_name(bar),
                    cuts=cut_pattern(bar), remaining=bar.remaining,
                    origin=f'{bar.source or "Satın alınacak"} · {mm(bar_length(value, bar))} mm')
                    for i,bar in enumerate(value.bars)])
                totals = plan_totals(value)
                usage = format(totals['usage'], '.1f').replace('.', ',')
                buy = [b for b in value.bars if not b.stock_id]
                taken = len(value.bars) - len(buy)
                self.plan_summary.setText(f'{totals["bars"]} çubuktan {totals["count"]} parça kesilecek · '
                    + (f'{taken} çubuk stoktan, ' if taken else '')
                    + (f'{len(buy)} çubuk satın alınacak (' + ', '.join(f'{n} × {mm(l)} mm' for l, n in
                        sorted({(bar_length(value, b)): sum(1 for x in buy if bar_length(value, x) == bar_length(value, b)) for b in buy}.items())) + ')'
                       if buy else 'satın alma yok'))
                self.plan_numbers.setText(f'Kullanım %{usage} · Artan profil {mm(totals["remaining"])} mm · '
                    f'Testere kaybı {mm(totals["saw"])} mm · Uç düzeltme kaybı {mm(totals["trim"])} mm')
                self.plan_numbers.setToolTip('Kullanım oranı: parça boyları + ilave boylar / toplam ham çubuk boyu. Testere ve uç düzeltmesi ayrıca kayıptır.')
                self.plan_proof.setText('Bu liste için en az çubuk adedi doğrulandı.' if value.optimal else
                    'Geçerli kesim planı. Daha az çubukla çözüm olamayacağı garanti edilmez.')
                self.plan_proof.setToolTip(value.method)
                self.plan_stack.setCurrentIndex(0)
                from .patterns import source_resolver
                try: keep = self.keep_threshold()
                except ValueError: keep = None
                self.cut_map.set_plan(value, resolve=source_resolver(self.inventory), keep_from=keep)
                self.show_plan_figures(value)
                self.tabs.setCurrentIndex(2); self.plan_view.selectRow(0); self.draw_bar(0)
                self.set_status('Kesim planı miktar, malzeme grubu ve stok sınırlarına karşı doğrulandı.')
            elif kind == 'profile_saved': self.mark_project_saved()
            elif kind == 'profile_io': self.set_status(value)
            elif kind == 'profile_project':
                project, result = value
                self.project = project
                for key in ('stock_length','kerf','trim',*ORDER_KEYS): self.form.set_value(key,getattr(project,key))
                self.scan_result = result; self.scan_current = False
                self.last_path = result.source if result is not None else None
                self.scan_model.replace([]); self.refresh_scan_table()
                self.source_label.setText('Kaydedilmiş tarama · Yeni aktarım için Verileri yenile düğmesini kullanın.')
                self.invalidate(); self.refresh_demands(); self.set_status('Proje açıldı; sonuç için yeniden hesaplayın.')
                self.mark_project_saved()
        self.update_actions()

    def draw_bar(self, index):
        if not self.plan or not 0 <= index < len(self.plan.bars): return
        self.cut_order.show_bar(self.plan, index)
        if hasattr(self, 'cut_map'): self.cut_map.select_bar(index)

    def theme_changed(self):
        if hasattr(self, 'plan_view'): self.draw_bar(max(0,self.plan_view.currentIndex().row()))

    def scan_details(self):
        if not self.scan_result: return
        lines = [f'{row.source} [{row.configuration}] / {row.folder} · {row.status}\n' +
                 '\n'.join(row.issues+row.errors()) + f'\nBoy kaynağı: {row.length_source} · {row.freshness}\nKaynak gösterim birimi: {row.display_unit or "okunamadı"} · Hesap: mm\n' +
                 '\n'.join(f'{p.name}: ham={p.raw} | çözümlenmiş={p.evaluated} | {p.status}' for p in row.properties.values())
                 for row in self.scan_result.rows]
        lines += [f'{value.get("source", "Kaynak")} [{value.get("configuration", "—")}]\n'
                  + str(value.get('detail') or '') for value in self.scan_result.diagnostics]
        show_details(self, 'Weldments · Tarama ayrıntıları', '\n\n'.join(lines) or 'Cut List bulunamadı.')

    def save_project(self):
        if not self.can_start(): return
        path,_ = QFileDialog.getSaveFileName(self, 'Profil kesim projesini kaydet', '', 'Profil projesi (*.gokprofile)')
        if not path: return
        project, result = deepcopy(self.project), deepcopy(self.scan_result)
        def operation(events,stop):
            try:
                save(project,result,path,stop=stop)
                events.put(('profile_saved',path)); events.put(('profile_io','Profil kesim projesi kaydedildi.'))
            except Cancelled: events.put(('phase','Proje kaydı durduruldu; önceki dosya korundu.'))
        self.jobs.start(self,operation)

    def open_project(self):
        if not self.can_start(): return
        self.guard_unsaved('Başka proje açmadan', self._open_project)

    def _open_project(self):
        path,_ = QFileDialog.getOpenFileName(self, 'Profil kesim projesini aç', '', 'Profil projesi (*.gokprofile)')
        if not path: return
        def operation(events,stop):
            try:
                checkpoint(stop); result=load(path); checkpoint(stop)
                events.put(('profile_project',result))
            except Cancelled: events.put(('phase','Proje açma durduruldu; önceki liste korundu.'))
        self.jobs.start(self,operation)

    def export_cut_list(self, kind, *, scan=False):
        """Workshop cut list (length, quantity, angles per profile) as PDF or Excel.

        From the SolidWorks tab (or with no parts entered) the scanned model is exported as
        the model states it; otherwise the parts list on the first tab.
        """
        if not self.can_start(): return
        from .cutlist import from_scan, from_project, export_pdf, export_excel
        use_scan = self.scan_result is not None and (scan or self.tabs.currentIndex() == 1 or not self.project.demands)
        try:
            cut_list = from_scan(self.scan_result) if use_scan else from_project(self.project)
        except ValueError as error:
            self.set_status(str(error), True); return
        if not cut_list.groups:
            self.set_status('Kesim listesine girecek profil yok.', True); return
        name = (source_name(self.scan_result.source).rsplit('.', 1)[0] if use_scan else 'profil') + '-kesim-listesi'
        title, pattern = (('PDF kaydet', 'PDF (*.pdf)') if kind == 'pdf' else ('Excel kaydet', 'Excel (*.xlsx)'))
        path, _ = QFileDialog.getSaveFileName(self, 'Kesim listesini ' + title.split()[0] + ' olarak kaydet',
                                              name + '.' + kind, pattern)
        if not path: return
        if not path.lower().endswith('.' + kind): path += '.' + kind
        plan = deepcopy(self.plan) if not use_scan else None
        def operation(events, stop):
            try:
                if kind == 'pdf': export_pdf(cut_list, path, stop=stop)
                else: export_excel(cut_list, path, plan=plan, stop=stop)
                events.put(('profile_io', f'Kesim listesi kaydedildi: {cut_list.count} parça, '
                                          f'{len(cut_list.groups)} profil · {path}'))
            except Cancelled: events.put(('phase', 'Kayıt durduruldu; yarım dosya yayımlanmadı.'))
        self.jobs.start(self, operation)

    def export_plan(self):
        """The computed plan as Excel or CSV: one row per cut, only what the workshop needs."""
        if self.plan is None or not self.can_start(): return
        path, chosen = QFileDialog.getSaveFileName(self, 'Kesim planını dışa aktar', 'kesim-plani.xlsx',
                                                   'Excel (*.xlsx);;CSV (*.csv)')
        if not path: return
        if not path.lower().endswith(('.xlsx', '.csv')): path += '.csv' if 'CSV' in (chosen or '') else '.xlsx'
        from .reports import cut_plan
        try:
            cut_plan(self.plan, path, self.inventory)
        except OSError as error:
            self.set_status(f'Kesim planı kaydedilemedi: {error}', True); return
        self.set_status(f'Kesim planı kaydedildi: {path}')

    def report(self):
        if not self.can_start(): return
        path,_ = QFileDialog.getSaveFileName(self, 'Kesim ve tarama raporunu kaydet', '', 'CSV (*.csv)')
        if not path: return
        project, result, plan = deepcopy(self.project), deepcopy(self.scan_result), deepcopy(self.plan)
        def operation(events,stop):
            try:
                export_report(project,result,plan,path,stop=stop)
                events.put(('profile_io','CSV raporu kaydedildi.'))
            except Cancelled: events.put(('phase','Rapor kaydı durduruldu; yarım rapor yayımlanmadı.'))
        self.jobs.start(self,operation)
