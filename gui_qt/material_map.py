"""User table: SOLIDWORKS (or supplier) material name → catalog name (S3).

Stored in the application settings; Nesting import and the DXF → Nesting
transfer list resolve names through it before catalog aliases.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QDialogButtonBox,
                               QHeaderView, QAbstractItemView, QComboBox)

from shared.materials import GRADES, MAP_KEY, clean_mapping, find
from .components import label, button


def load(settings):
    return clean_mapping(settings.get(MAP_KEY, {}))


def rows_to_mapping(rows):
    """[(source, target)] → mapping; empty rows skipped, duplicate sources rejected."""
    mapping, seen = {}, set()
    for source, target in rows:
        source, target = str(source).strip(), str(target).strip()
        if not source and not target:
            continue
        if not source or not target:
            raise ValueError('Her satırda SOLIDWORKS adı ve katalog adı birlikte gerekli.')
        if source.casefold() in seen:
            raise ValueError(f'{source} iki kez eşlenmiş.')
        seen.add(source.casefold()); mapping[source] = target
    return mapping


class MaterialMapDialog(QDialog):
    def __init__(self, parent, mapping, suggestions=()):
        super().__init__(parent)
        self.setWindowTitle('Malzeme eşleme')
        self.resize(640, 400)
        self.value = None
        layout = QVBoxLayout(self)
        layout.addWidget(label('SOLIDWORKS’te yazan malzeme adını katalogdaki ada eşleyin. Eşlenmeyen adlar '
                               'katalog eş adlarıyla (304 = AISI 304 = 1.4301) tanınır; tanınmayan ad olduğu gibi kalır.', 'muted'))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(['SOLIDWORKS malzeme adı', 'Katalog adı'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAccessibleName('Malzeme eşleme tablosu')
        layout.addWidget(self.table, 1)
        self.suggestions = list(dict.fromkeys(str(s) for s in suggestions if s))
        for source, target in mapping.items():
            self.add_row(source, target)
        tools = QHBoxLayout()
        tools.addWidget(button('Satır ekle', lambda: self.add_row(self.next_source(), '')))
        tools.addWidget(button('Seçili satırları kaldır', self.remove_selected)); tools.addStretch()
        layout.addLayout(tools)
        self.error = label('', 'error'); layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('Uygula'); buttons.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        buttons.accepted.connect(self.submit); buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def next_source(self):
        """First seen material name that has no row and is not a catalog name already."""
        taken = {self.source(r).casefold() for r in range(self.table.rowCount())}
        return next((s for s in self.suggestions if s.casefold() not in taken and find(s) is None), '')

    def add_row(self, source, target):
        row = self.table.rowCount(); self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(source))
        combo = QComboBox(); combo.setEditable(True)
        combo.addItems([grade.name for grade in GRADES]); combo.setCurrentText(target)
        combo.setAccessibleName('Katalog adı')
        self.table.setCellWidget(row, 1, combo)
        return row

    def source(self, row):
        item = self.table.item(row, 0)
        return item.text().strip() if item is not None else ''

    def target(self, row):
        widget = self.table.cellWidget(row, 1)
        return widget.currentText().strip() if widget is not None else ''

    def remove_selected(self):
        for row in sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)

    def submit(self):
        try:
            self.value = rows_to_mapping([(self.source(r), self.target(r)) for r in range(self.table.rowCount())])
        except ValueError as error:
            self.error.setText(str(error)); return
        self.accept()


def edit(parent, settings, suggestions=()):
    """Open the editor; saves and returns the new mapping, or None when cancelled."""
    dialog = MaterialMapDialog(parent, load(settings), suggestions)
    try:
        if dialog.exec() != QDialog.Accepted:
            return None
        settings.set(MAP_KEY, dialog.value)
        return dialog.value
    finally:
        dialog.deleteLater()
