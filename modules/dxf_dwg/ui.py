"""Sheet-metal exports and source-matched preview; shared export flow is intact."""

from pathlib import Path
from shared.files import write_csv_atomic

from PySide6.QtCore import Qt, QTimer, QEvent, Slot, QFileSystemWatcher, QObject, QSignalBlocker
from PySide6.QtWidgets import QSplitter, QFileDialog, QHeaderView, QHBoxLayout, QCheckBox, QGridLayout, QVBoxLayout, QWidget
from gui_qt.export import ExportPage, AdaptiveRow
from gui_qt.components import label, button, ValueForm, Disclosure, fit_columns, scroll, section_header
from modules.cad_converter.models import Cancelled
from modules.cad_converter.api import RestoreError
from .preview.models import Request, MeshCache, PreviewCache, file_stamp
from .preview.panel import PreviewPanel
from .preview.cancellation import cancellable_read
from .inventory import display_rows, selected_items
from shared.order_quantity import OrderQuantity
from .table import SheetTableModel
from gui_qt.models import LABELS


def capture(request, cache, stop=None, **options):
    # Open the SolidWorks adapter in the preview worker on first use.
    from .preview.solidworks import capture as read_preview
    return read_preview(request, cache, stop, **options)


def _accepts(function, name):
    """Whether a (possibly injected) preview reader takes the keyword ``name``."""
    import inspect
    try:
        parameters = inspect.signature(function).parameters
    except (TypeError, ValueError):
        return False
    return name in parameters or any(p.kind is p.VAR_KEYWORD for p in parameters.values())


class _PageEvents(QObject):
    """Explicit GUI-affine receiver, avoiding a shadowed inherited Qt slot.

    PySide can bind an override of ExportPage's decorated slot through the
    inherited meta-method. Composition gives JobManager one unambiguous slot.
    """
    def __init__(self, page):
        super().__init__(page)
        self.page = page

    @Slot(object)
    def accept(self, events):
        self.page.process_events(events)


class SettingsRibbon(QWidget):
    """Setting groups side by side under the page commands; they wrap to more rows when narrow."""
    def __init__(self, groups, minimum=270):
        super().__init__()
        self.setObjectName('dxfRibbon'); self.setAttribute(Qt.WA_StyledBackground, True)
        self.groups, self.minimum, self.columns = groups, minimum, None
        self.grid = QGridLayout(self); self.grid.setContentsMargins(8, 6, 8, 8)
        self.grid.setHorizontalSpacing(20); self.grid.setVerticalSpacing(12)
        self.arrange(len(groups))

    def arrange(self, columns):
        columns = max(1, min(len(self.groups), columns))
        if columns == self.columns:
            return
        self.columns = columns
        for group in self.groups:
            self.grid.removeWidget(group)
        for index, group in enumerate(self.groups):
            self.grid.addWidget(group, index // columns, index % columns, Qt.AlignTop)
        for column in range(len(self.groups)):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange(event.size().width() // self.minimum)


def ribbon_group(title, *widgets, trailing=()):
    group = QWidget(); box = QVBoxLayout(group); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(6)
    box.addWidget(section_header(title, *trailing))
    for widget in widgets:
        box.addWidget(widget)
    box.addStretch(1)
    group.setMinimumWidth(240)
    return group


class DxfDwgPage(ExportPage):
    def __init__(self, context):
        super().__init__(context, 'dxf_dwg')
        self.inventory = None
        self.checked_instances = {}
        self._legacy_save_csv=self.results.save_csv
        self.results.save_csv=self.save_sheet_csv
        self.scan_origin = ('folder', '')
        self.active_scan_button = button('Aktif montajı tara', self.scan_active)
        self.file_scan_button = button('Dosya seç…', self.scan_file)
        self.file_scan_button.setToolTip('SLDPRT veya SLDASM seçerek sac gövdelerini tara')
        self.active_scan_button.setToolTip('SolidWorks’te açık olan etkin montajın sac gövdelerini tara')
        self.controls.extend((self.active_scan_button,self.file_scan_button))
        # Alternative sources sit directly under the folder field, side by side.
        self.scan_actions = AdaptiveRow(self.active_scan_button,self.file_scan_button)
        self.form.form.insertRow(1,self.scan_actions)
        self.start_button.setText('Seçili parçaları dışa aktar')
        self.start_button.setToolTip('İşaretli sac gövdelerini ayrı DXF/DWG dosyalarına aktarır; kaynak CAD dosyaları kaydedilmez.')
        previous_model = self.results.model
        self.results.model = SheetTableModel()
        self.results.proxy.setSourceModel(self.results.model)
        self.source_files.proxy.setSourceModel(self.results.model)
        previous_model.deleteLater()
        self.results.table.setItemDelegateForColumn(1, None)
        self.results.table.setItemDelegateForColumn(6, self.status_delegate)
        self.fit_sheet_columns()
        self.results.table.setColumnHidden(7,True)  # Full detail remains in tooltip / Return / CSV.
        self.results.table.setColumnHidden(2,True)  # Body column appears for multi-body inventories.
        self.results.filter.setItemText(self.results.filter.findData('pending'),'Hazır')
        controls = QHBoxLayout()
        self.select_all_button = button('Tümünü seç', lambda:self.select_sheets(True))
        self.select_all_button.setToolTip('Tüm hazır sac parçaları seç')
        self.select_all_button.setAccessibleName('Tüm sac parçaları seç')
        self.select_none_button = button('Seçimi kaldır', lambda:self.select_sheets(False))
        self.group_instances = QCheckBox('Grupla')
        self.group_instances.setToolTip('Özdeş parçaları grupla; kapatınca montaj örneklerini ayrı göster')
        self.group_instances.setAccessibleName('Özdeş parçaları grupla / ayrı göster')
        # Always opens grouped (one row per part, Adet = assembly count). Showing single
        # occurrences is a per-look choice, not remembered: a forgotten off state listed
        # every occurrence as its own "1 adet" row.
        self.group_instances.setChecked(True)
        self.group_instances.toggled.connect(self.render_inventory)
        for widget in (self.select_all_button,self.select_none_button,self.group_instances):
            controls.addWidget(widget);self.controls.append(widget)
        controls.addStretch()
        self.results.layout.insertLayout(1,controls)
        self.results.model.selectionEdited.connect(self.sheet_selection_changed)
        for signal in (self.results.model.modelReset,self.results.model.rowsInserted,self.results.model.rowsRemoved):
            signal.connect(self.update_source_count)
            signal.connect(self.refresh_outcome)
        self.results.cleared.connect(self.clear_inventory)
        self.naming_form=ValueForm(self.settings,'dxf_dwg_')
        for option, title in (('code','Parça kodunu kullan'),('body','Gövde adını ekle'),
                              ('configuration','Konfigürasyon ekle'),('material','Malzeme ekle')):
            control = self.naming_form.check('name_'+option,title,False)
            self.form.fields['name_'+option] = control
        self.naming_form.changed.connect(self.form.changed)
        self.material_map_button = button('Malzeme eşleme…', self.edit_material_map)
        self.material_map_button.setToolTip('SolidWorks malzeme adlarını katalog adlarına eşler; Nesting aktarım listesi bu eşlemeyi kullanır.')
        self.naming_form.form.addRow(self.material_map_button); self.controls.append(self.material_map_button)
        self.naming_options=Disclosure('Dosya adlandırma',self.naming_form,expanded=False)
        self.options_form.form.addRow(self.naming_options)
        self.preview_before_export = self.options_form.check(
            'preview_before_export', 'Kaydetmeden önce önizle', True)
        self.preview_before_export.setToolTip(
            'Önce seçili parçanın açınımını gösterir. Listeden parçaları kontrol edin; '
            'kaydetmek için Seçili parçaları dışa aktar düğmesine tekrar basın.')
        self.form.fields['preview_before_export'] = self.preview_before_export
        for key, title, default, tip in (
                ('order_sets', 'Takım adedi', '1', 'Montaj adedi bu sayıyla çarpılır.'),
                ('order_spare_percent', 'Yedek · %', '0', 'Takım adedinden sonra eklenir; sonuç yukarı yuvarlanır.'),
                ('order_spare_fixed', 'Yedek · adet', '0', 'Her parçaya eklenen sabit yedek adet.')):
            field = self.options_form.text(key, title, default)
            field.setToolTip(tip)
            self.form.fields[key] = field
        self.options_form.form.addRow(label('Toplam adet = montaj adedi × takım + % yedek (yukarı yuvarlanır) + yedek adet.', 'muted'))
        self.options_form.changed.connect(lambda key: self.render_inventory() if key.startswith('order_') else None)
        self.options_form.form.addRow(label('Her sac gövdesi ayrı aktarılır. Kalınlık ve toplam adet dosya adına yazılır; gerekli gövde/konfigürasyon ayrımı otomatik eklenir.', 'muted'))
        self._events = _PageEvents(self)
        self.handle_events = self._events.accept
        self.preview = PreviewPanel()
        self.preview.set_mesh_visible(self.settings.get('dxf_dwg_show_3d', True) is not False)
        self.preview.meshVisibilityChanged.connect(lambda value: self.settings.set('dxf_dwg_show_3d', value))
        self.preview.set_flat_visible(self.settings.get('dxf_dwg_show_2d', True) is not False)
        self.preview.flatVisibilityChanged.connect(lambda value: self.settings.set('dxf_dwg_show_2d', value))
        self.preview.refresh_button.setToolTip('Önizlemeyi yeniler; değiştirilmiş SolidWorks belgeleri sessizce otomatik kaydedilir.')
        self.preview_cache = MeshCache()
        self.preview_snapshots = PreviewCache()
        self.preview_snapshot_cached = False
        self.preview_snapshot_key = None
        self.preview_generation = 0
        self.preview_request = self.preview_pending = None
        self.preview_running = False
        self._preview_cancelled = False
        self._stop_message_pending = False
        self._preview_restore_failed = False
        self._preview_restore_detail = ''
        self._capture_geometry = None
        self.preview_force = False
        self._export_after_preview = False
        self._preview_after_scan = False
        self._awaiting_flat_review = False
        self.preview_payload = None
        self.preview_timer = QTimer(self); self.preview_timer.setSingleShot(True); self.preview_timer.setInterval(180)
        # Precise: on Windows a coarse 180 ms timer becomes a low-priority WM_TIMER
        # that a busy message queue can starve, leaving a queued preview unread.
        self.preview_timer.setTimerType(Qt.PreciseTimer)
        self.preview_timer.timeout.connect(self.start_preview)
        self.preview_button = self.action('Önizleme', self.show_preview, locked=False)
        self.last_transfer = None
        self.nesting_button = self.action("Nesting'e gönder", self.send_to_nesting, locked=False)
        self.nesting_button.setToolTip('Son aktarımın dosyalarını kalınlık, adet ve malzemesiyle Nesting içe aktarma penceresinde açar.')
        self.nesting_button.setEnabled(False)
        self.stop_button.clicked.connect(self.cancel_pending_preview)
        self.preview.refreshRequested.connect(self.refresh_preview)
        self.preview_splitter = QSplitter(Qt.Horizontal)
        self.preview_splitter.setChildrenCollapsible(False)
        self.results.tabs.removeTab(0)
        self.preview_splitter.addWidget(self.results.table)
        self.preview_splitter.addWidget(self.preview)
        self.preview_splitter.setSizes([650, self.preview_width()])
        self.results.tabs.insertTab(0, self.preview_splitter, 'Dosyalar')
        self.results.tabs.setCurrentIndex(0)
        self.results.table.show()
        self.preview_compact = False
        self._moving_preview = False
        self.preview_layout_timer = QTimer(self)
        self.preview_layout_timer.setSingleShot(True)
        self.preview_layout_timer.timeout.connect(self.layout_preview)
        self.results.installEventFilter(self)
        self.results.table.selectionModel().currentChanged.connect(self.selection_changed)
        self.source_files.view.selectionModel().currentChanged.connect(self.selection_changed)
        self.results.table.clicked.connect(self.selection_changed)
        self.source_files.view.clicked.connect(self.selection_changed)
        self.results.model.dataChanged.connect(self.selected_updated)
        self.results.model.modelReset.connect(self.clear_preview)
        self.results.cleared.connect(self.clear_preview)
        self.results.cleared.connect(self.preview_snapshots.clear)
        self.jobs.finished.connect(self.resume_preview)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self.source_changed)
        self.form.changed.connect(self.preview_option_changed)
        self._capture = capture  # injectable boundary; no COM import or connection during construction
        self.build_ribbon_layout()
        self.preview_layout_timer.start(0)

    def build_ribbon_layout(self):
        """Settings on top in a ribbon of groups, the part list and preview below at full width.

        Same widgets, values and commands as the shared transfer layout; only their
        place changes (Kaynak · Çıktı · Aktarım seçenekleri · Sac gövdeleri).
        """
        old = self.splitter
        self.options.set_expanded(True); self.options.toggle.hide()      # the group title already names it
        self.source_files.view.setMinimumHeight(72)
        self.source_files.setMinimumWidth(240)
        groups = [ribbon_group('1 · Kaynak', self.form),
                  ribbon_group('2 · Çıktı', self.output_form, trailing=(self.open_output_button,)),
                  ribbon_group('3 · Seçenekler', self.options),
                  self.source_files]
        self.ribbon = SettingsRibbon(groups)
        self.splitter = QSplitter(Qt.Vertical); self.splitter.setObjectName('dxfWorkspace')
        self.splitter.setChildrenCollapsible(False)
        self.source_scroll = scroll(self.ribbon); self.source_scroll.setMinimumHeight(110)
        self.source_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.splitter.addWidget(self.source_scroll); self.splitter.addWidget(self.results)
        self.splitter.setStretchFactor(0, 0); self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([250, 650])
        self.ribbon_height = None      # set when the user drags the divider; otherwise fitted to the window
        self.splitter.splitterMoved.connect(lambda *_: setattr(self, 'ribbon_height', self.splitter.sizes()[0]))
        self.layout.replaceWidget(old, self.splitter)
        old.hide(); old.setParent(None); old.deleteLater()
        self.build_menu()

    def build_menu(self):
        """Classic drop-down menus over the same commands and settings (nothing duplicated)."""
        from gui_qt.page_menu import PageMenuBar
        bar = self.menu_bar = PageMenuBar(self); f = self.form.fields
        menu = bar.addMenu('&Dosya')
        self.menu_commands = [
            (bar.command(menu, 'Klasörü tara', self.scan, shortcut='Ctrl+R', tip='Kaynak klasördeki sac gövdelerini bul'), self.scan_button),
            (bar.command(menu, 'Aktif montajı tara', self.scan_active), self.active_scan_button),
            (bar.command(menu, 'Dosya seç ve tara…', self.scan_file, shortcut='Ctrl+O'), self.file_scan_button)]
        menu.addSeparator()
        self.menu_commands += [(bar.command(menu, 'Rapor kaydet…', self.results.save_dialog, shortcut='Ctrl+S'), self.results.save),
                               (bar.command(menu, 'Günlüğü kopyala', self.results.copy_log_text), self.results.copy_log),
                               (bar.command(menu, 'Listeyi temizle', self.results.clear), self.results.clear_button)]
        menu = bar.addMenu('&Kaynak')
        bar.command(menu, 'Kaynak klasör seç…', self.source.browse)
        bar.check(menu, 'Alt klasörleri de tara', f['recursive'])
        menu = bar.addMenu('&Çıktı')
        bar.command(menu, 'Çıktı klasörü seç…', self.output.browse)
        bar.command(menu, 'Çıktı klasörünü aç', self.open_output_button.click)
        menu.addSeparator(); bar.choice(menu.addMenu('Çıktı türü'), f['format'], key='Çıktı türü')
        menu = bar.addMenu('&Seçenekler')
        for key, title in (('overwrite', 'Üzerine yaz'), ('bend_lines', 'Büküm çizgilerini ekle'),
                           ('group_by_thickness', 'Kalınlığa göre klasörle'), ('preview_before_export', 'Kaydetmeden önce önizle')):
            bar.check(menu, title, f[key])
        naming = menu.addMenu('Dosya adına ekle')
        for key, title in (('code', 'Parça kodu'), ('body', 'Gövde adı'), ('configuration', 'Konfigürasyon'), ('material', 'Malzeme')):
            bar.check(naming, title, f['name_' + key], key='Dosya adı/' + title)
        menu = bar.addMenu('S&eçim')
        self.menu_commands += [(bar.command(menu, 'Tümünü seç', lambda: self.select_sheets(True), shortcut='Ctrl+A'), self.select_all_button),
                               (bar.command(menu, 'Seçimi kaldır', lambda: self.select_sheets(False)), self.select_none_button)]
        bar.check(menu, 'Özdeş parçaları grupla', self.group_instances)
        menu = bar.addMenu('&Aktarım')
        self.menu_commands += [(bar.command(menu, 'Önizleme', self.show_preview, shortcut='F5'), self.preview_button),
                               (bar.command(menu, 'Seçili parçaları dışa aktar', self.start_export, shortcut='Ctrl+E'), self.start_button),
                               (bar.command(menu, 'Durdur', self.jobs.cancel, shortcut='Esc'), self.stop_button)]
        from PySide6.QtWidgets import QMenu
        for menu in bar.findChildren(QMenu):
            menu.aboutToShow.connect(lambda: bar.sync_enabled(self.menu_commands))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'ribbon') and self.splitter.height() > 0:
            # Settings take at most ~30 % of short windows so the list and preview keep their room.
            total = self.splitter.height() - self.splitter.handleWidth()
            fitted = max(110, min(self.ribbon.sizeHint().height() + 4, int(total * .3) if total < 760 else 280))
            height = min(self.ribbon_height or fitted, max(110, total - 320))
            self.splitter.setSizes([height, max(0, total - height)])

    def fit_sheet_columns(self):
        """Header-fitted, draggable widths: every caption stays readable and the
        part name takes the free width (shared ColumnFitter behaviour)."""
        table = self.results.table; header = table.horizontalHeader()
        header.setTextElideMode(Qt.ElideRight)
        bold = header.font(); bold.setBold(True)
        from PySide6.QtGui import QFontMetrics
        metrics = QFontMetrics(bold)
        # Caption + section padding + a little air; content minimums keep
        # typical values (S235JR, Kısmen tamamlandı) unclipped.
        minimum = {0: 44, 2: 90, 3: 0, 4: 76, 5: 52, 6: 150, 7: 160}
        defaults = {index: max(minimum.get(index, 60), metrics.horizontalAdvance(self.results.model.headerData(index, Qt.Horizontal)) + 20)
                    for index in range(self.results.model.columnCount()) if index != 1}
        fit_columns(table, elastic=1, minimum=170, fixed=(0,), defaults=defaults, autofit=(4, 6),
                    settings=self.settings, key='dxf_dwg.sheets')
        # Status reads right after the part name, so it stays in view when a
        # narrow table scrolls horizontally (model column order is unchanged).
        header.moveSection(header.visualIndex(6), 2)

    def fit_part_column(self):
        self.results.table.column_fitter.fit()

    def theme_changed(self):
        super().theme_changed()
        if hasattr(self, 'preview'):
            self.preview.set_appearance(self.context.appearance)

    def clear_inventory(self):
        self.inventory = None; self.checked_instances.clear()

    def save_sheet_csv(self,path):
        if self.inventory is None:return self._legacy_save_csv(path)
        rows=[];order=self.order_quantity(strict=False)
        for row in self.inventory:
            selected=len(set(row['instances']) & self.checked_instances.get(row['sheet_id'],set()))
            rows.append((row['source'],row['configuration'],row.get('code',''),row['body_name'],
                row.get('thickness_mm',''),row.get('material',''),row['quantity'],selected,
                order.total(selected) if order is not None and selected else '',
                'Hazır' if row['status']=='pending' else LABELS.get(row['status'],row['status']),row.get('output',''),row.get('detail','')))
        write_csv_atomic(path,('Kaynak','Konfigürasyon','Parça kodu','Gövde','Kalınlık mm','Malzeme',
                               'Montaj adedi','Seçili adet','Toplam adet','Durum','Çıktı','Açıklama'),rows)

    def update_source_count(self,*args):
        self.source_files.counter.setText(f'Sac gövdeleri · {self.results.model.rowCount()}')
        if not self.results.model.rowCount():
            self.source_files.search.clear();self.source_files.timer.stop();self.source_files.proxy.set_query('')

    def render_inventory(self,*args):
        if self.inventory is None:
            return
        rows = display_rows(self.inventory,self.checked_instances,self.group_instances.isChecked())
        order = self.order_quantity(strict=False)
        for row in rows:
            # A single occurrence row shows the production count of its whole group.
            row['order_total'] = None if order is None else order.total(row['quantity'] if row['grouped'] else row['total_quantity'])
        self.results.model.replace(rows)
        self.results.table.setColumnHidden(2,all(r.get('body_count',1)==1 for r in self.inventory))
        self.fit_part_column()
        self.results.refresh_count()

    def sheet_selection_changed(self,row,checked):
        if 'sheet_id' not in row:
            return
        selected = self.checked_instances.setdefault(row['sheet_id'],set())
        if checked: selected.update(row['instances'])
        else: selected.difference_update(row['instances'])

    def select_sheets(self,checked):
        if self.jobs.busy:
            return
        if self.inventory is None:
            for row in self.results.model.rows: row['selected'] = checked
            self.results.model.layoutChanged.emit()
            return
        for row in self.inventory:
            self.checked_instances[row['sheet_id']] = set(row['instances']) if checked and row.get('exportable') else set()
        self.render_inventory()

    def send_to_nesting(self):
        """Open the last export in Nesting's import dialog, values from the transfer list (S2)."""
        from shared.transfer_list import read
        if self.jobs.busy or not self.last_transfer:
            return
        folder = Path(self.last_transfer).parent
        try:
            entries = read(folder)
        except ValueError as error:
            return self.set_status(str(error), True)
        files = [folder/entry['path'] for entry in entries.values() if (folder/entry['path']).is_file()]
        # A part exported as both DXF and DWG is sent once, as DXF (same rule as folder import).
        drawings = {str(f.with_suffix('')).casefold() for f in files if f.suffix.lower() == '.dxf'}
        files = [str(f) for f in files if f.suffix.lower() == '.dxf' or str(f.with_suffix('')).casefold() not in drawings]
        if not files:
            return self.set_status('Aktarım listesinde gönderilecek dosya kalmadı.', True)
        if 'nesting' not in self.context.pages:
            return self.set_status('Nesting modülü bu pakette yok.', True)
        nesting = self.context.pages['nesting']
        navigate = getattr(self.context, 'navigate', None)
        if navigate is not None: navigate('nesting')
        nesting.configure_import(files, detail=f'{len(files)} dosya DXF / DWG aktarımından geldi.')

    def edit_material_map(self):
        from gui_qt.material_map import edit
        names = sorted({row.get('material') for row in self.inventory or () if row.get('material')})
        mapping = edit(self, self.settings, names)
        if mapping is not None:
            self.set_status(f'Malzeme eşleme kaydedildi · {len(mapping)} satır.')

    def order_quantity(self, *, strict=True):
        """Sets and spares from the options; invalid input raises, or is None when not strict."""
        try:
            return OrderQuantity.parse(self.form.value('order_sets'), self.form.value('order_spare_percent'),
                                       self.form.value('order_spare_fixed'))
        except ValueError:
            if strict: raise
            return None

    def validate(self, *, output=False):
        values = super().validate(output=output)
        if output: self.order_quantity()
        return values

    def export_arguments(self):
        if self.inventory is None:
            return {}  # Compatibility for integrations supplying legacy result rows.
        from gui_qt.material_map import load as material_map
        order = self.order_quantity()
        return dict(items=selected_items(self.inventory,self.checked_instances),
                    naming=tuple(k for k in ('code','body','configuration','material') if self.form.value('name_'+k)),
                    order=None if order.is_default else order, material_map=material_map(self.settings))

    def prepare_export_results(self):
        if self.inventory is None:
            return super().prepare_export_results()
        self.results.results.clear(); self.results.log.clear()
        self.results.refresh_count(); self.refresh_outcome()

    def scan_active(self):
        self.scan_origin = ('active','')
        self.scan_inventory()

    def scan_file(self):
        if not self.can_start():
            return
        path,_ = QFileDialog.getOpenFileName(self,'SolidWorks sac parçası / montaj seç','','SolidWorks (*.SLDPRT *.SLDASM *.sldprt *.sldasm)')
        if path:
            self.source.setText(str(Path(path).parent))
            self.scan_origin = ('file',path)
            self.scan_inventory()

    def scan_inventory(self):
        if not self.can_start():
            return
        from .sheetmetal import scan_sources
        mode,path = self.scan_origin
        self._preview_cancelled = False
        self.preview_snapshots.clear()
        self.inventory = None; self.checked_instances.clear()
        self.results.reset()
        recursive = self.form.value('recursive')
        self.jobs.start(self,lambda sink,stop:scan_sources(path,recursive,sink,stop,mode=mode))
        self.set_status('Sac gövdeleri taranıyor…')

    def eventFilter(self, watched, event):
        if watched is self.results and event.type() == QEvent.Resize:
            self.preview_layout_timer.start(0)
        return super().eventFilter(watched, event)

    def layout_preview(self):
        if self._moving_preview:
            return
        compact = self.results.width() < 700
        if compact == self.preview_compact:
            return
        self._moving_preview = True
        try:
            if compact:
                self.results.tabs.addTab(self.preview, 'Önizleme')
            else:
                index = self.results.tabs.indexOf(self.preview)
                if index >= 0: self.results.tabs.removeTab(index)
                self.preview_splitter.addWidget(self.preview)
                width = self.preview_width()
                self.preview_splitter.setSizes([max(250, self.results.width()-width), width])
                self.results.table.show()
                self.preview.show()
            self.preview_compact = compact
        finally:
            self._moving_preview = False

    def preview_width(self):
        """Preview takes ~38 % of the results pane; the file table keeps the rest."""
        return max(300, min(420, int(self.results.width()*.38)))

    def _reveal_preview(self):
        self.layout_preview()
        self.results.tabs.setCurrentWidget(self.preview if self.preview_compact else self.preview_splitter)

    def show_preview(self):
        """Reveal and populate the existing panel, even before any output exists."""
        if self.context.closing:
            return False
        self._reveal_preview()
        self._preview_cancelled = False  # An explicit Preview command resumes a stopped read.
        if self.preview_request and not self._source_in_scope(self.preview_request.source):
            self.clear_preview()
        self._awaiting_flat_review = True
        if self.preview_request:
            if self._flat_ready_for_export():
                self.preview.focus_flat()
            elif not self.preview_running and self.preview_pending is None:
                self.refresh_preview()
            return True
        if any(self._source_in_scope(row['source']) for row in self.results.model.rows):
            return self._select_preview_row()
        if not self.can_start():
            return False
        self._preview_after_scan = True
        self.scan()  # Folder discovery only: no CAD Save3 or production export.
        if not self.jobs.busy or self.jobs.owner is not self:
            self._preview_after_scan = False
            return False
        return True

    def _source_in_scope(self, source):
        if self.inventory is not None:
            return any(row['source']==source for row in self.inventory)
        root = self.form.value('source')
        if not root:
            return True
        path, folder = Path(source).resolve(), Path(root).resolve()
        return path.is_relative_to(folder) if self.form.value('recursive') else path.parent == folder

    def _select_preview_row(self):
        if self.context.closing or self._preview_cancelled:
            return False
        self._reveal_preview()
        index = self.results.table.currentIndex()
        if not index.isValid() or not self._source_in_scope(index.data(Qt.UserRole)['source']):
            index = next((candidate for row in range(self.results.proxy.rowCount())
                          if (candidate := self.results.proxy.index(row, 0)).isValid()
                          and self._source_in_scope(candidate.data(Qt.UserRole)['source'])),
                         self.results.proxy.index(-1, 0))
        if not index.isValid():
            self.set_status('Önizleme için görünür bir SLDPRT parçası seçin.', True)
            return False
        self.results.table.setCurrentIndex(index)
        self.request_preview(index.data(Qt.UserRole))
        return True

    def scan(self):
        self.preview_snapshots.clear()
        self.scan_origin = ('folder',self.form.value('source'))
        self.inventory = None; self.checked_instances.clear()
        if not self.jobs.busy and not self.context.closing:
            self._preview_cancelled = False
        super().scan()
        if not self.jobs.busy or self.jobs.owner is not self:
            self._preview_after_scan = False

    def preview_option_changed(self, key):
        if key in ('source', 'recursive'):
            self.preview_snapshots.clear()
            had_inventory = self.inventory is not None
            self.clear_inventory()
            self.scan_origin = ('folder','')
            self.clear_preview()
            if had_inventory:self.results.reset()
        elif key == 'bend_lines' and self.preview_request:
            self.refresh_preview()

    def _flat_ready_for_export(self):
        payload = self.preview_payload
        if (self.preview_running or self.preview_pending is not None or self._preview_cancelled
                or not payload or not payload.flat or not payload.flat.strokes or not self.preview_request):
            return False
        if self.preview_request.bend_lines != self.form.value('bend_lines'):
            return False
        if not self._source_in_scope(self.preview_request.source):
            return False
        try:
            return payload.revision[1] == file_stamp(self.preview_request.source)
        except (RuntimeError, IndexError):
            return False

    def clear_preview(self, *args):
        self.preview_generation += 1
        self.preview_timer.stop()
        self.preview_request = self.preview_pending = self.preview_payload = None
        self.preview_snapshot_cached = False
        self.preview_snapshot_key = None
        self._awaiting_flat_review = False
        self.preview.clear()
        if self.watcher.files(): self.watcher.removePaths(self.watcher.files())
        if self.preview_running and self.jobs.owner is self: self.jobs.cancel()

    def selection_changed(self, current, previous=None):
        row = current.data(Qt.UserRole) if current.isValid() else None
        if row:
            if not self.preview_compact:self._reveal_preview()
            self.request_preview(row, read=not self.jobs.busy or self.preview_running)
        else:
            self.clear_preview()

    def selected_updated(self, *args):
        if self._preview_cancelled:
            return
        if self.preview_request:
            row = self.preview_row()
            if row: self.request_preview(row, read=False)

    def preview_row(self):
        request = self.preview_request
        if request and self.inventory is None:
            return next((r for r in self.results.model.rows if r.get('source')==request.source),None)
        return next((r for r in self.results.model.rows if r.get('source')==request.source
                     and str(r.get('configuration',''))==request.configuration
                     and str(r.get('body_ref',''))==request.body_ref),None) if request else None

    def snapshot_key(self, request):
        try:
            output_stamp = file_stamp(request.output) if request.output and Path(request.output).is_file() else None
            return request, file_stamp(request.source), output_stamp
        except RuntimeError:
            return None

    def request_preview(self, row, force=False, *, read=True):
        if row.get('sheet_id') and not Path(row['source']).is_file():
            self.clear_preview(); self.preview.clear(row.get('detail','Kaynak dosya bulunamadı.'))
            return
        bend_lines = self.form.value('bend_lines')
        outputs = [o for o in row.get('outputs', ()) if o.get('status') in ('success', 'skipped')
                   and row.get('bend_lines', bend_lines) == bend_lines]
        output = next((o for o in outputs if o.get('format', '').upper() == 'DXF'), outputs[0] if outputs else {})
        quantity = row.get('quantity')
        request = Request(str(row['source']), str(row.get('configuration', '')), str(row.get('body_ref', '')),
                          str(output.get('path', '')), str(output.get('status', '')), tuple(row.get('source_stamp') or ()),
                          row.get('update_stamp'), quantity if type(quantity) is int and quantity > 0 else None,
                          bool(bend_lines),str(row.get('flat_ref','')),str(row.get('body_name','')),row.get('thickness_mm'),
                          str(row.get('flat_pattern','')),str(row.get('cut_list','')))
        if (not force and request == self.preview_request and not self._preview_cancelled
                and self.preview_snapshot_key == self.snapshot_key(request)
                and (self.preview_payload is not None or self.preview_pending is not None or self.preview_running)):
            return
        if force:self.preview_snapshots.invalidate_source(request.source)
        key = self.snapshot_key(request)
        snapshot = self.preview_snapshots.get(key) if key and not force and not self._preview_restore_failed else None
        self.preview_generation += 1
        self._preview_cancelled = False
        self._stop_message_pending = False
        self.preview_request = request
        self.preview_pending = request if read and snapshot is None else None
        self.preview_payload = None
        self.preview_snapshot_key = key
        self.preview_snapshot_cached = snapshot is not None
        self.preview_force |= force
        self.preview_timer.stop()
        self.preview.clear('SolidWorks kaynak ve bükülmüş geometri kontrol ediliyor…')
        self.preview.source_label.setText(Path(request.source).name+(' · '+request.body_name if request.body_name else ''))
        self.preview.source_label.setToolTip(request.source)
        if self.watcher.files(): self.watcher.removePaths(self.watcher.files())
        self.watcher.addPath(request.source)
        if self.preview_running and self.jobs.owner is self: self.jobs.cancel()
        if snapshot is not None:
            self.preview_payload = snapshot
            self.preview.show_payload(snapshot)
            self.set_status('Önizleme hazır · son okunan görüntü. Güncel CAD verisi için Yenile.')
        elif read:
            self.preview_timer.start()
        else:
            self.preview.clear('Seçili parçayı görüntülemek için Önizleme veya Yenile’ye basın.')
            self.preview.source_label.setText(Path(request.source).name+(' · '+request.body_name if request.body_name else ''))

    def refresh_preview(self):
        self.selected_updated()
        if self.preview_request:
            row = self.preview_row()
            if row: self.request_preview(row, force=True)

    def source_changed(self, path):
        self.preview_snapshots.invalidate_source(path)
        if self._preview_cancelled:
            return
        if self.preview_request and path == self.preview_request.source:
            # Native autosave can replace the file while this worker owns the
            # preview. Its live/disk validation decides whether the snapshot is
            # current; restarting here would create a save -> refresh loop.
            if Path(path).is_file() and path not in self.watcher.files():
                self.watcher.addPath(path)
            if self.preview_running:
                return
            try:
                if self.preview_payload and self.preview_payload.revision[1] == file_stamp(path):
                    return  # A delayed notification for the revision just read.
            except RuntimeError:
                pass
            self.refresh_preview()

    def resume_preview(self):
        self.preview_running = False
        if self._preview_cancelled:
            self.preview_pending = None
            self._export_after_preview = False
            if self._stop_message_pending and not self._preview_restore_failed:
                self.set_status('Durduruldu.')
                self.preview.message.setText('Önizleme durduruldu. Yenile ile tekrar okuyabilirsiniz.')
                if self.preview_payload is None or self.preview_payload.flat is None:
                    self.preview.flat_label.setText('Açınım · durduruldu')
                    self.preview.flat_view.show_flat(None, self.preview.message.text())
            self._stop_message_pending = False
            return
        if self._preview_after_scan:
            self._preview_after_scan = False
            self._awaiting_flat_review = True
            QTimer.singleShot(0, self._select_preview_row)
            return
        export = self._export_after_preview
        self._export_after_preview = False
        if export and not self.context.closing:
            QTimer.singleShot(0, self.start_export)
            return
        if self.preview_pending is not None and not self.context.closing:
            # The selection debounce has already elapsed while the job ran; start
            # the queued read on the next event-loop turn instead of re-arming it.
            self.preview_timer.stop()
            QTimer.singleShot(0, self.start_preview)

    def start_export(self):
        if self.context.closing:
            return
        if self.inventory is not None and not selected_items(self.inventory,self.checked_instances):
            self.set_status('Aktarım için en az bir hazır sac gövdesini işaretleyin.',True)
            return
        if self.inventory is not None and self.preview_before_export.isChecked():
            chosen={row['sheet_id'] for row in selected_items(self.inventory,self.checked_instances)}
            current=self.preview_row()
            if current is None or current.get('sheet_id') not in chosen:
                for index in range(self.results.proxy.rowCount()):
                    candidate=self.results.proxy.index(index,0)
                    row=candidate.data(Qt.UserRole)
                    if row and row.get('sheet_id') in chosen:
                        self.results.table.setCurrentIndex(candidate);self.request_preview(row)
                        break
                else:
                    # Search/status filters must not substitute an unchecked
                    # error row for the selected body's pre-export review.
                    source_index = next((index for index,row in enumerate(self.results.model.rows)
                                         if row.get('sheet_id') in chosen), None)
                    if source_index is not None:
                        self.results.clear_filters()
                        candidate = self.results.proxy.mapFromSource(self.results.model.index(source_index,0))
                        self.results.table.setCurrentIndex(candidate)
                        self.request_preview(self.results.model.rows[source_index])
        if self.inventory is not None and not self.source.text():
            first = self.inventory[0]['source'] if self.inventory else ''
            # Naming root only; active-assembly rows outside it remain in scope.
            if first:
                with QSignalBlocker(self.source):
                    self.source.setText(str(Path(first).parent))
        if self.inventory is None and not self.results.model.rows:
            if self.scan_origin[0] in ('active','file'):
                self.scan_inventory()
            else:
                self.scan()
            self.set_status('Önce sac listesini kontrol edin; sonra işaretli gövdeleri dışa aktarın.')
            return
        if self._preview_restore_failed and not self.preview_running:
            message = 'Kaynak durumu geri alınamadığı için aktarım başlatılmadı. SolidWorks’te kaynağı kontrol edip Yenile ile tekrar doğrulayın.'
            if self._preview_restore_detail:
                message += '\nAsıl hata: ' + self._preview_restore_detail
            self.set_status(message, True)
            return
        if self.preview_before_export.isChecked() and self.preview_snapshot_cached:
            self.refresh_preview()
            self.set_status('Kayıt öncesi güncel açınım doğrulanıyor. Hazır olunca açınımı kontrol edip tekrar dışa aktarın.')
            return
        if self.preview_before_export.isChecked() and (not self._flat_ready_for_export()
                                                       or not self.preview.flat_view.isVisible()):
            if self.jobs.busy and not (self.preview_running and self.jobs.owner is self):
                self.can_start()
                return
            self._preview_cancelled = False
            if self.show_preview():
                self.set_status('Önce açınımı kontrol edin. Önizleme tamamlanmadan dosyalar kaydedilmez; hazır olunca Seçili parçaları dışa aktar düğmesine tekrar basın.')
            return
        if self.preview_running and self.jobs.owner is self and self.jobs.busy:
            self._export_after_preview = True
            self.preview_pending = None; self.preview_timer.stop()
            self.preview_generation += 1  # discard a result already in transit
            self.jobs.cancel()
            self.set_status('Önizleme durduruluyor; kaynak durumu geri alınınca aktarım başlayacak.')
            return
        self._preview_cancelled = False
        self._stop_message_pending = False
        self._preview_after_scan = False
        self._awaiting_flat_review = False
        super().start_export()

    def cancel_pending_preview(self):
        self._export_after_preview = False
        self._preview_after_scan = False
        self._awaiting_flat_review = False
        self.preview_pending = None; self.preview_timer.stop()
        self._preview_cancelled = True
        self._stop_message_pending = True
        self.preview_generation += 1
        self.stop_button.setEnabled(False)
        self.set_status('Durdurma isteği alındı; yeni önizleme ve aktarım başlatılmayacak.')

    def start_preview(self):
        if self.preview_pending is None or self.context.closing:
            return
        if self.jobs.busy:
            return  # CAD export has priority; its finished signal resumes this request.
        request, generation, force = self.preview_pending, self.preview_generation, self.preview_force
        show_mesh = self.preview.mesh_visible()
        self.preview_pending = None; self.preview_force = False
        self.preview_running = True
        self.preview.flat_label.setText('Açınım · okunuyor…')
        self.set_status('SolidWorks belgeleri otomatik kaydediliyor; seçili gövdenin açınımı okunuyor…')
        def operation(sink, stop):
            try:
                if force: self.preview_cache.clear()
                with cancellable_read(stop):
                    if self._capture is capture and self._capture_geometry is None:
                        def flat_ready(flat):
                            sink.put(('dxf_preview_flat', (generation, flat)))
                            sink.flush()
                        def mesh_ready(mesh):
                            sink.put(('dxf_preview_mesh', (generation, mesh)))
                            sink.flush()
                        options = dict(on_flat=flat_ready, save_modified=True)
                        if show_mesh and _accepts(capture, 'on_mesh'):
                            # The folded 3D comes before the slow native flat export.
                            options['on_mesh'] = mesh_ready
                        payload = capture(request, self.preview_cache, stop, **options)
                    else:
                        # Optional injected readers retain their staged contract.
                        if self._capture_geometry is not None:
                            geometry = self._capture_geometry(request, self.preview_cache, stop)
                            sink.put(('dxf_preview_geometry', (generation, geometry)))
                            sink.flush()
                        payload = self._capture(request, self.preview_cache, stop)
                sink.put(('dxf_preview', (generation, payload)))
            except Cancelled:
                sink.put(('dxf_preview_cancelled', (generation, 'Önizleme durduruldu. Yenile ile tekrar okuyabilirsiniz.')))
            except RestoreError as error:
                sink.put(('dxf_preview_restore_error', (generation, str(error))))
            except Exception as error:
                sink.put(('dxf_preview_error', (generation, str(error))))
        self.jobs.start(self, operation)

    def set_busy(self, busy):
        super().set_busy(busy)
        if hasattr(self, 'nesting_button'):
            self.nesting_button.setEnabled(not busy and bool(self.last_transfer))
        if hasattr(self, 'preview'):
            self.results.model.locked = busy
            self.preview.refresh_button.setEnabled(not busy)
            # With review enabled, Start reveals the flat without cancelling it.
            # Direct export can preempt capture only after native state restores.
            if busy and self.preview_running: self.start_button.setEnabled(True)

    def process_events(self, events):
        ordinary = []
        for kind, value in events:
            if kind == 'sheet_inventory':
                if self._preview_cancelled or self.context.closing:
                    continue
                self.inventory = value
                self.checked_instances = {r['sheet_id']:set(r['instances']) if r.get('exportable') else set() for r in value}
                self.group_instances.blockSignals(True); self.group_instances.setChecked(True)
                self.group_instances.blockSignals(False)
                self.render_inventory()
                continue
            if kind=='done' and value.get('state')=='preview' and self._preview_cancelled:
                value=dict(value,state='cancelled')
            if kind in ('sheet_current','sheet_result'):
                identifier = value if kind=='sheet_current' else value['sheet_id']
                changes = dict(status='running') if kind=='sheet_current' else {k:v for k,v in value.items()
                    if k not in ('row_id','instances','quantity','selected')}
                for row in list(self.results.model.rows):
                    if row.get('sheet_id')==identifier:
                        self.results.model.upsert(dict(row,**changes))
                if kind=='sheet_result':
                    for row in self.inventory or ():
                        if row['sheet_id']==identifier: row.update(changes)
                    self.results.results.append(value)
                    self.results.append_log(f"{value['status']} · {value['source']} [{value['configuration']}] · {value['body_name']} · {value['detail']}")
                    self.results.refresh_count(); self.refresh_outcome()
                continue
            if kind == 'done' and value.get('state') == 'preview' and not self._preview_cancelled:
                self._preview_after_scan |= self.preview_before_export.isChecked()
            if kind == 'done' and value.get('transfer_list'):
                self.last_transfer = value['transfer_list']
                self.results.append_log('Aktarım listesi: '+value['transfer_list'])
                if value.get('transfer_changes'): self.results.append_log(value['transfer_changes'])
            if kind == 'done' and value.get('native_restore_failed'):
                self._preview_restore_failed = True
                self._preview_restore_detail = value.get('error', '') or self._preview_restore_detail
                self._export_after_preview = False
                self.preview_pending = None
            if kind == 'dxf_preview_restore_error':
                self._preview_restore_failed = True
                self._preview_restore_detail = value[1]
                self.results.append_log('SolidWorks oturum durumu geri alınamadı: ' + value[1])
                self._export_after_preview = False
                self.preview_pending = None
                self.preview_timer.stop()
                self.preview_generation += 1
                if self.preview_running and self.jobs.owner is self: self.jobs.cancel()
                self.preview.clear(value[1])
                self.set_status('SolidWorks oturum durumu geri alınamadı: ' + value[1], True)
            elif kind in ('dxf_preview_flat', 'dxf_preview_mesh', 'dxf_preview_geometry', 'dxf_preview', 'dxf_preview_error', 'dxf_preview_cancelled'):
                generation, result = value
                if generation != self.preview_generation:
                    continue  # An older selection must never repaint the current part.
                if kind == 'dxf_preview_mesh':
                    # Provisional 3D, like the provisional flat: never a review result.
                    self.preview.show_pending_mesh(result)
                    self.set_status('3D önizleme hazır · açınım okunuyor…')
                elif kind == 'dxf_preview_flat':
                    # Provisional display only. Export review/cache require the
                    # final payload after live validation and full restoration.
                    self.preview.show_pending_flat(result)
                    self.set_status('Açınım görüntüsü hazır · 3D ve kaynak kontrolü tamamlanıyor…')
                    if self._awaiting_flat_review:
                        self._reveal_preview()
                        self.preview.focus_flat()
                elif kind in ('dxf_preview_geometry', 'dxf_preview'):
                    if kind == 'dxf_preview':
                        try:
                            current_stamp = file_stamp(self.preview_request.source)
                        except RuntimeError:
                            current_stamp = None
                        if result.revision[1] != current_stamp:
                            self.preview_payload = None
                            self.preview.clear('Kaynak dosya önizleme tamamlanırken değişti. Yenile’ye basın.')
                            self.set_status('Kaynak değişti; eski önizleme gösterilmedi.', True)
                            continue
                        if self.preview_request.source not in self.watcher.files():
                            self.watcher.addPath(self.preview_request.source)
                    self._preview_restore_failed = False
                    self._preview_restore_detail = ''
                    self.preview_payload = result
                    self.preview_snapshot_cached = False
                    if kind=='dxf_preview':
                        current_key = self.snapshot_key(self.preview_request)
                        if current_key is not None and result.revision[1] == current_key[1]:
                            self.preview_snapshot_key = current_key
                            self.preview_snapshots.put(current_key,result)
                    self.preview.show_payload(result)
                    if kind == 'dxf_preview' and result.timings:
                        self.results.append_log('Önizleme · ' + Path(result.source).name + ' · '
                            + ' · '.join(f'{name}: {seconds:.2f} sn' for name, seconds in result.timings))
                    self.set_status('3D önizleme hazır · ' + result.configuration)
                    if kind == 'dxf_preview_geometry':
                        self.preview.flat_label.setText('Açınım · okunuyor…')
                        self.set_status('3D önizleme hazır; açınım okunuyor…')
                    elif result.flat:
                        self.set_status('Açınım hazır · listeden parçaları kontrol edin. Kaydetmek için Seçili parçaları dışa aktar düğmesine basın.')
                        if self._awaiting_flat_review:
                            self._reveal_preview()
                            self.preview.focus_flat()
                    else:
                        self.set_status('Açınım önizlemesi okunamadı. Ayrıntıyı kontrol edip Yenile ile tekrar deneyin.', True)
                else:
                    self.preview_payload = None
                    self.preview.clear(result)
                    self.set_status('Önizleme: ' + result, kind == 'dxf_preview_error')
            else:
                ordinary.append((kind, value))
        if ordinary:
            super().handle_events(ordinary)
            if any(kind=='done' and value.get('state')=='preview' for kind,value in ordinary) and self.inventory is not None:
                summary=next(value for kind,value in ordinary if kind=='done' and value.get('state')=='preview')
                warnings=len(summary.get('warnings',()))
                if not self.inventory:
                    reason = next(iter(summary.get('warnings', ())), '') or (
                        'Seçilen kaynakta sac gövdesi bulunamadı. Parçaların SolidWorks Sac Levha özelliğiyle '
                        'modellendiğini ve “Alt klasörleri tara” seçeneğini kontrol edin.')
                    self.set_status('Sac gövdesi bulunamadı. ' + reason, tone='warning')
                else:
                    self.set_status(f'Tarama tamamlandı. {len(self.inventory)} benzersiz sac gövdesi bulundu.'
                                    +(f' · {warnings} uyarı: Günlük bölümünü kontrol edin.' if warnings else ''),
                                    tone='warning' if warnings else 'success')
