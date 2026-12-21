"""Shared three-column desktop / three-tab compact gear workspace."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QScrollArea,
    QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QWidget,
)
from gui_qt.components import Disclosure, card, fit_columns, label
from gui_qt.technical import table_number
from gui_qt.theme import ROW_HEIGHT


def advanced_form():
    host = QWidget()
    form = QFormLayout(host)
    form.setContentsMargins(0, 0, 0, 0)
    form.setRowWrapPolicy(QFormLayout.WrapLongRows)
    return Disclosure('Gelişmiş', host), form


def motion_bar(panel):
    bar = QWidget()
    row = QHBoxLayout(bar)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    panel.play_button.setFixedWidth(82)
    panel.selection.setSizeAdjustPolicy(QComboBox.AdjustToContents)
    for widget in (panel.play_button, panel.reset_button, panel.fit_button,
                   label('Hız', 'muted', wrap=False), panel.speed,
                   panel.pitch, panel.base, panel.selection):
        row.addWidget(widget)
    row.addStretch()
    area = QScrollArea()
    area.setFrameShape(QScrollArea.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(bar)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setFixedHeight(max(30, bar.sizeHint().height()) + area.horizontalScrollBar().sizeHint().height())
    return area


class ResultCards(QWidget):
    def __init__(self):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        self.items = []
        for i in range(4):
            box, layout = card()
            layout.setSpacing(2)
            title, value = label('', 'muted'), label('', 'result')
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            layout.addWidget(title)
            layout.addWidget(value)
            self.items.append((title, value))
            grid.addWidget(box, *divmod(i, 2))
            grid.setColumnStretch(i % 2, 1)

    def display(self, rows):
        for (title, value), (name, number, unit) in zip(self.items, rows, strict=True):
            title.setText(f'{name} · {unit}' if unit else name)
            value.setAccessibleName(title.text())
            value.setText(table_number(number))
            value.setToolTip(str(number).replace('.', ','))


def result_area(panel, layout, name):
    panel.summary = ResultCards()
    layout.addWidget(panel.summary)
    table = QTableWidget(0, 3)
    table.setHorizontalHeaderLabels(['Özellik', 'Değer', 'Birim'])
    table.setAccessibleName(name)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setAlternatingRowColors(True)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    table.horizontalHeaderItem(1).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    fit_columns(table, elastic=0, minimum=130, autofit=(1, 2))
    table.setMinimumHeight(200)
    panel.all_results = Disclosure('Tüm sonuçlar', table, expanded=True)
    layout.addWidget(panel.all_results, 1)
    panel.warnings = label('')
    layout.addWidget(panel.warnings)
    panel.details_label = label('', 'muted')
    panel.details = Disclosure('Hesap kapsamı ve varsayımlar', panel.details_label)
    layout.addWidget(panel.details)
    return table


def fill_table(table, rows):
    table.setRowCount(0)  # rowsInserted every time, so the column fitter re-measures new values.
    table.setRowCount(len(rows))
    for i, (name, value, unit) in enumerate(rows):
        for j, text in enumerate((name, table_number(value), unit)):
            cell = QTableWidgetItem(text)
            cell.setToolTip(str(value).replace('.', ',') if j == 1 else text)
            if j == 1:
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            table.setItem(i, j, cell)



class GearWorkspace(QStackedWidget):
    def __init__(self,inputs,viewer,results,parent=None):
        super().__init__(parent)
        self.panels=(inputs,viewer,results);self.compact_mode=False
        self.splitter=QSplitter(Qt.Horizontal);self.splitter.setChildrenCollapsible(False)
        for panel in self.panels:self.splitter.addWidget(panel)
        self.splitter.setStretchFactor(1,1);self.splitter.setSizes([300,600,350])
        self.compact_tabs=QTabWidget();self.addWidget(self.splitter);self.addWidget(self.compact_tabs)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        compact=self.width()<1100
        if compact==self.compact_mode:return
        self.compact_mode=compact
        if compact:
            for panel,title in zip(self.panels,('Parametreler','Görünüm','Sonuçlar / CAD')):
                self.compact_tabs.addTab(panel,title)
            self.compact_tabs.setCurrentIndex(1);self.setCurrentWidget(self.compact_tabs)
        else:
            while self.compact_tabs.count():self.compact_tabs.removeTab(0)
            for panel in self.panels:self.splitter.addWidget(panel);panel.show()
            self.setCurrentWidget(self.splitter);self.splitter.setSizes([300,max(300,self.width()-650),350])
