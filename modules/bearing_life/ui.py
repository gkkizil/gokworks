"""Nominal bearing hours and reliability adjustment with supplier loads."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QTableView, QVBoxLayout, QWidget

from gui_qt.calculations import CalculationPage
from gui_qt.components import Disclosure, button, card, configure_view, label, section_header
from gui_qt.models import Column, TableModel
from shared.numbers import parse_range
from . import catalog, rules
from .diagram import draw_life, draw_loads, number


def fmt(value):
    return f'{value:.6g}'.replace('.', ',')


# Field help: where each value comes from. Shown as tooltips and in the guide.
HELP = dict(
    kind='Bilyalı rulmanlarda (sabit, eğik, oynak bilyalı, eksenel) ömür üssü p = 3, makaralı '
         '(silindirik, konik, oynak makaralı) rulmanlarda p = 10/3 alınır.',
    dynamic_rating='Temel dinamik yük sayısı C. Rulman üreticisinin kataloğunda rulman numarasının '
                   'satırında verilir (ör. Cr). Newton olarak girin; kN değerini 1000 ile çarpın.',
    radial='Mile dik etkiyen yük Fr: kayış/zincir çekişi, dişli kuvvetleri, ağırlık. '
           'İki rulmanlı milde mesnet tepkisini girin.',
    axial='Mil ekseni boyunca etkiyen yük Fa: helis dişli, salyangoz, eğik yük. Yoksa 0 girin.',
    x='Radyal yük katsayısı X. Katalogda Fa/Fr oranına göre verilir; '
      'yalnız radyal yükte X = 1.',
    y='Eksenel yük katsayısı Y. Katalogda Fa/Fr ve Fa/C₀ oranına göre verilir; '
      'eksenel yük yoksa Y = 0.',
    rpm='Rulmanın döndüğü devir. Ömür saati bu devirle hesaplanır.',
    reliability='Hedeflenen güvenilirlik. %90 standart L₁₀ ömrüdür; daha yüksek güvenilirlik '
                'a1 katsayısıyla ömrü kısaltır.',
    daily_hours='Yalnız yıl karşılığını göstermek içindir; hesaba girmez.',
    bore='Rulmanın oturacağı mil çapı. Seçici bu delik çapındaki SKF standart rulmanlarını tarar '
         '(10-100 mm).',
    select_kind='Yalnız bir rulman çeşidini listelemek için seçin. Tümü bütün çeşitleri karşılaştırır.',
    required_hours='Rulmanın en az kaç saat çalışması gerektiği. Seçilen güvenilirlikteki ömür '
                   '(a1 × L₁₀h) bu değerle karşılaştırılır.',
)

GUIDE = ('<b>1. Rulmanı seçin.</b> Türünü ve katalogdaki temel dinamik yük sayısını (C) girin.<br>'
         '<b>2. Yükleri girin.</b> Radyal Fr ve eksenel Fa yüklerini, katalogdan aldığınız X ve Y '
         'katsayılarıyla birlikte yazın. Yalnız radyal yükte X = 1, Y = 0 kalır.<br>'
         '<b>3. Çalışmayı girin.</b> Devir ve istenen güvenilirliği seçin. Sonuç saat ve yıl olarak görünür.<br>'
         '<b>4. Rulman seçin.</b> Mil çapını ve istenen ömrü yazın. <i>Uygun rulmanlar</i> sekmesi aynı '
         'yüklerle SKF kataloğundaki rulmanları karşılaştırır; birini seçip hesaba aktarabilirsiniz.')

FORMULAS = ('Eşdeğer yük: <b>P = X·Fr + Y·Fa</b><br>'
            'Nominal ömür: <b>L₁₀ = (C / P)<sup>p</sup></b> · milyon devir '
            '(bilyalı p = 3, makaralı p = 10/3)<br>'
            'Saat olarak: <b>L₁₀h = 10⁶ / (60·n) · L₁₀</b><br>'
            'Güvenilirlik düzeltmesi: <b>Lₙₘ = a1 · L₁₀</b>')


class BearingLifePage(CalculationPage):
    def __init__(self, context):
        super().__init__(context, 'Rulman ömrü',
                         'Rulmanın eşdeğer yükünü ve nominal yorulma ömrünü hesaplayın.', 'bearing_life_')
        form = self.form
        form.form.addRow(section_header('Rulman'))
        self.hint(form.combo('kind', 'Rulman türü', rules.KINDS), 'kind')
        self.hint(form.text('dynamic_rating', 'Temel dinamik yük C · N', '32000'), 'dynamic_rating')
        form.form.addRow(section_header('Yükler'))
        self.hint(form.text('radial', 'Radyal yük Fr · N', '2500'), 'radial')
        self.hint(form.text('axial', 'Eksenel yük Fa · N', '0'), 'axial')
        self.hint(form.text('x', 'Radyal yük katsayısı X', '1'), 'x')
        self.hint(form.text('y', 'Eksenel yük katsayısı Y', '0'), 'y')
        form.form.addRow(section_header('Çalışma'))
        self.hint(form.text('rpm', 'Devir n · dev/dk', '900'), 'rpm')
        self.hint(form.combo('reliability', 'Güvenilirlik · %', tuple(map(str, rules.RELIABILITY)),
                             str(rules.DEFAULT_RELIABILITY)), 'reliability')
        self.hint(form.text('daily_hours', 'Günlük çalışma · saat', '8'), 'daily_hours')
        form.form.addRow(section_header('Rulman seçici'))
        self.hint(form.text('bore', 'Mil çapı d · mm', '40'), 'bore')
        self.hint(form.combo('select_kind', 'Rulman çeşidi', rules.SELECT_KINDS), 'select_kind')
        self.hint(form.text('required_hours', 'İstenen ömür · saat', str(rules.DEFAULT_REQUIRED_HOURS)),
                  'required_hours')

        guide, guide_layout = card('Nasıl kullanılır?')
        guide_layout.addWidget(self.rich(GUIDE))
        self.extra_layout.addWidget(guide)
        sources = self.rich('<br>'.join(f'<b>{title}:</b> {HELP[key]}' for key, title in (
            ('dynamic_rating', 'C'), ('radial', 'Fr'), ('axial', 'Fa'), ('x', 'X'), ('y', 'Y'),
            ('kind', 'Üs p'), ('reliability', 'Güvenilirlik'))))
        self.extra_layout.addWidget(Disclosure('Değerler nereden alınır?', sources))
        self.extra_layout.addWidget(Disclosure('Formüller', self.rich(FORMULAS)))
        kinds = self.rich('<br>'.join(f'<b>{kind}:</b> {note}<br>{rules.EQUIVALENT_RULES[kind]}'
                                      for kind, (_, _, note) in catalog.TYPES.items()))
        self.extra_layout.addWidget(Disclosure('Rulman çeşitleri', kinds))
        assumptions = self.rich(rules.SCOPE+'<br><br>'+rules.ASSUMPTIONS+'<br><br>'+rules.SELECT_SCOPE+'<br><br>'
                                +f'<a href="{rules.SOURCE}">NSK nominal ömür ve a1 tablosu</a> · '
                                +f'<a href="{catalog.SOURCE}">SKF rulman verileri</a> '
                                +f'({catalog.READ_ON} tarihinde okundu)')
        assumptions.setOpenExternalLinks(True)
        self.extra_layout.addWidget(Disclosure('Varsayımlar ve kapsam', assumptions))

        self.add_diagram('loads', 'Rulman ve yükler', width=650, height=300)
        self.add_diagram('life', 'Güvenilirlik ve ömür', width=650, height=300)
        self.diagrams['loads'].setAccessibleName('Rulman şematik kesiti, radyal ve eksenel yükler, eşdeğer yük')
        self.diagrams['life'].setAccessibleName('Güvenilirlik düzeylerine göre rulman ömrü grafiği')
        self.diagram_tabs.addTab(self.build_selector(), 'Uygun rulmanlar')
        view = self.settings.get('bearing_life_view')
        titles = [self.diagram_tabs.tabText(i) for i in range(self.diagram_tabs.count())]
        self.diagram_tabs.setCurrentIndex(titles.index(view) if view in titles else 0)
        self.diagram_tabs.currentChanged.connect(
            lambda index: self.settings.set('bearing_life_view', self.diagram_tabs.tabText(index)))
        self.scope_note = label(rules.SCOPE, 'muted')
        self.right.insertWidget(self.right.indexOf(self.report_disclosure), self.scope_note)
        self.update_result()

    def build_selector(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(6)
        self.selection_summary = label('', 'muted')
        self.selection_summary.setTextFormat(Qt.RichText)
        layout.addWidget(self.selection_summary)
        self.selection_model = TableModel((
            Column('Rulman', 'designation'), Column('Çeşit', 'kind'), Column('d × D × B · mm', 'size'),
            Column('C · kN', 'rating'), Column('P · N', 'load'), Column('Ömür · saat', 'life'),
            Column('Sınır devir', 'speed'), Column('Durum', 'state')))
        self.selection_view = configure_view(QTableView())
        self.selection_view.setSortingEnabled(False)
        self.selection_view.horizontalHeader().setStretchLastSection(True)
        self.selection_view.setModel(self.selection_model)
        self.selection_view.setAccessibleName('Uygun rulmanlar listesi')
        self.selection_view.setMinimumHeight(150)
        self.selection_view.doubleClicked.connect(lambda index: self.transfer_selected())
        self.selection_view.selectionModel().selectionChanged.connect(lambda *args: self.update_transfer_button())
        layout.addWidget(self.selection_view, 1)
        row = QHBoxLayout()
        self.transfer_button = button('Seçili rulmanı hesaba aktar', self.transfer_selected, primary=True)
        self.transfer_button.setToolTip('Rulmanın türünü, C değerini ve bu yüklere göre X ve Y katsayılarını '
                                        'hesap alanlarına yazar.')
        row.addStretch()
        row.addWidget(self.transfer_button)
        layout.addLayout(row)
        self.selection = None
        self.update_transfer_button()
        return panel

    def selected_candidate(self):
        indexes = self.selection_view.selectionModel().selectedRows()
        if not indexes:
            return None
        return self.selection_model.rows[indexes[0].row()]['_candidate']

    def update_transfer_button(self):
        candidate = self.selected_candidate()
        self.transfer_button.setEnabled(candidate is not None and candidate.x is not None)

    def transfer_selected(self):
        candidate = self.selected_candidate()
        if candidate is None or candidate.x is None:
            return
        bearing = candidate.bearing
        self.form.set_value('kind', bearing.kind)
        self.form.set_value('dynamic_rating', fmt(bearing.C*1000))
        self.form.set_value('x', fmt(round(candidate.x, 3)))
        self.form.set_value('y', fmt(round(candidate.y, 3)))
        self.update_result()
        self.set_status(f'{bearing.designation} hesaba aktarıldı. X ve Y bu yüklere göredir; '
                        'yükleri değiştirirseniz rulmanı yeniden aktarın.')

    def update_selection(self, values):
        self.selection_model.replace([])
        try:
            self.selection = selection = rules.select(
                bore=values['bore'], kind=values['select_kind'], radial=values['radial'],
                axial=values['axial'], rpm=values['rpm'], required_hours=values['required_hours'],
                reliability=values['reliability'])
        except ValueError as error:
            self.selection = None
            self.selection_summary.setText(f'Rulman seçici: {error}')
            self.update_transfer_button()
            return
        suitable = selection.suitable
        self.selection_model.replace([dict(
            designation=c.bearing.designation, kind=c.bearing.kind,
            size=f'{fmt(c.bearing.d)} × {fmt(c.bearing.D)} × {fmt(c.bearing.B)}',
            rating=fmt(c.bearing.C), load='—' if c.equivalent_load_n is None else number(c.equivalent_load_n),
            life='—' if c.reliability_hours is None else number(c.reliability_hours),
            speed=number(c.bearing.limiting_speed),
            state='Uygun' if c.ok else ' '.join(c.reasons), _candidate=c) for c in selection.candidates])
        for column, width in enumerate((96, 140, 108, 56, 66, 86, 76)):
            self.selection_view.setColumnWidth(column, width)
        need = f'%{fmt(selection.reliability_percent)} güvenilirlikte en az {number(selection.required_hours)} saat'
        if suitable:
            best = suitable[0].bearing
            self.selection_summary.setText(
                f'{fmt(selection.bore_mm)} mm mil için {len(suitable)} uygun rulman ({need}). '
                f'En küçük dış çaplı öneri: <b>{best.designation}</b> · {best.kind.lower()}, '
                f'{fmt(best.d)} × {fmt(best.D)} × {fmt(best.B)} mm.')
            self.selection_view.selectRow(0)
        else:
            self.selection_summary.setText(
                f'{fmt(selection.bore_mm)} mm milde {need} sağlayan rulman yok. Yükü azaltın, '
                'istenen ömrü düşürün ya da daha büyük mil çapı deneyin; en uzun ömürlüler listede üstte.')
        self.update_transfer_button()

    def selection_report(self):
        selection = self.selection
        if selection is None:
            return []
        suitable = selection.suitable
        return [('Seçici · mil çapı d · mm', fmt(selection.bore_mm)), ('Seçici · çeşit', selection.kind),
                ('Seçici · istenen ömür · saat', fmt(selection.required_hours)),
                ('Seçici · uygun rulmanlar', ', '.join(c.bearing.designation for c in suitable) or 'yok'),
                ('Seçici · veri', f'SKF · {catalog.READ_ON} · {catalog.SOURCE}')]

    @staticmethod
    def hint(widget, key):
        widget.setToolTip(HELP[key])
        return widget

    @staticmethod
    def rich(text):
        widget = label(text, 'muted')
        widget.setTextFormat(Qt.RichText)
        return widget

    def render(self, result):
        appearance = self.context.appearance
        self.diagrams['loads'].render_geometry(lambda scene: draw_loads(scene, result, appearance))
        self.diagrams['life'].render_geometry(lambda scene: draw_life(scene, result, appearance))

    def update_result(self):
        values = self.form.values()
        self.update_selection(values)
        for key in ('bore', 'select_kind', 'required_hours'):
            values.pop(key)
        daily = values.pop('daily_hours')
        try:
            self.result = result = rules.calculate(**values)
            daily = parse_range(daily, 'Günlük çalışma', positive=True)
            if daily > 24:
                raise ValueError('Günlük çalışma en fazla 24 saat olabilir.')
        except ValueError as error:
            self.result = None
            self.invalid(error)
            self.details.clear()
            self.render(None)
            return
        years = result.reliability_hours/(daily*365)
        self.headline.setText(f'L₁₀h · {number(result.basic_hours)} saat')
        self.summary.setText(f'%{fmt(result.reliability_percent)} güvenilirlikte '
                             f'{number(result.reliability_hours)} saat · günde {fmt(daily)} saatle '
                             f'≈ {number(years)} yıl')
        self.details.setText(f'Eşdeğer yük P = {number(result.equivalent_load_n)} N · '
                             f'C / P = {number(result.dynamic_rating_n/result.equivalent_load_n)} · '
                             f'a1 = {fmt(result.a1)}')
        self.render(result)
        self.present([
            ('Kapsam', rules.SCOPE), ('Varsayımlar', rules.ASSUMPTIONS), ('Kaynak', rules.SOURCE),
            ('Rulman türü', result.kind), ('C · N', fmt(result.dynamic_rating_n)),
            ('Fr / Fa · N', f'{fmt(result.radial_n)} / {fmt(result.axial_n)}'),
            ('X / Y', f'{fmt(result.x)} / {fmt(result.y)}'), ('n · dev/dk', fmt(result.rpm)),
            ('P · N', fmt(result.equivalent_load_n)), ('Üs p', fmt(result.p)),
            ('L₁₀ · milyon devir', fmt(result.basic_million_revs)), ('L₁₀h · saat', fmt(result.basic_hours)),
            ('Güvenilirlik · %', fmt(result.reliability_percent)), ('Katsayı a1', fmt(result.a1)),
            ('a1 ile ömür · milyon devir', fmt(result.reliability_million_revs)),
            ('a1 ile ömür · saat', fmt(result.reliability_hours)),
            ('Günlük çalışma · saat', fmt(daily)), ('a1 ile ömür · yıl', fmt(years)),
            *self.selection_report(),
        ])
        self.set_status('Rulman ömrü ön boyutlandırması güncel.')
