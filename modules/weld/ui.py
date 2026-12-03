"""Fillet weld geometry, load components, and two preliminary checks."""

from PySide6.QtCore import Qt

from gui_qt.calculations import CalculationPage
from gui_qt.components import Disclosure, label
from . import rules


def fmt(value):
    return f'{value:.6g}'.replace('.', ',')


class WeldPage(CalculationPage):
    def __init__(self, context):
        super().__init__(context, 'Kaynak dikişi hesabı',
                         'Köşe kaynağını yönsel ve basitleştirilmiş yöntemle değerlendirin.', 'weld_')
        self.diagram_tabs.hide()
        self.form.combo('material', 'Ana malzeme', tuple(rules.BETA))
        self.form.text('throat', 'Boğaz kalınlığı a · mm', '4')
        self.form.text('length', 'Etkin dikiş boyu · mm', '100')
        self.form.text('thin_plate', 'İnce levha kalınlığı · mm', '8')
        self.form.text('normal_force', 'Boğaza dik F⊥ · N', '0')
        self.form.text('transverse_force', 'Dikişe dik kayma · N', '0')
        self.form.text('longitudinal_force', 'Dikişe paralel kayma · N', '10000')
        self.form.text('gamma_m2', 'γM2 kısmi katsayısı', str(rules.DEFAULT_GAMMA_M2).replace('.', ','))
        self.form.text('fu', 'Çekme dayanımı fu · MPa', '').setPlaceholderText('Boşsa katalog alt sınırı')
        assumptions = label(rules.SCOPE+'<br><br>'+rules.GEOMETRY+'<br><br>'
                            +f'<a href="{rules.SOURCE}">Yönsel ve basitleştirilmiş yöntemin kaynağı</a>')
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
        self.headline.setText(f'Yönsel %{fmt(result.directional_ratio*100)} · '
                              f'Basit %{fmt(result.simplified_ratio*100)}')
        self.summary.setText(rules.SCOPE)
        warnings = list(result.warnings)
        if max(result.directional_ratio, result.simplified_ratio) > 1:
            warnings.append('En az bir yöntemde dayanım sınırı aşıldı.')
        self.details.setText('\n'.join(warnings))
        self.present([
            ('Kapsam', rules.SCOPE), ('Geometri varsayımı', rules.GEOMETRY), ('Kaynak', rules.SOURCE),
            ('Ana malzeme', result.material), ('fu kaynağı', result.fu_source), ('fu · MPa', fmt(result.fu_mpa)),
            ('βw / γM2', f'{fmt(result.beta_w)} / {fmt(result.gamma_m2)}'),
            ('Boğaz / etkin boy / ince levha · mm',
             ' / '.join(map(fmt, (result.throat_mm, result.length_mm, result.thin_plate_mm)))),
            ('Kuvvetler F⊥ / kayma ⊥ / kayma ∥ · N', ' / '.join(map(fmt, result.component_forces_n))),
            ('Geometrik boğaz üst sınırı · mm', fmt(result.maximum_throat_mm)),
            ('Etkin boğaz alanı · mm²', fmt(result.throat_area_mm2)),
            ('σ⊥ / τ⊥ / τ∥ · MPa',
             ' / '.join(map(fmt, (result.normal_mpa, result.shear_transverse_mpa, result.shear_longitudinal_mpa)))),
            ('Eşdeğer gerilme / sınır · MPa', f'{fmt(result.equivalent_mpa)} / {fmt(result.equivalent_limit_mpa)}'),
            ('Boğaza dik çekme gerilmesi sınırı · MPa', fmt(result.normal_limit_mpa)),
            ('Yönsel kullanım · %', fmt(result.directional_ratio*100)),
            ('Dikiş yükü / Fw,Rd · N/mm', f'{fmt(result.load_n_per_mm)} / {fmt(result.resistance_n_per_mm)}'),
            ('Basitleştirilmiş kullanım · %', fmt(result.simplified_ratio*100)),
            *[('Uyarı', warning) for warning in warnings],
        ])
        self.set_status('Kaynak dikişi ön boyutlandırması güncel.')
