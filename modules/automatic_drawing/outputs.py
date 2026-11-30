"""No-clobber drawing packages, same-folder staging and source fingerprints."""

import json
import math
import os
from pathlib import Path
import re
import string
from tempfile import mkstemp
import uuid

from shared.files import write_text_atomic
from .models import Box, SCHEMA_VERSION, checkpoint


class ExistingOutput(RuntimeError):
    pass


def fingerprint(path):
    stat = Path(path).stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def safe_name(value):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(value)).strip(' .')
    value = re.sub(r'\s+', ' ', value)[:140].rstrip(' .')
    if not value:
        value = 'Teknik-resim'
    if value.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL',
            *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        value = '_' + value
    return value


def output_stem(info, pattern):
    fields = {'name': Path(info.source.path).stem, 'configuration': info.source.configuration,
              'part_number': info.properties.get('PartNumber', '')}
    for _, field, spec, conversion in string.Formatter().parse(pattern):
        if field is not None and (field not in fields or spec or conversion):
            raise ValueError('Dosya adı yalnız {name}, {configuration}, {part_number} alanlarını kullanabilir.')
    return safe_name(pattern.format(**fields).rstrip('-_ '))


def _existing(folder, stem, suffixes):
    wanted = {(stem+s).casefold() for s in suffixes}
    return any(p.name.casefold() in wanted for p in folder.iterdir())


class OutputTransaction:
    """Stage in the FINAL folder, so relative model reference bases do not move.

    SLDDRW is always the primary deliverable. Optional exports and a JSON report
    form one package. Publication never replaces an existing file, including a
    file another process creates after the first existence check.
    """

    def __init__(self, info, options):
        self.info, self.options = info, options
        self.folder = Path(options.output_dir or Path(info.source.path).parent).resolve()
        self.staged, self.targets, self.published = {}, {}, {}
        self.lock = None
        self.suffixes = {'slddrw': '.SLDDRW', 'report': '.drawing.json'}
        if options.pdf: self.suffixes['pdf'] = '.pdf'
        if options.dxf: self.suffixes['dxf'] = '.dxf'

    def __enter__(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        stem = output_stem(self.info, self.options.naming)
        for number in range(10000):
            candidate = stem if not number else f'{stem}-{number:02d}'
            if _existing(self.folder, candidate, self.suffixes.values()):
                if self.options.existing == 'skip':
                    raise ExistingOutput('Mevcut çıktı atlandı: ' + candidate)
                continue
            lock = self.folder / ('.'+candidate+'.gokworks-drawing.lock')
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                if self.options.existing == 'skip':
                    raise ExistingOutput('Bu çıktı başka bir işlemde hazırlanıyor: ' + candidate)
                continue
            self.lock = lock
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                    stream.write(json.dumps({'source': self.info.source.path,
                                             'configuration': self.info.source.configuration}))
            except BaseException:
                try: os.close(fd)
                except OSError: pass
                lock.unlink(missing_ok=True); self.lock = None
                raise
            if _existing(self.folder, candidate, self.suffixes.values()):
                lock.unlink(); self.lock = None
                if self.options.existing == 'skip':
                    raise ExistingOutput('Çıktı başka bir işlem tarafından oluşturuldu.')
                continue
            try:
                token = uuid.uuid4().hex
                for kind, suffix in self.suffixes.items():
                    self.targets[kind] = self.folder / (candidate+suffix)
                    fd, temporary = mkstemp(prefix='.gokworks-drawing-'+token+'-', suffix=suffix,
                                            dir=self.folder)
                    os.close(fd)
                    self.staged[kind] = Path(temporary)
                return self
            except BaseException:
                self.__exit__(None, None, None)
                raise
        raise ValueError('Benzersiz çıktı adı üretilemedi.')

    def discard(self, kind):
        path = self.staged.pop(kind, None)
        self.targets.pop(kind, None)
        if path is not None:
            path.unlink(missing_ok=True)

    def write_report(self, result):
        self.staged['report'].write_text(json.dumps(result.as_dict(), ensure_ascii=False,
            indent=2, allow_nan=False), encoding='utf-8')

    def commit(self):
        if 'slddrw' not in self.staged or not self.staged['slddrw'].stat().st_size:
            raise RuntimeError('SLDDRW doğrulanmadan çıktı paketi yayımlanamaz.')
        try:
            # JSON last: a published report never describes an uncommitted drawing.
            for kind in sorted(self.staged, key=lambda k: (k == 'report', k)):
                source, target = self.staged[kind], self.targets[kind]
                if not source.is_file() or not source.stat().st_size:
                    raise RuntimeError('Boş veya eksik çıktı: ' + kind)
                try:
                    os.link(source, target)
                except FileExistsError:
                    raise ExistingOutput('Çıktı işlem sırasında oluşturuldu; üzerine yazılmadı: '+str(target))
                except OSError:
                    if os.name != 'nt':
                        raise
                    # Win32 MoveFile's rename semantics reject existing targets.
                    # This also supports SMB/FAT volumes that cannot hard-link.
                    os.rename(source, target)
                self.published[kind] = fingerprint(target)
                # Clear staged hard-links while publication can still roll back.
                source.unlink(missing_ok=True)
            self.lock.unlink()
            self.lock = None
            return {key: str(value) for key, value in self.targets.items()}
        except BaseException:
            # Remove only the exact files this transaction created.
            for kind, stamp in self.published.items():
                target = self.targets[kind]
                try:
                    if fingerprint(target) == stamp:
                        target.unlink()
                except OSError:
                    pass
            raise

    def __exit__(self, kind, error, tb):
        for path in self.staged.values():
            try: path.unlink(missing_ok=True)
            except OSError: pass  # a native file lock must not erase the real API error
        if self.lock is not None:
            try: self.lock.unlink(missing_ok=True)
            except OSError:
                if error is None:
                    raise
            finally: self.lock = None


OLE_HEADER = bytes.fromhex('d0cf11e0a1b11ae1')


def foreign_header(header):
    """PDF, ZIP or plain text: certainly not a native SolidWorks document."""
    return (header.startswith((b'%PDF-', b'PK\x03\x04'))
            or all(32 <= byte < 127 or byte in (9, 10, 13) for byte in header))


def check_file(path, kind):
    path = Path(path)
    if not path.is_file() or path.stat().st_size < 16:
        raise RuntimeError('Çıktı boş veya bulunamadı: '+str(path))
    with path.open('rb') as stream:
        header = stream.read(16)
        if kind == 'pdf':
            if not header.startswith(b'%PDF-'):
                raise RuntimeError('PDF dosya başlığı doğrulanamadı.')
            stream.seek(max(0, path.stat().st_size-2048))
            if b'%%EOF' not in stream.read():
                raise RuntimeError('PDF tamamlanmamış görünüyor.')
        elif kind == 'slddrw' and not header.startswith(OLE_HEADER) and foreign_header(header):
            # SolidWorks 2015+ no longer writes an OLE compound file (2025 SP5 SLDDRW starts
            # 'D0 61 70 30 00 00 00 04'); the format is undocumented. Only a recognisably
            # foreign file is refused here; verify_saved() reopens the drawing in SolidWorks.
            raise RuntimeError('SLDDRW dosya başlığı SolidWorks belgesi değil.')
    if kind == 'dxf':
        import ezdxf
        doc = ezdxf.readfile(path)
        if not doc.modelspace() and not any(len(layout) for layout in doc.layouts):
            raise RuntimeError('DXF içinde görünüş geometrisi bulunamadı.')
        audit = doc.audit()
        if audit.has_errors or audit.fixes:
            raise RuntimeError('DXF yapısal denetimi başarısız veya dosya onarım gerektiriyor.')
        return doc


def _view_has_ink(image, outline: Box, width_mm: float, height_mm: float) -> bool:
    # The native sheet origin is at the bottom left. The raster starts at the top left.
    sx, sy = image.width()/width_mm, image.height()/height_mm
    left = max(0, math.floor(outline.x*sx))
    right = min(image.width(), math.ceil(outline.right*sx))
    top = max(0, math.floor((height_mm-outline.top)*sy))
    bottom = min(image.height(), math.ceil((height_mm-outline.y)*sy))
    if right <= left or bottom <= top:
        return False
    pixels, stride = image.constBits(), image.bytesPerLine()
    return any(min(pixels[row*stride+left:row*stride+right]) < 245 for row in range(top, bottom))


def verify_pdf(path: Path, sheets: list[dict], stop=None) -> dict:
    """Read and render the saved PDF against the reopened SolidWorks sheets."""
    from PySide6.QtCore import QFile, QIODevice, QSize, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtPdf import QPdfDocument

    check_file(path, 'pdf')
    file = QFile(str(path))
    if not file.open(QIODevice.OpenModeFlag.ReadOnly):
        raise RuntimeError('Kaydedilen PDF okunamadı.')
    document = QPdfDocument()
    try:
        document.load(file)
        if document.error() != QPdfDocument.Error.None_ or document.status() != QPdfDocument.Status.Ready:
            raise RuntimeError('Kaydedilen PDF açılamadı.')
        page_count = document.pageCount()
        if not sheets or page_count != len(sheets):
            raise RuntimeError(f'PDF sayfa sayısı SLDDRW ile uyuşmuyor ({page_count}/{len(sheets)}).')
        pages = []
        for index, sheet in enumerate(sheets):
            checkpoint(stop)
            size = document.pagePointSize(index)
            width_mm, height_mm = (value*25.4/72 for value in (size.width(), size.height()))
            # The PDF MediaBox can be rounded to whole points by the exporter.
            if not (math.isclose(width_mm, sheet['width_mm'], abs_tol=1.) and
                    math.isclose(height_mm, sheet['height_mm'], abs_tol=1.)):
                raise RuntimeError(f'PDF sayfa boyutu SLDDRW ile uyuşmuyor: {sheet["name"]}.')
            factor = 1800/max(size.width(), size.height())
            image = document.render(index, QSize(round(size.width()*factor), round(size.height()*factor)))
            if image.isNull():
                raise RuntimeError(f'PDF sayfası görüntülenemedi: {sheet["name"]}.')
            # Qt PDF renders an unpainted area with alpha zero. Composite onto paper before sampling.
            paper = QImage(image.size(), QImage.Format.Format_RGB32)
            if paper.isNull():
                raise RuntimeError('PDF sayfası için bellek ayrılamadı.')
            paper.fill(Qt.GlobalColor.white)
            painter = QPainter(paper)
            painter.drawImage(0, 0, image)
            painter.end()
            paper = paper.convertToFormat(QImage.Format.Format_Grayscale8)
            views = sheet['views']
            if not views:
                raise RuntimeError(f'PDF ile karşılaştırılacak kayıtlı görünüş yok: {sheet["name"]}.')
            for view in views:
                if not _view_has_ink(paper, view['outline'], width_mm, height_mm):
                    raise RuntimeError(f'PDF görünüş alanı boş: {sheet["name"]} / {view["name"]}.')
            pages.append(dict(sheet=sheet['name'], width_mm=round(width_mm, 3),
                              height_mm=round(height_mm, 3), rendered_views=len(views)))
        return dict(page_count=page_count, pages=pages)
    finally:
        document.close()
        file.close()


def verify_dxf(path: Path, sheet: dict, stop=None) -> dict:
    """Compare exported vector bounds to native visible model edges at sheet scale."""
    from ezdxf import bbox, units
    from ezdxf.disassemble import recursive_decompose

    from .layout import union

    document = check_file(path, 'dxf')
    if document.units != units.MM:
        raise RuntimeError('DXF dosyasında mm birimi doğrulanamadı.')
    layouts = [layout for layout in document.layouts if len(layout)]
    if len(layouts) != 1:
        raise RuntimeError('DXF geometrisi tek pafta alanında bulunamadı.')
    layout = layouts[0]
    curves = {'LINE', 'ARC', 'CIRCLE', 'ELLIPSE', 'SPLINE', 'LWPOLYLINE', 'POLYLINE'}
    drawable = curves | {'INSERT'}
    boxes, layers = [], set()
    for entity in recursive_decompose(entity for entity in layout if entity.dxftype() in drawable):
        checkpoint(stop)
        if entity.dxftype() not in curves:
            continue
        bounds = bbox.extents([entity])
        if bounds.has_data and (bounds.size.x > 0. or bounds.size.y > 0.):
            boxes.append(Box(bounds.extmin.x, bounds.extmin.y, bounds.size.x, bounds.size.y))
            layers.add(entity.dxf.layer)
    evidence = []
    for view in sheet['views']:
        expected = view['geometry_outline']
        tolerance = max(.1, .005*max(expected.width, expected.height))
        region = expected.grow(tolerance)
        matching = [box for box in boxes if region.contains(box)]
        actual = union(matching)
        if actual is None or not actual.grow(tolerance).contains(expected):
            raise RuntimeError(f'DXF görünüş geometrisi veya pafta ölçeği uyuşmuyor: {view["name"]}.')
        evidence.append(dict(view=view['name'], width_mm=round(actual.width, 3),
                             height_mm=round(actual.height, 3), entities=len(matching)))
    if not evidence:
        raise RuntimeError('DXF ile karşılaştırılacak kayıtlı görünüş yok.')
    return dict(layout=layout.name, mode='sheet', scale=sheet['scale'], unit='mm',
                version=document.dxfversion, geometry_layers=sorted(layers), views=evidence)


def write_batch_report(path, results):
    payload = {'schema_version': SCHEMA_VERSION, 'results': [r.as_dict() for r in results],
               'summary': dict((status, sum(r.status == status for r in results))
                               for status in ('PASS', 'WARNING', 'FAIL', 'CANCELLED', 'SKIPPED')),
               'scope': 'PASS temel yapısal doğrulamadır; imalata serbest bırakma onayı değildir.'}
    return write_text_atomic(path, json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False))
