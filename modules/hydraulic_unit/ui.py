"""Hidrolik ünite hesabı ve isteğe bağlı proje ayrıntıları.

All engineering values come from ``modules.hydraulic_unit.core`` (SI). This page
only converts display units, shows the core's issues/rows and starts the existing
save / Excel / JSON / PDF functions. Nothing is recalculated here.
"""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QRect, QSize, QCoreApplication, QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QLineEdit, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget, QListWidget, QListWidgetItem)

from gui_qt.components import BasePage, Disclosure, button, fit_columns, label, scroll, section_header
from gui_qt.theme import COLORS, ROW_HEIGHT

from .core import models as M
from .core.catalogs import DEBOUNCE_MS, OIL_EXAMPLES, PUMP_LABELS
from .core.cylinder import areas, buckling, calculate_cylinder
from .core.piping import oil_for_grade, recommended_velocity
from .core.pump_motor import pump_for_type
from .core.service import calculate_project
from .core.units import convert
from .core.validation import InputError
from .presentation import result_rows
from . import serialization
from .guidance import ADVANCED, SECTION_HELP, ACTIONS
from .practical import PracticalInputs, practical_project
from .practical_view import PracticalView
from .charts import MotionStrip, StepChart

# ---------------------------------------------------------------------------------------------
# Display units (inputs follow the metric workshop units; the result table follows display_units)
# ---------------------------------------------------------------------------------------------
PLAIN = ('1', 's', 'kg/m3', 'W/m2K')
SHOWN = Qt.UserRole + 1          # table cell: (text written by fill_table, exact SI value)


def to_si(value, unit, si):
    if unit in PLAIN or unit == si:
        return value
    if unit == 'GPa':
        return value * 1e9
    if unit == '%':
        return value / 100
    return convert(value, unit, si)


def from_si(value, unit, si):
    if value is None:
        return None
    if unit in PLAIN or unit == si:
        return value
    if unit == 'GPa':
        return value / 1e9
    if unit == '%':
        return value * 100
    return convert(value, si, unit)


def fmt(value, digits=4):
    if value is None:
        return '—'
    if isinstance(value, bool):
        return 'evet' if value else 'hayır'
    text = f'{value:.{digits}f}'.rstrip('0').rstrip('.') if isinstance(value, float) else str(value)
    return (text if text not in ('-0', '') else '0').replace('.', ',')


def parse(text):
    """Turkish or dot decimal; empty → None. Raises ValueError for anything else."""
    text = text.strip().replace(' ', '')
    if not text:
        return None
    if text.count(',') == 1 and '.' not in text:
        text = text.replace(',', '.')
    value = float(text)
    if value != value or value in (float('inf'), float('-inf')):
        raise ValueError
    return value


CONTROL = {'fixed': 'Sabit debili', 'pressure': 'Basınç kompanzatörlü', 'power': 'Güç limitli'}
ROLE = {'pressure': 'Basınç hattı (valf → silindir)', 'return': 'Dönüş hattı', 'suction': 'Emiş hattı'}
INSTALL = {'stationary': 'Sabit tesis', 'mobile': 'Mobil makine'}
MOUNT = {'pinned_pinned': 'Mafsal – mafsal (K=1)', 'fixed_free': 'Ankastre – serbest (K=2)',
         'fixed_pinned': 'Ankastre – mafsal (K=0,7)', 'fixed_fixed': 'Ankastre – ankastre (K=0,5)'}
KIND = {'extend': 'İleri (itme)', 'regenerate': 'Rejeneratif ileri', 'retract': 'Geri (çekme)',
        'hold': 'Basınçta bekleme', 'idle': 'Boşta'}
GRADES = dict(**{g: g for g in OIL_EXAMPLES}, Custom='Kullanıcı yağı')
SEVERITY = {'info': ('Bilgi', 'muted'), 'warning': ('Uyarı', 'warning'), 'critical': ('Kritik', 'danger')}

# section -> [(field, label, display unit or choices, tooltip)]; SI units come from the model fields.
SI = {'displacement': 'm3/rev', 'angular_speed': 'rad/s', 'max_pressure': 'Pa', 'compensator_pressure': 'Pa',
      'power_limit': 'W', 'leakage_flow': 'm3/s', 'idle_pressure': 'Pa', 'target_velocity': 'm/s', 'min_velocity': 'm/s',
      'max_velocity': 'm/s', 'length': 'm', 'diameter': 'm', 'nu40': 'm2/s', 'nu100': 'm2/s', 'temperature': 'K',
      'residence_time': 's', 'width': 'm', 'height': 'm', 'ambient': 'K', 'target': 'K', 'minimum_pressure': 'Pa',
      'maximum_pressure': 'Pa', 'precharge_pressure': 'Pa', 'delivery_volume': 'm3', 'atmospheric_pressure': 'Pa',
      'relief_pressure': 'Pa', 'selected_motor': 'W', 'bore': 'm', 'rod': 'm', 'stroke': 'm', 'effective_length': 'm',
      'young_modulus': 'Pa', 'initial_position': 'm', 'force': 'N', 'speed': 'm/s', 'duration': 's', 'back_pressure': 'Pa',
      'pressure': 'Pa', 'travel': 'm'}
FORMS = {
    'pump': [('kind', 'Pompa tipi', PUMP_LABELS, 'Tip değişince tipik verimleri "Tipik değerleri uygula" ile alabilirsiniz.'),
             ('control', 'Kontrol', CONTROL, ''),
             ('displacement', 'Bir devirde basılan yağ', 'cm3/rev', 'Pompa kataloğunda deplasman olarak geçer.'),
             ('angular_speed', 'Pompa devri', 'rpm', '50 Hz: 2 kutup ≈ 2900, 4 kutup ≈ 1450, 6 kutup ≈ 960 dev/dak.'),
             ('volumetric_efficiency', 'Hacimsel verim ηv', '1', '0–1'),
             ('mechanical_efficiency', 'Hidromekanik verim ηhm', '1', '0–1'),
             ('max_pressure', 'Pompa azami basıncı', 'bar', ''),
             ('compensator_pressure', 'Kompansatör basıncı', 'bar', 'Yalnız basınç kompanzatörlü pompada.'),
             ('power_limit', 'Güç limiti', 'kW', 'Yalnız güç limitli pompada.'),
             ('leakage_flow', 'Ek kaçak debisi', 'L/min', 'Hacimsel verime dahil iç kaçak dışında, basınç tarafından tanka dönen debi.'),
             ('idle_pressure', 'Boşta basınç', 'bar', 'Tank referansına göre boşta fazında pompa çıkış basıncı.')],
    'project': [('relief_factor', 'Emniyet valfi katsayısı', '1', 'Ayar = max(ihtiyaç, boşta, kompansatör) × katsayı (≥ 1).'),
                ('relief_pressure', 'Emniyet valfi ayarı (elle)', 'bar', 'Boş bırakılırsa katsayıdan hesaplanır.'),
                ('overload', 'Motor aşırı yük payı', '%', 'Tepe gücü için motorun kısa süreli aşırı yük payı.'),
                ('selected_motor', 'Seçilen motor (elle)', 'kW', 'Boş bırakılırsa nominal seriden seçilir.')],
    'pipe': [('role', 'Hesaplanan hat', ROLE, 'Basınç hattı kaybı çevrim basıncına eklenir.'),
             ('target_velocity', 'Hedef akış hızı', 'm/s', ''), ('min_velocity', 'En düşük hız', 'm/s', ''),
             ('max_velocity', 'En yüksek hız', 'm/s', ''), ('length', 'Hat boyu', 'm', ''),
             ('diameter', 'İç çap (elle)', 'mm', 'Boş bırakılırsa nominal seriden seçilir.'),
             ('zeta', 'Yerel kayıp katsayıları ζ', 'list', 'Dirsek, valf vb. ζ değerleri; noktalı virgülle ayırın.'),
             ('hose_laminar', 'Hortum (laminer düzeltme)', 'bool', '')],
    'oil': [('grade', 'Yağ', GRADES, 'Örnek eğri; gerçek ν40/ν100 değerlerini ve kaynağını girin.'),
            ('nu40', 'Viskozite ν40', 'cSt', '40 °C kinematik viskozite.'),
            ('nu100', 'Viskozite ν100', 'cSt', '100 °C kinematik viskozite.'),
            ('temperature', 'Çalışma sıcaklığı', '°C', ''), ('density', 'Yoğunluk', 'kg/m3', ''),
            ('source', 'Veri kaynağı', 'text', 'Yağ veri sayfası veya üretici adı.')],
    'thermal': [('installation', 'Kurulum', INSTALL, ''),
                ('residence_time', 'Tankta kalma süresi', 's', 'Sabit tesis tipik 180–300 s, mobil 60–120 s.'),
                ('length', 'Tank boyu', 'mm', ''), ('width', 'Tank eni', 'mm', ''), ('height', 'Tank yüksekliği', 'mm', ''),
                ('fill_fraction', 'Doluluk oranı', '1', '0–1'),
                ('heat_transfer', 'Isı geçiş katsayısı k', 'W/m2K', 'Durgun hava ≈ 10–15 W/m²K.'),
                ('ambient', 'Ortam sıcaklığı', '°C', ''), ('target', 'Hedef yağ sıcaklığı', '°C', '')],
    'accumulator': [('enabled', 'Akümülatör hesabı', 'bool', 'Çevrimdeki pompa boyutunu kendiliğinden küçültmez.'),
                    ('minimum_pressure', 'En düşük çalışma basıncı p1', 'bar', 'Gösterge basıncı.'),
                    ('maximum_pressure', 'En yüksek çalışma basıncı p2', 'bar', 'Gösterge basıncı.'),
                    ('precharge_pressure', 'Ön dolum basıncı p0', 'bar', 'Boş bırakılırsa önerilen değer kullanılır.'),
                    ('delivery_volume', 'Verilecek yağ hacmi ΔV', 'L', ''),
                    ('exponent', 'Politropik üs n', '1', 'Hızlı boşalma ≈ 1,4; yavaş ≈ 1,0.'),
                    ('atmospheric_pressure', 'Atmosfer basıncı', 'bar', '')],
}
CYL_COLUMNS = [('id', 'Silindir adı', 'text'), ('bore', 'Piston Ø · mm', 'mm'), ('rod', 'Mil Ø · mm', 'mm'),
               ('stroke', 'Strok · mm', 'mm'), ('initial_position', 'Başlangıç · mm', 'mm'),
               ('efficiency', 'Verim', '1'), ('effective_length', 'Burkulma boyu · mm', 'mm'),
               ('mounting', 'Bağlantı', MOUNT), ('young_modulus', 'E · GPa', 'GPa')]
PHASE_COLUMNS = [('name', 'Faz', 'text'), ('cylinder_id', 'Silindir', 'cyl'), ('kind', 'Hareket', KIND),
                 ('force', 'Kuvvet · kN', 'kN'), ('stroke', 'Strok · mm', 'mm'), ('speed', 'Hız · mm/s', 'mm/s'),
                 ('duration', 'Süre · s', 's'), ('back_pressure', 'Karşı basınç · bar', 'bar')]


class FormPage(QWidget):
    """Dar alanda ayar gruplarını alt alta dizer; sayılar kesilmez."""
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self,'columns'):
            self.columns.setDirection(QBoxLayout.TopToBottom if self.width() < 680 else QBoxLayout.LeftToRight)


class IssueList(QListWidget):
    """Uyarı ve çözüm metnini dar panelde üç noktayla kesmeden sarar."""
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()

    def reflow(self):
        width = max(100,self.viewport().width()-14)
        for row in range(self.count()):
            item = self.item(row)
            bounds = self.fontMetrics().boundingRect(QRect(0,0,width,10000),Qt.TextWordWrap,item.text())
            size = QSize(width,bounds.height()+12)
            if item.sizeHint() != size: item.setSizeHint(size)


def _table(headers, elastic=0, defaults=None):
    table = QTableWidget(0, len(headers)); table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().hide(); table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
    table.setSelectionBehavior(QAbstractItemView.SelectRows); table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter); table.setShowGrid(False)
    fit_columns(table, elastic=elastic, minimum=90, defaults=defaults or {})
    return table


class HydraulicPage(BasePage):
    project_title = 'Hidrolik proje'
    recovery_suffix = '.gwhyd'

    def project_snapshot(self):
        return serialization.dumps(self.project_with_edits())

    def project_with_edits(self):
        if self.edited or self.quick.pending:
            return self.build_project()
        return self.project

    def write_recovery(self, path):
        serialization.save(self.project_with_edits(), path)

    def restore_recovery(self, path):
        project = serialization.load(path)
        self._apply_loaded_project(project, None)
        from gui_qt.projects import mark_recovered; mark_recovered(self)
        self.set_status('Önceki oturumdan kurtarılan hidrolik proje açıldı; henüz kaydedilmedi.', tone='warning')
    quiet_cancel_on_close = True

    def __init__(self, context):
        super().__init__(context, 'Hidrolik ünite hesaplayıcı',
                         'Silindir ölçülerini ve yapılacak hareketleri girin; motor, pompa ve soğutma ihtiyacını öğrenin.')
        self.project, example_inputs = self.restore_project()
        self.result = None; self.pdf_job = None; self.loading = False; self.path = None
        self.edited = False
        self._result_appearance = None
        self.fields = {}; self.invalid_widgets = []; self.advanced_sections = {}; self.optional_rows = {}
        self.problem_field = None
        self.open_button = self.action('Proje aç…', self.open_project)
        self.save_button = self.action('Proje kaydet…', self.save_project)
        self.example_button = self.action('Örnek pres ünitesi', self.load_example)
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(DEBOUNCE_MS)
        self.timer.timeout.connect(self.recalculate)

        top = QHBoxLayout(); top.setSpacing(8)
        self.name = QLineEdit(); self.name.setAccessibleName('Proje adı'); self.name.setMaximumWidth(320)
        self.name.textEdited.connect(self.changed)
        self.units = QComboBox(); self.units.addItem('Metrik (bar · L/min)', 'metric'); self.units.addItem('ABD (psi · gpm)', 'us')
        self.units.setToolTip('Sonuçların gösterim birimi. Girdiğiniz ölçüler ve hesap değişmez.')
        self.units.currentIndexChanged.connect(self.changed)
        top.addWidget(label('Proje', 'muted')); top.addWidget(self.name, 1); top.addStretch(1)
        top.addWidget(label('Sonuç birimi', 'muted')); top.addWidget(self.units)
        self.layout.addLayout(top)

        self.quick = PracticalView(self, self)
        self.quick.fresh = example_inputs
        self.layout.addWidget(self.quick, 1)
        details = QWidget(self.quick)
        detail_layout = QVBoxLayout(details)
        detail_layout.setContentsMargins(0, 4, 0, 0)
        self.detail_notice = label('', 'muted')
        detail_layout.addWidget(self.detail_notice)
        self.splitter = QSplitter(Qt.Horizontal, details)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setMinimumHeight(450)
        detail_layout.addWidget(self.splitter)
        self.tabs = QTabWidget(self.splitter)
        self.tabs.setDocumentMode(True)
        self.tabs.setAccessibleName('Hidrolik proje ayrıntıları')
        self.splitter.addWidget(self.tabs)
        self.tabs.addTab(self.build_cylinders(), 'Silindirler')
        self.tabs.addTab(self.build_phases(), 'Hareket sırası')
        self.tabs.addTab(self.form_tab(('pump', 'Pompa'), ('project', 'Emniyet valfi ve motor'), extra=self.pump_tools()), 'Pompa / motor')
        self.tabs.addTab(self.form_tab(('pipe', 'Hat'), ('oil', 'Yağ'), extra=self.pipe_tools()), 'Hat / yağ')
        self.tabs.addTab(self.form_tab(('thermal', 'Tank ve ısı dengesi'), result_key='thermal'), 'Tank / ısı')
        self.tabs.addTab(self.form_tab(('accumulator', 'Akümülatör'), result_key='accumulator'), 'Akümülatör')
        self.tabs.addTab(self.build_results(), 'Hesap dökümü')
        self.summary_panel = self.build_summary()
        self.splitter.addWidget(self.summary_panel)
        self.splitter.setStretchFactor(0, 3); self.splitter.setStretchFactor(1, 1); self.splitter.setSizes([900, 360])
        self.details = self.quick.attach_details(details)
        self.finish_layout()
        self.controls += [self.quick, self.name, self.units, self.open_button, self.save_button, self.example_button]
        self.statusChanged.connect(lambda text, *_: self.quick.status.setText(text))
        self.populate()
        if example_inputs:
            self.update_cylinder_check()
            self.refresh_actions()
        else:
            self.recalculate()
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.cancel_pdf)

    # ----------------------------------------------------------------- building
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'summary_panel'):
            self.summary_panel.setVisible(event.size().width() >= 950)

    def open_detailed(self,tab=0):
        self.details.set_expanded(True)
        self.tabs.setCurrentIndex(tab)
        self.quick.reveal_details()

    def use_pump_recommendation(self):
        if self.result is None:return
        value=self.result.cycle['displacement']['nominal']
        if value is None:return
        self.project=replace(self.project,pump=replace(self.project.pump,displacement=value))
        self.populate(reset_pump=False); self.recalculate()
        self.set_status('Önerilen pompa hacmi uygulandı; basınç, motor ve soğutma kontrollerini yeniden inceleyin.')

    def field(self, key, title, unit, tip):
        if isinstance(unit, dict):
            widget = QComboBox()
            for value, text in unit.items():
                widget.addItem(text, value)
            widget.currentIndexChanged.connect(self.changed)
        elif unit == 'bool':
            widget = QCheckBox(title); widget.toggled.connect(self.changed)
        else:
            widget = QLineEdit(); widget.textEdited.connect(self.changed)
            if unit not in ('text', 'list'):
                widget.setMinimumWidth(100)
                widget.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        widget.setAccessibleName(title); widget.setToolTip(tip)
        if isinstance(widget, QLineEdit) and key in ('project.relief_pressure','project.selected_motor','pipe.diameter','accumulator.precharge_pressure'):
            widget.setPlaceholderText('Otomatik')
        self.fields[key] = (widget, unit, tip)
        return widget

    def form_tab(self, *sections, extra=None, result_key=None):
        page = FormPage(); box = QVBoxLayout(page); box.setContentsMargins(8, 8, 8, 8); box.setSpacing(10)
        columns = QHBoxLayout(); columns.setSpacing(24)
        page.columns = columns
        for section, title in sections:
            column = QVBoxLayout(); column.addWidget(label(title, 'section'))
            column.addWidget(label(SECTION_HELP[section], 'muted'))
            form = QFormLayout(); form.setRowWrapPolicy(QFormLayout.WrapLongRows)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            advanced = QWidget(); advanced_form = QFormLayout(advanced)
            advanced_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
            for name, title_, unit, tip in FORMS[section]:
                widget = self.field(f'{section}.{name}', title_, unit, tip)
                target = advanced_form if name in ADVANCED[section] else form
                if unit == 'bool':
                    target.addRow(widget)
                else:
                    display_unit = {'cm3/rev': 'cm³/dev', 'rpm': 'dev/dak', 'L/min': 'L/dak'}.get(unit, unit) if isinstance(unit, str) else ''
                    shown = '' if display_unit in ('', '1', 'text', 'list') else f' · {display_unit.replace("3", "³").replace("m2", "m²")}'
                    target.addRow(title_ + shown, widget)
                    if (section, name) in (('pump', 'compensator_pressure'), ('pump', 'power_limit')):
                        self.optional_rows[name] = target, widget
            column.addLayout(form)
            disclosure = Disclosure('Gelişmiş ayarlar', advanced)
            self.advanced_sections[section] = disclosure
            column.addWidget(disclosure); column.addStretch(1); columns.addLayout(column, 1)
        box.addLayout(columns)
        if extra is not None:
            box.addWidget(extra)
        if result_key:
            table = _table(['Sonuç', 'Değer']); table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            table.setMinimumHeight(150); setattr(self, f'{result_key}_table', table)
            box.addWidget(label('Sonuç', 'section')); box.addWidget(table)
        box.addStretch(1)
        return scroll(page)

    def pump_tools(self):
        row = QWidget(); box = QHBoxLayout(row); box.setContentsMargins(0, 0, 0, 0)
        self.pump_defaults_button = button('Tipik değerleri uygula', self.apply_pump_defaults)
        self.pump_defaults_button.setToolTip('Seçili pompa tipinin örnek verimlerini ve azami basıncını yazar (üretici verisi değildir).')
        self.recommended_pump = button('Önerilen pompa hacmini uygula', self.use_pump_recommendation)
        self.recommended_pump.setToolTip('Hesaplanan aday hacmi yazar. Azami basınç ve verimler aynı kalır.')
        box.addWidget(self.pump_defaults_button); box.addWidget(self.recommended_pump); box.addStretch(1)
        return row

    def pipe_tools(self):
        row = QWidget(); box = QHBoxLayout(row); box.setContentsMargins(0, 0, 0, 0)
        self.velocity_button = button('Önerilen hızları uygula', self.apply_recommended_velocity)
        self.velocity_button.setToolTip('Hat rolüne ve basınca göre başlangıç önerisi; yalnız siz basınca uygulanır.')
        self.oil_button = button('Örnek yağ verilerini kullan', self.apply_oil_grade)
        box.addWidget(self.velocity_button); box.addWidget(self.oil_button); box.addStretch(1)
        return row

    def build_cylinders(self):
        page = QWidget(); box = QVBoxLayout(page); box.setContentsMargins(8, 8, 8, 8); box.setSpacing(8)
        box.addWidget(label('Önce silindirin ölçülerini girin. Çevrimde hareketleri bu silindir adıyla seçeceksiniz. Hücreye çift tıklayarak düzenleyin.', 'muted'))
        commands = QHBoxLayout()
        self.add_cylinder_button = button('+ Silindir', self.add_cylinder)
        self.remove_cylinder_button = button('Seçiliyi sil', self.remove_cylinder)
        commands.addWidget(self.add_cylinder_button); commands.addWidget(self.remove_cylinder_button); commands.addStretch(1)
        box.addLayout(commands)
        self.cylinder_advanced = QCheckBox('Verim ve burkulma ayarlarını göster')
        self.cylinder_advanced.toggled.connect(self.show_cylinder_advanced)
        box.addWidget(self.cylinder_advanced)
        self.cylinder_table = _table([title for _, title, _ in CYL_COLUMNS], elastic=7, defaults={0: 104}); self.cylinder_table.setMinimumHeight(120)
        self.cylinder_table.setMaximumHeight(220)
        self.show_cylinder_advanced(False)
        self.cylinder_table.cellChanged.connect(self.changed)
        self.cylinder_table.itemSelectionChanged.connect(self.update_cylinder_check)
        box.addWidget(self.cylinder_table, 1)
        check_page = QWidget(); check_box = QVBoxLayout(check_page); check_box.setContentsMargins(0,0,0,0)
        check_box.addWidget(label('Seçili silindiri bağımsız inceler. Buradaki hız ve kuvvet çevrim fazlarını değiştirmez.', 'muted'))
        check = QHBoxLayout(); check.setSpacing(24)
        form = QFormLayout()
        self.point = {}
        for key, title, unit in (('kind', 'Hareket', {k: KIND[k] for k in ('extend', 'retract', 'regenerate')}),
                                 ('pressure', 'Çalışma basıncı · bar', 'bar'), ('force', 'Gerekli kuvvet · kN', 'kN'),
                                 ('speed', 'Hız · mm/s', 'mm/s'), ('travel', 'Hareket boyu · mm', 'mm'),
                                 ('back_pressure', 'Karşı basınç · bar', 'bar')):
            widget = self.field('point.' + key, title, unit, '')
            form.addRow(title, widget); self.point[key] = widget
        check.addLayout(form, 1)
        self.cylinder_result = _table(['Büyüklük', 'Değer']); self.cylinder_result.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cylinder_result.setMinimumHeight(180)
        check.addWidget(self.cylinder_result, 1)
        check_box.addLayout(check)
        self.cylinder_check_section = Disclosure('Seçili silindiri ayrıca kontrol et', check_page)
        box.addWidget(self.cylinder_check_section); box.addStretch(1)
        return scroll(page)

    def show_cylinder_advanced(self, visible):
        for col in range(5, len(CYL_COLUMNS)):
            self.cylinder_table.setColumnHidden(col, not visible)

    def build_phases(self):
        page = QWidget(); box = QVBoxLayout(page); box.setContentsMargins(8, 8, 8, 8); box.setSpacing(8)
        box.addWidget(label('Her satır sıradaki bir işlemdir. Hareket için hız veya süre girin. Bekleme için yalnız süre girin.', 'muted'))
        commands = QHBoxLayout()
        for text, callback in (('Hareket ekle', self.add_phase), ('Kopyala', lambda: self.add_phase(copy=True)), ('Sil', self.remove_phase),
                               ('↑', lambda: self.move_phase(-1)), ('↓', lambda: self.move_phase(1))):
            control = button(text, callback)
            if text in ('↑', '↓'):
                control.setFixedWidth(32)
            commands.addWidget(control)
        commands.addStretch(1); box.addLayout(commands)
        entry = QHBoxLayout()
        entry.addWidget(label('Seçili hareketi tanımlama', 'muted'))
        self.phase_input_method = QComboBox()
        self.phase_input_method.addItem('Hız gir — süre hesaplansın', 'speed')
        self.phase_input_method.addItem('Süre gir — hız hesaplansın', 'duration')
        self.phase_input_method.setAccessibleName('Seçili faz için hız veya süre girişi')
        self.phase_input_method.currentIndexChanged.connect(self.choose_phase_input)
        entry.addWidget(self.phase_input_method); entry.addStretch(1); box.addLayout(entry)
        self.phase_table = _table([title for _, title, _ in PHASE_COLUMNS], defaults={1: 96, 2: 170}); self.phase_table.setMinimumHeight(150)
        self.phase_table.cellChanged.connect(self.changed)
        self.phase_table.itemSelectionChanged.connect(self.update_phase_input)
        box.addWidget(self.phase_table, 1)
        box.addWidget(label('Faz sonuçları', 'section'))
        self.phase_results = _table(['Faz', 'Konum · mm', 'Süre · s', 'Gerekli basınç · bar', 'Gerekli debi · L/min',
                                     'Besleme basıncı · bar', 'Mil gücü · kW', 'Karşılanıyor'])
        self.phase_results.setEditTriggers(QAbstractItemView.NoEditTriggers); self.phase_results.setMinimumHeight(140)
        box.addWidget(self.phase_results, 1)
        return page

    def build_results(self):
        page = QWidget(); box = QVBoxLayout(page); box.setContentsMargins(8, 8, 8, 8); box.setSpacing(8)
        reports = QHBoxLayout()
        self.excel_button = button('Excel raporu…', lambda: self.export('excel'))
        self.json_button = button('JSON…', lambda: self.export('json'))
        self.pdf_button = button('PDF raporu…', self.export_pdf, primary=False)
        self.cancel_pdf_button = button('PDF işlemini durdur', self.cancel_pdf); self.cancel_pdf_button.hide()
        self.report_status = label('', 'muted')
        for widget in (self.excel_button, self.json_button, self.pdf_button, self.cancel_pdf_button):
            reports.addWidget(widget)
        reports.addWidget(self.report_status, 1)
        box.addLayout(reports)
        charts = QHBoxLayout(); charts.setSpacing(8)
        self.charts = {'pressure': StepChart('Gerekli basınç', 'bar'), 'flow': StepChart('Gerekli debi', 'L/min'),
                       'shaft_power': StepChart('Pompa mil gücü', 'kW')}
        for chart in self.charts.values():
            chart.appearance = self.context.appearance
            charts.addWidget(chart, 1)
        box.addLayout(charts)
        self.motion_chart = MotionStrip()
        self.motion_chart.appearance = self.context.appearance
        box.addWidget(self.motion_chart)
        box.addWidget(label('Mil gücü elektrik şebekesinden çekilen güç değildir. Basınç/debi eğrileri ihtiyaçtır, pompa beslemesi değildir.', 'muted'))
        self.rows_table = _table(['Sonuç', 'Değer', 'Birim']); self.rows_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.rows_table.setMinimumHeight(220)
        box.addWidget(self.rows_table, 1)
        self.assumptions = label('', 'muted')
        box.addWidget(Disclosure('Varsayımlar ve kapsam', self.assumptions))
        return scroll(page)

    def build_summary(self):
        panel = QWidget(); box = QVBoxLayout(panel); box.setContentsMargins(8, 0, 0, 0); box.setSpacing(6)
        self.headline = label('—', 'result'); box.addWidget(self.headline)
        self.status_note = label('', 'muted'); box.addWidget(self.status_note)
        self.status_note.setTextFormat(Qt.PlainText)
        self.fix_button = button('İlgili ayara git →', self.focus_first_problem)
        self.fix_button.hide(); box.addWidget(self.fix_button)
        self.summary_table = _table(['Özet', 'Değer']); self.summary_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        fit_columns(self.summary_table,elastic=0,minimum=120,defaults={1:110},autofit=())
        self.summary_table.setMinimumHeight(300); self.summary_table.setMaximumHeight(330)
        box.addWidget(self.summary_table)
        box.addWidget(section_header('Uyarılar'))
        self.issue_list = IssueList(); self.issue_list.setWordWrap(True); self.issue_list.setAccessibleName('Hesap uyarıları')
        self.issue_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.issue_list.setTextElideMode(Qt.ElideNone); self.issue_list.setResizeMode(QListWidget.Adjust)
        self.issue_list.itemActivated.connect(self.focus_issue); self.issue_list.itemClicked.connect(self.focus_issue)
        box.addWidget(self.issue_list, 1)
        panel.setMinimumWidth(280)
        return panel

    # ----------------------------------------------------------------- project <-> widgets
    def restore_project(self):
        text = self.settings.get('hydraulic_unit_project')
        if isinstance(text, str):
            try:
                return serialization.loads(text), False
            except Exception:
                pass
        return practical_project(M.Project(), PracticalInputs()), True

    def set_widget(self, key, value):
        widget, unit, _ = self.fields[key]
        if isinstance(widget, QComboBox):
            widget.setCurrentIndex(max(widget.findData(value), 0))
        elif isinstance(widget, QCheckBox):
            widget.setChecked(bool(value))
        elif unit == 'list':
            widget.setText('; '.join(fmt(v) for v in value))
            widget._shown = (widget.text(), value)
        elif unit == 'text':
            widget.setText(str(value))
        else:
            name = key.split('.')[-1]
            widget.setText('' if value is None else fmt(from_si(value, unit, SI.get(name, unit)), 6))
            widget._shown = (widget.text(), value)     # untouched text reads back the exact stored SI value

    def populate(self, *, reset_point=True, reset_pump=True):
        self.loading = True
        try:
            p = self.project
            self.name.setText(p.name); self.units.setCurrentIndex(max(self.units.findData(p.display_units), 0))
            for section in ('pump', 'pipe', 'oil', 'thermal', 'accumulator'):
                for name, *_ in FORMS[section]:
                    self.set_widget(f'{section}.{name}', getattr(getattr(p, section), name))
            for name, *_ in FORMS['project']:
                self.set_widget(f'project.{name}', getattr(p, name))
            if reset_point:
                point = M.CylinderOperatingPoint()
                for name in self.point:
                    self.set_widget('point.' + name, getattr(point, name))
            self.fill_table(self.cylinder_table, CYL_COLUMNS, p.cylinders)
            self.fill_table(self.phase_table, PHASE_COLUMNS, p.phases)
            self.quick.populate(p, reset_pump=reset_pump)
        finally:
            self.loading = False
        self.sync_optional_controls()

    def fill_table(self, table, columns, items):
        table.blockSignals(True)
        for row in range(table.rowCount()):            # drop old row editors now, not at the next deferred delete
            for col in range(table.columnCount()):
                widget = table.cellWidget(row, col)
                if widget is not None:
                    widget.hide(); table.removeCellWidget(row, col)
        table.setRowCount(len(items))
        for row, item in enumerate(items):
            for col, (name, _, unit) in enumerate(columns):
                value = getattr(item, name)
                if isinstance(unit, dict) or unit == 'cyl':
                    combo = QComboBox(); combo.setMinimumWidth(0)       # never wider than its column
                    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); combo.setMinimumContentsLength(2)
                    options = unit if isinstance(unit, dict) else {c.id: c.id for c in self.project.cylinders}
                    for key, text in options.items():
                        combo.addItem(text, key)
                    combo.setCurrentIndex(max(combo.findData(value), 0))
                    combo.currentIndexChanged.connect(self.changed)
                    if table is self.phase_table and name == 'kind':
                        combo.currentIndexChanged.connect(lambda _, row=row: self.phase_kind_changed(row))
                    table.setCellWidget(row, col, combo)
                else:
                    text = str(value) if unit == 'text' else '' if value is None else fmt(from_si(value, unit, SI.get(name, unit)), 6)
                    cell = QTableWidgetItem(text); cell.setData(SHOWN, (text, value))
                    if unit != 'text':
                        cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    table.setItem(row, col, cell)
        table.blockSignals(False)
        if table is self.phase_table:
            self.configure_phase_cells()
            self.update_phase_input()

    def configure_phase_cells(self):
        """Hız/süre ve hareket/bekleme için yalnız kullanılabilir hücreler düzenlenir."""
        names = [c[0] for c in PHASE_COLUMNS]
        for row in range(self.phase_table.rowCount()):
            kind = self.phase_table.cellWidget(row,names.index('kind')).currentData()
            moving = kind in ('extend','retract','regenerate')
            for name in ('stroke','speed','duration','force','back_pressure'):
                item = self.phase_table.item(row,names.index(name))
                allowed = moving or name in ('duration','force','back_pressure') and kind == 'hold' or name == 'duration' and kind == 'idle'
                item.setFlags(item.flags() | Qt.ItemIsEditable if allowed else item.flags() & ~Qt.ItemIsEditable)
                item.setToolTip('Hareket boyu bu fazdaki mesafedir; toplam silindir stroku değildir.' if name == 'stroke' and moving
                    else 'Hız veya süre girin. Seçimi yukarıdaki menüden değiştirebilirsiniz.' if name in ('speed','duration') and moving
                    else 'Bu hareket türünde kullanılmıyor.' if not allowed else '')

    def update_phase_input(self):
        if not self.phase_table.rowCount(): return
        row = self._phase_index()
        names = [c[0] for c in PHASE_COLUMNS]
        kind = self.phase_table.cellWidget(row,names.index('kind')).currentData()
        speed = self.phase_table.item(row,names.index('speed')).text().strip()
        self.phase_input_method.blockSignals(True)
        self.phase_input_method.setCurrentIndex(0 if speed else 1)
        self.phase_input_method.setEnabled(kind in ('extend','retract','regenerate'))
        self.phase_input_method.blockSignals(False)

    def choose_phase_input(self, *args):
        if self.loading or not self.phase_table.rowCount(): return
        row = self._phase_index(); names = [c[0] for c in PHASE_COLUMNS]
        selected = self.phase_input_method.currentData()
        other = 'duration' if selected == 'speed' else 'speed'
        self.phase_table.blockSignals(True)
        self.phase_table.item(row,names.index(other)).setText('')
        item = self.phase_table.item(row,names.index(selected))
        self.phase_table.setCurrentCell(row,names.index(selected))
        self.phase_table.blockSignals(False)
        self.phase_table.editItem(item)
        self.changed()

    def phase_kind_changed(self, row):
        if self.loading: return
        names = [c[0] for c in PHASE_COLUMNS]
        kind = self.phase_table.cellWidget(row,names.index('kind')).currentData()
        if kind in ('hold','idle'):
            self.phase_table.item(row,names.index('speed')).setText('')
        if kind == 'idle':
            self.phase_table.item(row,names.index('force')).setText('0')
        self.configure_phase_cells(); self.update_phase_input()

    def read_value(self, key):
        widget, unit, _ = self.fields[key]
        if isinstance(widget, QComboBox):
            return widget.currentData()
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if unit == 'text':
            return widget.text()
        shown = getattr(widget, '_shown', None)
        if shown is not None and shown[0] == widget.text():
            return shown[1]
        if unit == 'list':
            parts = [part for part in widget.text().replace(',', '.').split(';') if part.strip()]
            try:
                return tuple(float(part) for part in parts)
            except ValueError:
                raise InputError(key, 'ζ değerlerini noktalı virgülle ayırın (ör. 1; 0,5).') from None
        try:
            value = parse(widget.text())
        except ValueError:
            raise InputError(key, 'Sayı girin (ondalık için virgül).') from None
        if value is None:
            return None
        return to_si(value, unit, SI.get(key.split('.')[-1], unit))

    def read_table(self, table, columns, factory, prefix):
        items = []
        for row in range(table.rowCount()):
            values = {}
            kind = table.cellWidget(row,2).currentData() if factory is M.Phase else None
            for col, (name, _, unit) in enumerate(columns):
                key = f'{prefix}.{row}.{name}'
                if factory is M.Phase and kind in ('hold','idle'):
                    if name == 'speed':
                        values[name] = None; continue
                    if name == 'stroke':
                        values[name] = self.project.phases[row].stroke if row < len(self.project.phases) else M.Phase().stroke
                        continue
                    if kind == 'idle' and name in ('force','back_pressure'):
                        values[name] = 0.; continue
                if isinstance(unit, dict) or unit == 'cyl':
                    values[name] = table.cellWidget(row, col).currentData(); continue
                cell = table.item(row, col); text = cell.text() if cell else ''
                if unit == 'text':
                    values[name] = text; continue
                shown = cell.data(SHOWN) if cell else None
                if shown and shown[0] == text and shown[1] is not None:
                    values[name] = shown[1]; continue
                try:
                    value = parse(text)
                except ValueError:
                    raise InputError(key, 'Sayı girin (ondalık için virgül).') from None
                values[name] = None if value is None else to_si(value, unit, SI.get(name, unit))
                if values[name] is None and name not in ('speed', 'duration'):
                    raise InputError(key, 'Değer gerekli.')
            items.append(factory(**values))
        return tuple(items)

    def build_project(self):
        sections = {}
        for section, cls in (('pump', M.Pump), ('pipe', M.Pipe), ('oil', M.Oil), ('thermal', M.Thermal), ('accumulator', M.Accumulator)):
            if section == 'accumulator' and not self.fields['accumulator.enabled'][0].isChecked():
                sections[section] = replace(self.project.accumulator, enabled=False)
                continue
            ignored = set()
            if section == 'pump':
                control = self.fields['pump.control'][0].currentData()
                if control != 'pressure': ignored.add('compensator_pressure')
                if control != 'power': ignored.add('power_limit')
            values = {name: getattr(getattr(self.project,section),name) if name in ignored else self.read_value(f'{section}.{name}')
                      for name, *_ in FORMS[section]}
            for name, value in values.items():
                if value is None and name not in ('diameter', 'precharge_pressure'):
                    raise InputError(f'{section}.{name}', 'Değer gerekli.')
            sections[section] = cls(**values)
        extra = {name: self.read_value(f'project.{name}') for name, *_ in FORMS['project']}
        for name in ('relief_factor', 'overload'):
            if extra[name] is None:
                raise InputError(f'project.{name}', 'Değer gerekli.')
        cylinders = self.read_table(self.cylinder_table, CYL_COLUMNS, M.Cylinder, 'cylinders')
        for index, cylinder in enumerate(cylinders):       # name the row of a cylinder-local error
            try:
                areas(cylinder); buckling(cylinder, 0)
            except InputError as error:
                raise InputError(f'cylinders.{index}.{error.field}', str(error)) from None
        phases = self.read_table(self.phase_table, PHASE_COLUMNS, M.Phase, 'phases')
        project = M.Project(name=self.name.text(), cylinders=cylinders, phases=phases,
                            display_units=self.units.currentData(), **sections, **extra)
        return self.quick.read_project(project)

    # ----------------------------------------------------------------- calculation
    def changed(self, *args):
        if self.loading:
            return
        if self.sender() is self.fields['pump.displacement'][0]:
            with QSignalBlocker(self.quick.auto_pump):
                self.quick.auto_pump.setChecked(False)
        self.edited = True
        self.sync_optional_controls()
        self.result = None
        self.headline.setText('Hesap güncelleniyor…')
        self.quick.invalidate_result()
        self.status_note.setText('Girdiler değişti. Sonuçlar yeniden hesaplanıyor; rapor almak için tamamlanmasını bekleyin.')
        self.refresh_actions()
        if not self.quick.pending:
            self.timer.start()

    def sync_optional_controls(self):
        control = self.fields['pump.control'][0].currentData()
        for field, mode in (('compensator_pressure','pressure'),('power_limit','power')):
            form, widget = self.optional_rows[field]
            widget.setEnabled(control == mode)
            form.setRowVisible(widget, control == mode)
        enabled = self.fields['accumulator.enabled'][0].isChecked()
        for name, *_ in FORMS['accumulator']:
            if name != 'enabled': self.fields['accumulator.'+name][0].setEnabled(enabled)

    def clear_invalid(self):
        for widget in self.invalid_widgets:
            try:
                widget.setProperty('invalid', False); widget.setToolTip(getattr(widget, '_tip', ''))
                widget.style().unpolish(widget); widget.style().polish(widget)
            except RuntimeError:
                pass
        for table in (self.cylinder_table, self.phase_table):
            blocked = table.blockSignals(True)   # marking is not an edit: no cellChanged → no recalculation loop
            for row in range(table.rowCount()):
                for col in range(table.columnCount()):
                    item = table.item(row, col)
                    if item is not None and item.data(Qt.UserRole):
                        item.setBackground(QColor(0, 0, 0, 0)); item.setToolTip(''); item.setData(Qt.UserRole, False)
            table.blockSignals(blocked)
        self.invalid_widgets = []

    def mark_invalid(self, field, message):
        """Outline the field an InputError names; tables colour the cell and select its tab."""
        parts = field.split('.')
        if parts[0] in ('cylinders', 'phases') and len(parts) >= 2 and parts[1].isdigit():
            table, columns, tab = ((self.cylinder_table, CYL_COLUMNS, 0) if parts[0] == 'cylinders'
                                   else (self.phase_table, PHASE_COLUMNS, 1))
            row = int(parts[1]); names = [c[0] for c in columns]
            col = names.index(parts[2]) if len(parts) > 2 and parts[2] in names else 0
            if row < table.rowCount():
                if parts[0] == 'cylinders' and col >= 5:
                    self.cylinder_advanced.setChecked(True)
                item = table.item(row, col)
                if item is not None:
                    blocked = table.blockSignals(True)   # colouring a cell must not count as an edit
                    item.setBackground(QColor(COLORS[self.context.appearance]['danger']).lighter(160 if self.context.appearance == 'light' else 60))
                    item.setToolTip(message); item.setData(Qt.UserRole, True)
                    table.blockSignals(blocked)
                widget = table.cellWidget(row, col)
                if widget is not None:
                    self._flag(widget, message)
            return tab
        key = field if field in self.fields else next((k for k in self.fields if k.split('.', 1)[-1] == field
                                                       or k == 'project.' + field), None)
        if key is None and parts[0] in ('pump', 'pipe', 'oil', 'thermal', 'accumulator'):
            return {'pump': 2, 'pipe': 3, 'oil': 3, 'thermal': 4, 'accumulator': 5}[parts[0]]
        if key is None:
            return None
        section, name = key.split('.',1)
        if name in ADVANCED.get(section,set()):
            self.advanced_sections[section].set_expanded(True)
        if section == 'point': self.cylinder_check_section.set_expanded(True)
        self._flag(self.fields[key][0], message)
        return {'pump': 2, 'project': 2, 'pipe': 3, 'oil': 3, 'thermal': 4, 'accumulator': 5, 'point': 0}.get(key.split('.')[0])

    def _flag(self, widget, message):
        widget._tip = widget.toolTip() if not widget.property('invalid') else getattr(widget, '_tip', '')
        widget.setProperty('invalid', True); widget.setToolTip(message)
        widget.style().unpolish(widget); widget.style().polish(widget)
        self.invalid_widgets.append(widget)

    def recalculate(self):
        self.timer.stop(); self.clear_invalid()
        was_pending = self.quick.pending
        was_edited = self.edited
        try:
            project = self.build_project()
            result = calculate_project(project)
            if was_pending and self.quick.auto_pump.isChecked():
                nominal=result.cycle['displacement']['nominal']
                if nominal is not None and project.pump.displacement!=nominal:
                    project=replace(project,pump=replace(project.pump,displacement=nominal))
                    result=calculate_project(project)
        except InputError as error:
            self.show_invalid(error); return
        previous = self.project
        self.project, self.result = project, result
        self.edited = False
        if was_pending:
            self.quick.fresh = False
            self.populate(reset_point=False, reset_pump=False)
        elif (previous.cylinders, previous.phases) != (project.cylinders, project.phases):
            self.quick.fresh = False
            self.quick.populate(project, reset_pump=False)
        elif was_edited:
            self.quick.fresh = False
        try:
            if not self.quick.fresh:
                self.settings.set('hydraulic_unit_project', serialization.dumps(project))
        except Exception:
            pass
        self.show_result()
        self.update_cylinder_check()

    def show_invalid(self, error):
        self.result = None
        self.problem_field = error.field
        tab = self.mark_invalid(error.field, str(error))
        self.quick.show_error(error, can_open_settings=tab is not None)
        self.headline.setText('Girdileri kontrol edin')
        self.status_note.setText(f'{error}\nDüzeltilecek alanı açmak için aşağıdaki düğmeyi kullanın.'); self.status_note.setProperty('role', 'error')
        self.fix_button.setVisible(tab is not None)
        self.status_note.style().unpolish(self.status_note); self.status_note.style().polish(self.status_note)
        for table in (self.summary_table, self.rows_table, self.phase_results, self.thermal_table, self.accumulator_table):
            table.setRowCount(0)
        self.issue_list.clear()
        for chart in self.charts.values():
            chart.set_values([], [])
        self.motion_chart.set_segments([])
        self.assumptions.setText('')
        self.refresh_actions()
        self.set_status(str(error), True)
        if tab is not None and self.tabs.currentIndex() != 6:
            self.tabs.tabBar().setTabTextColor(tab, QColor(COLORS[self.context.appearance]['danger']))

    def current_result_ready(self):
        return self.result is not None and self.quick.ready

    def refresh_actions(self):
        ready = self.current_result_ready() and self.pdf_job is None and not self.busy
        for widget in (self.excel_button, self.json_button, self.pdf_button):
            widget.setEnabled(ready)
            widget.setToolTip('' if ready else 'Geçerli bir sonuç gerekli.')
        self.save_button.setEnabled(self.current_result_ready() and not self.busy)
        self.recommended_pump.setEnabled(ready and self.result.cycle['displacement']['nominal'] is not None)
        for index in (0, 1):
            self.tabs.setTabEnabled(index, not self.quick.motion_pending)
        self.detail_notice.setText('Hareket satırlarını düzenlemek için temel ölçü ve süreleri önce hesaplayın.'
                                   if self.quick.motion_pending else '')
        self.detail_notice.setVisible(self.quick.motion_pending)
        self.quick.update_actions(self.result, self.busy, self.pdf_job is not None)

    def _rows(self, table, rows, tips=None):
        table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                item = QTableWidgetItem(value if isinstance(value, str) else fmt(value, 3))
                if c and not isinstance(value, str):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if tips and tips[r]:
                    item.setToolTip(tips[r])
                table.setItem(r, c, item)

    def show_result(self):
        r, p = self.result, self.project
        rows = result_rows(p, r)
        self.quick.show_result(p, r, rows)
        for index in range(self.tabs.count()):
            self.tabs.tabBar().setTabTextColor(index, QColor())
        cycle = r.cycle
        critical = [i for i in r.issues if i.severity == 'critical']
        self.headline.setText('Kritik kontrol yok' if r.feasible else f'{len(critical)} konu çözülmeli')
        notes = []
        if not cycle['demand_met']:
            notes.append('Pompa bazı fazlarda ihtiyacı karşılamıyor; sonuçlar senaryodur.')
        if r.thermal.get('status') == 'scenario_only':
            notes.append('Isı sonuçları gerçekleşmiş performans değil, varsayımsal senaryodur.')
        if p.pump.control != 'fixed' and p.pump.leakage_flow == 0:
            notes.append('Değişken pompanın basınçta bekleme hesabında ek kaçak sıfırdır.')
        notes.append('Uygunluk üretici veya ürün onayı değildir.')
        self.status_note.setText('\n'.join(notes))
        first = next((issue for issue in sorted(r.issues,key=lambda i: ('critical','warning','info').index(i.severity)) if issue.field),None)
        self.problem_field = first.field if first else None
        self.fix_button.setVisible(first is not None)
        self.status_note.setProperty('role', 'warning' if not cycle['demand_met'] or not r.feasible else 'muted')
        self.status_note.style().unpolish(self.status_note); self.status_note.style().polish(self.status_note)
        lookup = {label_: (value, unit) for label_, value, unit, _ in rows}
        short = {'Maksimum gerekli basınç':'Basınç ihtiyacı','Maksimum gerekli pompa debisi':'Pompa debisi ihtiyacı',
                 'Emniyet valfi ayarı':'Valf ayarı','Seçilen motor':'Motor seçimi',
                 'Nominal deplasman adayı':'Pompa hacmi','Gerekli soğutucu':'Soğutucu ihtiyacı'}
        summary = [(short.get(name,name), f"{fmt(lookup[name][0], 2)} {lookup[name][1].replace('cm3/rev', 'cm³/dev')}") for name in
                   ('Maksimum gerekli basınç', 'Maksimum gerekli pompa debisi', 'Emniyet valfi ayarı', 'Tepe mil gücü',
                    'Seçilen motor', 'Nominal deplasman adayı', 'Çevrim süresi', 'Gerekli soğutucu') if name in lookup]
        summary.insert(0, ('Pompa yeterli mi?', 'evet' if cycle['demand_met'] else 'hayır'))
        self._rows(self.summary_table, summary)
        self._rows(self.rows_table, [(label_, value, unit) for label_, value, unit, _ in rows],
                   tips=[formula for *_, formula in rows])
        entries = []
        for issue in sorted(r.issues, key=lambda i: ('critical', 'warning', 'info').index(i.severity)):
            title, token = SEVERITY.get(issue.severity, ('Uyarı', 'warning'))
            action = ACTIONS.get(issue.code,'')
            entries.append((f'{title} · {issue.message}' + (f'\n→ {action}' if action else ''), issue.field,
                            f'{issue.code}' + (f' · {issue.field}' if issue.field else ''),
                            QColor(COLORS[self.context.appearance][token if token != 'muted' else 'muted'])))
        current = [(self.issue_list.item(i).text(), self.issue_list.item(i).data(Qt.UserRole))
                   for i in range(self.issue_list.count())]
        if current == [(text, field) for text, field, _, _ in entries]:
            # Same issues (e.g. a theme change): recolour in place. Rebuilding the list here
            # crashed Qt natively on Windows (access violation in clear() during theme change).
            for i, (_, _, tip, colour) in enumerate(entries):
                self.issue_list.item(i).setForeground(colour); self.issue_list.item(i).setToolTip(tip)
        else:
            self.issue_list.clear()
            for text, field, tip, colour in entries:
                item = QListWidgetItem(text); item.setData(Qt.UserRole, field)
                item.setForeground(colour); item.setToolTip(tip)
                self.issue_list.addItem(item)
            self.issue_list.reflow()
        phase_rows = []
        for f in cycle['phases']:
            phase_rows.append((f.name, f'{fmt(f.start_position * 1000, 1)} → {fmt(f.end_position * 1000, 1)}', f.duration,
                               convert(f.pressure, 'Pa', 'bar'), convert(f.flow, 'm3/s', 'L/min'),
                               convert(f.supply_pressure, 'Pa', 'bar'), f.shaft_power / 1000, 'evet' if f.feasible else 'hayır'))
        self._rows(self.phase_results, phase_rows)
        durations = [f.duration for f in cycle['phases']]
        pressure_unit, flow_unit = ('psi', 'gpm') if p.display_units == 'us' else ('bar', 'L/min')
        self.charts['pressure'].unit = pressure_unit
        self.charts['flow'].unit = flow_unit
        self.charts['pressure'].set_values(durations, [convert(f.pressure, 'Pa', pressure_unit) for f in cycle['phases']])
        self.charts['flow'].set_values(durations, [convert(f.flow, 'm3/s', flow_unit) for f in cycle['phases']])
        self.charts['shaft_power'].set_values(durations, [f.shaft_power / 1000 for f in cycle['phases']])
        single_cylinder = len(p.cylinders) == 1
        self.motion_chart.setVisible(single_cylinder)
        self.motion_chart.set_segments(
            [(f.name, f.duration, f.start_position * 1000, f.end_position * 1000, f.feasible)
             for f in cycle['phases']] if single_cylinder else [])
        t = r.thermal
        self._rows(self.thermal_table, [
            ('Durum', 'yalnız senaryo' if t.get('status') == 'scenario_only' else 'hesaplandı'),
            ('Gerekli başlangıç yağı · L', t['required_initial_oil_volume'] * 1000),
            ('Mevcut başlangıç yağı · L', t['usable_volume'] * 1000),
            ('Çevrimde en düşük yağ hacmi · L', t['minimum_oil_volume'] * 1000),
            ('Çevrimde en yüksek yağ hacmi · L', t['maximum_oil_volume'] * 1000),
            ('Isı atan yüzey · m²', t['exposed_area']), ('Ortalama ısı yükü · kW', t['average_loss'] / 1000),
            ('Soğutucusuz denge · °C', convert(t['equilibrium_temperature'], 'K', '°C')), ('Gerekli soğutucu · kW', t['cooler_power'] / 1000)])
        a = r.accumulator
        self._rows(self.accumulator_table, [('Durum', 'Kullanılmıyor — isteğe bağlı hesap kapalı')] if a.get('status') == 'disabled' else [
            ('Gerekli gaz hacmi · L', a['required_volume'] * 1000),
            ('Nominal hacim adayı · L', None if a['nominal_volume'] is None else a['nominal_volume'] * 1000),
            ('Ön dolum · bar (gösterge)', convert(a['precharge_pressure'], 'Pa', 'bar')),
            ('En düşük basınç · bar (gösterge)', convert(p.accumulator.minimum_pressure, 'Pa', 'bar')),
            ('En yüksek basınç · bar (gösterge)', convert(p.accumulator.maximum_pressure, 'Pa', 'bar'))])
        self.assumptions.setText('\n'.join('• ' + text for text in r.assumptions))
        self._result_appearance = self.context.appearance
        self.refresh_actions()
        self.set_status('Hesap güncel · ' + ('kritik kontrol yok' if r.feasible else 'kritik uyarılar var'),
                        tone='success' if r.feasible else 'warning')

    def update_cylinder_check(self):
        if self.loading or self.project is None:
            return
        rows = self.cylinder_table.selectionModel().selectedRows() if self.cylinder_table.selectionModel() else []
        index = rows[0].row() if rows else 0
        if not self.project.cylinders:
            return
        cylinder = self.project.cylinders[min(index, len(self.project.cylinders) - 1)]
        try:
            values = {name: self.read_value('point.' + name) for name in self.point}
            if values['speed'] is None:
                raise InputError('point.speed', 'Hız gerekli.')
            check = calculate_cylinder(cylinder, M.CylinderOperatingPoint(**values, duration=None))
        except InputError as error:
            field = error.field if error.field.startswith('point.') else 'point.' + error.field
            if field in self.fields:
                self._flag(self.fields[field][0], str(error))
            self.cylinder_result.setRowCount(0); return
        b = check['buckling']
        if values['kind'] == 'regenerate':
            dimensions = [('Gerekli mil Ø (teorik) · mm', check['required_regenerative_rod'] * 1000),
                          ('Nominal mil Ø · mm', None if check['nominal_regenerative_rod'] is None
                           else check['nominal_regenerative_rod'] * 1000)]
        else:
            dimensions = [('Gerekli piston Ø (teorik) · mm', None if check['theoretical_bore'] is None
                           else check['theoretical_bore'] * 1000),
                          ('Nominal piston Ø · mm', None if check['nominal_bore'] is None else check['nominal_bore'] * 1000)]
        self._rows(self.cylinder_result, [
            ('Silindir', cylinder.id), ('Piston alanı · cm²', check['piston_area'] * 1e4), ('Halka alanı · cm²', check['annular_area'] * 1e4),
            ('Alan oranı φ', check['area_ratio']), ('Bu basınçta kuvvet · kN', check['force'] / 1000),
            ('Gerekli basınç · bar', convert(check['required_pressure'], 'Pa', 'bar')),
            ('Debi · L/min', convert(check['flow'], 'm3/s', 'L/min')), ('Süre · s', check['duration']),
            *dimensions,
            ('Narinlik λ (sınır λg)', f"{b['slenderness']:.0f} ({b['slenderness_limit']:.0f})"),
            ('Kritik burkulma kuvveti · kN', b['critical_force'] / 1000),
            ('Burkulma yöntemi', 'Euler' if b['method'] == 'euler' else 'Tetmajer'),
            ('Burkulma emniyeti', b['safety']), ('Burkulma kontrolü (≥ 3,5)', 'geçti' if b['passed'] else 'kaldı')])

    # ----------------------------------------------------------------- table commands
    def _commit(self):
        """Apply the current table text to the project when it is valid (adding rows keeps edits)."""
        try:
            self.project = self.build_project()
            return True
        except InputError as error:
            self.show_invalid(error)
            return False

    def add_cylinder(self):
        if not self._commit(): return
        ids = {c.id for c in self.project.cylinders}
        n = len(ids) + 1
        while f'C{n}' in ids:
            n += 1
        self.project = replace(self.project, cylinders=self.project.cylinders + (M.Cylinder(id=f'C{n}'),))
        self.populate(); self.recalculate()

    def remove_cylinder(self):
        rows = self.cylinder_table.selectionModel().selectedRows()
        if not rows or len(self.project.cylinders) <= 1:
            self.set_status('En az bir silindir gerekli.', True); return
        if not self._commit(): return
        index = rows[0].row()
        cylinders = tuple(c for i, c in enumerate(self.project.cylinders) if i != index)
        self.project = replace(self.project, cylinders=cylinders)
        self.populate(); self.recalculate()

    def _phase_index(self):
        rows = self.phase_table.selectionModel().selectedRows()
        return rows[0].row() if rows else len(self.project.phases) - 1

    def add_phase(self, copy=False):
        if not self._commit(): return
        index = self._phase_index(); phases = list(self.project.phases)
        phase = phases[index] if copy and phases else M.Phase(cylinder_id=self.project.cylinders[0].id)
        phases.insert(index + 1, replace(phase, name=phase.name + (' (kopya)' if copy else '')) if copy else phase)
        self.project = replace(self.project, phases=tuple(phases)); self.populate(); self.recalculate()
        self.phase_table.selectRow(index + 1)

    def remove_phase(self):
        if len(self.project.phases) <= 1:
            self.set_status('En az bir faz gerekli.', True); return
        if not self._commit(): return
        index = self._phase_index()
        self.project = replace(self.project, phases=tuple(p for i, p in enumerate(self.project.phases) if i != index))
        self.populate(); self.recalculate()

    def move_phase(self, step):
        if not self._commit(): return
        index = self._phase_index(); target = index + step
        phases = list(self.project.phases)
        if not 0 <= target < len(phases):
            return
        phases[index], phases[target] = phases[target], phases[index]
        self.project = replace(self.project, phases=tuple(phases)); self.populate(); self.recalculate()
        self.phase_table.selectRow(target)

    # ----------------------------------------------------------------- helper actions (explicit, never automatic)
    def apply_pump_defaults(self):
        pump = pump_for_type(self.fields['pump.kind'][0].currentData())
        for name in ('volumetric_efficiency', 'mechanical_efficiency', 'max_pressure'):
            self.set_widget(f'pump.{name}', getattr(pump, name))
        self.changed(); self.set_status('Tipik pompa değerleri yazıldı (örnek; üretici verisi değildir).')

    def apply_recommended_velocity(self):
        role = self.fields['pipe.role'][0].currentData()
        pressure = self.result.cycle['max_pressure'] if self.result is not None else 0.
        low, high = recommended_velocity(role, pressure)
        self.set_widget('pipe.min_velocity', low); self.set_widget('pipe.max_velocity', high)
        self.set_widget('pipe.target_velocity', (low + high) / 2)
        self.changed(); self.set_status(f'Önerilen hız aralığı yazıldı: {fmt(low)}–{fmt(high)} m/s (başlangıç önerisi).')

    def apply_oil_grade(self):
        grade = self.fields['oil.grade'][0].currentData()
        if grade not in OIL_EXAMPLES:
            self.set_status('Kullanıcı yağında ν40/ν100 değerlerini veri sayfasından girin.', True); return
        oil = oil_for_grade(grade)
        for name in ('nu40', 'nu100', 'source'):
            self.set_widget(f'oil.{name}', getattr(oil, name))
        self.changed()

    def focus_issue(self, item):
        self.navigate_to_field(item.data(Qt.UserRole) or '')

    def focus_first_problem(self):
        self.navigate_to_field(self.problem_field or '')

    def navigate_to_field(self, field):
        """Uyarıdaki ayarı açar; geçerli girdiyi kırmızı hata olarak işaretlemez."""
        field = field.removeprefix('project.') if field not in self.fields else field
        parts = field.split('.')
        tab = {'cylinders':0,'phases':1,'pump':2,'project':2,'pipe':3,'oil':3,'thermal':4,'accumulator':5,'point':0}.get(parts[0])
        key = field if field in self.fields else next((k for k in self.fields if k == 'project.'+field),None)
        if key:
            section,name = key.split('.',1)
            tab = {'pump':2,'project':2,'pipe':3,'oil':3,'thermal':4,'accumulator':5,'point':0}[section]
        self.open_detailed(6 if tab is None else tab)
        if key:
            if name in ADVANCED.get(section,set()):
                self.advanced_sections[section].set_expanded(True)
            if section == 'point':
                self.cylinder_check_section.set_expanded(True)
            widget = self.fields[key][0]
            self.tabs.widget(tab).ensureWidgetVisible(widget)
            widget.setFocus()
        elif parts[0] in ('cylinders','phases') and len(parts)>1 and parts[1].isdigit():
            table = self.cylinder_table if parts[0] == 'cylinders' else self.phase_table
            row = min(int(parts[1]),table.rowCount()-1)
            if parts[0] == 'cylinders': self.cylinder_advanced.setChecked(True)
            if row >= 0: table.selectRow(row); table.setFocus()

    # ----------------------------------------------------------------- files
    def open_project(self):
        self.guard_unsaved('Başka proje açmadan', self._open_project)

    def _open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Hidrolik proje aç', '', 'Hidrolik ünite (*.gwhyd)')
        if path:
            self.load_path(path)

    def load_example(self):
        self.guard_unsaved('Örneği açmadan', self._load_example)

    def _load_example(self):
        self.load_path(Path(__file__).resolve().parents[2] / 'examples' / 'ornek_pres_unitesi.gwhyd')

    def load_path(self, path):
        try:
            project = serialization.load(path)
        except (OSError, ValueError) as error:
            self.set_status(f'Proje açılamadı: {error}', True); return
        self._apply_loaded_project(project, Path(path))
        self.mark_project_saved()
        self.set_status(f'Proje açıldı: {self.path.name}')

    def _apply_loaded_project(self, project, path):
        self.project, self.path = project, path
        self.quick.fresh = False
        self.populate(); self.recalculate()

    def save_project(self):
        if self.edited or self.quick.pending:
            self.recalculate()
        if not self.current_result_ready():
            return
        name = str(self.path or (self.project.name + '.gwhyd'))
        path, _ = QFileDialog.getSaveFileName(self, 'Hidrolik projeyi kaydet', name, 'Hidrolik ünite (*.gwhyd)')
        if not path:
            return
        if not path.lower().endswith('.gwhyd'):
            path += '.gwhyd'
        try:
            serialization.save(self.project, path)
        except (OSError, ValueError) as error:
            self.set_status(f'Kaydedilemedi: {error}', True); return
        self.path = Path(path); self.mark_project_saved(); self.set_status(f'Proje kaydedildi: {Path(path).name}')

    def export(self, kind):
        if not self.current_result_ready() or not self.can_start():
            return
        suffix, title = ('xlsx', 'Excel (*.xlsx)') if kind == 'excel' else ('json', 'JSON (*.json)')
        path, _ = QFileDialog.getSaveFileName(self, 'Raporu kaydet', f'{self.project.name}.{suffix}', title)
        if not path:
            return
        from .report.export import export_excel, export_json
        writer = export_excel if kind == 'excel' else export_json
        project, result = self.project, self.result

        def run(events, stop):
            writer(project, result, path, stop=stop)
            events.put(('hydraulic_report', path))
        self.set_status('Rapor hazırlanıyor…'); self.jobs.start(self, run)

    def handle_events(self, events):
        for kind, value in events:
            if kind == 'hydraulic_report':
                self.set_status(f'Rapor kaydedildi: {Path(value).name}')
        super().handle_events(events)

    def export_pdf(self):
        if not self.current_result_ready() or self.pdf_job is not None or self.busy:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'PDF raporu kaydet', f'{self.project.name}.pdf', 'PDF (*.pdf)')
        if not path:
            return
        from .report.export import create_pdf_job
        job = create_pdf_job(self.project, self.result, path, parent=self)
        job.progress.connect(lambda page, total: self.report_status.setText(f'PDF: sayfa {page}/{total}'))
        job.progress.connect(lambda page,total:self.quick.status.setText(f'PDF raporu hazırlanıyor: {page}/{total} sayfa'))
        job.finished.connect(self.pdf_finished); job.failed.connect(self.pdf_failed)
        self.pdf_job = job; self.cancel_pdf_button.show(); self.refresh_actions()
        self.report_status.setText('PDF hazırlanıyor…'); job.start()

    def _pdf_done(self):
        job, self.pdf_job = self.pdf_job, None
        if job is not None:
            job.deleteLater()
        self.cancel_pdf_button.hide(); self.refresh_actions()

    def pdf_finished(self, path):
        self._pdf_done(); self.report_status.setText(''); self.set_status(f'PDF raporu kaydedildi: {Path(path).name}')

    def pdf_failed(self, message):
        self._pdf_done(); self.report_status.setText(''); self.set_status(message, True)

    def cancel_pdf(self):
        if self.pdf_job is not None:
            self.pdf_job.cancel()

    def set_busy(self, busy):
        super().set_busy(busy)
        if hasattr(self, 'excel_button'):
            self.refresh_actions()

    def theme_changed(self):
        if hasattr(self,'quick'):self.quick.apply_theme()
        for chart in getattr(self, 'charts', {}).values():
            chart.appearance = self.context.appearance; chart.update()
        if hasattr(self, 'motion_chart'):
            self.motion_chart.appearance = self.context.appearance; self.motion_chart.update()
        if self.result is not None and self._result_appearance != self.context.appearance:
            self.show_result()
