"""Nominal bearing hours and reliability adjustment with supplier loads."""

from PySide6.QtCore import Qt

from gui_qt.calculations import CalculationPage
from gui_qt.components import Disclosure, label
from . import rules


def fmt(value):
    return f'{value:.6g}'.replace('.', ',')


class BearingLifePage(CalculationPage):
    def __init__(self, context):
        super().__init__(context, 'Rulman ömrü',
                         'Rulmanın eşdeğer yükünü ve nominal yorulma ömrünü hesaplayın.', 'bearing_life_')
        self.diagram_tabs.hide()
        self.form.combo('kind', 'Rulman türü', tuple(rules.EXPONENTS))
        self.form.text('dynamic_rating', 'Temel dinamik yük C · N', '32000')
        self.form.text('radial', 'Radyal yük Fr · N', '2500')
        self.form.text('axial', 'Eksenel yük Fa · N', '0')
        self.form.text('x', 'Radyal yük katsayısı X', '1')
        self.form.text('y', 'Eksenel yük katsayısı Y', '0')
        self.form.text('rpm', 'Devir n · dev/dk', '900')
        self.form.combo('reliability', 'Güvenilirlik · %', tuple(map(str, rules.RELIABILITY)),
                        str(rules.DEFAULT_RELIABILITY))
        assumptions = label(rules.SCOPE+'<br><br>'+rules.ASSUMPTIONS+'<br><br>'
                            +f'<a href="{rules.SOURCE}">NSK nominal ömür ve a1 tablosu</a>')
        assumptions.setTextFormat(Qt.RichText)
        assumptions.setOpenExternalLinks(True)
        self.extra_layout.addWidget(Disclosure('Varsayımlar', assumptions))
        self.update_result()

    def update_result(self):
        try:
            self.result = result = rules.calculate(**self.form.values())
        except ValueError as error:
            self.invalid(error)
            self.details.clear()
            return
        self.headline.setText(f'L₁₀h · {fmt(result.basic_hours)} saat')
        self.summary.setText(rules.SCOPE)
        self.details.setText(f'P = {fmt(result.equivalent_load_n)} N\n'
                             f'%{fmt(result.reliability_percent)} güvenilirlikte '
                             f'{fmt(result.reliability_hours)} saat · a1 = {fmt(result.a1)}')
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
        ])
        self.set_status('Rulman ömrü ön boyutlandırması güncel.')
