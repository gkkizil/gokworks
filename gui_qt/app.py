"""GOKWORKS Qt desktop shell: persistent pages, asynchronous jobs and safe close."""

import os
import sys
from PySide6.QtCore import Qt, QTimer, QEvent, QPoint, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut, QGuiApplication, QSurfaceFormat
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QLabel,
    QVBoxLayout, QStackedWidget, QProgressBar, QComboBox, QMessageBox,
    QDialog, QDialogButtonBox, QCheckBox, QDockWidget, QMenu)
from .settings import SettingsStore
from .workers import JobManager
from .workspace import ModuleBrowser
from .theme import apply_theme, COLORS
from .icons import ASSETS, icon, set_application_identity
from .components import label, button, Disclosure, card, ElidedLabel
from . import services
from solidworks import diagnostics
from importlib import import_module
from .pages import PageRegistry


PAGE_TYPES = {
    'pdf': ('modules.pdf.ui', 'PdfPage'),
    'dxf_dwg': ('modules.dxf_dwg.ui', 'DxfDwgPage'),
    'bom': ('modules.bom.ui', 'BomPage'),
    'naming': ('modules.naming.ui', 'NamingPage'),
    'k_factor': ('modules.k_factor.ui', 'KrPage'),
    'bolt': ('modules.bolt.ui', 'BoltPage'),
    'bolt_torque': ('modules.bolt_torque.ui', 'TorquePage'),
    'weld': ('modules.weld.ui', 'WeldPage'),
    'bearing_life': ('modules.bearing_life.ui', 'BearingLifePage'),
    'weight': ('modules.weight.ui', 'WeightPage'),
    'iso_fits': ('modules.iso_fits.ui', 'IsoPage'),
    'geometric_tolerances': ('modules.geometric_tolerances.ui', 'GdtPage'),
    'tolerance_stack': ('modules.tolerance_stack.ui', 'ToleranceStackPage'),
    'nesting': ('modules.nesting.ui', 'NestingPage'),
    'smart_splitting': ('modules.smart_splitting.ui', 'SmartSplittingPage'),
    'cad_converter': ('modules.cad_converter.ui', 'CadConverterPage'),
    'profile_cutting': ('modules.profile_cutting.ui', 'ProfileCuttingPage'),
    'shaft_generator': ('modules.shaft_generator.ui', 'ShaftPage'),
    'gear_calculator': ('modules.gear_calculator.ui', 'GearPage'),
    'dfm_analyzer': ('modules.dfm_analyzer.ui', 'DfmPage'),
    'belt_drive': ('modules.belt_drive.ui', 'BeltDrivePage'),
    'power_drive': ('modules.power_drive.ui', 'PowerDrivePage'),
    'sheet_unfolding': ('modules.sheet_unfolding.ui', 'UnfoldPage'),
    'press_brake': ('modules.press_brake.ui', 'PressBrakePage'),
    'hydraulic_unit': ('modules.hydraulic_unit.ui', 'HydraulicPage'),
    'automatic_drawing': ('modules.automatic_drawing.ui', 'AutoDrawingPage'),
}


def __getattr__(name):
    # Preserve explicit legacy imports such as `from gui_qt.app import PdfPage`.
    for module, class_name in PAGE_TYPES.values():
        if class_name == name:
            return getattr(import_module(module), name)
    raise AttributeError(name)


MODULES = (
    ('pdf', 'PDF aktarımı', 'AKTARIM VE MONTAJ'),
    ('dxf_dwg', 'DXF / DWG', 'AKTARIM VE MONTAJ'),
    ('cad_converter', '3D dönüştürücü', 'AKTARIM VE MONTAJ'),
    ('bom', 'BOM · Ürün ağacı', 'AKTARIM VE MONTAJ'),
    ('naming', 'İsimlendirme aracı', 'AKTARIM VE MONTAJ'),
    ('k_factor', 'K faktörü / yarıçap', 'MÜHENDİSLİK HESAPLARI'),
    ('iso_fits', 'ISO geçme toleransları', 'MÜHENDİSLİK HESAPLARI'),
    ('geometric_tolerances', 'Geometrik toleranslar', 'MÜHENDİSLİK HESAPLARI'),
    ('tolerance_stack', 'Tolerans yığılması', 'MÜHENDİSLİK HESAPLARI'),
    ('bolt', 'Cıvata hesabı', 'MÜHENDİSLİK HESAPLARI'),
    ('bolt_torque', 'Hızlı tork hesabı', 'MÜHENDİSLİK HESAPLARI'),
    ('weld', 'Kaynak dikişi hesabı', 'MÜHENDİSLİK HESAPLARI'),
    ('bearing_life', 'Rulman ömrü', 'MÜHENDİSLİK HESAPLARI'),
    ('weight', 'Ağırlık hesabı', 'MÜHENDİSLİK HESAPLARI'),
    ('nesting', 'Nesting · Sac maliyeti', 'MÜHENDİSLİK HESAPLARI'),
    ('smart_splitting', 'Akıllı parça bölme', 'MÜHENDİSLİK HESAPLARI'),
    ('hydraulic_unit', 'Hidrolik ünite', 'MÜHENDİSLİK HESAPLARI'),
    ('profile_cutting', 'Profil kesim', 'MÜHENDİSLİK HESAPLARI'),
    ('shaft_generator', 'Parametrik mil', 'ÜRETİM'),
    ('dfm_analyzer', 'İmalat uygunluğu', 'ÜRETİM'),
    ('sheet_unfolding', 'Sac açınımı', 'ÜRETİM'),
    ('press_brake', 'Abkant simülasyonu', 'ÜRETİM'),
    ('automatic_drawing', 'Otomatik teknik resim', 'ÜRETİM'),
    ('gear_calculator', 'Dişli hesabı', 'MAKİNE ELEMANLARI'),
    ('belt_drive', 'Kayış–kasnak tasarımı', 'MAKİNE ELEMANLARI'),
    ('power_drive', 'Güç–devir hesabı', 'MAKİNE ELEMANLARI'),
)


class MainWindow(QMainWindow):
    updateFound = Signal(object)        # emitted from the release-check thread

    def __init__(self, settings_path=None):
        super().__init__()
        self._graphics_anchor=None
        if QApplication.platformName() not in ('offscreen','minimal'):
            # Qt chooses the native window surface from its child hierarchy.
            # A hidden 1px GL anchor prepares that surface before first show,
            # without eagerly constructing any engineering page. Otherwise the
            # first lazy QOpenGLWidget changes RasterSurface to OpenGLSurface
            # and QWidget destroys/recreates the already-visible native HWND.
            from PySide6.QtOpenGLWidgets import QOpenGLWidget
            self._graphics_anchor=QOpenGLWidget(self)
            self._graphics_anchor.setObjectName('graphicsSurfaceAnchor')
            self._graphics_anchor.setFixedSize(1,1)
            self._graphics_anchor.setFocusPolicy(Qt.NoFocus)
            self._graphics_anchor.hide()
        self.setWindowTitle('GOKWORKS · Mühendislik araçları')
        self.setWindowIcon(QIcon(str(ASSETS / 'GOK_app_windows.ico')))
        self.settings = SettingsStore(parent=self) if settings_path is None else SettingsStore(settings_path, self)
        self.appearance = str(self.settings.get('appearance', 'dark'))
        if self.appearance not in COLORS:
            self.appearance = 'dark'
        # The theme rules live on this window, set before any child exists (see apply_theme).
        from .theme import theme_style_sheet
        app = QApplication.instance()
        if app is not None and app.styleSheet():
            app.setStyleSheet('')
        self.setStyleSheet(theme_style_sheet(self.appearance))
        self.jobs = JobManager(self)
        self.closing = False
        self.busy = False
        self.pages = {}
        self.navigation = {}
        self.setMinimumSize(820, 560)
        self.resize(1360, 900)
        container = QWidget()
        outer = QHBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.browser = ModuleBrowser(MODULES,self.settings,self.navigate,self.toggle_sidebar,
                                     self.show_settings,self.show_about,self.set_theme,show_contact=self.show_contact)
        self.sidebar = self.browser; self.sidebar_collapsed = False
        self.navigation = self.browser.buttons
        self.logo = self.browser.logo; self.brand_label = self.browser.caption
        self.menu_toggle = self.browser.menu_toggle
        self.section_labels = [group.toggle for group in self.browser.groups.values()]
        self.settings_button = self.browser.settings_button
        self.about_button=self.browser.about_button;self.contact_button=self.browser.contact_button
        self.theme_picker = self.browser.theme_picker
        self.stack = QStackedWidget()
        from .transitions import PageTransition
        self.page_transition = PageTransition(self.stack, self.settings.get('page_transitions', True) is not False)
        outer.addWidget(self.sidebar)
        outer.addWidget(self.stack, 1)
        self.setCentralWidget(container)
        self.create_inspector()
        self.global_status = ElidedLabel('Hazır')
        self.global_status.setProperty('role', 'muted')
        self.global_status.setMaximumWidth(600)
        self.statusBar().addWidget(self.global_status, 1)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(120)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        # CAD state reads at a glance: grey = not checked, green = connected, red = offline.
        self.connection_indicator = QLabel('●'); self.connection_indicator.setObjectName('connectionIndicator')
        self.connection_indicator.setAccessibleName('SolidWorks bağlantı durumu')
        self.set_connection_state('unknown', 'SolidWorks bağlantısı henüz kontrol edilmedi.')
        self.statusBar().addPermanentWidget(self.connection_indicator)
        self.connection_button = button('SolidWorks · Bağlantıyı kontrol et', self.connection_clicked)
        self.connection_button.setToolTip('Açık SolidWorks oturumunu kontrol et. Birden fazla oturum açıksa '
                                          'hangisine bağlanılacağını buradan seçin.')
        self.session_name = ''
        self.statusBar().addPermanentWidget(self.connection_button)
        # Shown only when gokworks.com has a newer EXE; the user updates whenever they like.
        self.update_notice = button('Yeni sürüm mevcut', self.show_update)
        self.update_notice.setObjectName('updateNotice'); self.update_notice.hide()
        self.statusBar().insertPermanentWidget(0, self.update_notice)
        self.update_release = None
        self.updateFound.connect(self.update_available)
        if getattr(sys, 'frozen', False):
            QTimer.singleShot(4000, self.check_for_update)
        # Only the restored initial module is constructed at startup. Existing
        # mapping access still loads any module explicitly requested by callers.
        self.pages = PageRegistry(PAGE_TYPES, self.create_page)
        from .projects import Recovery
        # Unsaved-work copies live next to the settings, never in a user's project folder.
        self.recovery = Recovery(self.settings.path.parent / 'recovery')
        self.recovery_timer = QTimer(self); self.recovery_timer.setInterval(60_000)
        self.recovery_timer.timeout.connect(self.write_recovery)
        self.recovery_timer.start()
        QTimer.singleShot(0, self.offer_recovery)
        self.jobs.busyChanged.connect(self.job_state_changed)
        self.jobs.finished.connect(self.finished_job)
        self.set_theme(self.appearance)
        initial = self.settings.get('mode', 'pdf')
        self.navigate(initial if isinstance(initial, str) and initial in self.pages else 'pdf')
        self.restore_window()
        self.set_sidebar_collapsed(self.settings.get('sidebar_collapsed',False) is True)
        QShortcut(QKeySequence('Ctrl+,'), self, activated=self.show_settings)
        QShortcut(QKeySequence('Ctrl+B'),self,activated=self.toggle_sidebar)
        QShortcut(QKeySequence('Ctrl+K'),self,activated=self.focus_module_search)
        QShortcut(QKeySequence('Ctrl+PgDown'),self,activated=lambda:self.navigate_relative(1))
        QShortcut(QKeySequence('Ctrl+PgUp'),self,activated=lambda:self.navigate_relative(-1))

    def create_page(self, mode, factory):
        module, class_name = factory
        page = getattr(import_module(module), class_name)(self)
        page.statusChanged.connect(lambda text, error, page=page: self.page_status(page, text, error))
        page.progressChanged.connect(self.set_progress)
        # Qt toggles updates recursively on the stack during a page switch.
        # Keep parked pages explicitly disabled so that traversal stops at
        # their roots. Their models and background jobs continue to run.
        if self.stack.count():
            page.setUpdatesEnabled(False)
        self.stack.addWidget(page)
        page.theme_changed()
        if page.project_title:
            page.mark_project_saved()      # a freshly opened tool has nothing unsaved
        return page

    def navigate_relative(self, step):
        """Ctrl+PgDown / Ctrl+PgUp: next / previous module in the sidebar order (wraps)."""
        order = [key for key in self.browser.buttons if key in self.pages]
        if not order:
            return
        index = order.index(self.mode) if getattr(self, 'mode', None) in order else 0
        self.navigate(order[(index + step) % len(order)])

    def toggle_sidebar(self):
        self.set_sidebar_collapsed(not self.sidebar_collapsed)

    def set_sidebar_collapsed(self, collapsed):
        self.sidebar_collapsed = bool(collapsed)
        self.browser.set_collapsed(self.sidebar_collapsed)
        self.settings.set('sidebar_collapsed',self.sidebar_collapsed)

    def create_inspector(self):
        self.inspectors = {}; self.inspector_available = {}; self._syncing_dock = False
        self.inspector_requested = self.settings.get('inspector_visible',True) is not False
        self.property_dock = QDockWidget('Özellikler',self)
        self.property_dock.setObjectName('propertiesDock');self.property_dock.setMinimumWidth(248)
        self.property_dock.installEventFilter(self)
        self.property_dock.setAllowedAreas(Qt.LeftDockWidgetArea|Qt.RightDockWidgetArea)
        self.inspector_stack = QStackedWidget();self.inspector_stack.setMinimumWidth(0)
        self.property_dock.setWidget(self.inspector_stack)
        self.addDockWidget(Qt.RightDockWidgetArea,self.property_dock)
        self.property_dock.hide()
        self.property_dock.visibilityChanged.connect(self.inspector_visibility_changed)

    def focus_module_search(self):
        if self.sidebar_collapsed:self.set_sidebar_collapsed(False)
        self.browser.search.setFocus();self.browser.search.selectAll()

    def register_inspector(self,mode,widget,*,available=None):
        self.inspectors[mode]=widget;self.inspector_stack.addWidget(widget)
        if available is not None:self.inspector_available[mode]=available
        widget.setEnabled(not self.jobs.busy)
        self.jobs.busyChanged.connect(lambda busy:widget.setEnabled(not busy))

    def current_inspector(self):
        mode = getattr(self,'mode',None)
        available = self.inspector_available.get(mode)
        return self.inspectors.get(mode) if available is None or available() else None

    def inspector_visibility_changed(self,visible):
        if not self._syncing_dock and not self.closing and self.isVisible() and self.current_inspector() is not None:
            self.inspector_requested=visible;self.settings.set('inspector_visible',visible)

    def update_inspector(self):
        if self._syncing_dock:return
        self._syncing_dock=True
        try:
            widget=self.current_inspector()
            if widget is not None:self.inspector_stack.setCurrentWidget(widget)
            show=widget is not None and self.inspector_requested and (self.width()>=1320 or self.property_dock.isFloating())
            was_visible=self.property_dock.isVisible()
            self.property_dock.setVisible(show)
            if show and not was_visible and not self.property_dock.isFloating():
                width=self.settings.get('inspector_width',286)
                if not isinstance(width,int) or isinstance(width,bool):width=286
                self.resizeDocks([self.property_dock],[max(248,min(width,self.width()//3))],Qt.Horizontal)
        finally:self._syncing_dock=False

    def eventFilter(self,watched,event):
        if watched is getattr(self,'property_dock',None) and event.type()==QEvent.Resize:
            if not self._syncing_dock and watched.isVisible() and not watched.isFloating():
                self.settings.set('inspector_width',watched.width())
        return super().eventFilter(watched,event)

    def toggle_inspector(self):
        if self.current_inspector() is None:return
        self.inspector_requested=not self.property_dock.isVisible()
        if self.inspector_requested and self.width()<1320:self.property_dock.setFloating(True)
        self.settings.set('inspector_visible',self.inspector_requested);self.update_inspector()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'property_dock'):self.update_inspector()

    def restore_window(self):
        geometry = self.settings.qt.value('window/geometry')
        if geometry:
            try:
                self.restoreGeometry(geometry)
            except (TypeError, ValueError):
                # A damaged INI value must not prevent the JSON/CAD workflow opening.
                pass
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            # 1366 x 768 at 150 % leaves about 911 x 480 logical pixels. Never
            # demand a minimum larger than the screen; panes scroll instead.
            frame = self.frameGeometry().size() - self.geometry().size()
            self.setMinimumSize(min(820, max(480, available.width() - frame.width())),
                                min(560, max(360, available.height() - frame.height())))
            self.resize(min(self.width(), available.width()), min(self.height(), available.height()))
            # Reconnects or unplugged monitors must not leave the saved window unreachable.
            if not any(s.availableGeometry().intersects(self.frameGeometry()) for s in QGuiApplication.screens()):
                self.move(available.topLeft())

    def navigate(self, mode):
        if mode not in self.pages:
            return
        previous = getattr(self, 'mode', None)
        page = self.pages[mode]
        outgoing = self.stack.currentWidget()
        if outgoing is not None and outgoing is not page:
            outgoing.setUpdatesEnabled(False)
        self.mode = mode
        self.stack.setCurrentWidget(page)
        if not page.updatesEnabled():
            page.setUpdatesEnabled(True)
        self.settings.set('mode', mode)
        if self.browser.buttons[mode].isHidden() and self.browser.search.text():self.browser.search.clear()
        self.browser.activate(mode)
        colors = COLORS[self.appearance]
        if previous != mode:
            if previous is not None:
                self.navigation[previous].setIcon(icon(previous, colors['muted']))
            self.navigation[mode].setIcon(icon(mode, colors['accent']))
        self.update_inspector()
        owner = self.jobs.owner
        status_page = owner if owner in self.pages.loaded_values() else page
        self.page_status(status_page, status_page.status_text, status_page.status.property('role') == 'error')
        if previous is not None and previous != mode:
            self.page_transition.play(colors['bg'])

    def set_theme(self, appearance):
        if appearance not in COLORS:
            return
        if appearance == self.appearance and getattr(self,'_theme_applied',False):
            return
        self.page_transition.stop()
        self.appearance = appearance
        if hasattr(self,'theme_picker'):
            blocked = self.theme_picker.blockSignals(True)
            self.theme_picker.setCurrentIndex(0 if appearance == 'dark' else 1)
            self.theme_picker.blockSignals(blocked)
        apply_theme(QApplication.instance(), appearance, self)
        self.logo.set_appearance(appearance)
        for mode, nav in self.navigation.items():
            nav.setIcon(icon(mode, COLORS[appearance]['accent' if nav.isChecked() else 'muted']))
        for page in self.pages.loaded_values():
            page.refresh_command_icons()
            page.theme_changed()
        self.settings.set('appearance', appearance)
        self._theme_applied=True

    def page_status(self, page, text, error):
        if page is self.jobs.owner or self.stack.currentWidget() is page:
            self.show_status(text,error,getattr(page,'status_kind',None))

    def show_status(self,text,error=False,tone=None):
        from .components import BasePage
        text=str(text)
        self.global_status.setText((text.splitlines() or ['Hazır'])[0][:130])
        self.global_status.setToolTip(text)
        role=BasePage.status_tone(text,error,tone)
        if self.global_status.property('role')!=role:
            self.global_status.setProperty('role',role)
            self.global_status.style().unpolish(self.global_status)
            self.global_status.style().polish(self.global_status)

    def set_progress(self, current, total):
        self.progress.setRange(0, total)
        self.progress.setValue(current)

    def job_state_changed(self, busy):
        self.connection_button.setEnabled(not busy)
        self.progress.setVisible(busy)
        if busy:
            self.progress.setRange(0, 0)

    def check_connection(self):
        self.jobs.start(self, services.check_connection)

    def connection_clicked(self):
        from solidworks.connection import list_sessions
        sessions = list_sessions()
        if len(sessions) > 1:
            self.show_session_menu(sessions)
        else:
            self.check_connection()

    def show_session_menu(self, sessions):
        """Birden fazla SolidWorks açıkken bütün modüllerin bağlanacağı oturumu seç."""
        from solidworks.connection import chosen_session, session_label
        menu = QMenu(self.connection_button); menu.setObjectName('sessionMenu'); menu.setToolTipsVisible(True)
        heading = menu.addAction(f'{len(sessions)} SolidWorks oturumu açık · bağlanılacak olanı seçin')
        heading.setEnabled(False)
        chosen = chosen_session()
        for session in sessions:
            action = menu.addAction(session_label(session))
            action.setCheckable(True); action.setChecked(session['pid'] == chosen)
            action.setToolTip(f"{session['title'] or 'SolidWorks'} · PID {session['pid']}")
            action.triggered.connect(lambda _=False, chosen=session: self.select_session(chosen))
        menu.addSeparator()
        menu.addAction('Bağlantıyı kontrol et', self.check_connection)
        self.session_menu = menu
        anchor = self.connection_button.mapToGlobal(QPoint(0, 0))
        menu.popup(anchor - QPoint(0, menu.sizeHint().height()))          # status bar is at the bottom: open upward

    def select_session(self, session):
        from solidworks.connection import choose_session, session_label
        choose_session(session['pid'])
        self.session_name = session_label(session)
        self.set_status(f'SolidWorks oturumu seçildi: {self.session_name}. Bütün modüller bu oturumda çalışacak.')
        self.check_connection()

    def set_busy(self, busy):
        self.busy = busy

    def set_status(self, text, error=False):
        self.show_status(text,error)

    def handle_events(self, events):
        for kind, result in events:
            if kind == 'connection_done':
                if result['connected']:
                    from solidworks.connection import chosen_session
                    if chosen_session() is None:
                        self.session_name = ''         # the chosen session closed; back to the only one left
                    shown = self.session_name.split(' · SolidWorks ')[0]
                    shown = shown if len(shown) <= 36 else shown[:35] + '…'
                    self.set_connection_state('connected', 'SolidWorks bağlı · ' + (self.session_name or result['revision']))
                    self.connection_button.setText('SolidWorks · ' + (shown or result['revision']))
                    self.connection_button.setToolTip(f"SolidWorks {result['revision']} bağlı. "
                                                      + ('Bağlı oturum: ' + self.session_name + '. ' if self.session_name else '')
                                                      + 'Birden fazla oturum açıksa buradan seçin.')
                    self.set_status('SolidWorks oturumuna bağlanıldı' + (f': {self.session_name}.' if self.session_name else '.'))
                else:
                    self.set_connection_state('offline', result['error'])
                    self.connection_button.setText('SolidWorks · Bağlantı yok')
                    self.connection_button.setToolTip(result['error'])
                    self.set_status(result['error'], True)
            elif kind == 'job_error':
                self.set_status(result['error'], True)

    def set_page_transitions(self, enabled):
        self.page_transition.enabled = bool(enabled)
        if not enabled:
            self.page_transition.stop()
        self.settings.set('page_transitions', bool(enabled))

    def set_connection_state(self, state, detail=''):
        indicator = self.connection_indicator
        indicator.setToolTip(detail)
        if indicator.property('state') != state:
            indicator.setProperty('state', state)
            indicator.style().unpolish(indicator); indicator.style().polish(indicator)

    def job_finished(self):
        pass

    def finished_job(self):
        if self.closing:
            QTimer.singleShot(0, self.close)

    def show_settings(self):
        dialog=QDialog(self);dialog.setWindowTitle('GOKWORKS · Uygulama ayarları');dialog.resize(480,300)
        layout=QVBoxLayout(dialog);layout.setSpacing(10)
        panel,body=card('Görünüm')
        body.addWidget(label('Tema','muted'))
        appearance=QComboBox();appearance.setObjectName('appearancePreference');appearance.setAccessibleName('Uygulama teması')
        appearance.addItem('Koyu tema','dark');appearance.addItem('Açık tema','light')
        appearance.setCurrentIndex(0 if self.appearance=='dark' else 1)
        appearance.currentIndexChanged.connect(lambda:self.set_theme(appearance.currentData()));body.addWidget(appearance)
        compact=QCheckBox('Sol menüyü simgelere daralt');compact.setObjectName('compactNavigationPreference')
        compact.setChecked(self.sidebar_collapsed);compact.toggled.connect(self.set_sidebar_collapsed);body.addWidget(compact)
        body.addWidget(label('Menüyü Ctrl+B ile de daraltıp genişletebilirsiniz.','muted'))
        motion=QCheckBox('Sayfa geçişlerinde yumuşak geçiş');motion.setObjectName('pageTransitionPreference')
        motion.setChecked(self.page_transition.enabled);motion.toggled.connect(self.set_page_transitions);body.addWidget(motion)
        layout.addWidget(panel)
        layout.addWidget(label('Tercihler ve girdiğiniz değerler otomatik kaydedilir.','muted'))
        details=label(f'Ayar dosyası: {self.settings.path}\n\nPencere konumu ve boyutu ayrıca korunur. '
            'SolidWorks araçları açık oturumu kullanır; hesap araçları bağlantı olmadan çalışır. '
            'K/R dosya kaydetme seçimi her açılışta kapalıdır.\n\nArayüz: PySide6 / Qt Widgets.','muted')
        layout.addWidget(Disclosure('Dosya ve çalışma bilgileri',details));layout.addStretch()
        close=QDialogButtonBox(QDialogButtonBox.Close);close.button(QDialogButtonBox.Close).setText('Kapat')
        close.rejected.connect(dialog.reject);layout.addWidget(close)
        try:dialog.exec()
        finally:self.settings.flush();dialog.deleteLater()

    def show_about(self):
        from .about import AboutDialog
        dialog=AboutDialog(self)
        try:dialog.exec()
        finally:dialog.deleteLater()

    def check_for_update(self):
        import threading
        from shared import update_check
        def run():
            update_check.cleanup()      # the EXE replaced by the last in-app update
            release = update_check.check()
            try:
                self.updateFound.emit(release)
            except RuntimeError:        # the window was closed while the site answered
                pass
        threading.Thread(target=run, name='gokworks-update-check', daemon=True).start()

    def update_available(self, release):
        if not release:
            return
        self.update_release = release
        date = release.get('date')
        self.update_notice.setText('Yeni sürüm mevcut' + (f' · {date}' if date else ''))
        self.update_notice.setToolTip('GOKWORKS\'ün yeni sürümü gokworks.com\'da yayında. '
                                      'Ayrıntı ve indirme için tıklayın.')
        self.update_notice.show()
        self.show_status('Yeni GOKWORKS sürümü mevcut. İstediğiniz zaman sağ alttaki '
                         '“Yeni sürüm mevcut” düğmesinden indirebilirsiniz.', tone='success')

    def show_update(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from shared import update_check
        release = self.update_release or {}
        date = release.get('date')
        size = release.get('size')
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle('Yeni sürüm mevcut')
        box.setText('GOKWORKS\'ün yeni sürümü yayında' + (f' ({date}).' if date else '.'))
        packaged = update_check.running_executable() is not None
        box.setInformativeText(('“Şimdi güncelle” yeni sürümü indirip bu programın yerine koyar; '
                                'isterseniz GOKWORKS yeniden başlar. Kurulum gerekmez.' if packaged else
                                'İndirme sayfası tarayıcıda açılır.')
                               + (f'\nDosya boyutu: {size/1_000_000:.0f} MB.' if isinstance(size, int) else ''))
        update = box.addButton('Şimdi güncelle', QMessageBox.AcceptRole) if packaged else None
        download = box.addButton('İndirme sayfasını aç', QMessageBox.ActionRole)
        box.addButton('Daha sonra', QMessageBox.RejectRole)
        box.setDefaultButton(update or download)
        try:
            box.exec()
            clicked = box.clickedButton()
        finally:
            box.deleteLater()
        if update is not None and clicked is update:
            from .updater import run_update
            run_update(self, release)
        elif clicked is download:
            QDesktopServices.openUrl(QUrl(update_check.DOWNLOAD_URL))

    restart_exe = None          # set by restart_into(): started once the window really closes

    def restart_into(self, exe):
        """Close as if the user did (unsaved work is asked about) and start the updated EXE."""
        self.restart_exe = exe
        self.request_user_close()
        if self.isVisible():        # the user kept the window open
            self.restart_exe = None

    def _start_restart_exe(self):
        import subprocess
        from shared import update_check
        exe, self.restart_exe = self.restart_exe, None
        if exe is None:
            return
        flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        try:
            subprocess.Popen([str(exe)], cwd=str(exe.parent), env=update_check.relaunch_environment(),
                             creationflags=flags, close_fds=True)
        except OSError as exc:
            diagnostics.record(f'update_restart_failed {type(exc).__name__}')

    def show_contact(self):
        from .about import ContactDialog
        dialog=ContactDialog(self)
        try:dialog.exec()
        finally:dialog.deleteLater()

    user_close = False          # set by request_user_close(): treat a programmatic close as the user's

    def project_pages(self):
        return [(key, page) for key, page in ((k, self.pages.peek(k)) for k in self.pages)
                if page is not None and page.project_title]

    def confirm_unsaved_projects(self):
        """Save / continue without saving / cancel for each tool with unsaved work.

        Returns True when the window may close now. A save running in the background
        keeps the window open and closes it only once that save finished cleanly.
        """
        from . import projects
        decided = getattr(self, '_discard_on_close', set())
        for key, page in self.project_pages():
            if key in decided or not page.has_unsaved_changes():
                continue
            self.navigate(key)
            choice = projects.ask(page, 'Çıkmadan')
            if choice == projects.CANCEL:
                self._discard_on_close = set()
                return False
            if choice == projects.DISCARD:
                decided.add(key); self._discard_on_close = decided
                continue
            outcome = projects.save_then(page, self.request_user_close)
            if outcome is not True:     # still saving (closes when done) or not saved (stays open)
                if outcome is False:
                    self._discard_on_close = set()
                return False
        for key, _ in self.project_pages():
            self.recovery.discard(key)  # saved or knowingly discarded: nothing left to recover
        self._discard_on_close = set()
        return True

    def write_recovery(self):
        """Copy unsaved work of idle tools to the recovery folder (each tool's own format)."""
        for key, page in self.project_pages():
            if self.jobs.busy and self.jobs.owner is page:
                continue
            try:
                if page.has_unsaved_changes():
                    stamp = getattr(page, '_recovered_digest', None)
                    from .projects import current_digest
                    now = current_digest(page)
                    if stamp != now and self.recovery.write(key, page):
                        page._recovered_digest = now
                else:
                    self.recovery.discard(key)
            except Exception as error:      # recovery must never disturb the work itself
                diagnostics.record(f'recovery_write_failed module={key} error={type(error).__name__}')

    def offer_recovery(self):
        """Offer copies left by an unclean exit; non-blocking, a broken copy is just skipped."""
        try:
            found = self.recovery.available(set(self.pages))
        except Exception:
            return
        if not found:
            return
        from datetime import datetime
        lines = '\n'.join(f"• {manifest.get('title') or key} · {datetime.fromtimestamp(manifest.get('saved_at', 0)):%d.%m.%Y %H:%M}"
                          for key, manifest, _ in found)
        box = QMessageBox(QMessageBox.Question, 'Kaydedilmemiş çalışma bulundu',
                          'Önceki oturumdan kaydedilmemiş çalışma kurtarılabilir:\n' + lines
                          + '\n\nKurtarılan çalışma kaydedilmemiş olarak açılır; proje dosyalarınıza dokunulmaz.', parent=self)
        restore = box.addButton('Kurtar', QMessageBox.AcceptRole)
        drop = box.addButton('Sil', QMessageBox.DestructiveRole)
        box.addButton('Sonra', QMessageBox.RejectRole)
        def answered(_):
            if box.clickedButton() is restore:
                self.restore_recovery(found)
            elif box.clickedButton() is drop:
                for key, _, _ in found:
                    self.recovery.discard(key)
        box.finished.connect(answered)
        self.recovery_prompt = box
        box.open()

    def restore_recovery(self, found):
        restored = []
        for key, manifest, data in found:
            page = self.pages[key]
            if page.has_unsaved_changes():
                continue                    # never replace work typed in this session
            try:
                page.restore_recovery(str(data))
            except Exception as error:
                page.set_status(f'Kurtarma kopyası açılamadı: {error}', True)
                continue
            restored.append(key)
        if restored:
            self.navigate(restored[0])

    def request_user_close(self):
        self.user_close = True
        self.close()

    def closeEvent(self, event):
        diagnostics.record(f'gui_close_requested busy={self.jobs.busy} closing={self.closing}')
        by_user, self.user_close = event.spontaneous() or self.user_close, False
        if self.jobs.busy and getattr(self.jobs.owner, 'quiet_cancel_on_close', False):
            # Short preview calculations (sheet unfolding) are stopped and awaited briefly;
            # only CAD/file work keeps the confirmation dialog below.
            import time
            from PySide6.QtCore import QEventLoop
            self.jobs.cancel()
            deadline = time.monotonic() + 3
            while self.jobs.busy and time.monotonic() < deadline:
                QApplication.processEvents(QEventLoop.AllEvents, 20); time.sleep(.005)
        if self.jobs.busy:
            event.ignore()
            if not self.closing:
                answer = QMessageBox.question(self, 'İşlem sürüyor',
                    'İşlemi durdurup çıkılsın mı? Geçerli CAD işlemi güvenli biçimde tamamlanana kadar beklenir.',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if answer != QMessageBox.Yes:
                    return
                self.closing = True
                owner = self.jobs.owner
                if hasattr(owner, 'pending_apply'):
                    owner.pending_apply = None
                self.jobs.cancel()
            return
        if by_user:
            # The user closes the window: every tool with a project file is asked.
            if not self.confirm_unsaved_projects():
                self.closing = False
                event.ignore()
                return
        else:
            shaft = self.pages.peek('shaft_generator')
            if shaft is not None and not shaft.confirm_close():
                self.closing = False
                event.ignore()
                return
        self.settings.qt.setValue('window/geometry', self.saveGeometry())
        self.settings.qt.sync()
        if not self.settings.flush():
            if QMessageBox.warning(self, 'Ayarlar kaydedilemedi', self.settings.last_error + '\nKaydetmeden çıkılsın mı?',
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                self.closing = False
                event.ignore()
                return
        self.closing = True
        for page in self.pages.loaded_values():
            # Pages holding files open (e.g. a SQLite database) release them now, not at deleteLater.
            release = getattr(page, 'release_resources', None)
            if release is not None: release()
        diagnostics.record('gui_close_accepted')
        event.accept()
        self._start_restart_exe()


_STYLE = None


def create_application(argv=None):
    existing = QApplication.instance()
    if existing is not None and existing.applicationName() == 'GOKWORKS':
        return existing
    set_application_identity()
    if existing is None:
        # Share resources across lazy/reparented GL widgets. The hidden anchor
        # in MainWindow separately fixes its native surface before first show.
        QApplication.setAttribute(Qt.AA_ShareOpenGLContexts,True)
        surface=QSurfaceFormat();surface.setDepthBufferSize(24);surface.setVersion(2,1)
        QSurfaceFormat.setDefaultFormat(surface)
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv if argv is None else argv)
    app.setApplicationName('GOKWORKS')
    app.setOrganizationName('GOKWORKS')
    from .theme import GokworksStyle
    global _STYLE
    # Keep the Python override alive for the whole application lifetime.
    if _STYLE is None:
        _STYLE = GokworksStyle('Fusion')
    app.setStyle(_STYLE)
    app.setWindowIcon(QIcon(str(ASSETS / 'GOK_app_windows.ico')))
    return app


def main():
    from solidworks.diagnostics import enable
    from solidworks.process_watch import start_watch
    from .diagnostics import install
    log = enable('gui')
    start_watch(os.getpid(), log, 'gui')
    install()
    app = create_application()
    app.lastWindowClosed.connect(lambda: diagnostics.record('gui_last_window_closed'))
    app.aboutToQuit.connect(lambda: diagnostics.record('gui_about_to_quit'))
    # Small frameless window while the main window builds; replaces the EXE's unpacking image.
    from .splash import SplashWindow, close_boot_splash, short_version
    splash = SplashWindow(version=short_version())
    splash.show(); splash.step('Arayüz hazırlanıyor…', 0.35)
    close_boot_splash()
    app.processEvents()
    window = MainWindow()
    splash.step('Açılıyor…', 1.0)
    window.show()
    splash.close()
    diagnostics.record('gui_ready')
    result = app.exec()
    diagnostics.record(f'gui_event_loop_returned code={result}')
    return result
