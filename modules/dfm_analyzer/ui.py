"""DFM Analyzer page: settings | 2D preview with findings | results and details."""

import copy
from html import escape
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import Qt, QSortFilterProxyModel
from PySide6.QtGui import QStandardItem, QStandardItemModel, QColor
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QSplitter, QTableView, QTabWidget, QTextBrowser, QVBoxLayout,
                               QWidget, QCheckBox, QMenu, QToolButton)

from gui_qt.components import empty_state, BasePage, button, configure_view, fit_columns, label, pane, scroll, NumberSpinBox, section_header
from gui_qt.theme import COLORS
from . import controller, reporting
from .models import SEVERITY_TITLES, ERROR, WARNING, INFO, NOT_EVALUATED, FAILED, PASSED
from .profiles import load as load_profile
from .rules import REGISTRY
from .visualization.view import DfmView

UNITS = (('Otomatik', None), ('mm', 'mm'), ('cm', 'cm'), ('m', 'm'), ('inç', 'inch'))
SEVERITY_ORDER = {ERROR: 0, WARNING: 1, INFO: 2}
CHECK_STATUS = {PASSED: 'Sorun yok', FAILED: 'İşaret var', NOT_EVALUATED: 'Yapılamadı'}
PROFILE_TITLES = {'geometry_basic': 'Çizim hataları', 'laser_generic': 'Lazer ve büküm (örnek)'}
DETAIL_HINT = 'Çizimde bir işarete veya listede bir satıra tıklayın.'


class FindingFilter(QSortFilterProxyModel):
    """Free text over every column plus an exact severity match (stored on column 0)."""
    severity = ''

    def filterAcceptsRow(self, row, parent):
        if self.severity and self.sourceModel().index(row, 0, parent).data(Qt.UserRole + 2) != self.severity:
            return False
        return super().filterAcceptsRow(row, parent)

    def set_filter(self, severity, text):
        if hasattr(self, 'beginFilterChange'):                     # Qt ≥ 6.9
            self.beginFilterChange(); self.severity = severity; self.endFilterChange()
        else:
            self.severity = severity; self.invalidateRowsFilter()
        self.setFilterFixedString(text)


def _number(value):
    return '' if value is None else f'{value:.3f}'.rstrip('0').rstrip('.').replace('.', ',')


def _rule_title(rule_id, fallback):
    rule = REGISTRY.get(rule_id)
    return rule.name if rule is not None else fallback


def _result_headline(summary):
    if summary['error']:
        return 'Çizimde hata işaretlendi.', 'warning'
    if summary['warning']:
        return 'İşaretli yerleri kontrol edin.', 'warning'
    if not summary['rules'] or summary['not_evaluated'] == summary['rules']:
        return 'Kontrol yapılamadı.', 'warning'
    if summary['not_evaluated']:
        return 'Bazı kontroller yapılamadı.', 'warning'
    if summary['info']:
        return 'Çizimle ilgili bilgi notları var.', 'muted'
    return 'Yapılan kontrollerde sorun bulunmadı.', 'success'


class DfmPage(BasePage):
    def __init__(self, context):
        super().__init__(context, 'İmalat uygunluğu',
                         'DXF çiziminde kesim ve büküm öncesi gözden geçirilecek yerleri bulun.')
        self.result = None
        self.result_inputs = None
        self.running_inputs = None
        self.needs_unit = False
        self.profiles = controller.profiles()
        self.custom_profile = None
        self.start_button = self.action('Kontrol et', self.start, primary=True)
        self.stop_button = self.action('Durdur', self.jobs.cancel, locked=False)
        self.open_button = self.action('Sonucu aç…', self.open_result)
        self.save_button = self.action('Rapor kaydet', None)
        menu = QMenu(self.save_button)
        menu.addAction('Sonucu kaydet (JSON)…', lambda: self.save_report('json'))
        menu.addAction('Bulgu listesini kaydet (CSV)…', lambda: self.save_report('csv'))
        self.save_button.setMenu(menu); self.save_button.setEnabled(False)
        self.controls.remove(self.save_button)

        # ---- left: analysis settings --------------------------------------------------
        left = QWidget(); left_layout = QVBoxLayout(left); left_layout.setContentsMargins(0, 0, 4, 0)
        source, source_layout = pane('DXF çizimi')
        row = QHBoxLayout(); self.path = QLineEdit(str(self.settings.get('dfm_path', '') or ''))
        self.path.setPlaceholderText('DXF dosyası'); self.path.setClearButtonEnabled(True)
        self.path.setAccessibleName('DXF dosyası')
        self.browse = button('Dosya seç…', self.choose_file)
        row.addWidget(self.path, 1); row.addWidget(self.browse); source_layout.addLayout(row)
        form = QFormLayout(); form.setSpacing(6)
        self.unit = QComboBox()
        for title, value in UNITS:
            self.unit.addItem(title, value)
        self.unit.setAccessibleName('Çizim birimi')
        self.unit.setToolTip('DXF dosyasının kendi birimi kullanılır. Çizimde birim bilgisi yoksa burada seçin.')
        form.addRow('Birim yoksa', self.unit)
        source_layout.addLayout(form)
        left_layout.addWidget(source)

        process, process_layout = pane('Kontrol ayarları', rule=True)
        pform = QFormLayout(); pform.setSpacing(6)
        pform.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.profile = QComboBox()
        self.profile.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.profile.setMinimumContentsLength(10)
        self.fill_profiles()
        self.profile.currentIndexChanged.connect(self.profile_changed)
        pform.addRow('Kontrol türü', self.profile)
        self.thickness = NumberSpinBox(3); self.thickness.setRange(0, 200); self.thickness.setSingleStep(.5)
        self.thickness.setSpecialValueText('Girilmedi')
        self.thickness.setValue(float(self.settings.get('dfm_thickness', 0) or 0))
        self.thickness.setToolTip('Lazer kesim ve bükümde bazı ölçü sınırları sac kalınlığına göre hesaplanır.')
        pform.addRow('Sac kalınlığı (mm)', self.thickness)
        self.thickness_label = pform.labelForField(self.thickness)
        process_layout.addLayout(pform)
        self.profile_note = label('', 'muted')
        process_layout.addWidget(self.profile_note)
        left_layout.addWidget(process)

        self.advanced_toggle = QToolButton()
        self.advanced_toggle.setText('Ayrıntılı ayarlar')
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setArrowType(Qt.RightArrow)
        self.advanced_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        left_layout.addWidget(self.advanced_toggle, alignment=Qt.AlignLeft)
        self.advanced, advanced_layout = pane()
        advanced_form = QFormLayout(); advanced_form.setSpacing(6)
        advanced_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.material = QLineEdit(str(self.settings.get('dfm_material', '') or ''))
        self.material.setPlaceholderText('ör. S235JR')
        self.material.setToolTip('Kontrol ayarlarında malzeme listesi varsa çizimde kullanılacak malzemeyi girin.')
        advanced_form.addRow('Malzeme', self.material)
        self.tolerance = NumberSpinBox(3); self.tolerance.setRange(.001, .1); self.tolerance.setSingleStep(.005)
        self.tolerance.setValue(float(self.settings.get('dfm_tolerance', .01) or .01))
        self.tolerance.setToolTip('Ölçüm için eğrileri düz parçalara ayırırken kullanılan tolerans.')
        advanced_form.addRow('Eğri toleransı (mm)', self.tolerance)
        self.excluded = QLineEdit(str(self.settings.get('dfm_excluded', '') or ''))
        self.excluded.setPlaceholderText('ör. ÖLÇÜ; YAZI')
        self.excluded.setToolTip('Kontrol dışı bırakacağınız çizim katmanlarının adını noktalı virgülle ayırın.')
        advanced_form.addRow('Atlanacak katmanlar', self.excluded)
        advanced_layout.addLayout(advanced_form)
        self.load_profile_button = button('Özel kontrol ayarları aç…', self.choose_profile)
        advanced_layout.addWidget(self.load_profile_button)
        advanced_layout.addWidget(label('Yapılacak kontroller', 'section'))
        self.rule_list = QListWidget(); self.rule_list.setAccessibleName('Yapılacak kontroller')
        self.rule_list.setMinimumHeight(160); self.rule_list.setTextElideMode(Qt.ElideRight)
        self.rule_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        advanced_layout.addWidget(self.rule_list)
        left_layout.addWidget(self.advanced)
        self.advanced.hide()
        self.advanced_toggle.toggled.connect(self.advanced.setVisible)
        self.advanced_toggle.toggled.connect(lambda on: self.advanced_toggle.setArrowType(Qt.DownArrow if on else Qt.RightArrow))
        left_layout.addStretch(1)
        self.controls += [self.path, self.browse, self.unit, self.tolerance, self.excluded, self.profile,
                          self.load_profile_button, self.material, self.thickness, self.rule_list]

        # ---- centre: preview ----------------------------------------------------------
        centre = QWidget(); centre_layout = QVBoxLayout(centre); centre_layout.setContentsMargins(4, 0, 4, 0)
        self.show_marks = QCheckBox('İşaretleri göster'); self.show_marks.setChecked(True)
        self.show_marks.toggled.connect(lambda on: self.view.set_show_findings(on))
        self.fit_button = button('Sığdır', lambda: self.view.fit())
        centre_layout.addWidget(section_header('Çizim', self.show_marks, self.fit_button))
        self.view = DfmView(); self.view.set_appearance(self.context.appearance)
        self.view.findingClicked.connect(self.select_finding_row)
        centre_layout.addWidget(self.view, 1)
        self.view_caption = label('Çizim, kontrolden sonra burada görünür.', 'muted')
        centre_layout.addWidget(self.view_caption)

        # ---- right: results -----------------------------------------------------------
        right = QWidget(); right_layout = QVBoxLayout(right); right_layout.setContentsMargins(4, 0, 0, 0)
        self.summary = label('', 'section')
        self.result_info = label('', 'muted')
        self.result_info.setTextFormat(Qt.PlainText)
        self.result_hint = label('', 'muted')
        self.input_notice = label('', 'muted')
        for info in (self.summary, self.result_info, self.result_hint, self.input_notice):
            info.hide()
        right_layout.addWidget(section_header('Sonuçlar'))
        for info in (self.summary, self.result_info, self.result_hint, self.input_notice):
            right_layout.addWidget(info)
        filters = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText('Sonuçlarda ara…')
        self.search.setClearButtonEnabled(True)
        self.severity = QComboBox()
        for title, value in (('Tümü', ''), ('Hatalar', ERROR), ('Uyarılar', WARNING), ('Bilgi notları', INFO)):
            self.severity.addItem(title, value)
        self.severity.setAccessibleName('Sonuç türüne göre süz')
        filters.addWidget(self.search, 1); filters.addWidget(self.severity)
        self.tabs = QTabWidget()
        self.model = QStandardItemModel(0, 6)
        self.model.setHorizontalHeaderLabels(['Tür', 'Kontrol', 'Çizimde ne bulundu?', 'Ölçülen', 'Sınır', 'Parça'])
        self.proxy = FindingFilter(self); self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive); self.proxy.setFilterKeyColumn(-1)
        self.proxy.setSortRole(Qt.UserRole + 1)
        self.table = QTableView(); self.table.setModel(self.proxy); configure_view(self.table)
        empty_state(self.table, 'Henüz sonuç yok', 'DXF dosyanızı seçin ve Kontrol et’e basın.', 'dfm_analyzer')
        self.table.setTextElideMode(Qt.ElideRight)
        fit_columns(self.table, elastic=2, minimum=100, autofit=(0,), settings=self.settings, key='dfm_findings_simple')
        for column in (1, 3, 4, 5):
            self.table.hideColumn(column)
        self.table.selectionModel().selectionChanged.connect(self.finding_selected)
        self.search.textChanged.connect(self.apply_filter); self.severity.currentIndexChanged.connect(self.apply_filter)
        findings_tab = QWidget(); ft = QVBoxLayout(findings_tab); ft.setContentsMargins(0, 4, 0, 0)
        ft.addLayout(filters)
        ft.addWidget(self.table, 2)
        self.details = QTextBrowser(); self.details.setOpenLinks(False); self.details.setAccessibleName('Ölçü ve öneri')
        self.details.anchorClicked.connect(lambda _: self.show_finding_check())
        self.details.hide()
        ft.addWidget(self.details, 2)
        self.tabs.addTab(findings_tab, 'İşaretli yerler')
        self.outcomes = QStandardItemModel(0, 2)
        self.outcomes.setHorizontalHeaderLabels(['Durum', 'Kontrol'])
        self.outcome_table = QTableView(); self.outcome_table.setModel(self.outcomes); configure_view(self.outcome_table)
        self.outcome_table.setTextElideMode(Qt.ElideRight)
        empty_state(self.outcome_table, 'Henüz kontrol yapılmadı')
        fit_columns(self.outcome_table, elastic=1, minimum=105, autofit=(0,), settings=self.settings, key='dfm_checks_simple')
        checks_tab = QWidget(); check_layout = QVBoxLayout(checks_tab); check_layout.setContentsMargins(0, 4, 0, 0)
        check_layout.addWidget(self.outcome_table, 1)
        self.outcome_details = QTextBrowser(); self.outcome_details.setAccessibleName('Kontrol açıklaması')
        self.outcome_details.setOpenLinks(False)
        check_layout.addWidget(self.outcome_details, 1)
        self.outcome_table.selectionModel().selectionChanged.connect(self.outcome_selected)
        self.tabs.addTab(checks_tab, 'Kontroller')
        self.notes = QTextBrowser()
        self.tabs.addTab(self.notes, 'Kapsam')
        right_layout.addWidget(self.tabs, 1)

        self.splitter = QSplitter(Qt.Horizontal)
        left_scroll = scroll(left); left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right.setMinimumWidth(252)
        self.splitter.addWidget(left_scroll); self.splitter.addWidget(centre); self.splitter.addWidget(right)
        self.splitter.setStretchFactor(0, 0); self.splitter.setStretchFactor(1, 3); self.splitter.setStretchFactor(2, 2)
        self.splitter.setSizes([246, 460, 420])
        self.layout.addWidget(self.splitter, 1)
        self.finish_layout()
        self.profile_changed()
        for signal in (self.path.textChanged, self.unit.currentIndexChanged, self.profile.currentIndexChanged,
                       self.thickness.valueChanged, self.material.textChanged, self.tolerance.valueChanged,
                       self.excluded.textChanged, self.rule_list.itemChanged):
            signal.connect(self.update_input_notice)

    # ---- profiles --------------------------------------------------------------------
    def fill_profiles(self):
        wanted = self.settings.get('dfm_profile', 'geometry_basic')
        self.profile.blockSignals(True); self.profile.clear()
        for pid, p in self.profiles.items():
            self.profile.addItem(PROFILE_TITLES.get(pid, p.name), pid)
        if self.custom_profile is not None:
            self.profile.addItem(self.custom_profile.name, '__custom__')
        index = self.profile.findData(wanted)
        self.profile.setCurrentIndex(index if index >= 0 else 0)
        self.profile.blockSignals(False)

    def current_profile(self):
        pid = self.profile.currentData()
        return self.custom_profile if pid == '__custom__' else self.profiles.get(pid)

    def profile_changed(self, *args):
        profile = self.current_profile()
        if profile is None:
            return
        self.settings.set('dfm_profile', self.profile.currentData())
        geometry_only = all(REGISTRY[rid].process == 'geometry' and not cfg.get('factor_t')
                            for rid, cfg in profile.rules.items())
        if geometry_only:
            info = 'Açık, kopya ve kesişen çizgiler gibi çizim hatalarına bakar.'
        elif self.profile.currentData() == 'laser_generic':
            info = 'Kalınlığı girin. Büküm için çizimde büküm çizgileri gerekir.'
        else:
            info = 'Açtığınız dosyadaki kontrol sınırları kullanılır.'
            if profile.materials:
                info += ' Ayrıntılı ayarlardan malzeme girin.'
        self.profile_note.setText(info)
        self.profile.setToolTip(profile.note)
        self.thickness.setVisible(not geometry_only)
        self.thickness_label.setVisible(not geometry_only)
        self.rule_list.clear()
        for rid, cfg in profile.rules.items():
            rule = REGISTRY[rid]
            item = QListWidgetItem(rule.name)
            item.setData(Qt.UserRole, rid)
            minimum, factor = cfg.get('min_mm'), cfg.get('factor_t')
            limit_parts = []
            if minimum is not None:
                limit_parts.append(f'{_number(minimum)} mm')
            if factor:
                limit_parts.append(f'sac kalınlığının {_number(factor)} katı')
            limit = f'\nKontrol sınırı: {" veya ".join(limit_parts)}' if limit_parts else ''
            if len(limit_parts) > 1:
                limit += ' (büyük olan değer).'
            item.setToolTip(f'{rule.description}{limit}\n{rid}')
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if cfg.get('enabled', True) else Qt.Unchecked)
            self.rule_list.addItem(item)

    def choose_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Özel kontrol ayarlarını aç', '', 'Kontrol ayarları (*.json)')
        if not path:
            return
        try:
            self.custom_profile = load_profile(path)
        except ValueError as error:
            self.set_status(str(error), True); return
        self.settings.set('dfm_profile', '__custom__')
        self.fill_profiles(); self.profile_changed()
        self.update_input_notice()
        self.set_status(f'Kontrol ayarları açıldı: {self.custom_profile.name}')

    def input_signature(self):
        return (self.path.text().strip(), self.current_profile(), self.unit.currentData(),
                self.thickness.value(), self.material.text().strip(), self.tolerance.value(),
                self.excluded.text(), tuple(self.rule_list.item(i).checkState() for i in range(self.rule_list.count())))

    def update_input_notice(self, *args):
        changed = self.result_inputs is not None and self.result_inputs != self.input_signature()
        self.input_notice.setText('Bu sonuç önceki ayarlara ait. Yenilemek için Kontrol et’e basın.' if changed else '')
        self.input_notice.setVisible(changed)

    # ---- analysis --------------------------------------------------------------------
    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'DXF seç', self.path.text(), 'DXF (*.dxf *.DXF)')
        if path:
            self.path.setText(path)

    def start(self):
        if not self.can_start():
            return
        path = Path(self.path.text().strip())
        if not self.path.text().strip() or not path.is_file():
            self.set_status('Kontrol etmek için bir DXF dosyası seçin.', True); return
        profile = copy.deepcopy(self.current_profile())
        for i in range(self.rule_list.count()):
            item = self.rule_list.item(i)
            profile.rules[item.data(Qt.UserRole)]['enabled'] = item.checkState() == Qt.Checked
        if not any(cfg.get('enabled', True) for cfg in profile.rules.values()):
            self.set_status('Ayrıntılı ayarlardan en az bir kontrol seçin.', True)
            self.advanced_toggle.setChecked(True)
            self.rule_list.setFocus()
            return
        thickness = self.thickness.value() or None
        options = dict(thickness=thickness, material=self.material.text().strip(), unit=self.unit.currentData(),
                       tolerance=self.tolerance.value(),
                       excluded_layers=[s.strip() for s in self.excluded.text().split(';') if s.strip()])
        for key, value in (('dfm_path', str(path)), ('dfm_thickness', thickness or 0), ('dfm_material', options['material']),
                           ('dfm_tolerance', options['tolerance']), ('dfm_excluded', self.excluded.text())):
            self.settings.set(key, value)
        self.running_inputs = self.input_signature()
        self.set_status('Çizim kontrol ediliyor…')
        self.jobs.start(self, controller.worker(str(path), profile, options))

    def handle_events(self, events):
        for kind, value in events:
            if kind == 'dfm_progress':
                index, total, text = value
                self.set_status(f'{text}…')
                self.progressChanged.emit(index, total)
            elif kind == 'dfm_result':
                self.show_result(value, inputs=self.running_inputs)
            elif kind == 'dfm_units_required':
                self.needs_unit = True
                self.set_status(value, True)
        super().handle_events(events)

    def job_finished(self):
        if self.needs_unit:
            self.needs_unit = False
            self.unit.setFocus()

    def set_busy(self, busy):
        super().set_busy(busy)
        self.save_button.setEnabled(not busy and self.result is not None)

    # ---- results ---------------------------------------------------------------------
    def show_result(self, result, *, inputs=None):
        self.result = result
        self.result_inputs = inputs
        self.update_input_notice()
        self.view.set_result(result)
        s = result.summary()
        headline, tone = _result_headline(s)
        self.summary.setText(headline)
        self.summary.show()
        counts = [f'{s[k]} {title}' for k, title in (('error', 'hata'), ('warning', 'uyarı'), ('info', 'bilgi notu'),
                                                     ('not_evaluated', 'kontrol yapılamadı')) if s[k]]
        if not counts:
            counts = [f'{s["passed"]} kontrol yapıldı']
        self.result_hint.setText(' · '.join(counts))
        self.result_hint.show()
        kind = 'Kontrol edilen çizim' if inputs is not None else 'Kaydedilmiş sonuç'
        file = PureWindowsPath(result.source).name
        profile_title = result.profile_name
        thickness = f' · {_number(result.thickness_mm)} mm sac' if result.thickness_mm is not None else ''
        source_hint = ''
        if result.profile_id == 'laser_generic' and not result.profile_verified:
            source_hint = '\nÖrnek sınırlar · Makineye göre doğrulayın.'
        elif not result.profile_verified:
            source_hint = '\nAyar dosyasındaki sınırlar doğrulanmamış.'
        self.result_info.setText(f'{kind}: {file}\n{profile_title}{thickness}{source_hint}')
        self.result_info.setToolTip(result.source)
        self.result_info.show()
        self.model.removeRows(0, self.model.rowCount())
        for index, f in enumerate(result.findings):
            cells = [SEVERITY_TITLES[f.severity], f'{f.rule_id} {_rule_title(f.rule_id, f.rule_name)}',
                     f.message, _number(f.measured), _number(f.limit), f.part]
            sort = [SEVERITY_ORDER[f.severity], f.rule_id, f.message, f.measured if f.measured is not None else -1,
                    f.limit if f.limit is not None else -1, f.part]
            row = []
            for text, key in zip(cells, sort):
                item = QStandardItem(text); item.setEditable(False)
                item.setData(index, Qt.UserRole); item.setData(key, Qt.UserRole + 1)
                row.append(item)
            row[0].setData(f.severity, Qt.UserRole + 2)
            row[2].setToolTip(f.message)
            self.model.appendRow(row)
        self.proxy.sort(0)
        self.outcomes.removeRows(0, self.outcomes.rowCount())
        order = {NOT_EVALUATED: 0, FAILED: 1, PASSED: 2}
        for index, o in sorted(enumerate(result.outcomes), key=lambda item: order[item[1].status]):
            cells = [CHECK_STATUS[o.status], _rule_title(o.rule_id, o.rule_name)]
            items = [QStandardItem(c) for c in cells]
            for item in items:
                item.setEditable(False)
                item.setData(index, Qt.UserRole)
                item.setToolTip(f'{cells[1]}\n{o.reason}' if o.reason else cells[1])
            self.outcomes.appendRow(items)
        self.colour_rows()
        self.notes.setPlainText('\n'.join([result.scope, ''] + result.notes +
                                          ['', f'Kontrol ayarları: {profile_title} · sürüm {result.profile_version}',
                                           f'Kaynak dosya: {result.source}']))
        empty_state(self.table, 'Çizimde işaret yok',
                    'Yapılamayan kontrolleri Kontroller sekmesinden inceleyin.' if s['not_evaluated'] else '', 'dfm_analyzer')
        self.details.setPlainText(DETAIL_HINT if result.findings else '')
        self.details.setVisible(bool(result.findings))
        self.outcome_details.setPlainText('Açıklamasını görmek için bir kontrol seçin.')
        self.save_button.setEnabled(not self.busy)
        self.view_caption.setText('Kırmızı: hata · Turuncu: uyarı · Gri: bilgi' if result.findings else '')
        if result.findings:
            self.tabs.setCurrentIndex(0)
        elif s['not_evaluated']:
            self.tabs.setCurrentIndex(1)
            self.outcome_table.selectRow(0)
        else:
            self.tabs.setCurrentIndex(0)
        self.set_status(headline, tone=tone)

    def colour_rows(self):
        colours = COLORS[self.context.appearance]
        tone = {ERROR: colours['danger'], WARNING: colours['warning'], INFO: colours['muted']}
        for index in range(self.model.rowCount()):
            item = self.model.item(index, 0)
            item.setForeground(QColor(tone[item.data(Qt.UserRole + 2)]))
        for index in range(self.outcomes.rowCount()):
            item = self.outcomes.item(index, 0)
            if self.result.outcomes[item.data(Qt.UserRole)].status == NOT_EVALUATED:
                item.setForeground(QColor(colours['warning']))

    def apply_filter(self, *args):
        self.proxy.set_filter(self.severity.currentData() or '', self.search.text().strip())

    def finding_selected(self, *args):
        rows = self.table.selectionModel().selectedRows()
        if not rows or self.result is None:
            if self.result is not None:
                self.details.setPlainText(DETAIL_HINT if self.result.findings else '')
                self.view.select(None)
            return
        index = rows[0].data(Qt.UserRole)
        f = self.result.findings[index]
        self.view.select(index)
        lines = [f'<b>{escape(_rule_title(f.rule_id, f.rule_name))}</b>',
                 escape(SEVERITY_TITLES[f.severity] + (f' · {f.part}' if f.part else '')),
                 '', escape(f.message)]
        measures = []
        if f.measured is not None:
            measures.append(f'Ölçülen: {_number(f.measured)} {f.unit}')
        if f.limit is not None:
            measures.append(f'Kontrol sınırı: {_number(f.limit)} {f.unit}')
        if measures:
            lines.append(escape(' · '.join(measures)))
        if f.suggestion:
            lines.extend(['', f'<b>Ne yapabilirsiniz?</b><br>{escape(f.suggestion)}'])
        if any(o.rule_id == f.rule_id for o in self.result.outcomes):
            lines.extend(['', '<a href="check">Ölçüm yöntemini ve sınırın kaynağını göster</a>'])
        self.details.setHtml('<br>'.join(lines))

    def show_finding_check(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows or self.result is None:
            return
        rule_id = self.result.findings[rows[0].data(Qt.UserRole)].rule_id
        for row in range(self.outcomes.rowCount()):
            outcome = self.result.outcomes[self.outcomes.item(row, 0).data(Qt.UserRole)]
            if outcome.rule_id == rule_id:
                self.tabs.setCurrentIndex(1)
                self.outcome_table.selectRow(row)
                self.outcome_table.scrollTo(self.outcomes.index(row, 0))
                break

    def outcome_selected(self, *args):
        rows = self.outcome_table.selectionModel().selectedRows()
        if not rows or self.result is None:
            self.outcome_details.setPlainText('Açıklamasını görmek için bir kontrol seçin.')
            return
        outcome = self.result.outcomes[rows[0].data(Qt.UserRole)]
        lines = [f'<b>{escape(_rule_title(outcome.rule_id, outcome.rule_name))}</b>',
                 escape(CHECK_STATUS[outcome.status])]
        if outcome.status == FAILED:
            lines.append(f'{outcome.findings} işaret var. İşaretli yerler sekmesinden inceleyin.')
        if outcome.reason:
            reason_label = 'Neden yapılamadı?' if outcome.status == NOT_EVALUATED else 'Bakılan öğeler'
            lines.extend(['', f'<b>{reason_label}</b>', escape(outcome.reason)])
        if outcome.limit is not None:
            lines.append(escape(f'Kontrol sınırı: {_number(outcome.limit)} {outcome.unit}'))
        if outcome.assumptions:
            lines.extend(['', '<b>Ölçüm yöntemi ve girdiler</b>',
                          '<br>'.join(escape(str(value)) for value in outcome.assumptions.splitlines())])
        if outcome.reference:
            lines.extend(['', '<b>Sınırın kaynağı</b>', escape(str(outcome.reference))])
        lines.append(f'<small>{escape(outcome.rule_id)}</small>')
        self.outcome_details.setHtml('<br>'.join(lines))

    def select_finding_row(self, index):
        for row in range(self.proxy.rowCount()):
            if self.proxy.index(row, 0).data(Qt.UserRole) == index:
                self.tabs.setCurrentIndex(0)
                self.table.selectRow(row); break

    # ---- files -----------------------------------------------------------------------
    def save_report(self, kind):
        if self.result is None:
            return
        stem = Path(self.result.source).stem + '_DFM'
        filters = {'json': 'Kontrol sonucu (*.json)', 'csv': 'Bulgu listesi (*.csv)'}
        path, _ = QFileDialog.getSaveFileName(self, 'Raporu kaydet', f'{stem}.{kind}', filters[kind])
        if not path:
            return
        try:
            (reporting.write_json if kind == 'json' else reporting.write_csv)(self.result, path)
        except (OSError, ValueError) as error:
            self.set_status(f'Rapor kaydedilemedi: {error}', True); return
        self.set_status(f'Rapor kaydedildi: {path}')

    def open_result(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Kaydedilmiş sonucu aç', '', 'Kontrol sonucu (*.json)')
        if not path:
            return
        try:
            result = reporting.read_json(path)
        except (OSError, ValueError, TypeError, KeyError) as error:
            self.set_status(f'Kontrol sonucu açılamadı: {error}', True); return
        self.show_result(result)
        self.set_status(f'Kontrol sonucu açıldı: {Path(path).name}')

    def theme_changed(self):
        self.view.set_appearance(self.context.appearance)
        if self.result is not None:
            self.colour_rows()
