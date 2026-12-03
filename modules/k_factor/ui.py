"""Embedded manual SheetMetal assignment, independent calculations and verified jobs."""

import json
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QTabWidget, QTableView, QHBoxLayout, QSplitter,
                              QStackedWidget, QWidget, QVBoxLayout)

from modules.k_factor.rules import (ManualAssignment, AssignmentTable, Recipe, calculate, number,
                            MATERIALS, DIE_OPENINGS, PUNCH_RADII, TOOL_ANGLES, ba_from_outside_dimensions)
from gui_qt.components import BasePage, ValueForm, ResultsPanel, card, scroll, button, label, configure_view
from gui_qt.models import TableModel, Column
from gui_qt.diagrams import EngineeringDiagram
from gui_qt.calculations import pane
from gui_qt.theme import ROW_HEIGHT
from shared.settings import strict_loads
from modules.k_factor.tooling_diagram import draw_tooling, PUNCH_TYPES, DIE_TYPES


class HelperWorkspace(QStackedWidget):
    """Keep a live preview beside the form, or above it on narrow windows."""

    def __init__(self, inputs, preview):
        super().__init__()
        self.inputs, self.preview = inputs, preview
        self.input_scroll, self.preview_scroll = scroll(inputs), scroll(preview)
        self.wide = QSplitter(Qt.Horizontal)
        self.wide.addWidget(self.input_scroll)
        self.wide.addWidget(self.preview_scroll)
        self.wide.setChildrenCollapsible(False)
        self.wide.setStretchFactor(0, 2)
        self.wide.setStretchFactor(1, 3)
        self.column = QWidget()
        self.column_layout = QVBoxLayout(self.column)
        self.column_layout.setContentsMargins(0, 0, 0, 0)
        self.column_scroll = scroll(self.column)
        self.addWidget(self.wide)
        self.addWidget(self.column_scroll)
        self.compact = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = event.size().width() < 940
        if compact != self.compact:
            self.compact = compact
            if compact:
                self.input_scroll.takeWidget()
                self.preview_scroll.takeWidget()
                self.column_layout.addWidget(self.preview)
                self.column_layout.addWidget(self.inputs)
                self.setCurrentWidget(self.column_scroll)
            else:
                self.column_layout.removeWidget(self.preview)
                self.column_layout.removeWidget(self.inputs)
                self.input_scroll.setWidget(self.inputs)
                self.preview_scroll.setWidget(self.preview)
                self.setCurrentWidget(self.wide)
                self.wide.setSizes([round(event.size().width() * .40), round(event.size().width() * .60)])
            self.preview.show()
            self.inputs.show()


class KrPage(BasePage):
    def __init__(self, context):
        super().__init__(context, 'K faktörü / yarıçap', 'Kalınlığa göre K faktörü ve iç yarıçap girin; montajdaki sac parçalara yazın.')
        self.preview = False
        self.pending_apply = None
        self.summary = None
        self.scan_button = self.action('Montajı tara', self.scan)
        self.apply_button = self.action('Montaja K/R uygula', self.apply, primary=True)
        self.stop_button = self.action('Durdur', self.stop, locked=False)
        self.stop_button.setEnabled(False)
        self.tabs = QTabWidget()
        # Assignment on the left, a short how-to card on the right, so the
        # tab reads as a finished page instead of a narrow form over empty space.
        manual = QWidget()
        manual_layout = QHBoxLayout(manual)
        manual_layout.setContentsMargins(0, 4, 0, 0)
        manual_layout.setSpacing(16)
        assignment, body = pane('Sac kalınlığı → K / R ataması')
        assignment.setMaximumWidth(660)
        manual_layout.addWidget(assignment, 3)
        first = {key: str(self.settings.get('kr_manual_' + field, default))
                 for key, field, default in (('thickness', 'thickness', '2'), ('k', 'k', ''), ('r', 'r', ''))}
        try:
            saved_rows = strict_loads(self.settings.get('kr_manual_rows', '[]'))
        except (ValueError, TypeError):
            saved_rows = []
        rows = [first] + [{key: str(row.get(key, '')) for key in ('thickness', 'k', 'r')}
                           for row in saved_rows if isinstance(row, dict)] if isinstance(saved_rows, list) else [first]
        self.rows_model = TableModel((Column('Sac kalınlığı · mm', 'thickness'), Column('K faktörü · 0–1', 'k'),
                                      Column('İç yarıçap R · mm', 'r')), rows, editable=('thickness', 'k', 'r'))
        self.rows = configure_view(QTableView())
        self.rows.setSortingEnabled(False)
        self.rows.setModel(self.rows_model)
        # Three short numeric columns: keep the grid compact instead of page-wide.
        self.rows.setMaximumWidth(640)
        for column, width in enumerate((200, 200)): self.rows.setColumnWidth(column, width)
        self.rows_model.edited.connect(self.persist_rows)
        self.rows_model.rowsInserted.connect(self.fit_assignment_rows)
        self.rows_model.modelReset.connect(self.fit_assignment_rows)
        self.fit_assignment_rows()
        body.addWidget(label('Her sac kalınlığı için K faktörünü ve iç yarıçapı girin.', 'muted'))
        body.addWidget(self.rows)
        actions = QHBoxLayout()
        self.add_row = button('Satır ekle', self.add_assignment)
        self.remove_row = button('Seçili satırı sil', self.remove_assignment)
        actions.addWidget(self.add_row)
        actions.addWidget(self.remove_row)
        actions.addStretch()
        body.addLayout(actions)
        self.save_form = ValueForm(self.settings, 'kr_')
        self.save_files = self.save_form.check('save', 'Parça dosyalarını kaydet', False, persist=False)
        body.addWidget(self.save_form)
        body.addWidget(label('Yalnız ana Sac-Levha K faktörü ve iç yarıçapı değiştirilir. Kalınlık ve özel alt büküm ayarları korunur. Büküm tablosundan değer alınmaz.', 'muted'))
        body.addStretch(1)
        manual_layout.addWidget(self.how_to_card(), 2, Qt.AlignTop)
        self.tabs.addTab(manual, 'Manuel K / R')
        helper, helper_body = pane('Hesap yardımı · atamadan bağımsız')
        helper_body.setContentsMargins(0, 4, 8, 0)
        self.helper = ValueForm(self.settings, 'kr_')
        self.helper.combo('material', 'Malzeme', [item.label for item in MATERIALS])
        from shared.materials import GRADES
        self.helper.combo('grade', 'Malzeme kalitesi · atölye tablosu', [grade.name for grade in GRADES], 'S235JR', editable=True)
        self.helper.combo('punch_type', 'Üst bıçak türü', PUNCH_TYPES)
        self.helper.combo('die_type', 'Alt kalıp türü', DIE_TYPES)
        self.helper.combo('punch', 'Üst bıçak uç R · mm', [str(value) for value in PUNCH_RADII], '1', editable=True)
        self.helper.combo('die', 'Kalıp V açıklığı · mm', ['Otomatik (8 × t)'] + [str(value) for value in DIE_OPENINGS], editable=True)
        self.helper.combo('punch_angle', 'Üst bıçak açısı · °', [str(x) for x in TOOL_ANGLES], '85', editable=True)
        self.helper.combo('die_angle', 'Alt kalıp açısı · °', [str(x) for x in TOOL_ANGLES], '85', editable=True)
        for key, title, default in (('thickness', 'Numune kalınlığı · mm', '2'), ('angle', 'Düz sactan büküm açısı · °', '90'),
                                     ('radius', 'Ölçülmüş iç R · mm (isteğe bağlı)', ''), ('ba', 'Ölçülmüş BA · mm', ''),
                                     ('outside_a', 'Dış ölçü A · mm', ''), ('outside_b', 'Dış ölçü B · mm', ''),
                                     ('flat', 'Ölçülmüş açınım boyu · mm', '')):
            self.helper.text(key, title, default)
        self.helper.combo('method', 'Hesap yöntemi', ('Tablo', 'BA ölçümü'))
        self.helper.text('springback', 'Ölçülen yaylanma · ° (isteğe bağlı)', '')
        self.helper.text('measured_by', 'Ölçen', '')
        helper_body.addWidget(self.helper)
        helper_body.addWidget(label('Üst bıçak / kalıp türü çizimin gövde biçimini seçer. '
                                   'Uç R, V açıklığı ve açılar girilen değerlerden alınır.', 'muted'))
        helper_body.addStretch()
        tooling, tooling_body = pane('Abkant takım kesiti')
        tooling_body.setContentsMargins(8, 4, 0, 0)
        self.tool_diagram = EngineeringDiagram(width=800, height=520)
        self.tool_diagram.setMinimumHeight(360)
        self.tool_diagram.setMaximumHeight(520)
        self.tool_diagram.setAccessibleName('Abkant üst bıçak, alt kalıp ve büküm numunesi')
        tooling_body.addWidget(self.tool_diagram, 1)
        tooling_body.addWidget(label('Şematik · ölçeksiz. Takım gövde ölçüleri temsilidir. '
                                    'Çift V kalıpta girilen değerler soldaki aktif ağza aittir.', 'muted'))
        tooling_body.addWidget(label('Hesap sonucu', 'section'))
        self.calculation_text = label('', 'section')
        self.calculation_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        tooling_body.addWidget(self.calculation_text)
        self.calculation_notes = label('', 'muted')
        tooling_body.addWidget(self.calculation_notes)
        self.workshop_button = button('Atölye tablosuna yaz', self.write_workshop_row)
        self.workshop_button.setToolTip('BA ölçümüyle kalibre edilen kuponu malzeme × kalınlık × V × R satırı olarak atölye tablosuna kaydeder; abkant ve sac açınımı bu satırı okur.')
        tooling_body.addWidget(self.workshop_button)
        tooling_body.addWidget(label('Hesap sonucu manuel satırlara otomatik aktarılmaz. Üretim değerlerini Manuel K / R bölümüne kendiniz girin.', 'muted'))
        self.helper_workspace = HelperWorkspace(helper, tooling)
        self.tabs.addTab(self.helper_workspace, 'Hesap yardımı')
        self.results = ResultsPanel(success_label='Uygulandı')
        self.results.cleared.connect(self.results_cleared)
        self.tabs.addTab(self.results, 'Montaj sonuçları')
        self.layout.addWidget(self.tabs, 1)
        self.controls.extend((self.rows, self.add_row, self.remove_row, self.save_form))
        self.helper_timer = QTimer(self)
        self.helper_timer.setSingleShot(True)
        self.helper_timer.setInterval(60)
        self.helper_timer.timeout.connect(self.calculate_helper)
        self.helper.changed.connect(lambda key: self.helper_timer.start())
        self.finish_layout()
        self.calculate_helper()

    def how_to_card(self):
        """Three numbered steps from values to the assembly, plus the helper shortcut."""
        how, layout = card('Nasıl çalışır')
        how.setMaximumWidth(460)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(12)
        steps = (('1', 'Değerleri girin', 'Tabloya kullandığınız her sac kalınlığı için K ve iç R yazın.'),
                 ('2', 'Montajı tarayın', 'SolidWorks’te açık montajdaki sac parçalar ve kalınlıkları bulunur.'),
                 ('3', 'Uygulayın', 'Kalınlığı eşleşen parçalara K ve R yazılır; sonuç “Montaj sonuçları” '
                                    'sekmesinde listelenir.'))
        for number_text, title, text in steps:
            row = QHBoxLayout()
            row.setSpacing(10)
            badge = label(number_text, 'section', wrap=False)
            badge.setFixedWidth(18)
            badge.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
            texts = QVBoxLayout()
            texts.setSpacing(0)
            texts.addWidget(label(title, 'section'))
            texts.addWidget(label(text, 'muted'))
            row.addWidget(badge, 0, Qt.AlignTop)
            row.addLayout(texts, 1)
            layout.addLayout(row)
        layout.addWidget(label('K değerini bilmiyor musunuz? Numune ölçüsünden ya da takım tablosundan '
                               'hesaplayabilirsiniz.', 'muted'))
        self.helper_link = button('Hesap yardımını aç', lambda: self.tabs.setCurrentIndex(1))
        layout.addWidget(self.helper_link, 0, Qt.AlignLeft)
        return how

    def fit_assignment_rows(self, *args):
        # Header + one ROW_HEIGHT per assignment; grows up to ~9 rows, then scrolls.
        header = self.rows.horizontalHeader().sizeHint().height()
        self.rows.setFixedHeight(min(280, max(80, header + 4 + self.rows_model.rowCount()*ROW_HEIGHT)))

    def persist_rows(self, *args):
        first = self.rows_model.rows[0]
        for key in ('thickness', 'k', 'r'):
            self.settings.set('kr_manual_' + key, first[key])
        self.settings.set('kr_manual_rows', json.dumps(self.rows_model.rows[1:], ensure_ascii=False))

    def add_assignment(self):
        if not self.busy:
            self.rows_model.append([dict(thickness='', k='', r='')])
            self.persist_rows()

    def remove_assignment(self):
        if self.busy:
            return
        index = self.rows.currentIndex()
        if index.isValid() and len(self.rows_model.rows) > 1:
            rows = list(self.rows_model.rows)
            rows.pop(index.row())
            self.rows_model.replace(rows)
            self.persist_rows()

    def recipe(self):
        rows = tuple(ManualAssignment(number(row['thickness'], 'Sac kalınlığı'),
                number(row['k'], 'K faktörü', zero=True), number(row['r'], 'İç yarıçap')) for row in self.rows_model.rows)
        result = AssignmentTable(rows, all_bends=False)
        result.validate()
        return result

    def calculate_helper(self, *args):
        values = self.helper.values()
        for key in ('ba', 'outside_a', 'outside_b', 'flat', 'springback', 'measured_by'):
            self.helper.show_field(key, values['method'] == 'BA ölçümü')
        try:
            thickness = number(values['thickness'], 'Numune kalınlığı')
            radius = number(values['radius'], 'İç yarıçap') if values['radius'].strip() else None
            measured_ba = None
            if values['method'] == 'BA ölçümü':
                if radius is None:
                    raise ValueError('BA kalibrasyonu için ölçülmüş iç R girin.')
                measured_ba = number(values['ba'], 'Ölçülmüş BA') if values['ba'].strip() else ba_from_outside_dimensions(
                    thickness, radius, values['outside_a'], values['outside_b'], values['flat'], values['angle'])
            material = next(item.key for item in MATERIALS if item.label == values['material'])
            recipe = Recipe(material=material, punch_radius_mm=number(values['punch'], 'Üst bıçak R'),
                die_opening_mm=None if values['die'] == 'Otomatik (8 × t)' else number(values['die'], 'Kalıp V'),
                measured_radius_mm=radius, angle_deg=number(values['angle'], 'Büküm açısı'),
                calibration_thickness_mm=thickness if measured_ba is not None else None, measured_ba_mm=measured_ba,
                punch_angle_deg=number(values['punch_angle'], 'Üst bıçak açısı'), die_angle_deg=number(values['die_angle'], 'Kalıp açısı'))
            self.helper_result = result = calculate(thickness, recipe)
            self.helper_recipe = recipe
            from shared import bend_table
            grade = values['grade'].strip()
            row = None if result.calibrated else bend_table.lookup(bend_table.load(self.settings), grade, thickness,
                                                                   result.die_opening_mm, recipe.punch_radius_mm)
            if row is not None:
                # A measured shop coupon wins over the general band (K1).
                self.calculation_text.setText(f'K = {row.k_factor:.6g} · İç R = {row.inner_radius_mm:.6g} mm · atölye ölçümü\n'
                    f'V = {row.die_opening_mm:g} mm · BD = {row.bend_deduction_mm:.9g} mm')
                notes = [row.describe()]
            else:
                self.calculation_text.setText(f'K = {result.k_factor:.6g} · İç R = {result.radius_mm:.6g} mm\n'
                    f'V = {result.die_opening_mm:g} mm · BA = {result.ba_mm:.9g} mm · BD = {result.bd_mm:.9g} mm')
                notes = list(result.notes) + ([] if result.calibrated else [bend_table.general_band_note(grade or 'malzeme', thickness)])
            self.calculation_notes.setText('\n'.join(notes))
            self.workshop_button.setEnabled(result.calibrated and bool(grade))
            self.tool_diagram.render_geometry(lambda scene: draw_tooling(scene, recipe, result,
                values['punch_type'], values['die_type'], self.context.appearance))
            self.tool_diagram.setAccessibleDescription(
                f"{values['punch_type']}; uç R {recipe.punch_radius_mm:g} mm; "
                f"üst bıçak açısı {recipe.punch_angle_deg:g} derece; {values['die_type']}; "
                f"V {result.die_opening_mm:g} mm; alt kalıp açısı {recipe.die_angle_deg:g} derece; "
                f"sac kalınlığı {thickness:g} mm; büküm açısı {result.angle_deg:g} derece; "
                f"iç yarıçap {result.radius_mm:g} mm. Şematik, ölçeksiz.")
        except (ValueError, StopIteration) as error:
            self.helper_result = None
            self.workshop_button.setEnabled(False)
            self.calculation_text.setText(str(error))
            self.calculation_notes.clear()
            self.tool_diagram.render_geometry(lambda scene: draw_tooling(scene, None, None,
                values['punch_type'], values['die_type'], self.context.appearance))
            self.tool_diagram.setAccessibleDescription(str(error))

    def write_workshop_row(self):
        """Store the calibrated coupon in the shared workshop bend table (K1)."""
        from shared import bend_table
        result, values = self.helper_result, self.helper.values()
        if result is None or not result.calibrated:
            return self.set_status('Atölye tablosu için BA ölçümüyle kalibre edilmiş bir sonuç gerekli.', True)
        try:
            row = bend_table.Row.create(material=values['grade'], thickness_mm=result.thickness_mm,
                die_opening_mm=result.die_opening_mm, punch_radius_mm=self.helper_recipe.punch_radius_mm,
                inner_radius_mm=result.radius_mm, k_factor=result.k_factor, bend_deduction_mm=result.bd_mm,
                springback_deg=values['springback'], measured_by=values['measured_by'])
            rows = bend_table.add(self.settings, row)
        except ValueError as error:
            return self.set_status(str(error), True)
        self.set_status(f'Atölye tablosuna yazıldı · {len(rows)} satır. ' + row.describe())

    def theme_changed(self):
        self.calculate_helper()

    def set_busy(self, busy):
        super().set_busy(busy)
        self.results.set_busy(busy)
        if busy and self.preview and self.pending_apply is None:
            self.apply_button.setEnabled(True)

    def results_cleared(self):
        self.summary = None
        self.pending_apply = None
        self.preview = False
        self.set_status('Montaj sonuçları ve işlem günlüğü temizlendi.')

    def scan(self):
        if not self.can_start():
            return
        try:
            recipe = self.recipe()
        except ValueError as error:
            self.tabs.setCurrentIndex(0)
            return self.set_status(error, True)
        self.start_operation(recipe, True, False)

    def apply(self):
        try:
            recipe = self.recipe()
        except ValueError as error:
            self.tabs.setCurrentIndex(0)
            return self.set_status(error, True)
        save = self.save_files.isChecked()
        if self.jobs.busy:
            if self.jobs.owner is self and self.preview:
                self.pending_apply = recipe, save
                self.apply_button.setEnabled(False)
                return self.set_status('Atama sıraya alındı; montaj kontrolü tamamlandıktan sonra başlayacak.')
            return self.can_start()
        self.start_operation(recipe, False, save)

    def start_operation(self, recipe, preview, save, scope=None):
        def operation(sink, stop):
            from .apply import update_assembly

            update_assembly(recipe, sink, stop, preview=preview, save=save, expected_scope=scope)

        self.preview, self.summary = preview, None
        self.results.reset()
        self.results.append_log('Montaj kontrolü; değişiklik yapılmaz.' if preview else 'Manuel Sac-Levha ataması başladı.')
        self.results.append_log(' | '.join(f't={row.thickness_mm:g} mm · K={row.k_factor:.12g} · R={row.radius_mm:.12g} mm' for row in recipe.rows))
        self.tabs.setCurrentIndex(2)
        self.jobs.start(self, operation)
        self.set_status('Montaj kontrol ediliyor…' if preview else 'K/R değerleri yazılıyor ve geri okunuyor…')

    def stop(self):
        self.pending_apply = None
        self.jobs.cancel()

    def handle_events(self, events):
        for kind, value in events:
            if kind == 'files':
                self.results.files(value)
            elif kind == 'current':
                self.results.model.upsert(dict(source=value, status='running'))
            elif kind == 'result':
                self.results.result(value)
            elif kind in ('phase', 'log'):
                self.set_status(value)
                if kind == 'log':
                    self.results.append_log(value)
            elif kind == 'progress':
                self.progressChanged.emit(*value)
            elif kind == 'done':
                self.summary = value
                if value.get('state') == 'error':
                    self.set_status(value.get('error', 'K/R tamamlanamadı.'), True)
                    self.results.append_log(value.get('error', ''))
                    self.results.tabs.setCurrentIndex(1)
                elif value.get('state') == 'cancelled':
                    self.pending_apply = None
                    self.set_status('K/R işlemi durduruldu; tamamlanan doğrulamalar korundu.')
                else:
                    caption = 'hazır' if self.preview else 'uygulanan'
                    self.set_status(f"{'Kontrol' if self.preview else 'Atama'} tamamlandı · {value.get('succeeded', 0)} {caption}, "
                                    f"{value.get('skipped', 0)} atlanan, {value.get('failed', 0)} hatalı."
                                    + (' K/R uygulanmadı.' if self.preview else ''))
                    if value.get('failed'):
                        self.results.tabs.setCurrentIndex(1)
            elif kind == 'job_error':
                self.pending_apply = None
                self.results.append_log(value['error'])
                self.set_status(value['error'], True)

    def job_finished(self):
        pending, self.pending_apply = self.pending_apply, None
        if pending and not self.context.closing and self.summary and self.summary.get('state') == 'completed' and self.summary.get('scope'):
            recipe, save = pending
            scope = self.summary['scope']
            # Start in the finished slot: exposing an idle interval with an
            # unparented timer lets close/test teardown race the next CAD job.
            self.start_operation(recipe, False, save, scope)
