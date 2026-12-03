"""Read-only stock movement history and its CSV/XLSX export."""
from pathlib import Path

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFileDialog, QTableView, QVBoxLayout

from gui_qt.components import button, configure_view, empty_state, fit_columns, label
from gui_qt.models import Column, TableModel
from modules.profile_cutting.reports import SHEET_LEDGER_COLUMNS, export_sheet_ledger, sheet_ledger_rows


class StockMovementsDialog(QDialog):
    def __init__(self, parent, movements, warning):
        super().__init__(parent)
        self.setWindowTitle('Sac stok hareketleri')
        self.resize(900, 520)
        layout = QVBoxLayout(self)
        if warning:
            layout.addWidget(label(warning, 'warning'))

        self.rows = sheet_ledger_rows(movements)
        columns = [Column(title, key, self.display_quantity if key == 'quantity' else None)
                   for title, key in SHEET_LEDGER_COLUMNS]
        self.model = TableModel(columns, self.rows, self)
        self.view = configure_view(QTableView())
        self.view.setAccessibleName('Sac stok hareketleri')
        self.view.setModel(self.model)
        fit_columns(self.view, elastic=5, minimum=120, defaults={0: 135, 1: 100, 2: 130, 3: 130, 4: 85})
        empty_state(self.view, 'Sac hareketi yok', 'Kayıtlı stok değişiklikleri ve onaylanan kesimler burada görünür.')
        layout.addWidget(self.view, 1)

        self.status = label('', 'muted')
        layout.addWidget(self.status)
        actions = QDialogButtonBox(QDialogButtonBox.Close)
        actions.button(QDialogButtonBox.Close).setText('Kapat')
        actions.rejected.connect(self.reject)
        self.export_button = button('Dışa aktar…', self.export)
        self.export_button.setEnabled(bool(self.rows))
        actions.addButton(self.export_button, QDialogButtonBox.ActionRole)
        layout.addWidget(actions)

    @staticmethod
    def display_quantity(value):
        return '' if value is None else str(value)

    def export(self):
        path, selected = QFileDialog.getSaveFileName(self, 'Sac stok hareketlerini kaydet',
                                                     'sac-stok-hareketleri.xlsx', 'Excel (*.xlsx);;CSV (*.csv)')
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() not in ('.xlsx', '.csv'):
            path = path.with_name(path.name + ('.csv' if selected.startswith('CSV') else '.xlsx'))
        try:
            export_sheet_ledger(path, self.rows)
        except (OSError, ValueError) as error:
            self.status.setText(f'Sac stok hareketleri kaydedilemedi. {error}')
            return
        self.status.setText(f'Sac stok hareketleri kaydedildi. {path}')
