"""Fillet weld: shop-floor inputs, a sketch with the loads, and a plain-language verdict."""

from PySide6.QtCore import Qt

from gui_qt.calculations import CalculationPage
from gui_qt.components import Disclosure, card, label, section_header
from shared.numbers import parse
from . import rules
from .diagram import draw_verdict, draw_weld, force_text, number, remedy


def fmt(value):
    return f'{value:.6g}'.replace('.', ',')


# Field help: what the value means and where it comes from. Shown as tooltips.
HELP = dict(
    material='Birleşen iki parçadan dayanımı düşük olanı seçin. Kaynak teli ana malzemeye uygun kabul edilir.',
    process='Dikişin hangi yöntemle çekileceği. Hesap dayanımı yönteme göre değişmez; '
            'yöntem rapora ISO 4063 numarasıyla yazılır ve gerekiyorsa uyarı verir.',
    size_kind='Teknik resimde “a4” yazıyorsa boğaz a, “z6” yazıyorsa bacak z seçin. '
              'Kaynakçı genelde bacağı (kenar boyunu) ölçer: a ≈ 0,7 × z.',
    size='Seçtiğiniz ölçünün değeri. Köşe kaynağında boğaz en az 3 mm olmalı.',
    length='Tek bir dikişin tam ölçüde dolu boyu. Başlangıç ve bitişteki krater hesaba katılmaz.',
    count='Yükü birlikte taşıyan eş dikiş sayısı. Parçanın iki yanı kaynaklıysa 2 girin.',
    thin_plate='Kaynaklanan parçalardan ince olanın kalınlığı. Kaynağın ne kadar büyük olabileceğini sınırlar.',
    force_unit='Kuvveti kN (kilonewton) ya da kg (o kütlenin ağırlığı, 1 kg ≈ 9,81 N) olarak girin. '
               'Birim değişince girilen değerler çevrilir.',
    along_force='Dikiş çizgisi boyunca, onu kaydırmaya çalışan kuvvet. Yoksa 0 girin.',
    across_force='Dikiş çizgisine dik, parçayı kaynaktan koparmaya çalışan kuvvet. Yoksa 0 girin.',
    gamma_m2='Kaynak için güvenlik katsayısı. EN 1993-1-8 önerisi 1,25; şartname başka değer vermiyorsa değiştirmeyin.',
    fu='Ana malzemenin çekme dayanımı. Boş bırakılırsa EN 10025-2 alt sınırı kullanılır (S235: 360, '
       'S275: 410, S355: 470 MPa).',
)

GUIDE = ('<b>1. Malzemeyi seçin.</b> İki parçadan zayıf olanı.<br>'
         '<b>2. Kaynağı tanımlayın.</b> Ölçüsünü (a veya z), dikiş boyunu ve kaç dikiş olduğunu yazın.<br>'
         '<b>3. Yükü girin.</b> Birimi (kN veya kg) seçin; yükü dikiş boyunca ve dikişe dik olarak ayırın. '
         'Sağda dikişin yeterli olup olmadığı ve gerekirse ne yapılacağı yazar.')

FORMULAS = ('Boğaz alanı: <b>A = a · n · L</b><br>'
            'Dikiş boyunca: <b>τ∥ = F∥ / A</b> · dikişe dik: <b>σ⊥ = τ⊥ = F⊥ / (√2 · A)</b><br>'
            'Ayrıntılı yöntem: <b>√(σ⊥² + 3(τ⊥² + τ∥²)) ≤ fu / (βw · γM2)</b> ve '
            '<b>σ⊥ ≤ 0,9 · fu / γM2</b><br>'
            'Basit yöntem: <b>F / (n · L) ≤ fu / (√3 · βw · γM2) · a</b><br>'
            'βw: S235 0,80 · S275 0,85 · S355 0,90')


class WeldPage(CalculationPage):
    def __init__(self, context):
        super().__init__(context, 'Kaynak dikişi hesabı',
                         'Köşe kaynağının yükü taşıyıp taşımadığını görün.', 'weld_')
        form = self.form
        form.form.addRow(section_header('Malzeme'))
        self.hint(form.combo('material', 'Ana malzeme', tuple(rules.BETA)), 'material')
        form.form.addRow(section_header('Kaynak'))
        self.hint(form.combo('process', 'Kaynak yöntemi', tuple(rules.PROCESSES)), 'process')
        self.process_note = label('', 'muted')
        form.form.addRow(self.process_note)
        self.hint(form.combo('size_kind', 'Ölçü türü', rules.SIZE_KINDS), 'size_kind')
        self.hint(form.text('size', 'Kaynak ölçüsü · mm', '4'), 'size')
        self.hint(form.text('length', 'Bir dikişin boyu · mm', '100'), 'length')
        self.hint(form.text('count', 'Dikiş sayısı', '1'), 'count')
        self.hint(form.text('thin_plate', 'Levha kalınlığı t · mm', '8'), 'thin_plate')
        form.form.addRow(section_header('Yük'))
        self.hint(form.combo('force_unit', 'Yük birimi', ('kN', 'kg')), 'force_unit')
        self.hint(form.text('along_force', 'Boyuna yük F∥', '10'), 'along_force')
        self.hint(form.text('across_force', 'Dik yük F⊥', '0'), 'across_force')
        self.unit = form.value('force_unit')
        form.fields['force_unit'].currentTextChanged.connect(self.convert_forces)
        self.label_forces()
        form.form.addRow(section_header('İleri ayarlar · genelde değiştirmeyin'))
        self.hint(form.text('gamma_m2', 'Güvenlik katsayısı γM2', fmt(rules.DEFAULT_GAMMA_M2)), 'gamma_m2')
        self.hint(form.text('fu', 'Çekme dayanımı · MPa', ''), 'fu').setPlaceholderText('Boşsa katalog değeri')

        guide, guide_layout = card('Nasıl kullanılır?')
        guide_layout.addWidget(self.rich(GUIDE))
        self.extra_layout.addWidget(guide)
        self.extra_layout.addWidget(Disclosure('Formüller', self.rich(FORMULAS)))
        processes = self.rich(rules.PROCESS_NOTE+'<br><br>'+'<br>'.join(
            f'<b>{name} ({code}):</b> {note}' for name, (code, note) in rules.PROCESSES.items()))
        self.extra_layout.addWidget(Disclosure('Kaynak yöntemleri', processes))
        assumptions = self.rich(rules.SCOPE+'<br><br>'+rules.GEOMETRY+'<br><br>'
                                +f'<a href="{rules.SOURCE}">Yönsel ve basitleştirilmiş yöntemin kaynağı</a>')
        assumptions.setOpenExternalLinks(True)
        self.extra_layout.addWidget(Disclosure('Varsayımlar ve kapsam', assumptions))

        self.add_diagram('weld', 'Kaynak ve yükler', width=650, height=300)
        self.add_diagram('verdict', 'Sonuç', width=650, height=300)
        self.diagrams['weld'].setAccessibleName('Köşe kaynağının kesiti ve üstten görünüşü, kuvvet yönleri')
        self.diagrams['verdict'].setAccessibleName('Dikiş kapasitesinin kullanım oranı ve öneri')
        view = self.settings.get('weld_view')
        self.diagram_tabs.setCurrentIndex(0 if view == 'Kaynak ve yükler' else 1)
        self.diagram_tabs.currentChanged.connect(
            lambda index: self.settings.set('weld_view', self.diagram_tabs.tabText(index)))
        self.scope_note = label(rules.SCOPE, 'muted')
        self.right.insertWidget(self.right.indexOf(self.report_disclosure), self.scope_note)
        self.update_result()

    def label_forces(self):
        for key, title in (('along_force', 'Boyuna yük F∥'), ('across_force', 'Dik yük F⊥')):
            self.form.form.labelForField(self.form.fields[key]).setText(f'{title} · {self.unit}')

    def convert_forces(self, unit):
        """Keep the same force when the unit changes: 10 kN becomes 1.019,72 kg."""
        if unit not in rules.FORCE_UNITS or unit == self.unit:
            return
        ratio = rules.FORCE_UNITS[self.unit]/rules.FORCE_UNITS[unit]
        self.unit = unit
        for key in ('along_force', 'across_force'):
            try:
                value = parse(self.form.value(key))
            except ValueError:
                continue
            self.form.set_value(key, fmt(round(value*ratio, 6)))
        self.label_forces()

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
        self.diagrams['weld'].render_geometry(lambda scene: draw_weld(scene, result, appearance))
        self.diagrams['verdict'].render_geometry(lambda scene: draw_verdict(scene, result, appearance))

    def update_result(self):
        process = self.form.value('process')
        if process in rules.PROCESSES:
            code, note = rules.PROCESSES[process]
            self.process_note.setText(f'ISO 4063 · {code}. {note}')
        try:
            self.result = result = rules.calculate(**self.form.values())
        except ValueError as error:
            self.result = None
            self.invalid(error)
            self.details.clear()
            self.render(None)
            return
        percent = number(result.directional_ratio*100)
        if not result.total_force_n:
            self.headline.setText('Kuvvet girin')
            self.summary.setText('Dikiş yüksüz; kuvvet girildiğinde taşıyıp taşımadığı görünür.')
        elif result.ok:
            self.headline.setText(f'Dikiş yeterli · kullanım %{percent}')
            self.summary.setText(f'Bu dikiş aynı yönde yaklaşık {force_text(result, result.capacity_n)} taşır; '
                                 f'uygulanan yük {force_text(result, result.total_force_n)}.')
        else:
            self.headline.setText(f'Dikiş yetersiz · kullanım %{percent}')
            text = remedy(result)
            self.summary.setText(text[0].upper()+text[1:])
        warnings = list(result.warnings)
        if result.ok and result.simplified_ratio > 1:
            warnings.append('Basit yöntem sınırı aştı; ayrıntılı yöntemle dikiş yeterli.')
        self.details.setText('\n'.join(warnings))
        self.render(result)
        self.present([
            ('Kapsam', rules.SCOPE), ('Geometri varsayımı', rules.GEOMETRY), ('Kaynak', rules.SOURCE),
            ('Kaynak yöntemi', f'{result.process} · ISO 4063 {result.process_code}'),
            ('Yöntemin etkisi', rules.PROCESS_NOTE),
            ('Ana malzeme', result.material), ('fu kaynağı', result.fu_source), ('fu · MPa', fmt(result.fu_mpa)),
            ('βw / γM2', f'{fmt(result.beta_w)} / {fmt(result.gamma_m2)}'),
            ('Boğaz a / bacak z · mm', f'{fmt(result.throat_mm)} / {fmt(result.leg_mm)}'),
            ('Dikiş boyu × sayısı · mm', f'{fmt(result.length_mm)} × {result.count} = {fmt(result.total_length_mm)}'),
            ('İnce parça · mm', fmt(result.thin_plate_mm)),
            ('Yük birimi', result.force_unit),
            (f'Kuvvet boyunca F∥ / dik F⊥ · {result.force_unit}',
             f'{fmt(result.force(result.along_n))} / {fmt(result.force(result.across_n))}'),
            ('Kuvvet boyunca F∥ / dik F⊥ · N', f'{fmt(result.along_n)} / {fmt(result.across_n)}'),
            ('Geometrik boğaz üst sınırı · mm', fmt(result.maximum_throat_mm)),
            ('Etkin boğaz alanı · mm²', fmt(result.throat_area_mm2)),
            ('σ⊥ / τ⊥ / τ∥ · MPa',
             ' / '.join(map(fmt, (result.normal_mpa, result.shear_transverse_mpa, result.shear_longitudinal_mpa)))),
            ('Eşdeğer gerilme / sınır · MPa', f'{fmt(result.equivalent_mpa)} / {fmt(result.equivalent_limit_mpa)}'),
            ('Boğaza dik çekme gerilmesi sınırı · MPa', fmt(result.normal_limit_mpa)),
            ('Yönsel kullanım · %', fmt(result.directional_ratio*100)),
            ('Dikiş yükü / Fw,Rd · N/mm', f'{fmt(result.load_n_per_mm)} / {fmt(result.resistance_n_per_mm)}'),
            ('Basitleştirilmiş kullanım · %', fmt(result.simplified_ratio*100)),
            (f'Taşıyabileceği yük · {result.force_unit}', fmt(result.force(result.capacity_n))),
            ('Yeterli boğaz a · mm', fmt(result.required_throat_mm)),
            ('Yeterli dikiş boyu · mm', fmt(result.required_length_mm)),
            *[('Uyarı', warning) for warning in warnings],
        ])
        self.set_status('Kaynak dikişi ön boyutlandırması güncel.')

