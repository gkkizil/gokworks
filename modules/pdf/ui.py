"""PDF workspace, preserving the shared transfer commands and export engine."""

from PySide6.QtWidgets import QWidget, QFrame, QHBoxLayout, QVBoxLayout

from gui_qt.export import ExportPage
from gui_qt.components import Disclosure, label
from gui_qt.icons import icon
from gui_qt.theme import COLORS, SPACING
from .presentation import PdfResultsPanel


class PdfPage(ExportPage):
    def __init__(self, context):
        super().__init__(context, 'pdf')
        self.description_label.setText('Teknik resimlerinizi tüm sayfalarıyla PDF olarak kaydedin.')
        self.results.choose_source.clicked.connect(self.source.browse)
        self.progressChanged.connect(self.results.show_progress)
        self._arrange_source()
        # Second source: the assembly open in SolidWorks instead of a folder.
        self.assembly_scan = None
        self.assembly_button = self.action('Aktif montajı tara', self.scan_assembly)
        self.actions.removeWidget(self.assembly_button)
        self.actions.insertWidget(self.actions.indexOf(self.scan_button)+1, self.assembly_button)
        self.assembly_button.setToolTip('SolidWorks\'te açık montajdaki parça ve alt montajların teknik resimlerini bulur.\n'
                                        'Teknik resim, modelle aynı adı taşıyan .SLDDRW dosyasıdır (modelin klasöründe '
                                        'veya montaj klasörünün altında).')
        self.source.changed.connect(lambda *_: self.clear_assembly())
        self.theme_changed()

    # ---- active assembly as the source ---------------------------------------------------
    def scan_assembly(self):
        if not self.can_start():
            return
        from .assembly import scan_active_assembly
        self.results.reset(); self.assembly_scan = None; self.show_assembly()
        self.jobs.start(self, scan_active_assembly)
        self.set_status('Aktif montaj taranıyor…')

    def clear_assembly(self):
        if self.assembly_scan is not None:
            self.assembly_scan = None; self.show_assembly()

    def show_assembly(self):
        scan = self.assembly_scan
        if scan is None:
            self.assembly_info.hide()
            self.source_hint.setText('Her çizim için bir PDF.\nTüm sayfalar dahil edilir.')
            return
        from pathlib import Path
        text = (f'Kaynak: aktif montaj · {Path(scan["assembly"]).name}\n'
                f'{scan["models"]} model · {len(scan["drawings"])} teknik resim bulundu')
        if scan['missing']:
            text += f' · {len(scan["missing"])} modelin teknik resmi yok'
        self.assembly_info.setText(text); self.assembly_info.show()
        self.source_hint.setText('PDF’ler çıktı klasörüne yan yana kaydedilir.\nKlasör kaynağına dönmek için “Klasörü tara”.')

    def scan(self):
        self.clear_assembly()
        super().scan()

    def start_export(self):
        if self.assembly_scan is None:
            return super().start_export()
        if not self.can_start():
            return
        values = self.form.values()
        output = values['output'].strip()
        if not output:
            return self.set_status('Geçerli bir çıktı klasörü seçin.', True)
        if not self.assembly_scan['drawings']:
            return self.set_status('Aktif montajda aktarılacak teknik resim bulunamadı.', True)
        self.settings.flush()
        self.prepare_export_results()
        from pathlib import Path
        from gui_qt import export as shared
        drawings = list(self.assembly_scan['drawings'])
        folder = str(Path(self.assembly_scan['assembly']).parent)
        overwrite, save_drawings = values['overwrite'], values['save_drawings']

        def operation(sink, stop):
            target = Path(output)
            if target.exists() and not target.is_dir():
                raise ValueError('Çıktı konumu bir klasör olmalı.')
            shared.export_drawings(folder, output, False, overwrite, sink, stop, drawings=drawings, save_drawings=save_drawings)

        self.jobs.start(self, operation)
        self.set_status(f'{len(drawings)} teknik resim PDF’e aktarılıyor…')

    def handle_events(self, events):
        rest = []
        for kind, value in events:
            if kind == 'assembly_scan':
                self.assembly_scan = value; self.show_assembly()
                if value['missing']:
                    from pathlib import Path
                    self.results.append_log(f'Teknik resmi bulunamayan {len(value["missing"])} model: '
                                            + ', '.join(Path(m).name for m in value['missing']))
            elif kind == 'done' and value.get('state') == 'assembly':
                scan = self.assembly_scan or {}
                found, missing = len(scan.get('drawings', ())), len(scan.get('missing', ()))
                self.set_status(f'Montaj tarandı · {found} teknik resim bulundu'
                                + (f', {missing} modelin teknik resmi yok (İşlem günlüğü)' if missing else '')
                                + '. “Aktarımı başlat” ile PDF’e kaydedin.', bool(not found))
            else:
                rest.append((kind, value))
        if rest:
            super().handle_events(rest)

    def create_results(self):
        return PdfResultsPanel(lambda:self.context.appearance)

    def _arrange_source(self):
        panel = self.source_scroll.widget(); layout = panel.layout()
        retained = (self.form,self.output_form,self.options,self.source_files)
        while layout.count():
            item = layout.takeAt(0); widget = item.widget()
            if widget is not None and widget not in retained:
                widget.hide(); widget.deleteLater()
        # The scroll area already reserves its scrollbar width. Keep outer
        # padding out of the minimum width of its independently padded blocks.
        layout.setContentsMargins(0,0,0,0); layout.setSpacing(10)
        self.source_block = self._source_block('Kaynak çizimler',self.form)
        self.assembly_info = label('', 'muted'); self.assembly_info.setObjectName('pdfAssemblySource')
        self.assembly_info.hide(); self.source_block.layout().addWidget(self.assembly_info)
        self.output_block = self._source_block('PDF çıktı klasörü',self.output_form,self.open_output_button)
        layout.addWidget(self.source_block); layout.addWidget(self.output_block)
        self.options_form.fields['recursive'].setText('Alt klasörleri dahil et')
        self.options_form.fields['overwrite'].setText('Mevcut PDF’lerin üzerine yaz')
        self.options.setContentsMargins(SPACING['xs'],0,SPACING['xs'],0)
        layout.addWidget(self.options)
        self.inventory = Disclosure('Bulunan teknik resimler',self.source_files,expanded=False)
        self.inventory.setContentsMargins(SPACING['xs'],0,SPACING['xs'],0)
        self.source_files.view.setMinimumHeight(140)
        layout.addWidget(self.inventory)
        layout.addStretch(1)
        hint_host = QWidget(); hint_layout = QVBoxLayout(hint_host)
        hint_layout.setContentsMargins(12,10,12,10)
        self.source_hint = label('Her çizim için bir PDF.\nTüm sayfalar dahil edilir.','muted')
        hint_layout.addWidget(self.source_hint)
        layout.addWidget(hint_host)
        for picker in (self.source,self.output):
            picker.entry.setToolTip(picker.text())
            picker.changed.connect(lambda text,p=picker:p.entry.setToolTip(text))

    @staticmethod
    def _source_block(title,form,trailing=None):
        block = QFrame(); block.setProperty('pdfBlock',True)
        body = QVBoxLayout(block); body.setContentsMargins(12,12,12,12); body.setSpacing(10)
        heading = QHBoxLayout(); heading.setSpacing(8)
        heading.addWidget(label(title,'section'),1)
        if trailing is not None:heading.addWidget(trailing)
        body.addLayout(heading); body.addWidget(form)
        return block

    def theme_changed(self):
        super().theme_changed()
        if not hasattr(self,'assembly_info'): return
        colors = COLORS[self.context.appearance]
        for picker in (self.source,self.output):
            picker.choose.setIcon(icon('folder',colors['muted']))
        self.results.refresh_icons()

    def refresh_outcome(self,*args):
        # The PDF summary already presents the same outcome counts above the
        # list. Keep the footer for filtered/total rows without a duplicate line.
        self.outcome.hide()
