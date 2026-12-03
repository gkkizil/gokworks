"""Virtualized hierarchical BOM, instance weights and complete Excel export."""

from gui_qt.components import empty_state, fit_columns
from dataclasses import asdict
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import Qt, QTimer, QPersistentModelIndex
from PySide6.QtWidgets import (QVBoxLayout, QWidget, QLineEdit, QTabWidget,
    QTableView, QTreeView, QFileDialog, QApplication, QToolButton, QMenu, QHeaderView)

from gui_qt.models import Column, TableModel, TreeModel, FilterProxy
from gui_qt.components import (BasePage, ValueForm, Disclosure, label, button, configure_view,
                           show_details, separator, section_header, TransferWorkspace, SearchToolbar)
from gui_qt.theme import SPACING


def scan_worker(sink, stop, **options):
    from .exporter import scan_worker as scan
    return scan(sink, stop, **options)


def export_worker(result, path, sink, stop, **options):
    from .exporter import export_worker as export
    return export(result, path, sink, stop, **options)


def mass(value):
    return 'Okunamadı' if value is None else f'{value:,.6f}'.replace(',', '_').replace('.', ',').replace('_', '.')


class _NumericColumns:
    """Right-aligned numeric columns (cells and headers), like a technical table."""
    numeric = ()

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.TextAlignmentRole and orientation == Qt.Horizontal:
            return (Qt.AlignRight if section in self.numeric else Qt.AlignLeft) | Qt.AlignVCenter
        return super().headerData(section, orientation, role)

    def data(self, index, role=Qt.DisplayRole):
        if role == Qt.TextAlignmentRole and index.isValid() and index.column() in self.numeric:
            return Qt.AlignRight | Qt.AlignVCenter
        return super().data(index, role)


class PartsModel(_NumericColumns, TableModel):
    numeric = (1, 2, 3)


class BomTreeModel(_NumericColumns, TreeModel):
    numeric = (3,)


class BomPage(BasePage):
    def __init__(self, context):
        super().__init__(context, 'BOM · Ürün ağacı', 'Montajın parça listesini, adetlerini ve isteğe bağlı ağırlıklarını çıkarın.')
        self.result = None
        self.scan_button = self.action('Montajı oku', self.scan, primary=True)
        self.export_button = self.action('Excel kaydet', self.export)
        self.export_button.setEnabled(False)
        self.stop_button = self.action('Durdur', self.jobs.cancel, locked=False)
        self.stop_button.setEnabled(False)
        self.form = ValueForm(self.settings, 'bom_')
        self.form.combo('read_mode', 'Okuma modu',
                        ('Hızlı liste · ağırlıksız', 'Tam çözümleme · ağırlıksız', 'Ağırlıklarla birlikte'),
                        'Hızlı liste · ağırlıksız').setToolTip(
            'Hızlı liste mevcut bileşen ağacını okur; parça geometrisini çözümlemez ve ağırlık hesaplamaz. '
            'Yüklenmemiş alt montajlar varsa Tam çözümleme seçin.')
        self.form.check('include_excluded', 'BOM dışındakileri dahil et', False)
        # Short label: the source column is 228 px wide in a small window; the detail is in the tooltip.
        self.form.check('read_attributes', 'Malzeme ve özellikleri oku', False).setToolTip(
            'Malzeme, özel özellik ve üretim türünü okur.\n'
            'Her parça için malzeme, seçilen özel özellikler ve kanıtıyla tür (sac, profil, satınalma/standart, talaşlı) okunur. '
            'Parça belgeleri çözümlenir; okuma uzar.')
        self.form.text('property_names', 'Özel özellik sütunları · ; ile ayırın', '').setToolTip(
            'Örnek: Malzeme Kodu; Tedarikçi. Konfigürasyon özelliği yoksa dosya özelliği okunur.')
        self.form.stack_fields()
        self.options = Disclosure('Okuma seçenekleri', self.form, expanded=True)
        self.options.layout().setSpacing(SPACING['xs'])
        # Flat source column: Okuma → Excel → Montaj ağacı, hairline-separated.
        source = QWidget(); source_layout = QVBoxLayout(source)
        source_layout.setContentsMargins(0, 0, SPACING['xs'], 0); source_layout.setSpacing(SPACING['m'])
        source_layout.addWidget(self.options)
        source_layout.addWidget(label('Ad ve adet için hızlı listeyi kullanın. '
                                      'Ağırlık hesabı büyük montajlarda daha uzun sürer.', 'subtitle'))
        source_layout.addWidget(separator())
        self.export_form = ValueForm(self.settings, 'bom_')
        self.include_images = self.export_form.check(
            'include_images', 'Excel’e parça görsellerini ekle', True)
        self.include_images.setToolTip(
            'İzometrik görselleri her iki Excel sayfasına ekler. '
            'Kapalıyken görseller alınmaz ve görsel sütunu eklenmez.')
        for key, title, default in (('order_sets', 'Takım adedi', '1'), ('order_spare_percent', 'Yedek · %', '0'),
                                    ('order_spare_fixed', 'Yedek · adet', '0')):
            self.export_form.text(key, title, default)
        self.export_form.form.addRow(label('Takım veya yedek girilirse Excel’e Toplam adet sütunu eklenir.', 'muted'))
        self.export_form.stack_fields()
        source_layout.addWidget(section_header('Excel'))
        source_layout.addWidget(self.export_form)
        self.set_button = button('Resim seti PDF…', self.export_drawing_set)
        self.set_button.setToolTip('PDF aktarımıyla oluşturulan teknik resimleri ürün ağacı sırasıyla, '
                                   'içindekiler kapağıyla tek PDF’de birleştirir.')
        self.set_button.setEnabled(False)
        source_layout.addWidget(self.set_button)
        source_layout.addWidget(separator())
        self.controls.append(self.form)
        self.controls.append(self.export_form)
        self.summary = label('SolidWorks’te ana montajı etkinleştirip Montajı oku düğmesine basın.', 'muted')
        source_layout.addWidget(section_header('Kaynak montaj'))
        source_layout.addWidget(self.summary)
        self.results_panel = QWidget(); result_layout = QVBoxLayout(self.results_panel)
        result_layout.setContentsMargins(0,0,0,0); result_layout.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Parça, montaj, konfigürasyon veya dosya yolu ara…')
        self.search.setClearButtonEnabled(True)
        self.tree_tools = QToolButton()
        self.tree_tools.setText('Ağaç')
        self.tree_tools.setAccessibleName('Ürün ağacı görünüm seçenekleri')
        self.tree_tools.setPopupMode(QToolButton.InstantPopup)
        tree_menu = QMenu(self.tree_tools)
        tree_menu.addAction('Tümünü aç', self.expand_all)
        tree_menu.addAction('Tümünü daralt', lambda: self.tree.collapseAll())
        self.tree_tools.setMenu(tree_menu)
        self.tree_tools.hide()
        self.clear_button = button('Temizle', self.clear)
        self.clear_button.setToolTip('Parça listesini ve ürün ağacını temizle')
        self.controls.append(self.clear_button)
        self.more_button = QToolButton()
        self.more_button.setText('Diğer')
        self.more_button.setAccessibleName('BOM satır işlemleri')
        self.more_button.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self.more_button)
        menu.addAction('Dosya yolunu kopyala', self.copy_path)
        self.columns_action = menu.addAction('Teknik sütunları göster')
        self.columns_action.setCheckable(True)
        self.columns_action.toggled.connect(self.show_technical_columns)
        self.more_button.setMenu(menu)
        self.toolbar = SearchToolbar(self.search,(self.tree_tools,self.clear_button,self.more_button))
        result_layout.addWidget(self.toolbar)
        self.tabs = QTabWidget()
        self.parts = configure_view(QTableView())
        empty_state(self.parts, 'Parça listesi boş', 'SolidWorks’te montajı açın ve Montajı oku’ya basın. Parçalar, adetler ve ağırlıklar burada listelenir.', 'bom')
        self.parts_model = PartsModel((Column('Parça adı', 'name'), Column('Adet', 'quantity'),
            Column('Birim ağırlık · kg', 'mass_kg', mass), Column('Toplam · kg', 'total_mass_kg', mass),
            Column('Konfigürasyon', 'configuration'), Column('Dosya yolu', 'path'), Column('Ağırlık durumu', 'mass_note')))
        self.parts_proxy = FilterProxy(self)
        self.parts_proxy.setSourceModel(self.parts_model)
        self.parts.setModel(self.parts_proxy)
        self.tree = configure_view(QTreeView())
        empty_state(self.tree, 'Ürün ağacı boş', 'Montaj okunduğunda alt montajlar ve parçalar burada ağaç olarak görünür.', 'bom')
        self.tree_model = BomTreeModel((Column('Montaj / parça', 'name'), Column('Pozisyon', 'number'),
            Column('Tür', 'kind'), Column('Ağırlık · kg', 'mass_kg', mass),
            Column('Konfigürasyon', 'configuration'), Column('Dosya yolu', 'path')))
        self.tree_proxy = FilterProxy(self, tree=True)
        self.tree_proxy.setSourceModel(self.tree_model)
        self.tree.setModel(self.tree_proxy)
        fit_columns(self.parts, elastic=0, minimum=200, defaults={1: 65, 2: 135, 3: 125, 4: 150, 5: 210, 6: 170},
                    settings=self.settings, key='bom.parts')
        fit_columns(self.tree, elastic=0, minimum=200, defaults={1: 70, 2: 85, 3: 115, 4: 150, 5: 210},
                    settings=self.settings, key='bom.tree')
        self.show_technical_columns(False)
        self.tabs.addTab(self.parts, 'Parça listesi')
        self.tabs.addTab(self.tree, 'Ürün ağacı')
        self.tabs.currentChanged.connect(lambda index: self.tree_tools.setVisible(index == 1))
        self.parts.doubleClicked.connect(self.details)
        self.tree.doubleClicked.connect(self.details)
        result_layout.addWidget(self.tabs, 1)
        self.source_tree = configure_view(QTreeView())
        empty_state(self.source_tree, 'Montaj okunmadı', 'Okunan montajın yapısı burada görünür.')
        self.source_tree.setModel(self.tree_proxy); self.source_tree.setHeaderHidden(True)
        self.source_tree.setAccessibleName('Kaynak montaj ve parça seçimi')
        self.source_tree.setMinimumHeight(96)
        for column in range(1,self.tree_model.columnCount()): self.source_tree.setColumnHidden(column,True)
        self.source_tree.selectionModel().currentChanged.connect(self.select_source)
        source_layout.addWidget(self.source_tree,1)
        self.selection = label('Bir satır seçerek ayrıntıları görün. Excel’e tüm montaj aktarılır.', 'subtitle')
        source_layout.addWidget(self.selection)
        self.splitter = TransferWorkspace(self,source,self.results_panel)
        self.source_scroll = self.splitter.source_scroll
        self.layout.addWidget(self.splitter,1)
        for view in (self.parts, self.tree):
            view.selectionModel().currentChanged.connect(self.select_row)
        self.search_timer = QTimer(self)
        self.search_timer.setInterval(120)
        self.search_timer.setSingleShot(True)
        self.search.textChanged.connect(lambda: self.search_timer.start())
        self.search_timer.timeout.connect(self.filter)
        self.expand_timer = QTimer(self)
        self.expand_timer.setInterval(0)
        self.expand_timer.timeout.connect(self.expand_batch)
        self.expand_pending = []
        self.finish_layout()

    def show_technical_columns(self, visible):
        if not hasattr(self,'parts'): return
        for column in range(4,self.parts_model.columnCount()): self.parts.setColumnHidden(column,not visible)
        for column in range(4,self.tree_model.columnCount()): self.tree.setColumnHidden(column,not visible)

    def set_busy(self, busy):
        super().set_busy(busy)
        self.export_button.setEnabled(not busy and self.result is not None)
        if hasattr(self, 'set_button'): self.set_button.setEnabled(not busy and self.result is not None)

    def clear(self):
        if self.busy:
            return
        self.expand_timer.stop()
        self.expand_pending.clear()
        self.clear_search()
        self.result = None
        self.parts_model.replace([])
        self.tree_model.replace([])
        self.export_button.setEnabled(False)
        self.selection.setText('Bir satır seçerek ayrıntıları görün. Excel’e tüm montaj aktarılır.')
        self.summary.setText('Henüz montaj okunmadı.')
        self.set_status('Parça listesi ve ürün ağacı temizlendi.')

    def clear_search(self):
        self.search.clear()
        self.search_timer.stop()
        self.parts_proxy.set_query('')
        self.tree_proxy.set_query('')

    def scan(self):
        if not self.can_start():
            return
        self.clear()
        include = self.form.value('include_excluded')
        mode = self.form.value('read_mode')
        from .attributes import parse_names
        try:
            names = parse_names(self.form.value('property_names'))
        except ValueError as error:
            return self.set_status(str(error), True)
        attributes = self.form.value('read_attributes')
        include_mass = mode == 'Ağırlıklarla birlikte'
        resolve = mode != 'Hızlı liste · ağırlıksız'
        extra = dict(read_attributes=True, property_names=names) if attributes else {}
        self.jobs.start(self, lambda sink, stop: scan_worker(sink, stop, include_excluded=include,
                        include_mass=include_mass, resolve_lightweight=resolve, **extra))
        self.set_status('Montaj, alt parçalar ve ağırlıkları okunuyor…' if include_mass
                        else 'Parça listesi ve adetler okunuyor; ağırlık hesabı yapılmıyor…')

    def load_result(self, result):
        self.result = result
        self.parts_model.replace([asdict(part) for part in result.parts])
        self.tree_model.replace([dict(asdict(node), id=node.number) for node in result.tree])
        for column in (2, 3): self.parts.setColumnHidden(column, not result.mass_included)
        self.tree.setColumnHidden(3, not result.mass_included)
        self.tree.expandToDepth(0)
        self.source_tree.expandToDepth(0)
        weight = f'Toplam: {mass(result.total_mass_kg)} kg' if result.mass_included else 'Ağırlık hesaplanmadı'
        self.summary.setText(f'{PureWindowsPath(result.assembly).name} · {result.configuration}\n'
            f'{len(result.parts)} farklı parça · {result.total_parts} adet · {weight} · '
            f'Bastırılmış: {result.suppressed} · BOM dışı: {result.excluded}'
            + self.kind_summary(result))
        self.export_button.setEnabled(not self.busy)

    def filter(self):
        query = self.search.text()
        self.parts_proxy.set_query(query)
        self.tree_proxy.set_query(query)
        if query:
            self.expand_all()

    def expand_all(self):
        self.expand_pending = [QPersistentModelIndex(self.tree_proxy.index(row, 0))
                               for row in range(self.tree_proxy.rowCount())]
        self.expand_timer.start()

    def expand_batch(self):
        for _ in range(min(100, len(self.expand_pending))):
            index = self.expand_pending.pop()
            if not index.isValid():
                continue
            self.tree.expand(index)
            self.expand_pending.extend(QPersistentModelIndex(self.tree_proxy.index(row, 0, index))
                                       for row in range(self.tree_proxy.rowCount(index)))
        if not self.expand_pending:
            self.expand_timer.stop()

    def select_row(self, index, previous=None):
        if not index.isValid():
            return
        row = index.data(Qt.UserRole) or {}
        self.selection.setText(f"{row.get('name', '')} · {row.get('configuration', '')}\n{row.get('path', '')}")

    def select_source(self,index,previous=None):
        self.select_row(index)
        if not index.isValid(): return
        row=index.data(Qt.UserRole) or {}
        key=(str(PureWindowsPath(row.get('path',''))).casefold(),row.get('configuration',''))
        for number,part in enumerate(self.parts_model.rows):
            if (str(PureWindowsPath(part['path'])).casefold(),part['configuration'])==key:
                target=self.parts_proxy.mapFromSource(self.parts_model.index(number,0))
                if target.isValid():
                    self.tabs.setCurrentIndex(0)
                    self.parts.setCurrentIndex(target); self.parts.scrollTo(target)
                    return
        self.tabs.setCurrentIndex(1)
        self.tree.setCurrentIndex(index); self.tree.scrollTo(index)

    def details(self, index):
        if index.isValid():
            row = index.data(Qt.UserRole) or {}
            show_details(self, row.get('name', 'BOM satırı'), '\n'.join(f'{key}: {value}' for key, value in row.items()))

    def copy_path(self):
        view = self.tree if self.tabs.currentIndex() == 1 else self.parts
        row = view.currentIndex().data(Qt.UserRole)
        if row:
            QApplication.clipboard().setText(row.get('path', ''))
            self.set_status('Dosya yolu panoya kopyalandı.')

    @staticmethod
    def kind_summary(result):
        from .attributes import KINDS
        counts = [(kind, sum(p.quantity for p in result.parts if p.part_type == kind)) for kind in KINDS]
        counts = [f'{kind}: {count}' for kind, count in counts if count]
        return ('\nTür: ' + ' · '.join(counts)) if counts else ''

    def order(self):
        from shared.order_quantity import OrderQuantity
        return OrderQuantity.parse(self.export_form.value('order_sets'), self.export_form.value('order_spare_percent'),
                                   self.export_form.value('order_spare_fixed'))

    def export(self):
        if self.result is None or not self.can_start():
            return
        try:
            order = self.order()
        except ValueError as error:
            return self.set_status(str(error), True)
        path, _ = QFileDialog.getSaveFileName(self, 'Ürün ağacını Excel dosyasına kaydet',
            PureWindowsPath(self.result.assembly).stem + '_BOM.xlsx', 'Excel (*.xlsx)')
        if path:
            result = self.result
            include_images = self.include_images.isChecked()
            extra = {} if order.is_default else dict(order=order)
            self.jobs.start(self, lambda sink, stop: export_worker(
                result, path, sink, stop, include_images=include_images, **extra))
            self.set_status('Parçaların izometrik görselleri ve Excel dosyası hazırlanıyor…'
                            if include_images else 'Excel dosyası hazırlanıyor…')

    def export_drawing_set(self, folder=None, path=None):
        """P1: drawing PDFs in BOM order behind a cover, in one PDF."""
        if self.result is None or not self.can_start():
            return
        if folder is None:
            start = self.settings.get('pdf_output', '') or ''
            folder = QFileDialog.getExistingDirectory(self, 'Teknik resim PDF klasörü', start)
            if not folder: return
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, 'Resim setini kaydet',
                str(Path(folder)/(PureWindowsPath(self.result.assembly).stem+' - resim seti.pdf')), 'PDF (*.pdf)')
            if not path: return
        result = self.result
        def operation(sink, stop):
            from .drawing_set import build
            try:
                items, missing = build(result, folder, path, stop=stop)
                outcome = dict(state='drawing_set', path=str(path), drawings=len(items)-missing, missing=missing)
            except InterruptedError:
                outcome = dict(state='cancelled')
            except Exception as error:
                outcome = dict(state='error', error=f'Resim seti oluşturulamadı: {error}')
            sink.put(('bom_done', outcome))
        self.jobs.start(self, operation)
        self.set_status('Teknik resimler ürün ağacı sırasıyla birleştiriliyor…')

    def handle_events(self, events):
        for kind, value in events:
            if kind == 'bom_phase':
                self.set_status(value)
            elif kind == 'bom_done':
                state = value.get('state')
                if state == 'completed':
                    self.load_result(value['result'])
                    self.set_status('Montaj ve ağırlık bilgileri okundu. Excel’e aktarabilirsiniz.'
                                    if value['result'].mass_included else
                                    'Parça listesi ve adetler okundu. Ağırlık hesaplanmadı; Excel’e aktarabilirsiniz.')
                elif state == 'exported':
                    missing = value.get('missing_images', 0)
                    note = f" · {value['images']} izometrik görsel" if 'images' in value else ''
                    if missing:
                        note += f' · {missing} parçanın görseli alınamadı; nedeni Excel satırında yazıyor.'
                    self.set_status('Excel kaydedildi: ' + value['path']+note, bool(missing))
                elif state == 'drawing_set':
                    missing = value['missing']
                    self.set_status(f"Resim seti kaydedildi: {value['path']} · {value['drawings']} resim"
                                    + (f' · {missing} konumun PDF’i bulunamadı; kapakta “PDF yok” yazıyor.' if missing else ''),
                                    bool(missing))
                elif state == 'cancelled':
                    self.set_status('İşlem durduruldu; mevcut sonuçlar korundu.')
                else:
                    self.set_status(value.get('error', 'BOM işlemi tamamlanamadı.'), True)
            elif kind == 'job_error':
                self.set_status(value['error'], True)
