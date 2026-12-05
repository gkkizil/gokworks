"""Operator review of the reusable material before updating physical stock."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout,
                               QListWidget, QListWidgetItem, QVBoxLayout)

from gui_qt.components import label
from .ui_widgets import NestingCanvas


class RemnantDialog(QDialog):
    def __init__(self,parent,project,plan,appearance):
        super().__init__(parent)
        self.setWindowTitle('Kesimi stoğa işle')
        self.resize(860,540)
        layout = QVBoxLayout(self)
        used = ' · '.join(f'{project.sheet(sheet_id).name} × {quantity}'
                          for sheet_id,quantity in plan.consumed)
        layout.addWidget(label(f'Stoktan düşülecek levhalar: {used}'))
        basis = ('Artık hesabı · Doğrulanmış telafili takım yolu, giriş ve çıkışlar dahil'
                 if plan.cam_signature else 'Artık hesabı · Nominal konturlar ve kesim rezervi')
        layout.addWidget(label(basis, 'muted'))
        self.list = QListWidget()
        self.list.setAccessibleName('Stoğa eklenecek artık saclar')
        if plan.remnants:
            layout.addWidget(label('Fiziksel olarak kullanılabilir artıkları seçin.'))
            review = QHBoxLayout()
            review.addWidget(self.list,1)
            canvas = NestingCanvas()
            canvas.theme = appearance
            canvas.setAccessibleName('Artık sac konturu önizlemesi')
            review.addWidget(canvas,2)
            layout.addLayout(review,1)
            for sheet in plan.remnants:
                item = QListWidgetItem(f'{sheet.name}\n{sheet.width:g} × {sheet.height:g} mm · {sheet.area:g} mm²')
                item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked)
                item.setData(Qt.UserRole,sheet.id)
                self.list.addItem(item)
            sheets = {sheet.id:sheet for sheet in plan.remnants}
            self.list.currentItemChanged.connect(
                lambda item,_: canvas.render_stock(project,sheets[item.data(Qt.UserRole)],margin=0) if item else canvas.empty())
            self.list.setCurrentRow(0)
        else:
            self.list.hide()
            layout.addWidget(label('Belirlenen ölçülerde kullanılabilir artık sac bulunamadı.'))
        confirmation = ('Mikro bağlantıları ayırdım ve seçili artık sacların ölçülerini kontrol ettim.'
                        if plan.tab_count else 'Kesim tamamlandı ve seçili artık sacları fiziksel olarak kontrol ettim.')
        confirmed = QCheckBox(confirmation)
        layout.addWidget(confirmed)
        actions = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        apply = actions.button(QDialogButtonBox.Ok)
        apply.setText('Stok kaydını işle')
        apply.setEnabled(False)
        actions.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        confirmed.toggled.connect(apply.setEnabled)
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        layout.addWidget(actions)

    def selected(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState()==Qt.Checked]
