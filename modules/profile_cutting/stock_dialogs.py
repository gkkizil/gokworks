"""Stock dialogs: purchase receipt, profile card, counting. Errors are shown inside the dialog, in Turkish."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QDialogButtonBox, QLineEdit,
                               QComboBox, QSpinBox, QCheckBox, QPlainTextEdit, QTableView, QAbstractItemView,
                               QFileDialog)

from gui_qt.components import label, button, configure_view, fit_columns
from gui_qt.models import TableModel, Column
from .inventory.models import KINDS, SURFACES, PRICE_UNITS, MIN_UNITS
from .inventory.service import InventoryError
from .fmt import length_mm


def _combo(values, current='', editable=True):
    box = QComboBox(); box.setEditable(editable); box.addItems([v for v in dict.fromkeys(values) if v])
    if current: box.setCurrentText(current) if editable else box.setCurrentIndex(max(0, box.findText(current)))
    return box


class _Dialog(QDialog):
    def __init__(self, parent, title, intro=''):
        super().__init__(parent)
        self.setWindowTitle(title); self.setModal(True)
        self.body = QVBoxLayout(self)
        if intro: self.body.addWidget(label(intro, 'muted'))
        self.form = QFormLayout(); self.form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.body.addLayout(self.form)
        self.error = label('', 'error'); self.error.hide(); self.body.addWidget(self.error)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.check); self.buttons.rejected.connect(self.reject)

    def finish(self):
        self.body.addWidget(self.buttons)

    def fail(self, message):
        self.error.setText(str(message)); self.error.show()

    def check(self):
        try:
            self.apply()
        except (InventoryError, ValueError) as error:
            self.fail(error); return
        self.accept()


class PurchaseDialog(_Dialog):
    """Goods receipt: profile, length, count, rack, supplier, waybill and cost (one ledger operation)."""
    def __init__(self, parent, inventory, *, section='', material='', sections=(), materials=()):
        super().__init__(parent, 'Satın alma girişi', 'Gelen profilleri stoğa ekleyin. Aynı profil, boy, konum ve '
                                                       'maliyetteki satıra adet eklenir.')
        self.inventory = inventory
        profiles = inventory.profiles(active_only=True)
        self.section = _combo([section, *sections, *[p.section for p in profiles]], section)
        self.material = _combo([material, *materials, *[p.material for p in profiles]], material)
        self.length = _combo(['6000', '6500', '12000'], '6000')
        self.count = QSpinBox(); self.count.setRange(1, 100000); self.count.setValue(1)
        self.location = QLineEdit(); self.location.setPlaceholderText('ör. A-3 raf')
        self.supplier = QLineEdit(); self.waybill = QLineEdit(); self.cost = QLineEdit(); self.lot = QLineEdit()
        self.cost.setPlaceholderText('isteğe bağlı'); self.lot.setPlaceholderText('isteğe bağlı')
        for title, widget in (('Profil kesiti', self.section), ('Malzeme', self.material), ('Boy · mm', self.length),
                              ('Adet', self.count), ('Konum', self.location), ('Tedarikçi', self.supplier),
                              ('İrsaliye no', self.waybill), ('Birim maliyet · TL/çubuk', self.cost),
                              ('Lot / heat no', self.lot)):
            widget.setAccessibleName('Satın alma ' + title.lower()); self.form.addRow(title, widget)
        self.section.currentTextChanged.connect(self.suggest)
        self.suggest(); self.finish(); self.resize(460, 0)

    def suggest(self, *args):
        p = self.inventory.find_profile(self.section.currentText(), self.material.currentText())
        if p:
            if p.supplier and not self.supplier.text(): self.supplier.setText(p.supplier)
            current = self.length.currentText()
            self.length.clear(); self.length.addItems(list(p.purchase_lengths)); self.length.setCurrentText(current or p.purchase_lengths[0])

    def apply(self):
        self.operation = self.inventory.purchase(
            self.section.currentText(), self.material.currentText(), self.length.currentText(), self.count.value(),
            location=self.location.text(), supplier=self.supplier.text(), waybill=self.waybill.text(),
            unit_cost=self.cost.text(), lot=self.lot.text())


class ProfileDialog(_Dialog):
    """Catalogue card: kg/m is filled from the section when empty; purchase lengths separated by commas."""
    def __init__(self, parent, inventory, profile=None):
        super().__init__(parent, 'Profil kartı' if profile else 'Yeni profil kartı',
                         'kg/m boş bırakılırsa kesitten hesaplanır (kutu, boru, lama, köşebent, dolu yuvarlak).')
        self.inventory, self.profile = inventory, profile
        p = profile
        self.fields = {}
        def text(key, title, value='', placeholder=''):
            field = QLineEdit(str(value)); field.setPlaceholderText(placeholder)
            self.fields[key] = field; self.form.addRow(title, field); field.setAccessibleName('Profil kartı ' + title)
        text('section', 'Profil kesiti', p.section if p else '', 'ör. 40x40x2')
        text('material', 'Malzeme', p.material if p else '', 'ör. S235JR')
        text('code', 'Kod', p.code if p else '')
        self.kind = _combo(KINDS, p.kind if p else 'Özel', editable=False); self.form.addRow('Tip', self.kind)
        self.surface = _combo(SURFACES, p.surface if p else 'Ham', editable=False); self.form.addRow('Yüzey', self.surface)
        text('standard', 'Standart', p.standard if p else '', 'ör. EN 10219')
        text('kg_per_m', 'kg/m', p.kg_per_m if p else '')
        text('purchase_lengths', 'Satın alma boyları · mm', ', '.join(p.purchase_lengths) if p else '6000', '6000, 6500, 12000')
        text('price', 'Birim fiyat · TL', p.price if p else '')
        self.price_unit = _combo(PRICE_UNITS, p.price_unit if p else 'kg', editable=False)
        self.form.addRow('Fiyat birimi', self.price_unit)
        text('supplier', 'Tedarikçi', p.supplier if p else '')
        text('min_level', 'Minimum stok', p.min_level if p else '')
        self.min_unit = _combo(MIN_UNITS, p.min_unit if p else 'm', editable=False)
        self.form.addRow('Minimum stok birimi', self.min_unit)
        text('min_offcut', 'Minimum artık boyu · mm', p.min_offcut if p else '', 'boş: genel sınır')
        self.note = QPlainTextEdit(p.note if p else ''); self.note.setMaximumHeight(60); self.form.addRow('Not', self.note)
        self.active = QCheckBox('Aktif'); self.active.setChecked(p.active if p else True); self.form.addRow('', self.active)
        self.finish(); self.resize(480, 0)

    def values(self):
        values = {k: f.text().strip() for k, f in self.fields.items()}
        values.update(kind=self.kind.currentText(), surface=self.surface.currentText(),
                      price_unit=self.price_unit.currentText(), min_unit=self.min_unit.currentText(),
                      note=self.note.toPlainText().strip(), active=self.active.isChecked())
        return values

    def apply(self):
        values = self.values()
        if self.profile is None:
            created = self.inventory.ensure_profile(values['section'], values['material'])
            rest = {k: v for k, v in values.items() if k not in ('section', 'material') and (v or k == 'active')}
            if not values['kg_per_m']: rest.pop('kg_per_m', None)
            self.result_profile = self.inventory.save_profile(created.id, **rest)
        else:
            if not values['kg_per_m']: values.pop('kg_per_m')
            self.result_profile = self.inventory.save_profile(self.profile.id, **values)


class CountDialog(_Dialog):
    """Stock counting: type the counted quantity, or export a sheet and import it filled in."""
    def __init__(self, parent, inventory):
        super().__init__(parent, 'Stok sayımı', 'Sayılan adedi “Sayılan” sütununa yazın; boş bırakılan satırlar '
                                                 'değişmez. Farklar sayım düzeltmesi olarak deftere işlenir.')
        self.inventory = inventory
        names = {p.id: p for p in inventory.profiles()}
        rows = [dict(kind='bar', ref=b.id, name=names[b.profile_id].name, length=b.length, location=b.location,
                     recorded=b.count, counted='') for b in inventory.bars(include_empty=True)]
        rows += [dict(kind='offcut', ref=c.id, name=f'{c.number} · {names[c.profile_id].name}', length=c.length,
                      location=c.location, recorded=1, counted='') for c in inventory.offcuts(statuses=('Stokta',))]
        self.model = TableModel((Column('Profil / artık', 'name'), Column('Boy · mm', 'length', length_mm),
                                 Column('Konum', 'location'), Column('Kayıtlı', 'recorded'), Column('Sayılan', 'counted')),
                                rows, editable=('counted',))
        self.table = configure_view(QTableView()); self.table.setModel(self.model); self.table.setSortingEnabled(False)
        self.table.setEditTriggers(QAbstractItemView.AllEditTriggers)
        self.table.setAccessibleName('Sayım listesi')
        fit_columns(self.table, elastic=0, minimum=80, autofit=(1, 2, 3, 4))
        self.body.insertWidget(1, self.table, 1)
        tools = QHBoxLayout()
        tools.addWidget(button('Sayım listesini dışa aktar…', self.export_sheet))
        tools.addWidget(button('Excel / CSV’den al…', self.import_sheet)); tools.addStretch()
        self.body.insertLayout(2, tools)
        self.finish(); self.resize(720, 520)

    def export_sheet(self):
        from .reports import count_sheet
        path, _ = QFileDialog.getSaveFileName(self, 'Sayım listesi', 'sayim.xlsx', 'Excel (*.xlsx);;CSV (*.csv)')
        if path:
            count_sheet(self.inventory, path)

    def import_sheet(self):
        from .reports import read_count_sheet
        path, _ = QFileDialog.getOpenFileName(self, 'Sayım listesi', '', 'Excel / CSV (*.xlsx *.csv)')
        if not path: return
        try:
            counted = read_count_sheet(path)
        except (ValueError, OSError) as error:
            self.fail(error); return
        for i, row in enumerate(self.model.rows):
            if (row['kind'], row['ref']) in counted:
                self.model.setData(self.model.index(i, 4), str(counted[(row['kind'], row['ref'])]), Qt.EditRole)

    def counted(self):
        result = {}
        for row in self.model.rows:
            if str(row['counted']).strip() != '':
                result[(row['kind'], row['ref'])] = row['counted']
        return result

    def apply(self):
        self.operation = self.inventory.count(self.counted())
