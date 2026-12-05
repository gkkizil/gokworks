"""Integrated DXF nesting workspace; every heavy operation uses the existing job runner."""

from gui_qt.components import empty_state, set_style_sheet
from gui_qt.components import fit_columns
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path
from sqlite3 import Error as SqliteError
import time

from PySide6.QtCore import Qt, QTimer, QEvent, QItemSelectionModel, QSignalBlocker, QSize
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QBoxLayout, QTabBar, QSplitter,
    QTableView, QLineEdit, QFileDialog, QDialog, QMenu,
    QAbstractItemView, QDialogButtonBox, QCheckBox, QApplication, QToolBar, QToolButton,
    QSizePolicy, QTreeView, QStatusBar, QTabWidget, QFrame, QMessageBox, QInputDialog)

from gui_qt.components import BasePage, card, label, button, scroll, configure_view, show_details, ValueForm, ElidedLabel
from gui_qt.icons import icon
from gui_qt.models import TableModel, Column, FilterProxy
from gui_qt.theme import COLORS
from modules.nesting.ui_widgets import Editor, Values, NestingCanvas, NestingTableModel
from modules.nesting.materials import new_project, SIZES
from modules.nesting.models import Marking, Material, Sheet, Options, Operations, uid, number, integer
from modules.nesting.geometry import polygons
from modules.nesting.accounting import mass, calculate, preview_areas
from modules.nesting.core.orientation import ROTATIONS
from modules.nesting.rotations import allowed_angles
from shared.order_quantity import OrderQuantity
from ..manual_ui import ManualLayout
from ..sketch_ui import SketchPage
from ..workspace_models import PartTreeModel, PartTree, PartQuantityDelegate, SheetTreeModel, configure_sheet_tree
from ..design import apply_design, plate_tabs_style, PANEL_WIDTH, PROPERTIES_WIDTH, CONTROL_HEIGHT, SPACING

IMPORT_LABELS = {'pending':'Sırada', 'running':'Okunuyor', 'success':'Hazır', 'error':'Okunamadı', 'cancelled':'Durduruldu', 'review':'Kontrol gerekli'}


def size(v):
    """Sheet dimension without trailing zeros: 1.250 / 1.250,5."""
    return fmt(v,1).rstrip('0').rstrip(',') if v is not None else '—'


def eyebrow(text):
    """Pane caption in the shared section-header style."""
    caption = label(text, wrap=False); caption.setProperty('eyebrow', True)
    return caption


def fmt(v, digits=3):
    if v is None: return '—'
    return f'{v:,.{digits}f}'.replace(',', '_').replace('.', ',').replace('_', '.')


def format_waste_area(area):
    return f'{fmt(area,1)} mm²' if area < 10_000 else f'{fmt(area/1_000_000,3)} m²'


def grain_angle(value):
    if not value.strip():
        return None
    angle = number(value, 'Hadde ekseni')
    if angle >= 180:
        raise ValueError('Hadde ekseni 0° ile 180° arasında olmalı (180° hariç).')
    return angle


class NestingPage(BasePage):
    project_title = 'Nesting projesi'
    recovery_suffix = '.goknest.json'

    def __init__(self, context):
        super().__init__(context, 'Nesting · Sac maliyeti',
                         'Parçaları ekleyin, sacı tanımlayın ve plakaları sırayla doldurun.')
        from ..stock_library import StockLibrary
        from ..sheet_ledger import SheetLedger
        self.stock_library=StockLibrary(self.settings,ledger=lambda:SheetLedger.beside(self.settings));self.stock_load_error=''
        self.project = self.fresh_stock_project(); self.result = None; self.loading = False
        self.material_merge_undo = None
        self.preordered_import = False
        self.folder_import_pending=None;self.folder_import_cancelled=False
        self.jobs.finished.connect(self.resume_folder_import)
        self.setObjectName('nestingWorkspace')
        # The page's own rules before its widgets exist: set afterwards, Qt restyles them all again.
        apply_design(self,self.context.appearance)
        self.preview_target = None; self._refreshing = False; self._syncing_sheet = False
        self.search_job = None; self.search_preview = None
        self.imports = []; self.sheet_totals = []; self.totals = None; self.preferred_sheet = None
        self.price_candidate = None
        self.pending_cut = None
        self.price_timer = QTimer(self); self.price_timer.setSingleShot(True); self.price_timer.setInterval(220)
        self.price_timer.timeout.connect(self.reprice)
        self.jobs.finished.connect(lambda:self.price_timer.start() if self.price_candidate is not None else None)
        self.pending_progress = None
        self.progress_timer = QTimer(self); self.progress_timer.setSingleShot(True); self.progress_timer.setInterval(80)
        self.progress_timer.timeout.connect(self.flush_progress)
        project_menu = QMenu(self)
        project_menu.addAction('Proje aç…', self.open_project)
        project_menu.addAction('Kaydet…', self.save_project)
        project_menu.addSeparator()
        self.new_button = project_menu.addAction('Yeni proje', self.new_project)
        self.project_menu = project_menu; self.command_bar.hide()
        # Project identity is shared by the layout and drawing workspaces.
        heading = self.layout.itemAt(0).layout(); captions = heading.itemAt(0).layout()
        captions.itemAt(0).widget().setText('Nesting · Sac maliyeti')
        captions.itemAt(0).widget().setWordWrap(False)
        captions.itemAt(1).widget().hide(); heading.setStretch(0,0)
        self.name = QLineEdit(self.project.name); self.name.textEdited.connect(self.name_changed)
        self.name.setMinimumWidth(0); self.name.setAccessibleName('Nesting proje adı')
        self.name.setToolTip('Proje adı'); heading.insertWidget(1,self.name,1); self.controls.append(self.name)
        self.work_tabs = QTabWidget()
        self.work_tabs.setObjectName('nestingWorkTabs')
        self.work_tabs.setAccessibleName('Nesting çalışma sekmeleri')
        self.work_tabs.setDocumentMode(True)
        self.layout.addWidget(self.work_tabs,1)
        self.placement_page = QWidget()
        placement_layout = QVBoxLayout(self.placement_page)
        placement_layout.setContentsMargins(0,0,0,0); placement_layout.setSpacing(SPACING)
        self.work_tabs.addTab(self.placement_page,'Yerleşim')
        commands = QToolBar(); commands.setObjectName('nestingCommands')
        commands.setMovable(False); commands.setFloatable(False); commands.setIconSize(QSize(16,16))
        commands.setAccessibleName('Nesting: Dosya, Düzenle, Yerleşim, Görünüm ve Rapor')
        self.nesting_commands = commands; self.command_menus = {}; self.command_groups = []
        # A compact menu bar: Title Case captions, no drop-down arrows; the
        # upper-case keys stay the stable internal names of the menus.
        for title,caption in (('DOSYA','Dosya'),('DÜZENLE','Düzenle'),('YERLEŞİM','Yerleşim'),
                              ('GÖRÜNÜM','Görünüm'),('RAPOR','Rapor')):
            menu = project_menu if title == 'DOSYA' else QMenu(self)
            menu.setToolTipsVisible(True); self.command_menus[title] = menu
            control = QToolButton(); control.setText(caption); control.setMenu(menu)
            control.setProperty('nestingMenu',True); control.setToolButtonStyle(Qt.ToolButtonTextOnly)
            control.setPopupMode(QToolButton.InstantPopup); control.setAccessibleName(caption+' komutları')
            commands.addWidget(control); self.command_groups.append(control)
        self.parts_toggle = button('Parçalar',flat=True); self.parts_toggle.setCheckable(True); self.parts_toggle.setChecked(True)
        self.parts_toggle.setToolTip('Parça listesini gizle / göster. Panel kenarını sürükleyerek genişliğini ayarlayın.')
        self.parts_toggle.toggled.connect(self.toggle_parts)
        self.settings_button = button('Sac ve ayarlar',self.show_settings,flat=True)
        self.controls.append(self.settings_button)
        spacer = QWidget(); spacer.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred); commands.addWidget(spacer)
        self.stop_button = button('Durdur',self.jobs.cancel,destructive=True)
        self.stop_control = commands.addWidget(self.stop_button)
        self.stop_control.setVisible(False)
        self.stop_button.clicked.connect(self.cancel_folder_import)
        self.nest_button = button('Yerleştir',self.start_nest,primary=True); commands.addWidget(self.nest_button)
        self.nest_button.setMinimumHeight(CONTROL_HEIGHT); self.stop_button.setMinimumHeight(CONTROL_HEIGHT)
        self.nest_button.setToolTip('Birinci plakadan başlayarak, stok adedi kadar plakayı sırayla doldur')
        self.controls.append(self.nest_button); placement_layout.addWidget(commands)
        self.workspace = QSplitter(Qt.Horizontal); self.workspace.setChildrenCollapsible(False)
        self.workspace.setAccessibleName('Parçalar ve sac yerleşimi')
        placement_layout.addWidget(self.workspace,1)
        # Flush panes on the panel surface: regions are separated by the
        # splitter gap and 1 px rules, never by nested framed cards.
        left = QFrame(); left.setProperty('nestingPane',True); left_outer = QVBoxLayout(left)
        left_outer.setContentsMargins(0,0,0,0); left_outer.setSpacing(0)
        self.parts_panel = left; left.setMinimumWidth(200)
        browser = QWidget(); left_layout = QVBoxLayout(browser); left_layout.setContentsMargins(0,0,0,0); left_layout.setSpacing(0)
        title_row = QHBoxLayout(); title_row.setContentsMargins(8,4,6,4); title_row.setSpacing(4)
        title_row.addWidget(eyebrow('Parçalar')); title_row.addStretch()
        self.import_button = button('DXF ekle', self.import_dialog); title_row.addWidget(self.import_button)
        self.import_button.setToolTip('DXF veya DWG dosyaları seç (Ctrl+I)')
        self.import_folder_button=QToolButton();self.import_folder_button.setIcon(icon('folder',COLORS[self.context.appearance]['muted']))
        self.import_folder_button.setProperty('nestingIcon','folder')
        self.import_folder_button.setAccessibleName('Klasör ve alt klasörlerden DXF/DWG ekle')
        self.import_folder_button.setToolTip('Klasör ve alt klasörlerden DXF/DWG ekle')
        self.import_folder_button.clicked.connect(self.import_folder_dialog)
        title_row.addWidget(self.import_folder_button);self.controls.append(self.import_folder_button)
        left_layout.addLayout(title_row); self.controls.append(self.import_button)
        part_tools = QHBoxLayout(); part_tools.setContentsMargins(8,0,8,6)
        self.search = QLineEdit(); self.search.setPlaceholderText('Parça veya dosya ara…'); self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName('Parçalarda ara')
        part_tools.addWidget(self.search,1); left_layout.addLayout(part_tools)
        self.part_model = NestingTableModel([Column('Parça','display_code'),Column('Adet','quantity'),
            Column('t · mm','thickness',lambda v:fmt(v,2)),Column('Malzeme','material'),
            Column('Durum','status',lambda s:IMPORT_LABELS.get(s,s)),Column('Toplam','total')])
        self.part_proxy = FilterProxy(self); self.part_proxy.setSourceModel(self.part_model)
        from ..thumbnails import PartThumbnails
        self.part_thumbnails=PartThumbnails()
        self.part_tree_model = PartTreeModel(self.part_proxy,self,quantity_editor=self.set_part_quantity,
            thumbnail_provider=lambda key:self.part_thumbnails.icon(key,self.context.appearance,self.devicePixelRatioF()))
        self.part_table = configure_view(PartTree()); self.part_table.setModel(self.part_tree_model)
        empty_state(self.part_table, 'Parça yok', 'DXF ekle ile kesilecek parçaları yükleyin.')
        self.part_table.setIconSize(QSize(36,28))
        self.part_table.setItemDelegateForColumn(1,PartQuantityDelegate(self.part_table))
        self.quantity_edit_triggers = (QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                       | QAbstractItemView.AnyKeyPressed)
        self.part_table.setEditTriggers(self.quantity_edit_triggers)
        self.part_table.sortByColumn(-1,Qt.AscendingOrder)
        self.part_tree = self.part_table
        self.part_tree_model.modelReset.connect(self.part_table.expandAll)
        self.part_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.part_table.setTextElideMode(Qt.ElideRight)
        metrics = self.part_table.fontMetrics()
        fit_columns(self.part_table, elastic=0, minimum=60, autofit=(),
                    defaults={column: metrics.horizontalAdvance(sample)+(28 if column==3 else 18)
                              for column,sample in ((1,'Adet '),(2,'t · mm '),(3,'Malzeme '))})
        # Part, quantity and thickness always stay visible; the material
        # column appears when the pane is wide enough. Import status and
        # source remain in the row tooltip and the properties dock.
        self.part_table.hideColumn(4); self.part_table.hideColumn(3)
        # Production count after sets/spares; shown only when the project uses them.
        self.part_table.hideColumn(5)
        self.part_table.installEventFilter(self)
        self.part_table.setToolTip('Adet hücresine çift tıklayıp yazın; Enter ile uygulayın. Parça adına çift tık: diğer özellikler. Ctrl / Shift: çoklu seçim.')
        self.part_table.doubleClicked.connect(self.part_double_clicked); self.search.textChanged.connect(self.part_proxy.set_query)
        self.part_table.selectionModel().selectionChanged.connect(self.part_selection_changed)
        self.part_table.selectionRestored.connect(self.part_selection_changed)
        left_layout.addWidget(self.part_table,1)
        buttons = QHBoxLayout(); buttons.setContentsMargins(8,4,8,0); buttons.setSpacing(4)
        self.edit_part_button = button('Düzenle', self.edit_part); buttons.addWidget(self.edit_part_button)
        self.remove_part_button = button('Kaldır', self.remove_part); buttons.addWidget(self.remove_part_button)
        self.order_button = button('Takım / yedek…', self.edit_order); buttons.addWidget(self.order_button)
        self.order_button.setToolTip('Takım adedi ve yedek: Adet sütunu montaj adedi, Toplam sütunu kesilecek adettir.')
        buttons.addStretch()
        self.import_report_button = button('…', self.show_import_report,flat=True); buttons.addWidget(self.import_report_button)
        self.import_report_button.setAccessibleName('DXF yükleme ayrıntıları'); self.import_report_button.setToolTip('DXF yükleme ayrıntıları')
        left_layout.addLayout(buttons)
        self.import_info = label('Henüz DXF seçilmedi.', 'subtitle'); self.import_info.setContentsMargins(8,2,8,4)
        left_layout.addWidget(self.import_info)
        self.browser_splitter = QSplitter(Qt.Vertical); self.browser_splitter.setChildrenCollapsible(False)
        self.browser_splitter.addWidget(browser)
        stock_browser = QWidget(); stock_list_layout = QVBoxLayout(stock_browser)
        stock_list_layout.setContentsMargins(0,0,0,0); stock_list_layout.setSpacing(0)
        stock_title = QHBoxLayout(); stock_title.setContentsMargins(8,4,6,4); stock_title.setSpacing(4)
        stock_title.addWidget(eyebrow('Sac listesi')); stock_title.addStretch()
        self.settings_button.setText('Fiyatlar…'); self.settings_button.setToolTip('Sac stoku, fiyatlar ve yerleşim ayarları')
        stock_title.addWidget(self.settings_button)
        self.add_sheet_button = button('+',lambda:self.edit_sheet(new=True)); self.add_sheet_button.setToolTip('Yeni sac stoku ekle')
        self.add_sheet_button.setAccessibleName('Sac ekle'); self.add_sheet_button.setMaximumWidth(30)
        self.controls.append(self.add_sheet_button); stock_title.addWidget(self.add_sheet_button); stock_list_layout.addLayout(stock_title)
        self.sheet_tree_model = SheetTreeModel(self); self.sheet_tree = QTreeView()
        configure_sheet_tree(self.sheet_tree); self.sheet_tree.setModel(self.sheet_tree_model)
        self.sheet_tree.setMinimumHeight(90); self.part_table.setMinimumHeight(90)
        self.sheet_tree.selectionModel().currentChanged.connect(self.select_browser_sheet)
        stock_list_layout.addWidget(self.sheet_tree,1)
        self.browser_splitter.addWidget(stock_browser)
        self.browser_splitter.setStretchFactor(0,3); self.browser_splitter.setStretchFactor(1,2)
        self.browser_splitter.setSizes([350,190]); left_outer.addWidget(self.browser_splitter,1)
        self.workspace.addWidget(left)
        self.controls.extend([self.edit_part_button,self.remove_part_button,self.order_button])
        self.settings_dialog = QDialog(self); self.settings_dialog.setWindowTitle('Nesting · Sac ve ayarlar')
        self.settings_dialog.setWindowModality(Qt.WindowModal)
        settings_layout = QVBoxLayout(self.settings_dialog)
        settings_layout.addWidget(label('Sac tanımları otomatik kaydedilir ve yeni projelerde de kullanılır. Yerleşim ayarları bu projeye aittir.','muted'))
        self.settings_error = label('','error'); self.settings_error.hide(); settings_layout.addWidget(self.settings_error)
        self.stock_widget = self.build_stock(); settings_layout.addWidget(self.stock_widget,1)
        self.settings_dialog.installEventFilter(self)
        close = QDialogButtonBox(QDialogButtonBox.Close); close.button(QDialogButtonBox.Close).setText('Kapat')
        close.rejected.connect(self.settings_dialog.reject); settings_layout.addWidget(close)
        # Centre: plate tabs and view tools, one caption line, the drawing
        # (all remaining height) and a compact results strip below it.
        preview = QFrame(); preview.setProperty('nestingPane',True); preview.setMinimumWidth(220)
        layout = QVBoxLayout(preview); layout.setContentsMargins(0,0,0,0); layout.setSpacing(0)
        header = QWidget(); header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(8,2,6,4); header_layout.setSpacing(0)
        toolbar = QBoxLayout(QBoxLayout.LeftToRight); toolbar.setSpacing(4); self.plate_toolbar = toolbar
        self.sheet_tabs = QTabBar()
        self.sheet_tabs.setObjectName('nestingPlates')
        self.sheet_tabs.setDocumentMode(True); self.sheet_tabs.setDrawBase(False)
        self.sheet_tabs.setExpanding(False); self.sheet_tabs.setUsesScrollButtons(True)
        self.sheet_tabs.setElideMode(Qt.ElideNone); self.sheet_tabs.setMinimumWidth(0)
        self.sheet_tabs.setAccessibleName('Plakalar')
        self.sheet_tabs.setToolTip('Plaka sekmesine tıklayın veya sol / sağ ok tuşlarıyla geçin.')
        self.sheet_tabs.currentChanged.connect(self.activate_plate); toolbar.addWidget(self.sheet_tabs,1)
        self.canvas = NestingCanvas()
        self.canvas.partActivated.connect(self.select_canvas_part)
        tools = QWidget(); tool_layout = QHBoxLayout(tools)
        tool_layout.setContentsMargins(0,0,0,0); tool_layout.setSpacing(2)
        tool_layout.addWidget(self.parts_toggle)
        self.manual_button = button('Elle',flat=True); tool_layout.addWidget(self.manual_button)
        self.manual_button.setAccessibleName('Elle yerleşim')
        self.manual_button.setToolTip('Elle yerleşimi aç veya kapat')
        self.fit_button = button('Sığdır', self.canvas.fit, flat=True); tool_layout.addWidget(self.fit_button)
        self.fit_button.setToolTip('Bütün plakayı göster (Home)')
        self.labels_toggle = QCheckBox('Adlar'); self.labels_toggle.setChecked(True)
        self.labels_toggle.setAccessibleName('Yerleşimde parça adlarını göster')
        self.labels_toggle.toggled.connect(self.canvas.set_labels_visible)
        self.labels_toggle.setToolTip('Uzun veya çok sayıdaki parça adlarını gizleyebilirsiniz. Ayrıntılar parça üzerinde bekleyince görünür.')
        tool_layout.addSpacing(4); tool_layout.addWidget(self.labels_toggle)
        toolbar.addWidget(tools,0,Qt.AlignRight); header_layout.addLayout(toolbar)
        self.current_note = ElidedLabel('DXF ekleyin, sacı tanımlayın ve Yerleştir düğmesine basın.')
        self.current_note.setProperty('role','subtitle')
        self.current_note.setToolTip('Tekerlek: yakınlaştır · Sürükle: kaydır · Parçaya tıkla: listede seç')
        header_layout.addWidget(self.current_note); layout.addWidget(header)
        layout.addWidget(self.canvas,1)
        # Results strip: values come from accounting.calculate (self.totals).
        self.results_strip = QFrame(); self.results_strip.setObjectName('nestingResults')
        strip = QVBoxLayout(self.results_strip); strip.setContentsMargins(8,4,6,4); strip.setSpacing(2)
        self.summary = ElidedLabel('Henüz yerleşim yok.'); self.summary.setAccessibleName('Yerleşim özeti')
        strip.addWidget(self.summary)
        self.cost_summary = ElidedLabel(''); self.cost_summary.setProperty('role','section')
        self.cost_summary.setAccessibleName('Maliyet özeti'); strip.addWidget(self.cost_summary)
        # The viewport itself resizes: an outer scroll area clips the sheet and
        # puts the summary below the fold, even when fitInView succeeds.
        self.preview_scroll = preview; preview.installEventFilter(self)
        self.workspace.addWidget(preview)
        self.workspace.setStretchFactor(0,0); self.workspace.setStretchFactor(1,1)
        self.workspace.setSizes([PANEL_WIDTH,820]); self.parts_width = PANEL_WIDTH
        self.workspace.splitterMoved.connect(lambda *_:self.update_result_text())
        self.workspace.splitterMoved.connect(self.remember_parts_width)
        self.controls.extend([self.stock_widget, self.parameters])
        self.result_actions = QWidget(); footer = QHBoxLayout(self.result_actions)
        footer.setContentsMargins(0,2,0,0); footer.setSpacing(4)
        detail_menu = QMenu(self)
        self.detail_button = detail_menu.addAction('Hesap ve maliyet ayrıntıları',self.show_calculations)
        self.verify_button = detail_menu.addAction('Yerleşimi yeniden doğrula',self.verify)
        self.cut_stock_action = detail_menu.addAction('Kesimi stoğa işle…',self.prepare_cut_stock)
        self.details_button = button('Ayrıntılar'); self.details_button.setMenu(detail_menu); footer.addWidget(self.details_button)
        export_menu = QMenu(self)
        self.dxf_button = export_menu.addAction('Plakaları DXF olarak kaydet…',self.export_dxf)
        export_menu.addAction('Etiketli plaka DXF’i…', lambda: self.export_dxf(labels=True))
        export_menu.addAction('Kesim önerili plaka DXF’i…', self.export_cut_advice)
        self.cam_button = export_menu.addAction('Kerf telafili takım yolu DXF’i…', self.export_toolpath)
        self.excel_button = export_menu.addAction('Excel raporu…',lambda:self.export_report('excel'))
        self.pdf_button = export_menu.addAction('PDF raporu…',lambda:self.export_report('pdf'))
        self.plate_pdf_button = export_menu.addAction('Levha üretim föyleri PDF…',lambda:self.export_report('plate_pdf'))
        labels_menu = export_menu.addMenu('Parça etiketleri PDF')
        labels_menu.addAction('A4 etiketler…', lambda: self.export_labels())
        labels_menu.addAction('A4 etiketler ve QR kodu…', lambda: self.export_labels(qr=True))
        self.export_button = button('Dışa aktar'); self.export_button.setMenu(export_menu); footer.addWidget(self.export_button)
        footer.addStretch()
        self.results_toggle = button('Sonuç tablosu',flat=True); self.results_toggle.setCheckable(True)
        self.results_toggle.setToolTip('Plaka ve parça sonuç tablolarını göster / gizle'); footer.addWidget(self.results_toggle)
        strip.addWidget(self.result_actions); layout.addWidget(self.results_strip)
        self.build_result_tables(layout)
        self.result_controls = [self.verify_button,self.detail_button,self.cut_stock_action,self.dxf_button,self.cam_button,
                                self.excel_button,self.pdf_button,self.plate_pdf_button]
        self.controls.extend(self.result_controls)
        self.bind_commands()
        self.module_status = QStatusBar(); self.module_status.setSizeGripEnabled(False)
        self.unit_status = label('mm', 'muted'); self.selection_status = label('', 'muted')
        self.selection_status.setWordWrap(False); self.unit_status.setWordWrap(False)
        self.module_status.addPermanentWidget(self.selection_status); self.module_status.addPermanentWidget(self.unit_status)
        placement_layout.addWidget(self.module_status)
        self.drawing_page = SketchPage(self)
        self.work_tabs.addTab(self.drawing_page,'Çizim')
        self.work_tabs.currentChanged.connect(self.workspace_changed)
        self.finish_layout(); self.refresh()
        self.layout.setContentsMargins(8,8,8,6); self.layout.setSpacing(SPACING)
        from ..inspector import NestingInspector
        self.inspector = NestingInspector(self)
        self.controls.append(self.inspector)
        context.register_inspector('nesting',self.inspector,
                                   available=lambda:self.work_tabs.currentWidget() is self.placement_page)
        self.style_sheet_tabs()
        self.set_status('DXF ekleyin · Sac ve ayarlardan stok tanımlayın · Yerleştir')
        if self.stock_load_error:
            self.stock_save_notice.setText(self.stock_load_error)
            self.set_status(self.stock_load_error,True)

    def bind_commands(self):
        from PySide6.QtGui import QAction
        def action(menu, text, callback, image='', shortcut=None):
            item = menu.addAction(text,callback)
            if image: item.setIcon(icon(image,COLORS[self.context.appearance]['muted']))
            if image: item.setProperty('nestingIcon',image)
            if shortcut:
                item.setShortcut(shortcut); item.setShortcutContext(Qt.WidgetWithChildrenShortcut)
                self.placement_page.addAction(item)
            return item
        files = self.command_menus['DOSYA']
        import_action = QAction('DXF içe aktar…',self); import_action.triggered.connect(self.import_dialog)
        import_action.setShortcut('Ctrl+I'); import_action.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        import_action.setIcon(icon('folder',COLORS[self.context.appearance]['muted']))
        import_action.setProperty('nestingIcon','folder')
        files.insertAction(files.actions()[0],import_action); self.placement_page.addAction(import_action)
        self.controls.append(import_action)
        folder_action=action(files,'Klasör ve alt klasörlerden ekle…',self.import_folder_dialog,'folder')
        self.controls.append(folder_action)
        edit = self.command_menus['DÜZENLE']
        self.edit_action = action(edit,'Seçili parçayı düzenle…',self.edit_part)
        self.marking_action = action(edit,'Seçili parçalara markalama…',self.edit_marking)
        self.remove_action = action(edit,'Seçili parçaları kaldır',self.remove_part)
        action(edit,'Tüm parçaları seç',self.part_table.selectAll)
        edit.addSeparator(); action(edit,'Sac ekle…',lambda:self.edit_sheet(new=True))
        action(edit,'Sac ve fiyat yönetimi…',self.show_settings)
        action(edit,'Malzeme kütüphanesi…',self.show_materials)
        self.undo_material_merge_action = action(edit,'Malzeme birleştirmesini geri al',self.undo_material_merge)
        self.undo_material_merge_action.setEnabled(False)
        placement = self.command_menus['YERLEŞİM']
        self.nest_action = action(placement,'Otomatik yerleştir',self.start_nest,'play')
        self.stop_action = action(placement,'İşlemi durdur',self.jobs.cancel,'stop')
        self.stop_action.triggered.connect(self.cancel_folder_import)
        placement.addSeparator()
        self.manual = ManualLayout(self,placement,self.manual_button)
        placement.addSeparator()
        placement.addAction(self.verify_button)
        action(placement,'Yerleşim ve maliyet ayarları…',self.show_settings)
        view = self.command_menus['GÖRÜNÜM']
        self.parts_view_action = view.addAction('Parça ve sac listesini göster')
        self.parts_view_action.setCheckable(True); self.parts_view_action.setChecked(True)
        self.parts_view_action.toggled.connect(self.parts_toggle.setChecked)
        self.parts_toggle.toggled.connect(self.parts_view_action.setChecked)
        self.properties_action = view.addAction('Sağ özellikler panelini göster')
        self.properties_action.setCheckable(True)
        self.properties_action.setChecked(self.context.inspector_requested)
        self.properties_action.triggered.connect(lambda checked:self.context.toggle_inspector()
            if checked != self.context.property_dock.isVisible() else None)
        self.context.property_dock.visibilityChanged.connect(self.properties_action.setChecked)
        view.addSeparator()
        self.zoom_in_action = action(view,'Yakınlaştır',lambda:self.canvas.zoom(1.25),shortcut='Ctrl++')
        self.zoom_out_action = action(view,'Uzaklaştır',lambda:self.canvas.zoom(.8),shortcut='Ctrl+-')
        action(view,'Saca / parçaya sığdır',self.canvas.fit)
        names = view.addAction('Parça adlarını göster'); names.setCheckable(True); names.setChecked(True)
        names.toggled.connect(self.labels_toggle.setChecked); self.labels_toggle.toggled.connect(names.setChecked)
        self.grid_action = view.addAction('Izgarayı göster'); self.grid_action.setCheckable(True); self.grid_action.setChecked(True)
        self.grid_action.toggled.connect(self.canvas.set_grid_visible)
        view.addSeparator(); action(view,'Panel genişliklerini sıfırla',self.restore_panels)
        report = self.command_menus['RAPOR']
        self.results_action = report.addAction('Sonuç tablosunu göster'); self.results_action.setCheckable(True)
        self.results_action.toggled.connect(self.adjust_result_visibility)
        self.results_action.toggled.connect(self.results_toggle.setChecked)
        self.results_toggle.toggled.connect(self.results_action.setChecked)
        report.addAction(self.detail_button); report.addSeparator()
        for item in (self.dxf_button,self.cam_button,self.excel_button,self.pdf_button): report.addAction(item)
        placement.addSeparator(); placement.addAction(self.cut_stock_action)

    def build_result_tables(self, layout):
        self.result_tabs = QTabWidget(); self.result_tabs.setMaximumHeight(172); self.result_tabs.setMinimumHeight(90)
        self.result_tabs.setAccessibleName('Gerçek yerleşim ve malzeme sonuç tabloları')
        self.result_sheet_model = NestingTableModel([Column('Plaka','plate'),Column('Malzeme','material'),
            Column('En · mm','width',size),Column('Boy · mm','height',size),
            Column('Verim · %','efficiency',lambda v:fmt(v,1)),
            Column('Brüt · kg','gross_weight',fmt),Column('Net · kg','net_weight',fmt),Column('Fire · kg','waste_weight',fmt)])
        self.result_sheet_view = configure_view(QTableView()); self.result_sheet_view.setModel(self.result_sheet_model)
        from PySide6.QtGui import QFontMetrics
        bold = self.result_sheet_view.horizontalHeader().font(); bold.setBold(True); metrics = QFontMetrics(bold)
        fit_columns(self.result_sheet_view, elastic=1, minimum=90, autofit=(),
                    defaults={column: max(width, metrics.horizontalAdvance(self.result_sheet_model.columns[column].title)+28)
                              for column,width in enumerate((52,90,64,64,64,64,64,64)) if column != 1})
        self.result_sheet_view.selectionModel().currentChanged.connect(self.select_result_sheet)
        self.result_tabs.addTab(self.result_sheet_view,'Saclar')
        self.result_part_model = NestingTableModel([Column('Parça','code'),Column('Yerleşen','quantity'),
            Column('İstenen','requested'),Column('Malzeme','material'),Column('Net · kg','total_weight',fmt),Column('Plakalar','sheets')])
        table = configure_view(QTableView()); table.setModel(self.result_part_model)
        fit_columns(table, elastic=0, minimum=120, defaults={5: 120}, autofit=(1,2,3,4))
        self.result_tabs.addTab(table,'Parçalar')
        self.result_tabs.hide(); layout.addWidget(self.result_tabs)

    def restore_panels(self):
        self.parts_toggle.setChecked(True)
        self.workspace.setSizes([PANEL_WIDTH,max(220,self.workspace.width()-PANEL_WIDTH)])
        if not self.context.property_dock.isVisible(): self.context.toggle_inspector()
        self.context.resizeDocks([self.context.property_dock],[PROPERTIES_WIDTH],Qt.Horizontal)

    def adjust_result_visibility(self,*args):
        expanded = self.result is not None and self.results_action.isChecked()
        self.result_tabs.setVisible(expanded)
        compact = expanded and self.preview_scroll.height()<440
        # The open table already contains these values. At low heights use
        # the available pixels for contours; all report commands stay in RAPOR.
        # Without a placement the strip has nothing to report and the drawing
        # keeps its height.
        self.summary.setVisible(not compact)
        for widget in (self.cost_summary,self.result_actions): widget.setVisible(self.result is not None and not compact)
        self.results_strip.setVisible((self.result is not None or self.search_preview is not None) and not compact)
        self.current_note.setVisible(not (compact and self.preview_scroll.height()<365))

    def select_result_sheet(self,index,*args):
        if index.isValid():
            row = index.data(Qt.UserRole)
            self.activate_sheet_key((row['id'],row['number']))

    def activate_sheet_key(self,key):
        if self.manual.active:
            return self.manual.switch_plate(key)
        index = next((i for i in range(self.sheet_tabs.count()) if self.sheet_tabs.tabData(i)==key),-1)
        if index >= 0:
            self.preview_target = None
            self.sheet_tabs.setCurrentIndex(index); self.render_sheet()

    def activate_plate(self,*args):
        if hasattr(self,'manual') and self.manual.active:
            key = self.selected_sheet_key()
            if key is not None:
                self.manual.switch_plate(key)
            return
        self.preview_target = None; self.render_sheet()

    def select_browser_sheet(self,index,*args):
        if self._syncing_sheet or not index.isValid(): return
        data = index.data(Qt.UserRole)
        if not data: return
        if self.manual.active:
            if data['kind']=='plate': self.manual.switch_plate(data['key'])
            else: self.manual.select_stock(data['id'])
            return
        if data['kind']=='plate': self.activate_sheet_key(data['key'])
        else:
            key = next(((s['id'],s['number']) for s in self.sheet_totals if s['id']==data['id']),None)
            if key: self.activate_sheet_key(key)
            else:
                self.preview_target = ('stock',data['id']); self.render_sheet()
        if hasattr(self,'inspector'):
            key = data['key'][0] if data['kind']=='plate' else data['id']
            self.inspector.sheet.setCurrentIndex(self.inspector.sheet.findData(key))

    def refresh_sheet_tree(self):
        if not hasattr(self,'sheet_tree'): return
        self._syncing_sheet = True
        try:
            self.sheet_tree_model.rebuild(self.project,self.sheet_totals)
            configure_sheet_tree(self.sheet_tree)
            self.sheet_tree.header().setMinimumSectionSize(32)
            self.sheet_tree.expandAll()
            key = self.selected_sheet_key()
            item = self.sheet_tree_model.by_key.get(key)
            if item is None and self.preview_target and self.preview_target[0]=='stock':
                item = self.sheet_tree_model.by_stock.get(self.preview_target[1])
            if item is not None: self.sheet_tree.setCurrentIndex(item.index())
        finally: self._syncing_sheet = False

    def set_status(self,text,error=False):
        super().set_status(text,error)
        if hasattr(self,'module_status'):
            phase = 'İşlem sürüyor' if self.busy else 'Kontrol gerekli' if error else 'Tamamlandı' if self.result else 'Hazır'
            self.module_status.showMessage(phase)
            self.module_status.setToolTip(str(text))

    def update_technical_status(self):
        if not hasattr(self,'module_status'): return
        pieces = sum(p.quantity for p in self.project.parts)
        text = f'{len(self.project.parts)} parça tipi · {pieces} adet'
        if hasattr(self,'manual') and self.manual.active:
            text += f' · Elle yerleşim · Levha {self.manual.key[1]}'
        elif self.result and self.totals and self.canvas.mode=='layout':
            index = self.sheet_tabs.currentIndex()
            text += f' · {index+1}/{len(self.sheet_totals)} plaka · %{fmt(self.totals["efficiency"],1)}'
        elif self.canvas.mode in ('stock','part'):
            text += ' · Stok önizlemesi' if self.canvas.mode=='stock' else ' · Parça önizlemesi'
        self.selection_status.setText(text)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'workspace') and self.parts_panel.isVisible():
            # Keep a useful drawing area at the application's minimum width.
            # A list narrowed by a small window regains the user's width
            # (or the default) when the window grows again.
            maximum = max(216,int(self.workspace.width()*.42))
            target = min(self.parts_width,maximum); sizes = self.workspace.sizes()
            if sizes[0] > maximum or (sizes[0] < target and self.isVisible()):
                self.workspace.setSizes([target,max(220,self.workspace.width()-target-self.workspace.handleWidth())])
        if hasattr(self,'cost_summary'): QTimer.singleShot(0,self.update_result_text)
        if hasattr(self,'result_tabs'):
            self.result_tabs.setMaximumHeight(min(172,max(90,int(self.height()*(.25 if self.height()>=600 else .2)))))
            QTimer.singleShot(0,self.adjust_result_visibility)

    def eventFilter(self, watched, event):
        if watched is getattr(self,'settings_dialog',None) and event.type() == QEvent.Resize:
            self.stock_layout.setDirection(QBoxLayout.LeftToRight if watched.width() >= 1040 else QBoxLayout.TopToBottom)
        elif watched is getattr(self,'part_table',None) and event.type() == QEvent.Resize:
            # Material is shown only when it fits beside part, quantity and
            # thickness; it never adds a horizontal scroll bar.
            self.part_table.setColumnHidden(3,watched.width() < 330)
        elif watched is getattr(self,'preview_scroll',None) and event.type() == QEvent.Resize:
            # Native Windows fonts can make one plate label wider than the
            # space left beside the tools. Give tabs the full preview width
            # on small windows; Qt can then scroll the selected plate into view.
            self.plate_toolbar.setDirection(QBoxLayout.LeftToRight if watched.width() >= 490 else QBoxLayout.TopToBottom)
        return super().eventFilter(watched,event)

    def show_settings(self, *, error=''):
        if not self.can_start(): return
        if hasattr(self,'inspector') and not self.inspector.apply_sheet(): return
        self.settings_error.setText(str(error)); self.settings_error.setVisible(bool(error))
        self.refresh_stock_difference()
        if not self.settings_dialog.isVisible():
            bounds = self.screen().availableGeometry()
            self.settings_dialog.resize(min(1100,bounds.width()-40),min(740,bounds.height()-60))
        self.settings_dialog.open()
        if error: self.stock_widget.verticalScrollBar().setValue(0)

    def remember_parts_width(self, *args):
        if self.parts_panel.isVisible(): self.parts_width = max(200,self.workspace.sizes()[0])

    def toggle_parts(self, visible):
        if not hasattr(self,'workspace'): return
        if not visible: self.parts_width = self.workspace.sizes()[0]
        self.parts_panel.setVisible(visible)
        if visible:
            width = min(self.parts_width,max(216,int(self.workspace.width()*.42)))
            self.workspace.setSizes([width,max(220,self.workspace.width()-width-8)])
        self.parts_toggle.setText('Parçalar' if visible else 'Parçaları göster')

    def part_selection_changed(self):
        self.update_part_actions()
        if not hasattr(self,'canvas') or self._refreshing or self.part_table._restoring: return
        ids = self.selected_part_ids()
        self.canvas.set_selected_parts(ids)
        if hasattr(self,'manual') and self.manual.active:
            return
        if self.result is None:
            self.preview_target = ('part',next(iter(ids))) if len(ids)==1 else None
            self.render_sheet()
        elif len(ids)==1:
            part_id = next(iter(ids))
            if part_id not in self.canvas.part_items:
                key = next(((p.sheet_id,p.sheet_number) for p in self.result.placements if p.part_id==part_id),None)
                if key: self.activate_sheet_key(key)
                else:
                    self.preview_target = ('part',part_id); self.render_sheet()

    def selected_part_ids(self):
        return {data['id'] for index in self.part_table.selectionModel().selectedRows()
                if (data:=index.data(Qt.UserRole)) and data.get('kind')=='part'}

    def select_canvas_part(self, part_id):
        if not part_id: return self.part_table.clearSelection()
        if not self.manual.active: self.parts_toggle.setChecked(True)
        # A click on the drawing should still find a row hidden by the search.
        index = self.part_tree_model.index_for_id(part_id)
        if not index.isValid():
            self.search.clear()
            index = self.part_tree_model.index_for_id(part_id)
        self.part_table.select_index(index)

    def update_part_actions(self):
        if not hasattr(self,'edit_part_button'): return
        count = len(self.part_table.selectionModel().selectedRows())
        self.edit_part_button.setEnabled(not self.busy and count == 1)
        self.remove_part_button.setEnabled(not self.busy and count > 0)
        self.remove_part_button.setText(f'Kaldır ({count})' if count > 1 else 'Kaldır')
        if hasattr(self,'edit_action'):
            self.edit_action.setEnabled(not self.busy and count==1)
            self.marking_action.setEnabled(not self.busy and bool(self.selected_part_ids()))
            self.remove_action.setEnabled(not self.busy and count>0)
        if hasattr(self,'manual'):
            self.manual.update_controls()

    def selected(self, table):
        data = table.currentIndex().data(Qt.UserRole) if table.currentIndex().isValid() else None
        return data if data and data.get('kind')!='group' else None

    def selected_sheet_key(self):
        return self.sheet_tabs.tabData(self.sheet_tabs.currentIndex()) if self.sheet_tabs.currentIndex() >= 0 else None

    def clear_sheet_tabs(self):
        with QSignalBlocker(self.sheet_tabs):
            while self.sheet_tabs.count(): self.sheet_tabs.removeTab(self.sheet_tabs.count()-1)

    def populate_sheet_tabs(self, keys, preferred):
        with QSignalBlocker(self.sheet_tabs):
            self.clear_sheet_tabs()
            for index,key in enumerate(keys,1):
                sheet = self.project.sheet(key[0])
                material = self.project.material(sheet.material).name
                tab = self.sheet_tabs.addTab(f'{index}. plaka')
                self.sheet_tabs.setTabData(tab,key)
                self.sheet_tabs.setTabToolTip(tab,f'{sheet.name} · {sheet.width:g} × {sheet.height:g} mm · {material} · t={sheet.thickness:g} mm')
            if preferred in keys: self.sheet_tabs.setCurrentIndex(keys.index(preferred))

    def material_field(self,form,current):
        choices = {f'{m.name} · {m.density:g} kg/m³':m.id for m in self.project.materials}
        box = form.combo('material','Malzeme',choices,next((name for name,key in choices.items() if key == current),next(iter(choices))))
        form.material_ids = choices
        return box

    @staticmethod
    def material_value(form):
        return form.material_ids[form.value('material')]

    def invalidate(self, *, preserve_price_candidate=False):
        if self.loading: return
        if hasattr(self,'manual'): self.manual.reset()
        if not preserve_price_candidate:
            self.price_candidate = None; self.price_timer.stop()
        had_result = self.result is not None
        self.result = None; self.sheet_totals = []; self.totals = None
        self.search_job = None; self.search_preview = None
        if hasattr(self,'result_sheet_model'):
            self.result_sheet_model.replace([]); self.result_part_model.replace([])
            self.result_tabs.hide()
        self.refresh_sheet_tree()
        self.clear_sheet_tabs()
        self.render_sheet()
        self.summary.setText('Yerleşim bekleniyor.'); self.summary.setToolTip(''); self.cost_summary.setText('')
        self.cost_summary.setToolTip(''); self.cost_summary.setAccessibleDescription('')
        self.update_buttons()
        self.update_technical_status()
        self.adjust_result_visibility()
        if hasattr(self,'inspector'): self.inspector.refresh_part()
        if had_result: self.set_status('Parça, sac veya ayarlar değişti. Güncel sonuç için yeniden otomatik yerleşim yapın.')

    def name_changed(self, value):
        self.cost_changed(); self.project.name = value

    def cost_changed(self):
        if self.loading: return
        if self.result is not None:
            self.preferred_sheet = self.selected_sheet_key()
            self.price_candidate = (self.project.placement_fingerprint(),deepcopy(self.result))
        self.invalidate(preserve_price_candidate=True)
        self.price_timer.start()

    def reprice(self):
        if self.price_candidate is None or self.busy or self.jobs.busy: return
        # An editor runs its own event loop. Wait for its draft to be accepted
        # or discarded before taking a price snapshot of the live project.
        modal = QApplication.activeModalWidget()
        if modal is not None and modal is not self.settings_dialog:
            self.price_timer.start(); return
        signature,candidate = self.price_candidate
        try:
            self.read_parameters()
            if signature != self.project.placement_fingerprint(): return self.invalidate()
            snapshot = deepcopy(self.project); candidate = deepcopy(candidate); candidate.digest = snapshot.fingerprint()
            from datetime import datetime,timezone
            from ..remnants import cut_key
            candidate.production_id = cut_key(candidate)
            candidate.timestamp = datetime.now(timezone.utc).isoformat()
            self.project.validate()
        except ValueError as error: return self.set_status(error,True)
        self.price_candidate = None
        def operation(sink,stop):
            totals = calculate(snapshot,candidate,complete=False,stop=stop)
            sink.put(('nest_result',(candidate,totals)))
        self.jobs.start(self,operation)

    def update_buttons(self):
        if not hasattr(self,'result_controls'): return
        ready = not self.busy and self.result is not None
        complete = ready and not self.result.unplaced
        for control in (self.detail_button,self.details_button,self.results_toggle): control.setEnabled(ready)
        for control in (self.verify_button,self.export_button,self.dxf_button,self.cam_button,self.excel_button,
                        self.pdf_button,self.plate_pdf_button):
            control.setEnabled(complete)
        recorded = False
        if complete:
            from ..remnants import cut_key
            try: recorded = self.stock_library.has_cut(cut_key(self.result))
            except ValueError: pass  # The action can show the actionable library error.
        self.cut_stock_action.setEnabled(complete and not recorded)
        self.export_button.setToolTip('Tüm parçalar yerleştiğinde DXF, Excel veya PDF kaydedebilirsiniz.'
                                     if not complete else 'DXF, Excel veya PDF kaydet')
        self.nest_button.setEnabled(not self.busy and bool(self.project.parts))
        if hasattr(self,'nest_action'):
            self.nest_action.setEnabled(self.nest_button.isEnabled()); self.stop_action.setEnabled(self.busy)
        if hasattr(self,'undo_material_merge_action'):
            self.undo_material_merge_action.setEnabled(
                not self.busy and self.material_merge_undo is not None
                and self.project is self.material_merge_undo[0])
            self.results_action.setEnabled(ready)
        self.stop_control.setVisible(self.busy)
        self.sheet_tabs.setEnabled(bool(self.sheet_totals) or self.search_preview is not None or self.manual.active)
        self.import_report_button.setVisible(bool(self.imports))
        self.update_part_actions()

    def set_busy(self, busy):
        super().set_busy(busy); self.update_buttons()
        self.part_table.setEditTriggers(QAbstractItemView.NoEditTriggers if busy else self.quantity_edit_triggers)
        if hasattr(self,'module_status'):
            self.module_status.showMessage('İşlem sürüyor' if busy else 'Kontrol gerekli' if self.status.property('role')=='error'
                else 'Tamamlandı' if self.result else 'Hazır')
        if not busy:
            self.progress_timer.stop(); self.pending_progress = None
            if self.search_preview is not None:
                self.invalidate()
            self.search_job = None

    def flush_progress(self):
        value,self.pending_progress = self.pending_progress,None
        if value is not None and self.jobs.owner is self:
            self.progressChanged.emit(value[0],value[1])
            if self.jobs.stop is None or not self.jobs.stop.is_set(): self.set_status(value[2])

    def fresh_stock_project(self):
        self.stock_load_error=''
        try:project = self.stock_library.new_project()
        except (ValueError,OSError) as error:
            self.stock_load_error=str(error)+' Kayıt korundu; geçici varsayılan stok gösteriliyor.'
            project = new_project()
        # A new GUI job explicitly starts in continuous mode. Opening a saved
        # project still restores its original angle restrictions verbatim.
        project.options.angles = None
        return project

    def persist_stock(self,**change):
        try:self.stock_library.remember(self.project,**change)
        except (ValueError,OSError,StopIteration) as error:
            message='Sac stoğu otomatik kaydedilemedi: '+str(error)
            self.stock_save_notice.setText(message);self.set_status(message,True)
            return False
        self.stock_save_notice.setText('Sac stoğu otomatik kaydedildi; yeni projelerde de kullanılacak.')
        if self.stock_library.ledger_error: self.set_status(self.stock_library.ledger_error,True)
        if self.settings_dialog.isVisible():
            self.refresh_stock_difference()
        return True

    def project_snapshot(self):
        # Typed options/costs are part of the project file; read them without changing the project.
        kept = self.project.options, self.project.operations
        try:
            self.read_parameters(preserve_duration=True)
            project = self.project.to_data()
        finally:
            self.project.options, self.project.operations = kept
        # Sheet definitions live in the stock library: saved automatically and kept by
        # New / Open, so editing them never loses work and never asks.
        project.pop('sheets', None)
        return dict(project=project, result=asdict(self.result) if self.result else None,
                    imports=deepcopy(self.imports))

    def write_recovery(self, path):
        from modules.nesting.storage import save_project
        kept = self.project.options, self.project.operations
        try:
            try: self.read_parameters(preserve_duration=True)
            except ValueError: pass         # keep the last valid options; parts and stock are the work
            save_project(self.project, path, self.result, overwrite=True, imports=self.imports)
        finally:
            self.project.options, self.project.operations = kept

    def restore_recovery(self, path):
        from modules.nesting.storage import load_project
        project, result, imports = load_project(path, with_imports=True)
        totals = calculate(project, result, complete=False) if result is not None else None
        self.handle_events([('nest_project', (project, result, imports, totals))])
        from gui_qt.projects import mark_recovered; mark_recovered(self)
        self.set_status('Önceki oturumdan kurtarılan nesting projesi açıldı; henüz kaydedilmedi.', tone='warning')

    def new_project(self):
        if not self.can_start(): return
        self.guard_unsaved('Yeni projeye geçmeden', self._new_project)

    def _new_project(self):
        self.manual.reset()
        self.material_merge_undo = None
        self.preordered_import = False
        self.project = self.fresh_stock_project(); self.result = None; self.imports = []; self.sync_forms(); self.refresh(); self.invalidate()
        self.search.clear(); self.parts_toggle.setChecked(True)
        self.settings_dialog.reject()
        self.set_status(self.stock_load_error or 'Yeni proje hazır. Kayıtlı sac tanımları kullanılabilir.',bool(self.stock_load_error))
        self.mark_project_saved()

    def build_stock(self):
        widget = QWidget(); self.stock_layout = QBoxLayout(QBoxLayout.LeftToRight,widget)
        self.stock_layout.setContentsMargins(0,8,0,0)
        panel, layout = card('Kullanılabilir saclar')
        self.sheet_model = NestingTableModel([Column('Sac / malzeme','title'),Column('Ölçü · mm','size'),
                                      Column('t · mm','thickness',lambda v:fmt(v,2)),Column('Stok','stock'),Column('Fiyat','price')])
        self.sheet_table = configure_view(QTableView()); self.sheet_table.setModel(self.sheet_model)
        self.sheet_table.setMinimumHeight(170); self.sheet_table.setMaximumHeight(260)
        fit_columns(self.sheet_table, elastic=0, minimum=140, defaults={1: 125, 2: 75, 3: 60, 4: 110})
        self.sheet_table.doubleClicked.connect(self.edit_sheet); layout.addWidget(self.sheet_table,1)
        row = QHBoxLayout()
        for text, callback in [('Sac ekle',lambda:self.edit_sheet(new=True)),('Düzenle',self.edit_sheet),('Kaldır',self.remove_sheet)]: row.addWidget(button(text,callback))
        layout.addLayout(row)
        self.stock_save_notice=label('Sac ekleme, düzenleme ve kaldırma işlemleri otomatik kaydedilir; stok yeni projelerde korunur.','muted')
        layout.addWidget(self.stock_save_notice)
        self.stock_difference = label('', 'warning'); self.stock_difference.hide()
        layout.addWidget(self.stock_difference)
        layout.addWidget(label('İlk plaka dolunca sıradakine geçilir. En fazla stok adedi kadar plaka kullanılır.', 'muted'))
        self.stock_hint = label('', 'muted'); layout.addWidget(self.stock_hint)
        self.stock_movements_button = button('Hareketler…', self.show_stock_movements)
        layout.addWidget(self.stock_movements_button)
        layout.addWidget(button('Malzeme kütüphanesi…',self.show_materials)); layout.addStretch()
        self.stock_layout.addWidget(panel,3)
        self.parameters = self.build_parameters(); self.stock_layout.addWidget(self.parameters,2)
        return scroll(widget)

    def refresh_stock_difference(self):
        message = detail = ''
        try:
            differences = self.stock_library.stock_discrepancies()
        except (ValueError, OSError, RuntimeError, SqliteError) as error:
            message = f'Sac stok defteri kontrol edilemedi. {error}'
        else:
            if differences:
                lines = [f'{name} · ayarlarda {saved}, defterde {recorded}'
                         for name, saved, recorded in differences]
                message = 'Sac stok farkı: ' + ' · '.join(lines[:3])
                if len(lines) > 3:
                    message += f' · {len(lines)-3} sac daha'
                detail = '\n'.join(lines)
        self.stock_difference.setText(message)
        self.stock_difference.setToolTip(detail)
        self.stock_difference.setVisible(bool(message))
        return message

    def show_stock_movements(self):
        if not self.can_start():
            return
        from ..stock_movements_ui import StockMovementsDialog

        warning = self.refresh_stock_difference()
        try:
            ledger = self.stock_library.ledger()
            movements = ledger.movements() if ledger is not None else []
        except (ValueError, OSError, RuntimeError, SqliteError) as error:
            self.stock_difference.setText(f'Sac stok hareketleri okunamadı. {error}')
            self.stock_difference.show()
            return
        dialog = StockMovementsDialog(self.settings_dialog, movements, warning)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def show_materials(self):
        if not self.can_start(): return
        dialog = QDialog(self); dialog.setWindowTitle('Malzeme kütüphanesi'); dialog.resize(720,500)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label('Yoğunluklar yaklaşık başlangıç değerleridir. Malzeme tanımları sac stoğuyla birlikte kaydedilir ve yeni projelerde kullanılır.', 'muted'))
        self.material_model = TableModel([Column('Malzeme','name'),Column('Yoğunluk kg/m³','density',fmt),Column('Kaynak','source')])
        self.material_table = configure_view(QTableView()); self.material_table.setModel(self.material_model)
        self.material_model.replace([asdict(m) for m in self.project.materials])
        self.material_table.doubleClicked.connect(self.edit_material); layout.addWidget(self.material_table,1)
        row = QHBoxLayout(); row.addWidget(button('Özel malzeme ekle',lambda:self.edit_material(new=True)))
        row.addWidget(button('Malzemeyi düzenle',self.edit_material)); layout.addLayout(row)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.button(QDialogButtonBox.Close).setText('Kapat'); close.rejected.connect(dialog.reject); layout.addWidget(close)
        try: dialog.exec()
        finally:
            self.material_table = self.material_model = None
            dialog.deleteLater()

    def build_parameters(self):
        widget, layout = card('Yerleşim ayarları')
        self.form = f = ValueForm(Values(), '')
        f.text('gap','Parça aralığı · mm',3); f.text('margin','Kenar payı · mm',10)
        f.check('rotation','Parçalar döndürülebilsin',True)
        self.rotation_mode = f.combo('rotation_mode','Dönüş biçimi',('Serbest','90° adımlı','Özel açılar'),'Serbest')
        quality = f.combo('quality','Yerleşim kalitesi',('Hızlı','Dengeli','Yüksek'),'Dengeli')
        quality.setToolTip('Hızlı daha az, Yüksek daha fazla iyileştirme dener. Hesaplama süresi otomatik yönetilir; sonuç iyileşmediğinde arama erken tamamlanır.')
        quality.setAccessibleName('Yerleşim kalitesi')
        f.form.addRow(label('Hesaplama süresi otomatik yönetilir.','muted'))
        self.advanced_button = button('Gelişmiş ayarları göster')
        self.advanced_button.setCheckable(True)
        f.form.addRow(self.advanced_button)
        f.text('kerf','Kesim genişliği (kerf) · mm',.2)
        angles_field = f.text('angles','Özel açılar · ; ile ayırın','0;90;180;270')
        step_field = f.text('angle_step','Özel açı adımı · ° (boşsa liste)','')
        def custom_rotation(*_):
            if not self.loading:
                self.rotation_mode.setCurrentText('Özel açılar')
        angles_field.textChanged.connect(custom_rotation); step_field.textChanged.connect(custom_rotation)
        f.check('grain_locked','Her parçanın hadde yönünü sacla hizala',False)
        seed = f.text('seed','Deneme sırası kodu',42)
        seed.setAccessibleName('Deneme sırası kodu')
        self.seed_hint = label('Varsayılan 42; değiştirmeniz gerekmez. Bu kod, farklı yerleşimlerin hangi sırayla deneneceğini belirler.', 'muted')
        seed.setToolTip(self.seed_hint.text()); f.form.addRow(self.seed_hint)
        self.advanced_note = label('Uygun delik içleri otomatik kullanılır. Aynalama kapalıdır. Delik içindeki parçalar, çevrelerindeki delik kesilmeden önce kesilmelidir. Kerf telafisi CAM tarafında yapılır. '
                                   'Yerleşim aralığı, parça aralığı ile kerf değerinin büyüğü ve kontur hata paylarıdır.', 'muted')
        f.form.addRow(self.advanced_note)
        def advanced(visible):
            for key in ('kerf','angles','angle_step','grain_locked','seed'): f.show_field(key,visible)
            self.seed_hint.setVisible(visible)
            self.advanced_note.setVisible(visible)
            self.advanced_button.setText('Gelişmiş ayarları gizle' if visible else 'Gelişmiş ayarları göster')
        self.advanced_button.toggled.connect(advanced); advanced(False)
        layout.addWidget(f)
        self.cost_form = c = ValueForm(Values(), '')
        for key, title in [('cut_price_m','Kesim · TL/m'),('piercing_price','Piercing · TL/kontur'),
                           ('bend_price','Büküm · TL/büküm'),('bend_setup','Abkant kurulumu · TL/parça türü'),('setup','Tezgâh hazırlık · TL'),
                           ('fixed','Sabit gider · TL'),('profit_percent','Kâr · %'),('vat_percent','KDV · %')]: c.text(key,title,0)
        self.price_table_button = button('Kalınlığa göre kesim fiyatları…', self.edit_price_table)
        self.price_table_button.setToolTip('Malzeme ve kalınlığa göre TL/m, TL/delme ve kesim hızı. Satırı olmayan parça yukarıdaki tek fiyatı kullanır.')
        c.form.addRow(self.price_table_button)
        self.cost_toggle = button('Kesim ve ek maliyetler')
        self.cost_toggle.setCheckable(True); self.cost_toggle.toggled.connect(c.setVisible)
        layout.addWidget(self.cost_toggle); layout.addWidget(c); c.hide()
        layout.addWidget(label('Sac birim fiyatını, sac satırına çift tıklayarak girebilirsiniz.', 'muted'))
        f.changed.connect(lambda:self.parameters_changed()); c.changed.connect(lambda:self.cost_changed())
        layout.addStretch(); return widget

    def read_parameters(self, *, preserve_duration=False):
        f = self.form
        step = f.value('angle_step').strip()
        if f.value('rotation_mode') == 'Serbest':
            angles = None
        elif f.value('rotation_mode') == '90° adımlı':
            angles = [0.,90.,180.,270.]
        elif step:
            step = number(step,'Açı adımı',positive=True)
            if step < 1 or step > 360: raise ValueError('Açı adımı 1–360° arasında olmalı.')
            angles = [i*step for i in range(int(359.999999/step)+1)]
        else:
            try: angles = [float(v.strip().replace(',','.')) for v in f.value('angles').split(';') if v.strip()]
            except ValueError: raise ValueError('Dönüş açılarını 0;90;180;270 biçiminde girin.') from None
        titles = dict(gap='Parça aralığı',margin='Kenar payı',kerf='Kesim genişliği')
        o = Options(**{k:number(f.value(k),titles[k]) for k in titles},
                    rotation=f.value('rotation'), angles=angles, grain_locked=f.value('grain_locked'),
                    quality=f.value('quality'),seed=integer(f.value('seed'),'Deneme sırası kodu',minimum=0,maximum=2**32-1),
                    seconds=self.project.options.seconds if preserve_duration else None,
                    engine=self.project.options.engine)
        operations = Operations(**{key:number(self.cost_form.value(key),self.cost_form.form.labelForField(self.cost_form.fields[key]).text())
                                   for key in asdict(self.project.operations) if key != 'price_table'},
                                price_table=self.project.operations.price_table)
        if o!=self.project.options: self.project.options = o
        if operations!=self.project.operations: self.project.operations = operations

    def update_price_table_button(self):
        rows = len(self.project.operations.price_table)
        self.price_table_button.setText(f'Kalınlığa göre kesim fiyatları · {rows} satır…' if rows else 'Kalınlığa göre kesim fiyatları…')

    def edit_price_table(self, *args):
        if not self.can_start(): return
        from ..price_table_ui import PriceTableDialog
        materials = [m.name for m in self.project.materials]
        thicknesses = sorted({p.thickness for p in self.project.parts} | {s.thickness for s in self.project.sheets})
        dialog = PriceTableDialog(self, self.project.operations.price_table, materials, thicknesses)
        try:
            if dialog.exec() != QDialog.Accepted or dialog.value == self.project.operations.price_table: return
            self.project.operations = replace(self.project.operations, price_table=dialog.value)
        finally: dialog.deleteLater()
        self.update_price_table_button(); self.cost_changed()
        self.set_status(f'Kesim fiyat tablosu: {len(self.project.operations.price_table)} satır. Satırı olmayan parçalar tek fiyatı kullanır.')

    def parameters_changed(self):
        if not self.loading: self.invalidate()

    def sync_forms(self):
        self.loading = True
        try:
            self.name.setText(self.project.name)
            for k,v in asdict(self.project.options).items():
                if k not in ('seconds','engine'): self.form.set_value(k,('0;90;180;270' if v is None else ';'.join(map(str,v))) if k == 'angles' else v)
            angles = self.project.options.angles
            self.rotation_mode.setCurrentText('Serbest' if angles is None else '90° adımlı' if angles == [0,90,180,270] else 'Özel açılar')
            self.form.set_value('angle_step','')
            for k,v in asdict(self.project.operations).items():
                if k != 'price_table': self.cost_form.set_value(k,v)
            self.update_price_table_button()
            self.cost_toggle.setChecked(any(asdict(self.project.operations).values()))
        finally: self.loading = False

    def refresh(self):
        self.part_thumbnails.set_parts(self.project.parts)
        selected_ids = {i.data(Qt.UserRole)['id'] for i in self.part_table.selectionModel().selectedRows()
                        if i.data(Qt.UserRole).get('id')}
        self._refreshing = True
        rows = []
        for p in self.project.parts:
            g = p.polygon; m = self.project.material(p.material)
            rows.append(dict(id=p.id,code=p.code,display_code=p.code,quantity=p.ordered_from,total=p.quantity,thickness=p.thickness,weight=mass(g.area,p.thickness,m.density),
                             material=m.name,status='success',source=p.source,
                             detail='Markalama etkin.' if p.has_marking else 'Kesim konturu hazır.',kind='part'))
        rows.extend(dict(id=e['id'],code=Path(e['source']).name,display_code=Path(e['source']).name+' · '+IMPORT_LABELS[e['status']],
                         quantity=None,total=None,thickness=e['options'].get('thickness',2),weight=None,
                         material=next((m.name for m in self.project.materials if m.id == e['options'].get('material','S235JR')),'—'),
                         status=e['status'],source=e['source'],detail=e['detail'],kind='import')
                    for e in self.imports if e['status'] != 'success')
        self.part_model.replace(rows)
        self.part_table.setColumnHidden(5,self.project.order.is_default)
        self.order_button.setText('Takım / yedek…' if self.project.order.is_default else self.project.order.describe()+'…')
        self.part_table.expandAll()
        for key in selected_ids:
            index = self.part_tree_model.index_for_id(key)
            if index.isValid():
                self.part_table.selectionModel().select(index,QItemSelectionModel.Select|QItemSelectionModel.Rows)
                if len(selected_ids)==1: self.part_table.setCurrentIndex(index)
        self.sheet_model.replace([dict(asdict(s),title=f'{s.name} · {self.project.material(s.material).name}',
            size=f'{s.width:g} × {s.height:g}',
            price=(f'{fmt(s.price_sheet,2)} TL/levha' if s.pricing == 'sheet' else f'{fmt(s.price_kg,2)} TL/kg')) for s in self.project.sheets])
        if getattr(self,'material_model',None) is not None: self.material_model.replace([asdict(m) for m in self.project.materials])
        missing = self.missing_stock()
        self.stock_hint.setText(('Eksik sac: '+', '.join(f'{self.project.material(m).name} · {t:g} mm' for m,t in missing)+'. Sac ekle ile tanımlayın.')
                               if missing else 'Parçalar yalnız aynı malzeme ve kalınlıktaki saclara yerleştirilir.')
        self.update_buttons()
        counts = {status:sum(e['status'] == status for e in self.imports) for status in IMPORT_LABELS}
        if self.imports:
            self.import_info.setText(f"{len(self.imports)} dosya · {counts['success']} hazır · {counts['error']} sorunlu"
                                     + (f" · {counts['pending']+counts['running']} bekliyor" if counts['pending']+counts['running'] else '')
                                     + (f" · {counts['cancelled']} durduruldu" if counts['cancelled'] else '')
                                     + (f" · {counts['review']} kontrol gerekli" if counts['review'] else ''))
        else: self.import_info.setText(f'{len(self.project.parts)} parça hazır.' if self.project.parts else 'Henüz DXF seçilmedi.')
        self.refresh_sheet_tree(); self._refreshing = False
        if not self.part_table.selectionModel().selectedRows() and self.part_proxy.rowCount(): self.part_table.selectRow(0)
        self.part_selection_changed(); self.update_technical_status()

    def show_import_report(self):
        lines = [self.import_info.text(), 'Okunamayan dosyaya çift tıklayıp birim/katman ayarlarını düzenleyerek yeniden deneyebilirsiniz.']
        for e in self.imports:
            lines.append(f"\n{Path(e['source']).name} · {IMPORT_LABELS[e['status']]}\n{e['detail']}")
        show_details(self,'DXF yükleme ayrıntıları','\n'.join(lines))

    def edit_material(self, *args, new=False):
        row = self.selected(self.material_table)
        if not new and not row: return self.set_status('Düzenlemek için bir malzeme seçin.')
        item = Material(uid(),'Özel malzeme',7850) if new else self.project.material(row['id'])
        def build(f):
            f.text('name','Malzeme adı',item.name); f.text('density','Yoğunluk · kg/m³',item.density); f.text('source','Kaynak / not',item.source)
        def parse(f):
            name = f.value('name').strip()
            if not name: raise ValueError('Malzeme adı boş olamaz.')
            return replace(item,name=name,density=number(f.value('density'),'Yoğunluk',positive=True),source=f.value('source'))
        dialog = Editor(self,'Malzeme tanımı',build,parse)
        try:
            if dialog.exec() == QDialog.Accepted:
                self.cost_changed()
                if new: self.project.materials.append(dialog.value)
                else: self.project.materials[self.project.materials.index(item)] = dialog.value
                self.refresh()
                self.persist_stock(material=dialog.value)
        finally: dialog.deleteLater()

    def edit_sheet(self, *args, new=False):
        if not self.can_start(): return
        row = self.selected(self.sheet_table)
        if not new and not row: return self.set_status('Düzenlemek için bir sac seçin.')
        item = Sheet(uid(),'Yeni sac') if new else self.project.sheet(row['id'])
        remnant_mode = 'DXF/DWG konturu'
        units = {'Dosyadan':None,'mm':'mm','cm':'cm','inç':'inch'}
        def build(f):
            mode = f.combo('shape','Sac biçimi',('Dikdörtgen',remnant_mode),
                           remnant_mode if item.geometry is not None else 'Dikdörtgen')
            preset = f.combo('preset','Ölçü şablonu',['Özel',*[f'{w} × {h}' for w,h in SIZES]],'Özel')
            f.text('name','Sac adı',item.name); f.text('width','En · mm',item.width); f.text('height','Boy · mm',item.height)
            path = f.text('outline','Artık sac dosyası')
            if item.geometry is not None:
                path.setPlaceholderText('Boş bırakılırsa mevcut kontur kullanılır')
            def browse():
                selected,_ = QFileDialog.getOpenFileName(f,'Artık sac konturunu seç',path.text(),
                                                         'DXF/DWG (*.dxf *.DXF *.dwg *.DWG)')
                if selected: path.setText(selected)
            browse_button = button('DXF/DWG seç…',browse)
            f.form.addRow(browse_button)
            f.combo('outline_unit','Birim · dosyada eksikse',units)
            f.text('thickness','Kalınlık · mm',item.thickness); self.material_field(f,item.material)
            f.text('grain_angle','Sac hadde ekseni · °', '' if item.grain_angle is None else item.grain_angle
                   ).setToolTip('En yönü 0°, boy yönü 90°. Boş bırakıldığında 0° kabul edilir.')
            f.text('stock','Stok adedi',item.stock); f.combo('pricing','Fiyat modeli',('TL/kg','TL/levha'),'TL/kg' if item.pricing == 'kg' else 'TL/levha')
            f.text('price_kg','TL/kg',item.price_kg); f.text('price_sheet','TL/levha',item.price_sheet)
            def change():
                if preset.currentIndex():
                    w,h = SIZES[preset.currentIndex()-1]; f.set_value('width',w); f.set_value('height',h)
            preset.currentIndexChanged.connect(change)
            def sync_shape():
                remnant = mode.currentText()==remnant_mode
                for key in ('outline','outline_unit'): f.show_field(key,remnant)
                for key in ('preset','width','height'): f.show_field(key,not remnant)
                browse_button.setVisible(remnant)
                if new and remnant and f.value('stock')==str(item.stock):
                    f.set_value('stock',1)
            mode.currentTextChanged.connect(sync_shape)
            sync_shape()
        def parse(f):
            remnant = f.value('shape')==remnant_mode
            path = f.value('outline').strip() if remnant else ''
            if remnant and not path and item.geometry is None:
                raise ValueError('Artık sacın DXF veya DWG konturunu seçin.')
            if path and Path(path).suffix.lower() not in ('.dxf','.dwg'):
                raise ValueError('Artık sac için bir DXF veya DWG dosyası seçin.')
            values = replace(item,name=f.value('name').strip() or 'Sac',
                           width=item.width if remnant else number(f.value('width'),'En',positive=True),
                           height=item.height if remnant else number(f.value('height'),'Boy',positive=True),
                           geometry=item.geometry if remnant else None,geometry_error=item.geometry_error if remnant else 0.,
                           grain_angle=grain_angle(f.value('grain_angle')),
                           thickness=number(f.value('thickness'),'Kalınlık',positive=True),
                           material=self.material_value(f),stock=integer(f.value('stock'),'Stok',minimum=0),
                           pricing='kg' if f.value('pricing') == 'TL/kg' else 'sheet',
                           price_kg=number(f.value('price_kg'),'TL/kg'),price_sheet=number(f.value('price_sheet'),'TL/levha'))
            return values,path,units[f.value('outline_unit')]
        dialog = Editor(self,'Sac ve fiyat tanımı',build,parse)
        try:
            if dialog.exec() == QDialog.Accepted:
                draft,path,unit = dialog.value
                if path:
                    def operation(sink,stop):
                        from ..dxf_import import read_stock_dxf, check_cancel
                        sheet = read_stock_dxf(path,draft,unit=unit,stop=stop)
                        check_cancel(stop)
                        sink.put(('nest_stock_outline',sheet))
                    self.jobs.start(self,operation)
                    self.set_status('Artık sac konturu okunuyor…')
                else: self.commit_sheet(draft)
        finally: dialog.deleteLater()

    def commit_sheet(self,sheet):
        self.cost_changed()
        previous = None
        for index,current in enumerate(self.project.sheets):
            if current.id==sheet.id:
                previous = current
                self.project.sheets[index] = sheet
                break
        else: self.project.sheets.append(sheet)
        self.refresh()
        self.persist_stock(sheet=sheet,previous=previous)

    def remove_sheet(self):
        if not self.can_start(): return
        row = self.selected(self.sheet_table)
        if row:
            self.project.sheets = [s for s in self.project.sheets if s.id != row['id']]; self.invalidate(); self.refresh()
            self.persist_stock(removed=row['id'])

    def part_double_clicked(self, index):
        if index.column() == 1 and (index.data(Qt.UserRole) or {}).get('kind') == 'part':
            return  # Native delegate edits the quantity in this cell.
        self.edit_part()

    def drawing_sheet(self):
        key = self.manual.key if self.manual.active else self.selected_sheet_key()
        stock = self.preview_target[1] if self.preview_target and self.preview_target[0]=='stock' else None
        sheet_id = key[0] if key else stock
        return next((item for item in self.project.sheets if item.id==sheet_id),next(iter(self.project.sheets),None))

    def workspace_changed(self):
        drawing = self.work_tabs.currentWidget() is self.drawing_page
        self.title_label.setText('Nesting · Çizim' if drawing else 'Nesting · Sac maliyeti')
        self.style_work_tabs()
        self.context.update_inspector()
        if drawing:
            self.drawing_page.prepare(self.project,self.drawing_sheet())
            self.drawing_page.view.setFocus(Qt.OtherFocusReason)
        else:
            self.adjust_result_visibility()

    def add_drawn_part(self, part):
        from ..manual_layout import layout
        from ..remnants import cut_key

        if self.jobs.busy:
            raise ValueError('Aktarmak için çalışan işlemin tamamlanmasını bekleyin.')
        if self.result and self.stock_library.has_cut(cut_key(self.result)):
            raise ValueError('Bu plan stoğa işlendi. Çizdiğiniz parçayı yeni bir plana ekleyin.')
        key = self.manual.key if self.manual.active else self.selected_sheet_key()
        part = self.project.ordered(part,part.quantity)
        project = replace(self.project,parts=[*self.project.parts,part])
        project.validate(require_work=False)
        result = layout(project,self.result.placements) if self.result is not None else None
        totals = calculate(project,result,complete=False) if result is not None else None
        self.project = project
        self.manual.past.clear(); self.manual.future.clear()
        self.manual.signature = project.fingerprint()
        self.manual.placing = None
        self.refresh()
        if result is not None:
            self.preferred_sheet = key
            self.show_result(result,totals)
        elif self.manual.active:
            self.render_sheet()
        self.work_tabs.setCurrentWidget(self.placement_page)
        self.select_canvas_part(part.id)
        self.set_status(f'{part.code} · çizimden yeni parça eklendi.')

    def set_part_quantity(self, part_id, value):
        if not self.can_start(): return False
        try:
            base = integer(value,'Adet')
            item = self.project.part(part_id)
            if base == item.ordered_from: return True
            updated = self.project.ordered(item,base)
            if sum(p.quantity for p in self.project.parts)-item.quantity+updated.quantity > 10000:
                raise ValueError('Bir projede en fazla 10000 parça örneği desteklenir.')
        except (ValueError, StopIteration) as error:
            self.set_status(str(error) or 'Parça artık listede yok.',True)
            return False
        self.project.parts[self.project.parts.index(item)] = updated
        self.invalidate(); self.refresh()
        total = '' if self.project.order.is_default else f' · toplam {updated.quantity} adet'
        self.set_status(f'{item.code}: {base} adet{total}. Güncel sonuç için Yerleştir düğmesine basın.')
        return True

    def edit_order(self, *args):
        """Sets and spares for the whole project; part Adet values stay the demand counts."""
        if not self.can_start(): return
        order = self.project.order
        def build(f):
            f.text('sets','Takım adedi',order.sets); f.text('spare_percent','Yedek · %',order.spare_percent)
            f.text('spare_fixed','Yedek · adet',order.spare_fixed)
            f.form.addRow(label('Toplam adet = adet × takım + % yedek (yukarı yuvarlanır) + yedek adet. '
                                'Parça listesindeki Adet değerleri değişmez; yerleşim toplam adetle yapılır.','muted'))
            if any(part.quantity_is_total for part in self.project.parts):
                f.form.addRow(label('DXF/DWG aktarımından toplam olarak alınan adetler korunur. '
                                    'Bu ayar montaj veya talep adedi olan parçalara uygulanır.','muted'))
            if self.preordered_import:
                f.form.addRow(label('Eski DXF/DWG listesinde takım/yedek bilgisi yok. '
                                    'Bu listedeki adetler zaten toplam olabilir.','warning'))
        def parse(f):
            value = OrderQuantity.parse(f.value('sets'),f.value('spare_percent'),f.value('spare_fixed'))
            trial = replace(self.project,parts=list(self.project.parts)); trial.apply_order(value)
            return trial
        dialog = Editor(self,'Takım ve yedek adedi',build,parse); dialog.resize(440,300)
        try:
            if dialog.exec() != QDialog.Accepted or dialog.value.order == order: return
            self.project.apply_order(dialog.value.order)
        finally: dialog.deleteLater()
        self.invalidate(); self.refresh()
        pieces = sum(p.quantity for p in self.project.parts)
        self.set_status(f'{self.project.order.describe()} · toplam {pieces} adet. Güncel sonuç için Yerleştir düğmesine basın.')

    def edit_part(self, *args):
        if not self.can_start(): return
        if len(self.part_table.selectionModel().selectedRows()) > 1:
            return self.set_status('Özelliklerini düzenlemek için tek parça seçin.')
        row = self.selected(self.part_table)
        if not row: return self.set_status('Düzenlemek için bir parça seçin.')
        if row.get('kind') == 'import':
            entry = next(e for e in self.imports if e['id'] == row['id'])
            return self.configure_import([entry['source']], defaults=entry['options'], retry_id=entry['id'], detail=entry['detail'])
        item = self.project.part(row['id']); bounds = item.polygon.bounds
        def build(f):
            f.text('code','Parça kodu',item.code); f.text('description','Açıklama',item.description)
            f.text('quantity','Adet',item.ordered_from); self.material_field(f,item.material)
            f.text('bend_count','Büküm sayısı · boşsa bilinmiyor','' if item.bend_count is None else item.bend_count)
            if not self.project.order.is_default:
                f.form.addRow(label(f'Toplam: {item.quantity} adet ({self.project.order.describe()}).','muted'))
            f.text('thickness','Kalınlık · mm',item.thickness)
            f.check('grain_locked','Açı boşsa haddeyi X yönünde kilitle',item.grain_locked)
            f.text('grain_angle','Parça hadde ekseni · °', '' if item.grain_angle is None else item.grain_angle
                   ).setToolTip('DXF X ekseninden ölçülür. Açı girildiğinde parça ve sac eksenleri hizalanır.')
            f.combo('rotation_mode','Parçanın dönüşü',ROTATIONS.values(),ROTATIONS[item.rotation_mode])
            f.check('allow_mirror','Aynalamaya izin ver',item.allow_mirror).setToolTip(
                'Yönü ve kesim yüzü uygunsa açın. Parça konturu ile markalama izleri birlikte yansıtılır.')
            f.text('priority','Yerleşim önceliği · 0–9',item.priority).setToolTip(
                'Stok tüm parçaları karşılamazsa büyük sayı önce değerlendirilir. 0 normal önceliktir.')
            f.form.addRow(label(f'Net ağırlık {fmt(mass(item.area,item.thickness,self.project.material(item.material).density))} kg/adet\n'
                                f'Net alan {fmt(item.area)} mm² · X {fmt(bounds[2]-bounds[0])} × Y {fmt(bounds[3]-bounds[1])} mm\n'
                                f'Dış çevre {fmt(sum(p.exterior.length for p in polygons(item.polygon)))} mm\n'
                                f'Delik çevresi {fmt(sum(r.length for p in polygons(item.polygon) for r in p.interiors))} mm\n'
                                f'Kaynak: {Path(item.source).name}\n'+ '\n'.join(item.notes), 'muted'))
        def parse(f):
            code = f.value('code').strip()
            if not code: raise ValueError('Parça kodu boş olamaz.')
            bends = f.value('bend_count').strip()
            turn = next(key for key,title in ROTATIONS.items() if title == f.value('rotation_mode'))
            return self.project.ordered(replace(item,code=code,description=f.value('description'),
                           bend_count=integer(bends,'Büküm sayısı',minimum=0) if bends else None,
                           priority=integer(f.value('priority'),'Yerleşim önceliği',minimum=0,maximum=9),
                           allow_mirror=f.value('allow_mirror'),rotation_mode=turn,
                           grain_angle=grain_angle(f.value('grain_angle')),
                           material=self.material_value(f),thickness=number(f.value('thickness'),'Kalınlık',positive=True),grain_locked=f.value('grain_locked')),
                           f.value('quantity'))
        dialog = Editor(self,'Parça özellikleri',build,parse)
        try:
            if dialog.exec() == QDialog.Accepted:
                self.project.parts[self.project.parts.index(item)] = dialog.value; self.invalidate(); self.refresh()
        finally: dialog.deleteLater()

    def edit_marking(self, *args):
        if not self.can_start():
            return
        from modules.nesting.marking import part_mark, validate_settings

        selected = self.selected_part_ids()
        parts = [part for part in self.project.parts if part.id in selected]
        if not parts:
            return self.set_status('Markalama için en az bir parça seçin.')
        existing = next((part.marking for part in parts if part.marking is not None),None)
        defaults = existing or Marking()

        def settings(form):
            if not form.value('enabled'):
                return None
            x,y = form.value('x').strip(),form.value('y').strip()
            record = Marking(text=form.value('text').strip(),
                             height=number(form.value('height'),'Harf yüksekliği',positive=True),
                             clearance=number(form.value('clearance'),'Kontur payı'),
                             angle=number(form.value('angle'),'Dönüş',minimum=-360),
                             x=number(x,'X') if x else None, y=number(y,'Y') if y else None)
            validate_settings(record)
            return record

        def build(form):
            subject = parts[0].code if len(parts)==1 else f'{len(parts)} seçili parçaya aynı şablonu uygula'
            form.form.addRow(label(subject,'section'))
            form.check('enabled','Üretim yazısı ekle',existing is not None)
            form.text('text','Metin',defaults.text)
            form.form.addRow(label('{parca} parça kodu · {sira} örnek sırası · {adet} toplam adet · {proje} proje adı','muted'))
            form.text('height','Harf yüksekliği · mm',defaults.height)
            form.text('clearance','Kontur payı · mm',defaults.clearance)
            form.text('angle','Parçaya göre dönüş · °',defaults.angle)
            form.text('x','Merkez X · mm',defaults.x if defaults.x is not None else '')
            form.text('y','Merkez Y · mm',defaults.y if defaults.y is not None else '')
            form.form.addRow(label('X ve Y boşken konum otomatik seçilir. Manuel merkez, parçanın sınırlayıcı kutusunun sol altından ölçülür.','muted'))
            preview = NestingCanvas(); preview.theme = self.context.appearance
            preview.setMinimumHeight(170); preview.setAccessibleName('Markalama önizlemesi')
            preview_status = label('','muted')
            form.form.addRow(preview); form.form.addRow(preview_status)

            def update_preview(*_):
                enabled = form.value('enabled')
                for key in ('text','height','clearance','angle','x','y'):
                    form.fields[key].setEnabled(enabled)
                draft = replace(parts[0],marking=None)
                try:
                    draft.marking = settings(form)
                    mark = part_mark(self.project,draft,1)
                except ValueError as error:
                    draft.marking = None
                    preview_status.setText(str(error))
                else:
                    preview_status.setText(mark.text if mark else '')
                preview.render_part(replace(self.project,parts=[draft]),draft)

            form.changed.connect(update_preview)
            update_preview()

        def parse(form):
            record = settings(form)
            for part in parts:
                draft = replace(part,marking=record)
                # Validate both the first and last serial before storing the draft.
                for instance in {1,part.quantity}:
                    part_mark(self.project,draft,instance)
            return record

        dialog = Editor(self,'Üretim markalaması',build,parse)
        try:
            if dialog.exec() != QDialog.Accepted:
                return
            previous = self.project.fingerprint()
            self.project.parts = [replace(part,marking=dialog.value) if part.id in selected else part
                                  for part in self.project.parts]
            if self.result is not None:
                if self.result.digest == previous:
                    self.result = replace(self.result,digest=self.project.fingerprint())
                else:
                    self.invalidate()
            self.refresh(); self.render_sheet()
            self.set_status(f'{len(parts)} parça için markalama yazısı '+('güncellendi.' if dialog.value else 'kaldırıldı.'))
        finally:
            dialog.deleteLater()

    def remove_part(self):
        if not self.can_start(): return
        rows = [index.data(Qt.UserRole) for index in self.part_table.selectionModel().selectedRows()]
        if not rows: return
        self.part_table.clearSelection()
        part_ids = {row['id'] for row in rows if row.get('kind') == 'part'}
        import_ids = {row['id'] for row in rows if row.get('kind') == 'import'}
        self.project.parts = [p for p in self.project.parts if p.id not in part_ids]
        self.imports = [e for e in self.imports if e['id'] not in import_ids]
        # Once all geometry from a successful source is removed, it can be
        # selected again. Keep partially removed sources deduplicated.
        remaining_sources = {p.source for p in self.project.parts}
        self.imports = [e for e in self.imports if e['status']!='success'
                        or str(Path(e['source']).resolve()) in remaining_sources]
        self.invalidate(); self.refresh()
        self.set_status(f'{len(rows)} satır listeden kaldırıldı.')

    def import_dialog(self):
        if not self.can_start(): return
        files,_ = QFileDialog.getOpenFileNames(self,'DXF/DWG dosyalarını yükle','','DXF/DWG (*.dxf *.DXF *.dwg *.DWG)')
        if not files: return
        self.configure_import(files)

    def import_folder_dialog(self):
        if not self.can_start():return
        folder=QFileDialog.getExistingDirectory(self,'DXF/DWG klasörü seç · alt klasörler dahil')
        if folder:self.import_folder(folder)

    def import_folder(self, folder, *, recursive=True, prefer_dxf=True):
        if not self.can_start():return
        self.folder_import_pending=None;self.folder_import_cancelled=False
        def operation(sink,stop):
            from ..folder_import import discover_sources
            try:
                files,paired=discover_sources(folder,recursive=recursive,prefer_dxf=prefer_dxf,stop=stop)
                if not stop.is_set():sink.put(('nest_folder_sources',(files,paired)))
            except InterruptedError:sink.put(('nest_message','Klasör taraması durduruldu.'))
        self.jobs.start(self,operation)
        self.set_status('Klasör ve alt klasörlerdeki DXF/DWG dosyaları taranıyor…')

    def cancel_folder_import(self):
        self.folder_import_cancelled=True;self.folder_import_pending=None

    def resume_folder_import(self):
        if self.folder_import_pending is None:return
        QTimer.singleShot(0,self.configure_folder_import)

    def configure_folder_import(self):
        pending,self.folder_import_pending=self.folder_import_pending,None
        if pending is None or self.folder_import_cancelled or self.context.closing:return
        files,paired=pending
        if not files:return self.set_status('Klasörde DXF/DWG dosyası bulunamadı.')
        detail=(f'{len(files)} dosya bulundu. Alt klasörler dahildir. '
                + (f'{len(paired)} aynı adlı DWG yerine DXF tercih edildi; adetler iki kez eklenmez.' if paired else ''))
        self.configure_import(files,detail=detail)

    def configure_import(self, files, *, defaults=None, retry_id=None, detail=''):
        if not self.can_start(): return
        from ..import_plan import normalize_options
        from ..import_ui import ImportDialog
        defaults = normalize_options({'material':self.project.materials[0].id,**(defaults or {})})
        entry = next((e for e in self.imports if e['id']==retry_id),None)
        def build(f, values):
            self.material_field(f,values['material'])
            f.text('thickness','Varsayılan kalınlık · mm',values['thickness'])
            f.text('quantity','Varsayılan adet · her parça',values['quantity'])
            f.combo('unit',"DXF'de birim yazmıyorsa",('Birim seçilmedi','mm','cm','inch'),values['unit'] or 'Birim seçilmedi')
            f.text('tolerance','Eğri kiriş toleransı · mm',values['tolerance'])
            f.text('join_tolerance','Uç birleştirme toleransı · mm',values['join_tolerance'])
            f.text('excluded_layers','Dışlanacak katmanlar · ; ile ayırın',';'.join(values['excluded_layers']))
            f.text('marking_layers','Markalama katmanları · ; ile ayırın',';'.join(values['marking_layers']))
            f.check('drawing_layout','Çerçeveli toplu çizim · her parçanın adedini çizimden oku',values['drawing_layout'])
            f.check('grouped','Her dosyadaki bağımsız konturları tek grup olarak tut',values['grouped'])
            f.check('bend_marking','Büküm çizgilerini markalama olarak işle',values['bend_marking']).setToolTip(
                'BEND / BÜKÜM adlı katmanlar kesim konturuna hiç alınmaz. İşaretliyse markalama izi olarak eklenir.')
        def parse(f):
            return normalize_options(dict(material=self.material_value(f),thickness=f.value('thickness'),
                        quantity=f.value('quantity'),unit=None if f.value('unit') == 'Birim seçilmedi' else f.value('unit'),
                        tolerance=f.value('tolerance'),join_tolerance=f.value('join_tolerance'),
                        excluded_layers=[s.strip() for s in f.value('excluded_layers').split(';') if s.strip()],
                        marking_layers=[s.strip() for s in f.value('marking_layers').split(';') if s.strip()],
                        grouped=f.value('grouped'),drawing_layout=f.value('drawing_layout'),bend_marking=f.value('bend_marking')))
        retained = {k:defaults[k] for k in ('thickness','quantity')} if entry else None
        listed = {}
        prepared = None
        if entry is None:
            from ..transfer_import import prepare_listed_import
            from gui_qt.material_map import load as material_map
            prepared = prepare_listed_import(files, self.project, material_map(self.settings))
            listed, notes = prepared.values, prepared.warnings
            if listed:
                notes.insert(0, f'{len(listed)} dosyanın kalınlık, adet ve malzemesi aktarım listesinden (GOKWORKS-aktarim.json) alındı.')
            detail = ' '.join(filter(None, (detail, *notes)))
        dialog = ImportDialog(self,files,defaults,build,parse,retained=retained,
                              review=entry.get('contour_review') if entry else None,detail=detail,listed=listed)
        try:
            if dialog.exec() == QDialog.Accepted:
                transfer_order = None
                if prepared is not None:
                    self.pending_bends = {**getattr(self,'pending_bends',{}), **prepared.bends}
                    if any(note.startswith('Eski aktarım listesinde') for note in prepared.warnings):
                        self.preordered_import = True
                    for plan in dialog.value:
                        if plan['source'] not in listed or plan['options']['drawing_layout']:
                            continue
                        transfer_order = prepared.order
                        plan['quantity_is_total'] = plan['source'] in prepared.fixed_totals
                self.import_files(files,retry_id=retry_id,per_file=dialog.value,transfer_order=transfer_order)
        finally: dialog.deleteLater()

    def import_files(self, files, *, retry_id=None, per_file=None, transfer_order=None, **options):
        if not self.can_start(): return
        from ..import_plan import normalize_options
        files = list(files)
        if not files: return
        if retry_id and len(files)!=1:
            return self.set_status('Yeniden okuma için tek kaynak dosya seçin.',True)
        source_keys = {}
        def source_key(path):
            path = str(path)
            if path not in source_keys: source_keys[path] = str(Path(path).resolve()).lower()
            return source_keys[path]
        plans = {source_key(p['source']):p for p in per_file or []}
        by_source = {source_key(e['source']):e for e in self.imports}
        by_id = {e['id']:e for e in self.imports}
        parts_by_source = {}
        for part in self.project.parts:
            if part.source: parts_by_source.setdefault(source_key(part.source),[]).append(part)
        entries = []; skipped = 0; seen = set()
        try:
            for path in dict.fromkeys(map(str,files)):
                key = source_key(path)
                if key in seen: continue
                seen.add(key)
                entry = by_id.get(retry_id) if retry_id else by_source.get(key)
                if retry_id and entry is None: raise ValueError('Yeniden okunacak DXF kaydı bulunamadı.')
                if not retry_id and ((entry and entry['status']=='success') or (entry is None and key in parts_by_source)):
                    skipped += 1; continue
                plan = plans.get(source_key(path),{})
                file_options = normalize_options({**(entry['options'] if entry else {}),**options,**plan.get('options',{})})
                draft = deepcopy(entry) if entry else dict(id=uid(),source=str(path))
                draft.update(source=str(path),status='pending',detail='Okuma sırasında.',options=file_options)
                for metadata_key in ('part_code','contour_approval','quantity_is_total'):
                    if metadata_key in plan: draft[metadata_key] = deepcopy(plan[metadata_key])
                # Preserve successful geometry until replacement has passed all checks.
                if entry:
                    draft['part_ids'] = [p.id for p in parts_by_source.get(key,[])]
                entries.append(draft)
        except (ValueError,TypeError) as error: return self.set_status(error,True)
        # No live project mutation until every selection option has validated.
        if not entries:
            return self.set_status(f'{skipped} dosya zaten yüklü; tekrar eklenmedi.')
        if transfer_order is not None and transfer_order != self.project.order:
            try:
                self.project.apply_order(transfer_order)
            except ValueError as error:
                return self.set_status(error,True)
        order = self.project.order
        quantities = {p.id: p.quantity for p in self.project.parts}
        for draft in entries:
            draft['replace_quantity'] = sum(quantities.get(key, 0) for key in draft.get('part_ids', []))
        self.search.clear(); self.invalidate(); self.parts_toggle.setChecked(True)
        for draft in entries:
            entry = next((e for e in self.imports if e['id']==draft['id']),None)
            saved = {k:v for k,v in deepcopy(draft).items() if k!='replace_quantity'}
            if entry is not None: entry.update(saved)
            else: self.imports.append(saved)
        existing_quantity = sum(quantities.values())
        self.refresh()
        def operation(sink,stop):
            from modules.nesting.batch_import import import_batch
            import_batch(entries,{},sink,stop,existing_quantity=existing_quantity,order=order)
        self.jobs.start(self,operation)
        self.set_status(f'{len(entries)} DXF/DWG dosyası sıraya eklendi; konturlar okunuyor…'
                        +(f' {skipped} dosya zaten yüklü; tekrar eklenmedi.' if skipped else ''))

    def missing_stock(self):
        return sorted({(part.material,part.thickness) for part in self.project.parts
                       if not any(s.material == part.material and abs(s.thickness-part.thickness) <= 1e-7 and s.stock > 0
                                  for s in self.project.sheets)})

    def merge_alias_materials(self):
        from ..materials import alias_groups, merge_aliases

        groups = alias_groups(self.project)
        if not groups:
            return
        replacements = {material.id: group[0].id for group in groups for material in group[1:]}
        merges = '\n'.join(', '.join(repr(m.name) for m in group)
                           + f' → {group[0].name} · Yoğunluk {group[0].density:g} kg/m³' for group in groups)
        message = ('Bu malzemeler aynı görünüyor, birleştirilsin mi?\n\n'
                   f'{merges}\n\n'
                   'Aynı kalınlıkta birden fazla fiyat varsa korunan malzemenin satırı, '
                   'o yoksa listedeki ilk satır kullanılır. Birleştirmeyi Düzenle menüsünden geri alabilirsiniz.')
        if QMessageBox.question(self, 'Eş adlı malzemeler', message,
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return

        previous_project, previous_imports = self.project, deepcopy(self.imports)
        project, imports = merge_aliases(previous_project, self.imports, replacements)
        self.material_merge_undo = (project, project.fingerprint(), deepcopy(imports),
                                    previous_project, previous_imports)
        self.project, self.imports = project, imports
        self.invalidate()
        self.refresh()
        self.update_price_table_button()

    def undo_material_merge(self):
        if not self.can_start() or self.material_merge_undo is None:
            return
        project, fingerprint, imports, previous_project, previous_imports = self.material_merge_undo
        self.material_merge_undo = None
        if self.project is not project or self.project.fingerprint() != fingerprint or self.imports != imports:
            self.update_buttons()
            return self.set_status('Birleştirmeden sonra proje değişti. Sonraki düzenlemeler korunuyor.', True)
        self.project, self.imports = previous_project, previous_imports
        self.invalidate()
        self.refresh()
        self.update_price_table_button()
        self.set_status('Malzeme birleştirmesi geri alındı.')

    def start_nest(self):
        if not self.can_start(): return
        if hasattr(self,'inspector') and not self.inspector.apply_sheet(): return
        problems = [e for e in self.imports if e['status'] != 'success']
        if problems:
            self.parts_toggle.setChecked(True)
            return self.set_status(f'{len(problems)} dosya henüz hazır değil. Listede Okunamadı/Durduruldu/Kontrol gerekli yazan dosyaya çift tıklayıp yeniden okuyun veya Kaldır ile çıkarın.',True)
        try: self.read_parameters(); self.project.validate()
        except ValueError as error:
            self.set_status(error,True); return self.show_settings(error=str(error))
        self.merge_alias_materials()
        missing = self.missing_stock()
        if missing:
            error = 'Sac tanımı / stok eksik: '+', '.join(f'{self.project.material(material).name} · {thickness:g} mm' for material,thickness in missing)
            error += '. Sac ekle ile uygun kalınlıkta sac tanımlayın veya stok adedini artırın.'
            self.set_status(error,True); return self.show_settings(error=error)
        self.invalidate(); self.preferred_sheet = None; snapshot = deepcopy(self.project)
        job = object()
        self.search_job = job
        def operation(sink,stop):
            from modules.nesting.solver import nest
            measure = preview_areas(snapshot)
            next_preview = 0.

            def preview(plan):
                nonlocal next_preview
                now = time.monotonic()
                if now < next_preview:
                    return
                next_preview = now+.35
                sink.put(('nest_preview',(job,plan,*measure(plan))))

            result = nest(snapshot,stop=stop,on_best=preview,
                          progress=lambda percent,text:sink.put(('nest_progress',(percent,100,text))))
            totals = calculate(snapshot,result,complete=False)
            sink.put(('nest_result',(result,totals)))
        self.jobs.start(self,operation); self.set_status('Parçalar plakalara yerleştiriliyor…')

    def show_search_preview(self, job, plan, keys, efficiency, waste):
        if job is not self.search_job or not self.busy or self.result is not None:
            return
        self.search_preview = plan
        if keys != [self.sheet_tabs.tabData(i) for i in range(self.sheet_tabs.count())]:
            self.populate_sheet_tabs(keys,self.selected_sheet_key())
        text = (f'{len(plan.placements)}/{len(plan.placements)+len(plan.unplaced)} parça · '
                f'{len(keys)} levha · Verim %{fmt(efficiency,1)} · Fire {format_waste_area(waste)}')
        self.summary.setText(text); self.summary.setToolTip(text)
        self.render_sheet(); self.update_buttons(); self.adjust_result_visibility()

    def show_result(self,result,totals=None):
        preferred = self.preferred_sheet or (self.selected_sheet_key() if self.search_preview is not None else None)
        self.search_job = None; self.search_preview = None
        self.result = result
        if result is None: return self.invalidate()
        self.preview_target = None
        totals = totals or calculate(self.project,result,complete=False)
        self.totals = totals
        self.sheet_totals = totals['sheets']
        self.result_sheet_model.replace(totals['sheets'])
        summaries = {row['id']:row for row in totals['part_summary']}
        self.result_part_model.replace([summaries.get(part.id,dict(id=part.id,code=part.code,quantity=0,
            requested=part.quantity,material=self.project.material(part.material).name,
            total_weight=0,sheets='Yerleşmedi',status='error')) for part in self.project.parts])
        self.result_tabs.setVisible(self.results_action.isChecked())
        self.populate_sheet_tabs([(s['id'],s['number']) for s in totals['sheets']],preferred)
        self.preferred_sheet = None
        self.update_result_text()
        self.refresh_sheet_tree(); self.render_sheet(); self.update_buttons(); self.update_technical_status()
        self.adjust_result_visibility()
        if hasattr(self,'inspector'): self.inspector.refresh_part()
        if result.unplaced:
            if self.manual.active:
                return self.set_status(f'{len(result.unplaced)} kopya yerleştirilmeyi bekliyor.')
            missing = [self.project.part(key) for key in set(result.unplaced)]
            codes = sorted({part.code for part in missing})
            reason = ('İşlem durduruldu; yeniden yerleşim başlatabilirsiniz.' if result.stopped else
                      'Otomatik hesaplama sınırına ulaşıldı; bulunan en iyi doğrulanmış sonuç gösteriliyor. Sacı/stoku ve yerleşim koşullarını kontrol edin.' if result.timed_out else
                      'Sac ölçüsü/stoku, dönüş açıları ve yerleşim paylarını kontrol edin.')
            conflicts = []
            for part in missing:
                matches = [sheet for sheet in self.project.sheets if sheet.stock > 0
                           and sheet.material == part.material and abs(sheet.thickness-part.thickness) <= 1e-7]
                if matches and all(allowed_angles(part,self.project.options,sheet) == []
                                   and allowed_angles(part,self.project.options,sheet,mirrored=True) == []
                                   for sheet in matches):
                    conflicts.append(part.code)
            if conflicts:
                reason += ' Dönüş ve hadde ayarları uygun bir yön bırakmıyor (' + ', '.join(sorted(conflicts)) + ').'
            self.set_status(f'{len(result.unplaced)} parça yerleşmedi: '+', '.join(codes)+'. '+reason+' Üretim çıktısı kapalı.',True)
        elif self.manual.active:
            self.set_status(f'Elle yerleşim doğrulandı · {totals["part_count"]} parça · {totals["sheet_count"]} levha')
        elif result.stopped:
            self.set_status(f'Arama durduruldu · En iyi doğrulanmış plan · {totals["part_count"]} parça · {totals["sheet_count"]} levha')
        else: self.set_status(f'Yerleşim doğrulandı · {totals["part_count"]} parça · {totals["sheet_count"]} levha · {result.elapsed:.1f} sn')

    def update_result_text(self):
        if self.result is None or self.totals is None: return
        totals = self.totals; compact = self.preview_scroll.width() < 560
        unplaced = f" · {len(self.result.unplaced)} parça yerleşmedi" if self.result.unplaced else ''
        area = format_waste_area(totals['waste_area'])
        waste = f"Fire {area} · {fmt(totals['waste_weight'])} kg"
        full = (f"{totals['sheet_count']} levha · Verim %{fmt(totals['efficiency'],1)} · {waste} · "
                f"{totals['part_count']} parça{unplaced}")
        self.summary.setToolTip(full+'\n'
            f"Brüt {fmt(totals['gross_weight'])} kg · Net {fmt(totals['net_weight'])} kg · Fire {fmt(totals['waste_weight'])} kg\n"
            f"Brüt {fmt(totals['gross_area']/1_000_000,3)} m² · Net {fmt(totals['net_area']/1_000_000,3)} m²")
        self.summary.setText((f"{totals['sheet_count']} levha · %{fmt(totals['efficiency'],1)} · "
                              f"Fire {area} · {totals['part_count']} parça{unplaced}") if compact else full)
        unpriced = any(s['price'] == 0 for s in totals['sheets'])
        prefix = 'Kısmi hesap' if self.result.unplaced else 'Toplam'
        self.cost_summary.setText(f"{prefix} {fmt(totals['total'],2)} TL"
                                  + (f" · Malzeme {fmt(totals['material_cost'],2)} TL" if not compact else '')
                                  + (' · Sac fiyatı eksik' if unpriced else ''))
        breakdown = f"{prefix} {fmt(totals['total'],2)} TL\nMalzeme {fmt(totals['material_cost'],2)} TL"
        if unpriced: breakdown += '\nSac fiyatı eksik'
        self.cost_summary.setAccessibleDescription(breakdown)
        self.cost_summary.setToolTip(breakdown+'\n\nGirilen sac, kesim, hazırlık, sabit gider, kâr ve KDV toplamı. '
                                     'Sıfır bırakılan fiyat ve giderler hesaba eklenmez.')

    def render_sheet(self):
        if hasattr(self,'manual') and self.manual.active:
            self.manual.render()
            return
        target = self.preview_target
        if self.search_preview is not None:
            self.canvas.render(self.project,self.search_preview,self.selected_sheet_key(),keep_view=True)
            self.current_note.setText(f'Arama sürüyor · En iyi doğrulanmış plan · {self.sheet_tabs.currentIndex()+1}/{self.sheet_tabs.count()} levha')
        elif target and target[0]=='part' and any(p.id==target[1] for p in self.project.parts):
            part = self.project.part(target[1]); self.canvas.render_part(self.project,part)
            x0,y0,x1,y1 = part.polygon.bounds
            self.current_note.setText(f'Parça önizlemesi · {part.code} · {x1-x0:g} × {y1-y0:g} mm · Yerleşim sonucu değildir.')
        elif self.result is None or (target and target[0]=='stock'):
            sheet_id = target[1] if target and target[0]=='stock' else None
            sheet = next((s for s in self.project.sheets if s.id==sheet_id),next(iter(self.project.sheets),None))
            if sheet:
                try: preview_margin=number(self.form.value('margin'),'Kenar payı')
                except ValueError: preview_margin=None
                self.canvas.render_stock(self.project,sheet,margin=preview_margin)
                self.current_note.setText(f'Stok önizlemesi · {sheet.width:g} × {sheet.height:g} × {sheet.thickness:g} mm · {self.project.material(sheet.material).name}')
            else: self.canvas.empty()
        else:
            self.canvas.render(self.project,self.result,self.selected_sheet_key())
        self.canvas.set_selected_parts(self.selected_part_ids())
        index = self.sheet_tabs.currentIndex(); count = self.sheet_tabs.count()
        if self.result is not None and not target and 0 <= index < len(self.sheet_totals):
            s = self.sheet_totals[index]
            quantity = sum((p.sheet_id,p.sheet_number) == (s['id'],s['number']) for p in self.result.placements)
            self.current_note.setText(f"{index+1}/{count} plaka · {s['width']:g} × {s['height']:g} mm · {s['material']} · t={s['thickness']:g} mm · {quantity} parça · Verim %{fmt(s['efficiency'],1)}")
            item = self.sheet_tree_model.by_key.get((s['id'],s['number']))
            if item:
                with QSignalBlocker(self.sheet_tree.selectionModel()): self.sheet_tree.setCurrentIndex(item.index())
        self.current_note.setToolTip(self.current_note.text()+'\nTekerlek: yakınlaştır · Sürükle: kaydır · Parçaya tıkla: listede seç')
        self.update_technical_status()

    def theme_changed(self):
        self.style_sheet_tabs()
        apply_design(self,self.context.appearance)
        self.style_work_tabs()
        self.drawing_page.theme_changed(self.context.appearance)
        for menu in self.command_menus.values():
            for action in menu.actions():
                name = action.property('nestingIcon')
                if name: action.setIcon(icon(name,COLORS[self.context.appearance]['muted']))
        self.canvas.theme = self.context.appearance; self.render_sheet()
        self.part_table.viewport().update()

    def style_work_tabs(self):
        colors = COLORS[self.context.appearance]
        for index,name in enumerate(('nesting','sketch')):
            color = 'accent' if index==self.work_tabs.currentIndex() else 'muted'
            self.work_tabs.setTabIcon(index,icon(name,colors[color]))

    def style_sheet_tabs(self):
        set_style_sheet(self.sheet_tabs, plate_tabs_style(self.context.appearance))

    def verify(self):
        if not self.can_start() or self.result is None: return
        project,result = deepcopy(self.project),deepcopy(self.result)
        def operation(sink,stop):
            from modules.nesting.validation import validate_result
            validate_result(project,result,stop=stop); sink.put(('nest_message','Yerleşim doğrulandı: adetler, malzeme/kalınlık, stok, kenar payı ve kontur aralıkları uygun.'))
        self.jobs.start(self,operation)

    def show_calculations(self):
        if self.result is None or self.totals is None: return
        try:
            from modules.nesting.report import summary_rows
            text = '\n'.join(f'{k}: {v}' for k,v in summary_rows(self.project,self.result,self.totals))
            show_details(self,'Nesting · Hesap ve maliyet ayrıntıları',text)
        except ValueError as error: self.set_status(error,True)

    def can_export(self):
        if not self.can_start() or self.result is None: return False
        if self.result.unplaced:
            self.set_status('Çıktı almak için tüm parçalar yerleşmeli. Sac stokunu/ölçüsünü ve yerleşim koşullarını kontrol edin.',True)
            return False
        return True

    def export_report(self,kind):
        if not self.can_export(): return
        suffix = '.xlsx' if kind == 'excel' else '.pdf'
        name = 'Levha Üretim Föyleri' if kind == 'plate_pdf' else 'Nesting'
        path,_ = QFileDialog.getSaveFileName(self,'Nesting raporu',name+suffix,'Rapor (*'+suffix+')')
        if not path: return
        project,result = deepcopy(self.project),deepcopy(self.result)
        def operation(sink,stop):
            from modules.nesting.report import export_excel,export_pdf
            if kind == 'excel':
                export_excel(project,result,path,overwrite=True,stop=stop)
            else:
                export_pdf(project,result,path,overwrite=True,stop=stop,production_only=kind=='plate_pdf',
                           progress=lambda done,total,info:sink.put(('nest_progress',(done,total,info))))
            sink.put(('nest_message','Rapor kaydedildi: '+str(path)))
        self.jobs.start(self,operation)

    def export_labels(self, *, qr=False):
        if not self.can_export():
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Parça etiketlerini kaydet',
                                              'Parça etiketleri.pdf', 'PDF (*.pdf)')
        if not path:
            return
        project, result = deepcopy(self.project), deepcopy(self.result)

        def operation(sink, stop):
            from modules.nesting.labels_pdf import export_labels_pdf
            export_labels_pdf(project, result, path, qr=qr, overwrite=True, stop=stop)
            sink.put(('nest_message', f'Parça etiketleri kaydedildi: {path}'))

        self.jobs.start(self, operation)

    def export_cut_advice(self):
        if not self.can_export():
            return
        from modules.nesting.cut_advice import DEFAULT_TABS, MAX_TABS

        count, accepted = QInputDialog.getInt(self, 'DXF kesim önerileri',
                                             'Dış kontur başına mikro bağlantı adedi',
                                             DEFAULT_TABS, 1, MAX_TABS)
        if accepted:
            self.export_dxf(advice_tabs=count)

    def export_dxf(self, *, labels=False, advice_tabs=0):
        if not self.can_export(): return
        folder = QFileDialog.getExistingDirectory(self,'DXF çıktısının kaydedileceği ana klasör')
        if not folder: return
        target = Path(folder)/('GOKWORKS-Nesting-'+uid()[:8]); project,result = deepcopy(self.project),deepcopy(self.result)
        def operation(sink,stop):
            from modules.nesting.dxf_export import export_dxf
            paths = export_dxf(project, result, target, stop=stop, labels=labels, advice_tabs=advice_tabs)
            report = ' · Etiket durumları ETIKETLER.csv dosyasında.' if labels else ''
            sink.put(('nest_message', f'{len(paths)} levha DXF olarak kaydedildi: {target}{report}'))
        self.jobs.start(self,operation)

    def export_toolpath(self):
        if not self.can_export():
            return
        from ..core.toolpath import CutSettings
        from ..cut_advice import MAX_TABS

        if self.project.options.kerf<=0:
            return self.set_status('Telafili çıktı için yerleşim ayarlarında pozitif kerf girip yeniden yerleştirin.',True)
        modes = {'Kapalı':'off','Çizgi':'line','Yay':'arc'}

        def build(form):
            form.form.addRow(label(f'Yerleşimde kullanılan kerf · {fmt(self.project.options.kerf)} mm','muted'))
            form.combo('lead_in','Giriş',modes)
            form.combo('lead_out','Çıkış',modes)
            form.text('lead_size','Çizgi boyu / yay yarıçapı · mm',2)
            form.text('tabs','Dış kontur başına mikro bağlantı',0)
            form.text('tab_width','Kalan bağlantı genişliği · mm',1)
            form.check('common_line','Uygun ortak hatları tek geçişte kes')
            shift = form.text('common_shift','Ortak hat taraf başına kayma sınırı · mm',.01)
            shift.setToolTip('0 girilirse yalnız tam çakışan telafili yollar birleştirilir.')
            form.text('heat_distance','Yakın kesimleri ayırma mesafesi · mm',35)
            field = form.text('rapid_speed','Boş hareket hızı · m/dk','')
            field.setToolTip('Hız girilmezse boş hareket mesafesi hesaplanır, süre alanı boş kalır.')

        def parse(form):
            speed = form.value('rapid_speed').strip()
            return CutSettings(lead_in=modes[form.value('lead_in')],lead_out=modes[form.value('lead_out')],
                               lead_size=number(form.value('lead_size'),'Giriş/çıkış boyu',positive=True),
                               tabs=integer(form.value('tabs'),'Mikro bağlantı adedi',minimum=0,maximum=MAX_TABS),
                               tab_width=number(form.value('tab_width'),'Bağlantı genişliği',positive=True),
                               common_line=form.value('common_line'),
                               common_shift=number(form.value('common_shift'),'Ortak hat kayma sınırı'),
                               heat_distance=number(form.value('heat_distance'),'Ayırma mesafesi'),
                               rapid_speed=number(speed,'Boş hareket hızı',positive=True) if speed else None)

        dialog = Editor(self,'Kerf telafili takım yolu',build,parse)
        try:
            if dialog.exec()!=QDialog.Accepted:
                return
            settings = dialog.value
        finally:
            dialog.deleteLater()
        folder = QFileDialog.getExistingDirectory(self,'Takım yolu çıktısının kaydedileceği ana klasör')
        if not folder:
            return
        target = Path(folder)/('GOKWORKS-Takim-Yolu-'+uid()[:8])
        project,result = deepcopy(self.project),deepcopy(self.result)

        def operation(sink,stop):
            from ..cam_export import export_cam
            paths,record = export_cam(project,result,target,settings,stop=stop,with_record=True,
                                      progress=lambda done,total,info:sink.put(('nest_progress',(done,total,info))))
            sink.put(('nest_cam_record',(result,record)))
            sink.put(('nest_message',f'{len(paths)} levhanın telafili DXF’i ve kesim hesabı kaydedildi: {target}'))

        self.jobs.start(self,operation)
        self.set_status('Takım yolu hazırlanıyor…')

    def prepare_cut_stock(self):
        if not self.can_start() or self.result is None: return
        if self.result.unplaced:
            return self.set_status('Kesimi stoğa işlemek için tüm parçalar yerleşmeli.',True)
        from ..remnants import cut_key, recover_stock
        try:
            if self.stock_library.has_cut(cut_key(self.result),refresh=True):
                self.update_buttons()
                return self.set_status('Bu yerleşim stoğa işlendi.')
        except (ValueError,OSError) as error:
            return self.set_status(error,True)
        def build(form):
            form.text('minimum_area','Asgari artık alanı · mm²',5000)
            form.text('minimum_width','Asgari kullanılabilir açıklık · mm',40)
            form.text('extra_clearance','Ek kesim rezervi · mm',1)
        def parse(form):
            return {key:number(form.value(key),title) for key,title in (
                ('minimum_area','Asgari artık alanı'),('minimum_width','Asgari kullanılabilir açıklık'),
                ('extra_clearance','Ek kesim rezervi'))}
        dialog = Editor(self,'Artık sacları hesapla',build,parse)
        try:
            if dialog.exec()!=QDialog.Accepted: return
            settings = dialog.value
        finally:
            dialog.deleteLater()
        project,result = deepcopy(self.project),deepcopy(self.result)
        def operation(sink,stop):
            from ..dxf_import import check_cancel
            plan = recover_stock(project,result,stop=stop,**settings,
                                 progress=lambda done,total,info:sink.put(('nest_progress',(done,total,info))))
            check_cancel(stop)
            sink.put(('nest_cut_stock',(plan,stop)))
        self.jobs.start(self,operation)
        self.set_status('Kesimden kalan sac konturları hesaplanıyor…')

    def job_finished(self):
        super().job_finished()
        pending,self.pending_cut = self.pending_cut,None
        if pending is not None and not pending[1].is_set():
            QTimer.singleShot(0,lambda:self.review_cut_stock(pending[0]))

    def review_cut_stock(self,plan):
        from ..remnants import cut_key
        from ..remnant_dialog import RemnantDialog
        record = self.result.cam_record if self.result is not None else None
        if (self.result is None or self.busy or self.jobs.busy
                or plan.key!=cut_key(self.result) or plan.digest!=self.project.fingerprint()
                or plan.cam_signature!=(record.signature if record else None)):
            return self.set_status('Yerleşim değişti. Kesim kaydını yeniden hazırlayın.',True)
        dialog = RemnantDialog(self,self.project,plan,self.context.appearance)
        try:
            if dialog.exec()!=QDialog.Accepted: return self.set_status('Kesim kaydı iptal edildi.')
            selected = dialog.selected()
        finally:
            dialog.deleteLater()
        try:
            if self.result is None or plan.key!=cut_key(self.result):
                raise ValueError('Yerleşim değişti. Kesim kaydını yeniden hazırlayın.')
            self.stock_library.confirm_cut(self.project,plan,selected)
        except (ValueError,OSError,StopIteration) as error:
            return self.set_status(str(error),True)
        self.update_buttons()
        count = sum(quantity for _,quantity in plan.consumed)
        self.set_status(f'Kesim stoğa işlendi · {count} levha kullanıldı · {len(selected)} artık sac eklendi.'
                        +(' '+self.stock_library.ledger_error if self.stock_library.ledger_error else ''),
                        bool(self.stock_library.ledger_error))

    def save_project(self):
        if not self.can_start(): return
        if hasattr(self,'inspector') and not self.inspector.apply_sheet(): return
        try: self.read_parameters(preserve_duration=True); self.project.validate(require_work=False)
        except ValueError as error: return self.set_status(error,True)
        path,_ = QFileDialog.getSaveFileName(self,'Nesting projesini kaydet','Nesting.goknest.json','Nesting (*.goknest.json)')
        if not path: return
        project,result,imports = deepcopy(self.project),deepcopy(self.result),deepcopy(self.imports)
        def operation(sink,stop):
            from modules.nesting.storage import save_project
            save_project(project,path,result,overwrite=True,stop=stop,imports=imports)
            sink.put(('nest_saved',path)); sink.put(('nest_message','Proje, geometrileri ve DXF yükleme listesiyle kaydedildi.'))
        self.jobs.start(self,operation)

    def open_project(self):
        if not self.can_start(): return
        self.guard_unsaved('Başka proje açmadan', self._open_project)

    def _open_project(self):
        path,_ = QFileDialog.getOpenFileName(self,'Nesting projesi aç','','Nesting (*.goknest.json)')
        if not path: return
        def operation(sink,stop):
            from modules.nesting.storage import load_project
            project,result,imports = load_project(path,with_imports=True)
            totals = calculate(project,result,complete=False,stop=stop) if result is not None else None
            sink.put(('nest_project',(project,result,imports,totals)))
        self.jobs.start(self,operation)

    def handle_events(self,events):
        imports_changed = False
        for kind,value in events:
            if kind=='nest_folder_sources':
                if not self.folder_import_cancelled:self.folder_import_pending=value
            elif kind == 'nest_progress':
                self.pending_progress = value
                if not self.progress_timer.isActive(): self.progress_timer.start()
            elif kind == 'nest_preview':
                self.show_search_preview(*value)
            elif kind == 'nest_file':
                entry = next((e for e in self.imports if e['id'] == value['id']),None)
                if entry is not None:
                    entry.update(status=value['status'],detail=value['detail'])
                    if 'contour_review' in value: entry['contour_review'] = value['contour_review']
                    if value['parts']:
                        old_ids = set(entry.get('part_ids',[]))
                        self.project.parts = [p for p in self.project.parts if p.id not in old_ids]
                        bends = getattr(self,'pending_bends',{}).get(entry['source'])
                        if bends is not None:
                            value['parts'] = [replace(p,bend_count=bends) for p in value['parts']]
                        self.project.parts.extend(value['parts'])
                        entry['part_ids'] = [p.id for p in value['parts']]
                        entry.pop('contour_review',None)
                    imports_changed = True
            elif kind == 'nest_import_done':
                self.progress_timer.stop(); self.pending_progress = None
                self.refresh()
                self.set_status(f"Yükleme tamamlandı · {value['selected']} dosya · {value['ready']} hazır · {value['parts']} parça · "
                                f"{value['errors']} okunamadı · {value['cancelled']} durduruldu · {value.get('reviews',0)} kontrol gerekli. "
                                + ('Sorunlu dosyalar listede; ayrıntı için çift tıklayın.' if value['errors'] or value['cancelled'] or value.get('reviews') else 'Yerleştir ile plakaları sırayla doldurun.'),
                                bool(value['errors'] or value['cancelled'] or value.get('reviews')))
            elif kind == 'nest_result':
                self.progress_timer.stop(); self.pending_progress = None; self.show_result(*value)
            elif kind == 'nest_cut_stock':
                self.pending_cut = value
            elif kind == 'nest_cam_record':
                exported,record = value
                if self.result == exported:
                    self.result = replace(self.result,cam_record=record)
            elif kind == 'nest_stock_outline':
                self.set_status(f'{value.name} · {fmt(value.area/1_000_000,4)} m² artık sac eklendi.')
                self.commit_sheet(value)
                item = self.sheet_tree_model.by_stock[value.id]
                with QSignalBlocker(self.sheet_tree.selectionModel()):
                    self.sheet_tree.setCurrentIndex(item.index())
                self.select_browser_sheet(item.index())
            elif kind == 'nest_project':
                self.manual.reset()
                self.material_merge_undo = None
                self.preordered_import = False
                self.price_candidate = None; self.price_timer.stop()
                self.project,result,self.imports,totals = value
                self.result = None; self.sheet_totals = []; self.totals = None
                self.clear_sheet_tabs()
                self.search.clear(); self.sync_forms(); self.refresh(); self.show_result(result,totals)
                self.parts_toggle.setChecked(True)
                if result is None: self.set_status('Proje açıldı. Otomatik yerleşim yapabilirsiniz.')
                self.mark_project_saved()
            elif kind == 'nest_saved': self.mark_project_saved()
            elif kind == 'nest_message': self.set_status(value)
            elif kind == 'job_error':
                self.progress_timer.stop(); self.pending_progress = None
                for entry in self.imports:
                    if entry['status'] in ('pending','running'):
                        entry.update(status='error',detail='Dosya okunamadı: '+value['error']); imports_changed = True
                self.set_status(value['error'],True)
        if imports_changed: self.refresh()
