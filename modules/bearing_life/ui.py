"""Nominal bearing hours and reliability adjustment with supplier loads."""

from PySide6.QtCore import Qt

from gui_qt.calculations import CalculationPage
from gui_qt.components import Disclosure, card, label, section_header
from shared.numbers import parse_range
from . import rules
from .diagram import draw_life, draw_loads, number


def fmt(value):
    return f'{value:.6g}'.replace('.', ',')


# Field help: where each value comes from. Shown as tooltips and in the guide.
HELP = dict(
    kind='Bilyalı rulmanlarda ömür üssü p = 3, makaralı (silindirik, konik, oynak makaralı) '
         'rulmanlarda p = 10/3 alınır.',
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
)

GUIDE = ('<b>1. Rulmanı seçin.</b> Türünü ve katalogdaki temel dinamik yük sayısını (C) girin.<br>'
         '<b>2. Yükleri girin.</b> Radyal Fr ve eksenel Fa yüklerini, katalogdan aldığınız X ve Y '
         'katsayılarıyla birlikte yazın. Yalnız radyal yükte X = 1, Y = 0 kalır.<br>'
         '<b>3. Çalışmayı girin.</b> Devir ve istenen güvenilirliği seçin. Sonuç saat ve yıl olarak görünür.')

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
        self.hint(form.combo('kind', 'Rulman türü', tuple(rules.EXPONENTS)), 'kind')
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

        guide, guide_layout = card('Nasıl kullanılır?')
        guide_layout.addWidget(self.rich(GUIDE))
        self.extra_layout.addWidget(guide)
        sources = self.rich('<br>'.join(f'<b>{title}:</b> {HELP[key]}' for key, title in (
            ('dynamic_rating', 'C'), ('radial', 'Fr'), ('axial', 'Fa'), ('x', 'X'), ('y', 'Y'),
            ('kind', 'Üs p'), ('reliability', 'Güvenilirlik'))))
        self.extra_layout.addWidget(Disclosure('Değerler nereden alınır?', sources))
        self.extra_layout.addWidget(Disclosure('Formüller', self.rich(FORMULAS)))
        assumptions = self.rich(rules.SCOPE+'<br><br>'+rules.ASSUMPTIONS+'<br><br>'
                                +f'<a href="{rules.SOURCE}">NSK nominal ömür ve a1 tablosu</a>')
        assumptions.setOpenExternalLinks(True)
        self.extra_layout.addWidget(Disclosure('Varsayımlar ve kapsam', assumptions))

        self.add_diagram('loads', 'Rulman ve yükler', width=650, height=300)
        self.add_diagram('life', 'Güvenilirlik ve ömür', width=650, height=300)
        self.diagrams['loads'].setAccessibleName('Rulman şematik kesiti, radyal ve eksenel yükler, eşdeğer yük')
        self.diagrams['life'].setAccessibleName('Güvenilirlik düzeylerine göre rulman ömrü grafiği')
        view = self.settings.get('bearing_life_view')
        self.diagram_tabs.setCurrentIndex(1 if view == 'Güvenilirlik ve ömür' else 0)
        self.diagram_tabs.currentChanged.connect(
            lambda index: self.settings.set('bearing_life_view', self.diagram_tabs.tabText(index)))
        self.scope_note = label(rules.SCOPE, 'muted')
        self.right.insertWidget(self.right.indexOf(self.report_disclosure), self.scope_note)
        self.update_result()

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
        ])
        self.set_status('Rulman ömrü ön boyutlandırması güncel.')
