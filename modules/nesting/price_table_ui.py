"""Editor for cut/piercing prices by material and thickness (M1).

Values are parsed with the model's own validation; nothing is priced here.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
                               QDialogButtonBox, QHeaderView, QAbstractItemView)

from gui_qt.components import label, button
from modules.nesting.models import validate_price_table

COLUMNS = (('material', 'Malzeme'), ('thickness', 'Kalınlık · mm'), ('cut_price_m', 'Kesim · TL/m'),
           ('piercing_price', 'TL/delme'), ('speed_m_min', 'Kesim hızı · m/dk'),
           ('piercing_seconds', 'Delme süresi · sn'))


def _text(value):
    if value is None:
        return ''
    if isinstance(value, float):
        return f'{value:g}'.replace('.', ',')
    return str(value)


def parse_rows(cells):
    """Text cells (row lists) → validated table rows; empty rows are skipped."""
    rows = []
    for values in cells:
        if not any(str(v).strip() for v in values):
            continue
        record = dict(zip((key for key, _ in COLUMNS), (str(v).strip() for v in values)))
        for key in ('thickness', 'cut_price_m', 'piercing_price', 'speed_m_min', 'piercing_seconds'):
            if key in record:
                record[key] = record[key].replace(',', '.')
        if not record['speed_m_min']:
            record['speed_m_min'] = None
        rows.append(record)
    return validate_price_table(rows)


class PriceTableDialog(QDialog):
    def __init__(self, parent, rows, materials=(), thicknesses=()):
        super().__init__(parent)
        self.setWindowTitle('Kalınlığa göre kesim fiyatları')
        self.resize(720, 420)
        self.value = None
        self.materials, self.thicknesses = list(materials), list(thicknesses)
        layout = QVBoxLayout(self)
        layout.addWidget(label('Her satır bir malzeme ve kalınlık için kesim (TL/m) ve delme (TL/kontur) fiyatıdır. '
                               'Kesim hızı girilirse raporda plaka başına tahmini kesim süresi gösterilir. '
                               'Her kontur için delme süresi eklenir. Boş bırakılırsa 0 sn kullanılır. '
                               'Satırı olmayan parça, maliyet formundaki tek fiyatı kullanır ve raporda belirtilir.', 'muted'))
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([title for _, title in COLUMNS])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAccessibleName('Kesim fiyat tablosu')
        if self.materials:
            self.table.horizontalHeaderItem(0).setToolTip('Projedeki malzemeler: ' + ', '.join(self.materials))
        layout.addWidget(self.table, 1)
        for row in rows:
            self.add_row([_text(row.get(key)) for key, _ in COLUMNS])
        tools = QHBoxLayout()
        self.add_button = button('Satır ekle', self.add_suggested)
        self.remove_button = button('Seçili satırları kaldır', self.remove_selected)
        tools.addWidget(self.add_button); tools.addWidget(self.remove_button); tools.addStretch()
        layout.addLayout(tools)
        self.error = label('', 'error'); layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('Uygula'); buttons.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        buttons.accepted.connect(self.submit); buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_row(self, values):
        row = self.table.rowCount(); self.table.insertRow(row)
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            if column:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, column, item)
        return row

    def add_suggested(self):
        """Next material/thickness pair of the project that has no row yet."""
        taken = {(self.cell(r, 0).casefold(), self.cell(r, 1).replace(',', '.')) for r in range(self.table.rowCount())}
        material, thickness = (self.materials or [''])[0], ''
        for name in self.materials or ['']:
            for value in self.thicknesses:
                if (name.casefold(), f'{value:g}') not in taken:
                    material, thickness = name, f'{value:g}'.replace('.', ',')
                    break
            else:
                continue
            break
        row = self.add_row([material, thickness, '0', '0', '', ''])
        self.table.setCurrentCell(row, 2)

    def remove_selected(self):
        for row in sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)

    def cell(self, row, column):
        item = self.table.item(row, column)
        return item.text().strip() if item is not None else ''

    def cells(self):
        return [[self.cell(row, column) for column in range(len(COLUMNS))] for row in range(self.table.rowCount())]

    def submit(self):
        try:
            self.value = parse_rows(self.cells())
        except ValueError as error:
            self.error.setText(str(error)); return
        self.accept()
