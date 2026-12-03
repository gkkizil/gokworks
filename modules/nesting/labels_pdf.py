"""Printable A4 labels. Optional QR codes use Segno (https://segno.readthedocs.io/)."""

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter

from shared.files import atomic_write
from .dxf_import import check_cancel
from .labels import COLUMNS, ROWS, make_label
from .validation import validate_result


def _draw_qr(painter, square, label, encode):
    code = encode('\n'.join(label.lines), encoding='utf-8', eci=True)
    modules, _ = code.symbol_size()
    step = square.width()/modules
    painter.fillRect(square, Qt.white)
    for y, row in enumerate(code.matrix_iter(scale=1)):
        for x, dark in enumerate(row):
            if dark:
                painter.fillRect(QRectF(square.x()+x*step, square.y()+y*step, step, step), Qt.black)


def _draw_label(painter, rect, label, encode):
    painter.setPen(QColor('#555555'))
    painter.drawRect(rect)
    padding = rect.width()*.05
    text_rect = rect.adjusted(padding, padding, -padding, -padding)
    if encode is not None:
        side = min(text_rect.height(), rect.width()*.41)
        qr_rect = QRectF(text_rect.right()-side, text_rect.center().y()-side/2, side, side)
        _draw_qr(painter, qr_rect, label, encode)
        text_rect.setRight(qr_rect.left()-padding)
    text = '\n'.join(label.lines)
    flags = Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWrapAnywhere
    painter.setPen(Qt.black)
    for size in (10, 9, 8, 7, 6, 5):
        painter.setFont(QFont('Arial', size))
        if painter.boundingRect(text_rect, flags, text).height() <= text_rect.height():
            painter.drawText(text_rect, flags, text)
            return
    raise ValueError(f'{label.code} · {label.instance}: metin A4 etiketine sığmıyor.')


def export_labels_pdf(project, result, path, *, qr=False, overwrite=False, stop=None):
    validate_result(project, result, stop=stop)
    if not result.placements:
        raise ValueError('Etiket oluşturmak için önce parçaları levhaya yerleştirin.')
    encode = None
    if qr:
        from segno import make_qr
        encode = make_qr
    parts = {part.id: part for part in project.parts}

    def write(temporary):
        writer = QPdfWriter(str(temporary))
        writer.setResolution(144)
        writer.setPageSize(QPageSize(QPageSize.A4))
        writer.setPageMargins(QMarginsF(8, 8, 8, 8), QPageLayout.Millimeter)
        writer.setTitle(f'Parça etiketleri · {project.name}')
        writer.setCreator('GOKWORKS')
        width, height = writer.width()/COLUMNS, writer.height()/ROWS
        painter = QPainter(writer)
        try:
            if not painter.isActive():
                raise OSError('Etiket PDF yazıcısı açılamadı.')
            for index, placement in enumerate(result.placements):
                check_cancel(stop)
                slot = index % (COLUMNS*ROWS)
                if index and slot == 0 and not writer.newPage():
                    raise OSError('Etiket PDF sayfası oluşturulamadı.')
                row, column = divmod(slot, COLUMNS)
                rect = QRectF(column*width+.5, row*height+.5, width-1, height-1)
                label = make_label(project, parts[placement.part_id], placement)
                _draw_label(painter, rect, label, encode)
        finally:
            painter.end()

    return atomic_write(path, write, overwrite=overwrite, stop=stop)
