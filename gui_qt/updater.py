"""In-app update: download the new EXE with a progress bar, swap it in, restart on request."""
import threading

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox, QProgressDialog

from shared import update_check


class _Bridge(QObject):
    progress = Signal(int, int)
    finished = Signal(object, str)      # downloaded path or None, error text


def open_download_page():
    QDesktopServices.openUrl(QUrl(update_check.DOWNLOAD_URL))


def _offer_page(window, title, text):
    box = QMessageBox(QMessageBox.Warning, title, text, parent=window)
    page = box.addButton('İndirme sayfasını aç', QMessageBox.AcceptRole)
    box.addButton('Kapat', QMessageBox.RejectRole)
    try:
        box.exec()
        if box.clickedButton() is page:
            open_download_page()
    finally:
        box.deleteLater()


def run_update(window, release):
    """Download the release beside the running EXE; the old EXE is swapped out only when it is verified."""
    exe = update_check.running_executable()
    if exe is None:
        open_download_page()
        return
    size = (release or {}).get('size')
    dialog = QProgressDialog('GOKWORKS\'ün yeni sürümü indiriliyor…', 'Vazgeç', 0, 100, window)
    dialog.setWindowTitle('Güncelleme')
    dialog.setWindowModality(Qt.WindowModal)
    dialog.setMinimumDuration(0)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.setValue(0)
    bridge = _Bridge(dialog)
    stop = threading.Event()

    def show_progress(done, total):
        if total:
            dialog.setValue(min(99, int(done * 100 / total)))
            dialog.setLabelText(f'GOKWORKS\'ün yeni sürümü indiriliyor… {done / 1e6:.0f} / {total / 1e6:.0f} MB')

    def finish(path, error):
        dialog.close()
        dialog.deleteLater()
        if path is None:
            if error:
                _offer_page(window, 'Güncelleme indirilemedi', error)
            return
        try:
            update_check.install(path, exe)
        except OSError:
            update_check.cleanup(exe)
            _offer_page(window, 'Güncelleme kurulamadı',
                        f'GOKWORKS.exe bu klasörde değiştirilemedi:\n{exe.parent}\n\n'
                        'Klasör yazmaya kapalı olabilir. Yeni sürümü indirme sayfasından alıp '
                        'bu sürümü kapattıktan sonra çalıştırın.')
            return
        answer = QMessageBox.question(
            window, 'Güncelleme hazır',
            'Yeni sürüm kuruldu. GOKWORKS şimdi yeniden başlatılsın mı?\n\n'
            'Kaydedilmemiş işleriniz için kapanmadan önce sorulur. “Sonra” derseniz yeni sürüm '
            'GOKWORKS\'ü bir sonraki açışınızda çalışır.',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if answer == QMessageBox.Yes:
            window.restart_into(exe)

    bridge.progress.connect(show_progress)
    bridge.finished.connect(finish)
    dialog.canceled.connect(stop.set)

    def work():
        try:
            path = update_check.download(exe, size, progress=bridge.progress.emit, cancelled=stop.is_set)
        except update_check.Cancelled:
            path, error = None, ''
        except ValueError as exc:
            path, error = None, str(exc)
        except OSError:
            path, error = None, ('Yeni sürüm indirilemedi. İnternet bağlantısını ve bu klasöre yazma '
                                 f'iznini denetleyin:\n{exe.parent}')
        else:
            error = ''
        try:
            bridge.finished.emit(path, error)
        except RuntimeError:        # the window was closed during the download
            if path is not None:
                update_check.cleanup(exe)

    threading.Thread(target=work, name='gokworks-update-download', daemon=True).start()
    dialog.show()
