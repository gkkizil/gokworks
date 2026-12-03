"""Drawing set PDF (P1): the assembly's drawing PDFs in BOM order behind one cover page.

Drawing PDFs come from the PDF export folder (one ``<drawing name>.pdf`` per
drawing; a drawing is matched to the part or assembly with the same file
name). Order: the top assembly, then the BOM tree top-down; a part used in
several places appears once, at its first position. The cover lists every
position with its page or "PDF yok". Merging uses pypdf (BSD-3-Clause); the
result is written to a temporary file and moved over the target when complete.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from html import escape
import os
from pathlib import Path, PureWindowsPath
from tempfile import mkstemp

from modules.pdf.assembly import match_drawings
from shared.settings import _publish


@dataclass(frozen=True)
class Item:
    position: str
    name: str
    kind: str
    configuration: str
    pdf: str | None          # None = no drawing PDF found
    pages: int = 0
    stale: bool = False


def _index(folder):
    """{file stem casefold: pdf path} for every PDF under ``folder`` (first found wins)."""
    found = {}
    for path in sorted(Path(folder).rglob('*.pdf'), key=lambda p: (len(p.parts), str(p).casefold())):
        if path.name.startswith('.gokworks-'):
            continue
        found.setdefault(path.stem.casefold(), path)
    return found


def _older_than_drawing(pdf, drawing):
    try:
        if drawing is None:
            name = pdf.with_suffix('.slddrw').name.casefold()
            drawing = next((path for path in pdf.parent.iterdir()
                            if path.name.casefold() == name and path.is_file()), None)
        return drawing is not None and pdf.stat().st_mtime_ns < drawing.stat().st_mtime_ns
    except OSError:
        return False


def plan(result, folder):
    """Items in BOM order: the top assembly first, then each part/assembly once."""
    if not Path(folder).is_dir():
        raise ValueError('Teknik resim PDF klasörü bulunamadı.')
    pdfs = _index(folder)
    items, seen = [], set()
    top = PureWindowsPath(result.assembly).stem
    items.append(Item('0', top, 'Montaj', result.configuration, str(pdfs[top.casefold()]) if top.casefold() in pdfs else None))
    seen.add(top.casefold())
    for node in result.tree:
        key = node.name.casefold()
        if key in seen:
            continue
        seen.add(key)
        pdf = pdfs.get(key)
        items.append(Item(node.number, node.name, node.kind, node.configuration, str(pdf) if pdf else None))
    models = [path for path in (result.assembly, *(node.path for node in result.tree))
              if path and Path(path).is_absolute() and Path(path).stem.casefold() in pdfs]
    drawings, _ = match_drawings(result.assembly, models) if models else ((), ())
    by_stem = {Path(path).stem.casefold(): Path(path) for path in drawings}
    return [replace(item, stale=_older_than_drawing(Path(item.pdf), by_stem.get(item.name.casefold())))
            if item.pdf else item for item in items]


def _cover(path, result, items, now):
    """One cover page (A4) with the position list; Qt is only needed here."""
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument
    writer = QPdfWriter(str(path)); writer.setResolution(96)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter)
    writer.setTitle('Teknik resim seti'); writer.setCreator('GOKWORKS')
    rows = ''.join(f'<tr><td>{escape(i.position)}</td><td>{escape(i.name)}</td><td>{escape(i.kind)}</td>'
                   f'<td>{escape(i.configuration)}</td><td>{i.pages if i.pdf else "PDF yok"}'
                   f'{" · PDF eski" if i.stale else ""}</td></tr>' for i in items)
    missing = sum(i.pdf is None for i in items)
    html = (f'<h1>Teknik resim seti</h1><p><b>{escape(PureWindowsPath(result.assembly).name)}</b> · '
            f'{escape(result.configuration)}<br>{now:%d.%m.%Y %H:%M} · {len(items)} konum · '
            f'{len(items)-missing} resim · {missing} resim bulunamadı</p>'
            '<p>Sıra ürün ağacı sırasıdır; birden çok yerde kullanılan parça ilk konumunda bir kez yer alır.</p>'
            '<table width="100%" cellspacing="0" cellpadding="3" border="1">'
            '<tr><th>Pozisyon</th><th>Parça / montaj</th><th>Tür</th><th>Konfigürasyon</th><th>Sayfa</th></tr>'
            f'{rows}</table>')
    document = QTextDocument(); document.setHtml(html)
    document.setPageSize(QSizeF(writer.width(), writer.height()))
    painter = QPainter(writer)
    try:
        if not painter.isActive():
            raise OSError('Kapak PDF yazıcısı açılamadı.')
        document.drawContents(painter)
    finally:
        painter.end()


def build(result, folder, destination, *, stop=None, now=None):
    """Write cover + drawings; returns (items, missing count)."""
    from pypdf import PdfReader, PdfWriter
    destination = Path(destination)
    if destination.suffix.lower() != '.pdf':
        raise ValueError('Resim seti .pdf uzantılı olmalı.')
    items = plan(result, folder)
    readers = []
    for index, item in enumerate(items):
        if stop is not None and stop.is_set():
            raise InterruptedError('Resim seti durduruldu.')
        if item.pdf:
            reader = PdfReader(item.pdf)
            readers.append((index, reader))
            items[index] = replace(item, pages=len(reader.pages))
    if not readers:
        raise ValueError('Klasörde bu montajın hiçbir teknik resim PDF’i bulunamadı; önce PDF aktarımını yapın.')
    now = now or datetime.now()
    fd, cover = mkstemp(prefix='.gokworks-', suffix='.pdf', dir=destination.parent); os.close(fd)
    fd, temporary = mkstemp(prefix='.gokworks-', suffix='.pdf', dir=destination.parent); os.close(fd)
    try:
        _cover(cover, result, items, now)
        writer = PdfWriter()
        writer.append(cover, outline_item='Kapak · içindekiler')
        for index, reader in readers:
            item = items[index]
            writer.append(reader, outline_item=f'{item.position} · {item.name}')
        writer.add_metadata({'/Title': f'{PureWindowsPath(result.assembly).stem} · teknik resim seti',
                             '/Creator': 'GOKWORKS'})
        with open(temporary, 'wb') as stream:
            writer.write(stream); stream.flush(); os.fsync(stream.fileno())
        _publish(Path(temporary), destination)
    finally:
        Path(cover).unlink(missing_ok=True); Path(temporary).unlink(missing_ok=True)
    return items, sum(item.pdf is None for item in items)
