"""Application information and developer contact details in native Qt dialogs."""
from html import escape

from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QWidget,QCheckBox,QFileDialog,QTextBrowser

from shared.app_info import AUTHOR,GITHUB_URL,EMAIL,LINKEDIN_URL,COPYRIGHT,DISCLAIMER,ROOT,version_text,revision_text
from .components import button,label,scroll


def link(text,target):
    widget=label(f'<a href="{escape(target,quote=True)}">{escape(text)}</a>')
    widget.setTextFormat(Qt.RichText)
    widget.setTextInteractionFlags(Qt.TextBrowserInteraction)
    widget.setOpenExternalLinks(False);widget.setToolTip(target)
    widget.linkActivated.connect(lambda url:QDesktopServices.openUrl(QUrl(url)))
    return widget


class AboutDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setWindowTitle('GOKWORKS · Hakkında');self.setMinimumSize(380,300)
        available=self.screen().availableGeometry()
        self.resize(min(620,available.width()-40),min(420,available.height()-60))
        outer=QVBoxLayout(self);outer.setSpacing(12)
        content=QWidget();body=QVBoxLayout(content);body.setContentsMargins(4,4,4,4);body.setSpacing(12)
        body.addWidget(label('GOKWORKS','section'))
        body.addWidget(label('CAD aktarımı, ürün ağacı, sac yerleşimi, profil kesimi ve mühendislik hesaplamaları '
                             'için geliştirilmiş ücretsiz ve açık kaynaklı masaüstü mühendislik araçları.'))
        fields=QFormLayout();fields.setSpacing(8)
        self.developer=label(AUTHOR);self.version=label(version_text())
        self.version.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.version.setToolTip(revision_text())
        self.github=link('github.com/gkkizil/gokworks',GITHUB_URL)
        fields.addRow('Geliştirici',self.developer);fields.addRow('Sürüm',self.version);fields.addRow('GitHub',self.github)
        body.addLayout(fields)
        self.release_notes_button = button('Bu sürümde yenilikler', self.show_release_notes)
        body.addWidget(self.release_notes_button, alignment=Qt.AlignLeft)
        body.addWidget(label('Sorumluluk reddi','section'))
        self.disclaimer=label(DISCLAIMER);self.disclaimer.setTextFormat(Qt.PlainText)
        self.disclaimer.setTextInteractionFlags(Qt.TextSelectableByMouse);body.addWidget(self.disclaimer)
        body.addWidget(label(COPYRIGHT,'muted'));body.addStretch()
        outer.addWidget(scroll(content),1)
        self.mask_report=QCheckBox('Kullanıcı adı ve dosya yollarını maskele');self.mask_report.setChecked(True)
        self.report_button=button('Hata raporu oluştur…',self.create_report)
        self.report_button.setToolTip('Sürüm, açık sayfa, son günlük metni ve günlük dosyalarını tek ZIP dosyasına kaydeder.')
        self.report_status=label('','muted')
        actions=QHBoxLayout()
        actions.addWidget(self.report_button);actions.addWidget(self.mask_report)
        actions.addStretch();actions.addWidget(button('Kapat',self.accept))
        outer.addWidget(self.report_status);outer.addLayout(actions)

    def show_release_notes(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Bu sürümde yenilikler')
        available = dialog.screen().availableGeometry()
        dialog.resize(min(680, available.width()-40), min(540, available.height()-60))
        layout = QVBoxLayout(dialog)
        notes = QTextBrowser(dialog)
        notes.setAccessibleName('Sürüm notları')
        notes.setOpenLinks(False)
        repository = QUrl(f'{GITHUB_URL}/blob/main/')
        notes.anchorClicked.connect(lambda url: QDesktopServices.openUrl(repository.resolved(url)))
        try:
            notes.setMarkdown((ROOT/'CHANGELOG.md').read_text(encoding='utf-8'))
        except (OSError, UnicodeError):
            notes.setPlainText('Sürüm notları dosyası açılamadı.')
        layout.addWidget(notes)
        layout.addWidget(button('Kapat', dialog.accept), alignment=Qt.AlignRight)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def report_context(self):
        """Open page, its title and its status/log text from the main window (if any)."""
        window=self.parent();mode=getattr(window,'mode','') or ''
        pages=getattr(window,'pages',None);page=None
        if pages is not None and mode:
            try:page=pages[mode]
            except (KeyError,TypeError):page=None
        from .app import MODULES
        title=next((name for key,name,_ in MODULES if key==mode),mode)
        lines=[]
        if page is not None:
            lines.append('Durum: '+str(getattr(page,'status_text','')))
            log=getattr(getattr(page,'results',None),'log',None)
            if log is not None and hasattr(log,'toPlainText'):lines.append(log.toPlainText())
        return mode,title,'\n'.join(lines)

    def create_report(self,path=None):
        from shared.error_report import build_report
        from datetime import datetime
        if not path:
            default=f'GOKWORKS-hata-raporu-{datetime.now():%Y%m%d-%H%M}.zip'
            path,_=QFileDialog.getSaveFileName(self,'Hata raporunu kaydet',default,'ZIP (*.zip)')
            if not path:return None
        mode,title,text=self.report_context()
        try:
            output=build_report(path,page=mode,page_title=title,last_text=text,mask=self.mask_report.isChecked())
        except (OSError,ValueError) as error:
            self.report_status.setText(f'Hata raporu kaydedilemedi: {error}');return None
        self.report_status.setText(f'Hata raporu kaydedildi: {output}')
        return output


class ContactDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setWindowTitle('GOKWORKS · İletişim');self.setMinimumSize(340,240)
        available=self.screen().availableGeometry()
        self.resize(min(520,available.width()-40),min(300,available.height()-60))
        layout=QVBoxLayout(self);layout.setContentsMargins(16,16,16,12);layout.setSpacing(12)
        layout.addWidget(label('İletişim','section'));layout.addWidget(label(AUTHOR))
        layout.addWidget(label('GOKWORKS ile ilgili soru, öneri ve geri bildirimleriniz için:','muted'))
        fields=QFormLayout();fields.setSpacing(10)
        self.email=link(EMAIL,'mailto:'+EMAIL);self.linkedin=link('Orhan Gökkızıl · LinkedIn',LINKEDIN_URL)
        fields.addRow('E-posta',self.email);fields.addRow('LinkedIn',self.linkedin);layout.addLayout(fields)
        layout.addStretch();layout.addWidget(label(COPYRIGHT,'muted'))
        actions=QHBoxLayout();actions.addStretch();actions.addWidget(button('Kapat',self.accept));layout.addLayout(actions)
