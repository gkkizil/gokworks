"""Printable press-brake setup and checked motion, arranged by bend step."""
from pathlib import Path
from threading import Event

from PySide6.QtCore import QMarginsF, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextLayout, QTextOption

from modules.cad_converter.models import checkpoint
from modules.dxf_dwg.preview.viewer import Camera, VIEWS, raster
from shared.files import atomic_write
from . import springback, tonnage, workshop
from .service import PHASES, STATUS
from .standard import default_segments


MARGIN = 30
GAP = 10
INK = '#162434'
MUTED = '#435568'
NAVY = '#14283d'
RULE = '#d7e0e9'
PANEL = '#f1f5f9'
STATES = {
    'clear': ('#eaf5ee', '#20543b'),
    'collision': ('#fceceb', '#8f201c'),
    'unknown': ('#fff2db', '#714700'),
}
PAIR_LABELS = {'sac–die': 'sac–alt kalıp', 'sac–holder': 'sac–tutucu', 'sac–punch': 'sac–üst bıçak'}
FOOTNOTE = 'Üretim öncesi tezgâh, takım bağlantısı, CNC stroku ve proses iç R doğrulanır.'


def _number(value, digits=None):
    if value is None:
        return 'Bilinmiyor'
    if digits is not None and round(value, digits) == 0:
        value = 0
    return (f'{value:g}' if digits is None else f'{value:.{digits}f}').replace('.', ',')


def _text(value, width, size, bold=False):
    font = QFont('Arial')
    font.setPixelSize(size)
    font.setBold(bold)
    font.setHintingPreference(QFont.PreferNoHinting)
    font.setKerning(False)
    layout = QTextLayout(value.replace('\n', '\u2028'), font)
    if not value:
        return layout, 0
    options = QTextOption()
    options.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    options.setUseDesignMetrics(True)
    layout.setTextOption(options)
    layout.beginLayout()
    height = 0
    while (line := layout.createLine()).isValid():
        line.setLineWidth(width)
        line.setPosition(QPointF(0, height))
        height += line.height()
    layout.endLayout()
    return layout, height


class _Sheet:
    def __init__(self, pdf, painter, stop, exclusions):
        self.pdf, self.painter, self.stop = pdf, painter, stop
        scale = pdf.resolution() / 72
        painter.scale(scale, scale)
        self.right = pdf.width() / scale - MARGIN
        self.width = self.right - MARGIN
        self.height = pdf.height() / scale
        self.top = MARGIN + 47
        self.bottom = self.height - 46
        self.page = 0
        self.y = 0
        self.step_label = ''
        self.exclusions = exclusions

    def _paint(self, layout, x, y, colour):
        self.painter.setPen(QColor(colour))
        layout.draw(self.painter, QPointF(x, y))

    def start(self, step_label, *, continuation=False):
        checkpoint(self.stop)
        if self.page and not self.pdf.newPage():
            raise OSError('Büküm föyü için yeni PDF sayfası açılamadı.')
        self.page += 1
        self.step_label = step_label
        self.painter.fillRect(QRectF(MARGIN, MARGIN, self.width, 39), QColor(NAVY))
        self._paint(_text('Abkant büküm föyü', self.width - 150, 20, True)[0], MARGIN + 14, MARGIN + 7, '#ffffff')
        self._paint(_text(step_label, 120, 11, True)[0], self.right - 130, MARGIN + 6, '#ffffff')
        if continuation:
            self._paint(_text('Devam', 120, 9)[0], self.right - 130, MARGIN + 21, '#e2ebf4')
        self.y = self.top
        self.painter.fillRect(QRectF(MARGIN, self.height - 39, self.width, 1), QColor(RULE))
        self._paint(_text(FOOTNOTE, self.width - 78, 9)[0], MARGIN, self.height - 32, MUTED)
        self._paint(_text(f'Sayfa {self.page}', 65, 9, True)[0], self.right - 65, self.height - 32, MUTED)

    def reserve(self, height):
        if self.y + height > self.bottom:
            self.start(self.step_label, continuation=True)

    def text(self, value, *, size=10, colour=INK, bold=False, after=4):
        if not value:
            return
        layout, height = _text(value, self.width, size, bold)
        if height <= self.bottom - self.top:
            self.reserve(height)
            self._paint(layout, MARGIN, self.y, colour)
            self.y += height
        else:
            self.painter.setPen(QColor(colour))
            for index in range(layout.lineCount()):
                line = layout.lineAt(index)
                self.reserve(line.height())
                self.painter.setPen(QColor(colour))
                line.draw(self.painter, QPointF(MARGIN, self.y - line.y()))
                self.y += line.height()
        self.y += after

    def heading(self, title, *, keep=28):
        self.reserve(24 + keep)
        self.y += 3
        self.text(title, size=12, bold=True, after=4)

    def cards(self, cards, *, metric=False, heading=None):
        width = (self.width - GAP * (len(cards) - 1)) / len(cards)
        content = [(_text(label, width - 20, 9, True),
                    _text(value, width - 20, 17 if metric else 11, True),
                    _text(note, width - 20, 10))
                   for label, value, note in cards]
        height = max(sum(h for _, h in card) for card in content) + 19
        if height > self.bottom - self.top - 24:
            if heading:
                self.heading(heading)
            for label, value, note in cards:
                self.text(label, size=9, colour=MUTED, bold=True)
                self.text(value, size=11, bold=True)
                self.text(note)
            return
        if heading:
            self.heading(heading, keep=height)
        else:
            self.reserve(height)
        for index, ((title, title_h), (value, value_h), (note, _)) in enumerate(content):
            x = MARGIN + index * (width + GAP)
            self.painter.fillRect(QRectF(x, self.y, width, height), QColor(PANEL))
            self._paint(title, x + 10, self.y + 8, MUTED)
            self._paint(value, x + 10, self.y + 10 + title_h, NAVY)
            self._paint(note, x + 10, self.y + 12 + title_h + value_h, MUTED)
        self.y += height + 6

    def status(self, label, state):
        fill, colour = STATES[state]
        layout, height = _text(label, self.width - 24, 11, True)
        self.reserve(height + 16)
        self.painter.fillRect(QRectF(MARGIN, self.y, self.width, height + 14), QColor(fill))
        self.painter.fillRect(QRectF(MARGIN, self.y, 3, height + 14), QColor(colour))
        self._paint(layout, MARGIN + 11, self.y + 7, colour)
        self.y += height + 22

    def views(self, frame):
        height = 134
        self.heading('Kontrol edilen konum', keep=height + 40)
        width = (self.width - GAP) / 2
        camera = Camera()
        camera.zoom = 1.14
        for i, (title, angles) in enumerate((('İzometrik görünüş', VIEWS['İzometrik']),
                                              ('Uçtan görünüş', VIEWS['Sağ']))):
            camera.yaw, camera.pitch = angles
            image = raster(frame.mesh, round(width * 3), height * 3, camera.state(), self.stop, (241, 245, 249))
            checkpoint(self.stop)
            x = MARGIN + i * (width + GAP)
            self.painter.drawImage(QRectF(x, self.y, width, height), image)
            self._paint(_text(title, width, 9, True)[0], x + 2, self.y + height + 5, MUTED)
        self.y += height + 21
        self.text(f'{PHASES[frame.phase]} · Dönüş {_number(frame.angle, 2)}° · {len(frame.hits)} çarpışma çifti',
                  size=9, colour=MUTED, after=7)


def _tool_note(tool, chosen, bend, detail):
    segments = default_segments(tool, bend) if chosen is None else chosen
    spans = ' · '.join(f'x {_number(item.start)}, L {_number(item.length)}' for item in segments) or 'Atanmamış'
    rated = (f'{_number(tool.line_load)} {tool.line_load_unit} (üretici beyanı)'
             if tool.line_load is not None else 'Bilinmiyor')
    return f'{tool.maker}\n{detail}\nSegmentler (mm): {spans}\nHat yükü: {rated}'


def _contact_label(body_id):
    kind, _, rest = body_id.partition(':')
    label = {'punch': 'Üst bıçak', 'die': 'Alt kalıp'}.get(kind)
    code, separator, segment = rest.rpartition(':')
    return f'{label} {code} (segment {segment})' if label and separator else body_id


def _draw_step(sheet, plan, step, checked, frame, rm_override, springback_material, workshop_rows):
    part = plan.part
    bend = plan.bend(step.bend)
    punch, die = plan.tool(step.punch), plan.tool(step.die)
    channel = next((c for c in die.channels if c.id == step.channel), None)
    force = tonnage.step_tonnage(plan, step, rm_override)

    sheet.text(part.name, size=16, bold=True)
    identity = f'Konfigürasyon: {part.configuration} · Malzeme: {part.material} · Sac: {_number(part.thickness)} mm'
    sheet.text(identity, colour=MUTED)
    name = f'{bend.id} · {bend.label}' if bend.label and bend.label != bend.id else bend.id
    sheet.text(f'Büküm: {name}' + (' · Örnek geometri' if part.demo else ''), bold=True, after=8)
    sheet.status(STATUS[checked.status], checked.status)
    if force is not None and force.exceeded:
        sheet.status('Tahmini hat yükü takım sınırını aşıyor', 'collision')

    target = plan.inside(step)
    sheet.cards((
        ('Hedef iç açı', f'{_number(target)}°', f'CAD: {_number(bend.inside_angle)}°' if target != bend.inside_angle else ''),
        ('Dönüş', f'{_number(plan.turn(step))}°', ''),
        ('İç R (CAD)', f'{_number(bend.radius)} mm', ''),
        ('Etkin boy', f'{_number(bend.length, 2)} mm', ''),
    ), metric=True)
    fixed = 'Ana flanş sabit' if step.fixed_side == 'parent' else 'Karşı taraf sabit'
    direction = bend.direction * (-1 if step.reverse else 1)
    sheet.text(f'{fixed} · Parça yönü {step.orientation}° · Büküm yönü {direction:+d}', bold=True)

    tip = f'{_number(punch.tip_radius)} mm' if punch.tip_radius is not None else 'Bilinmiyor'
    v_detail = (f'Kanal {channel.id} · V {_number(channel.opening)} mm · Referans {channel.center}'
                if channel else f'Kanal {step.channel} · V ve referans bilinmiyor')
    sheet.cards((
        ('Üst bıçak', punch.code, _tool_note(punch, step.punch_segments, bend, f'Uç R: {tip}')),
        ('Alt kalıp', die.code, _tool_note(die, step.die_segments, bend, v_detail)),
    ), heading='Takım kurulumu')
    if frame:
        sheet.views(frame)
    if checked.first_hit:
        hit = checked.first_hit
        sheet.heading('İlk çarpışma')
        sheet.text(f'{PHASES[hit.phase]} · Dönüş {_number(hit.angle, 2)}°', bold=True)
        for entry in hit.hits:
            pair = ' ↔ '.join(_contact_label(body) for body in entry.pair)
            location = ' / '.join(f'{axis} {_number(value, 2)}' for axis, value in zip('XYZ', entry.location))
            sheet.text(f'{pair} · Konum {location} mm')

    sheet.heading('Proses tahminleri')
    if force is None:
        reason = 'malzeme dayanımı (Rm) bilinmiyor' if channel else 'seçili V kanalı bulunamadı'
        force_text = f'Tonaj hesabı: {reason}.'
    else:
        force_text = tonnage.describe(force) + ' · Genel hava bükümü yaklaşımı'
    sheet.text(force_text, bold=bool(force and force.exceeded))
    estimate = springback.step_springback(plan, step, springback_material)
    sheet.text('Geri yaylanma: bu adım için tahmin üretilemedi.' if springback_material and estimate is None
               else springback.describe(estimate))
    sheet.text(workshop.describe(workshop.step_row(plan, step, None, rows=workshop_rows), part))

    sheet.heading('Kontrol ve kaynak bilgileri')
    pairs = ', '.join(PAIR_LABELS.get(pair, pair) for pair in checked.pairs)
    sheet.text(f'{checked.samples} katı poz kontrolü · Çiftler: {pairs or "Yok"}', size=9)
    for note in checked.notes:
        sheet.text(note, size=9, colour=MUTED)
    sheet.text(f'Eksen: {bend.start} → {bend.end} mm · Ölçü kaynağı: {bend.provenance} · Parça kaynağı: {part.source}',
               size=9, colour=MUTED)
    sources = ' / '.join(dict.fromkeys((punch.source, die.source)))
    sheet.text(f'Takım kesiti kaynağı: {sources}', size=9, colour=MUTED)
    if sheet.exclusions:
        sheet.text('Kontrol kapsamı dışında: ' + ' · '.join(sheet.exclusions), size=9, colour=MUTED)


def export_pdf(plan, result, path, *, overwrite=False, stop=None, rm_override=None, springback_material=None,
               workshop_rows=()):
    if result.revision != plan.revision or tuple(step.step for step in result.steps) != tuple(range(len(plan.steps))):
        raise ValueError('Plan veya adım sonuçları değişti. PDF’den önce hareket kontrolünü yeniden çalıştırın.')
    stop = stop if stop is not None else Event()
    final_frames = {frame.step: frame for frame in result.frames if frame.phase == 'bend'}

    def write(temporary):
        pdf = QPdfWriter(str(temporary))
        pdf.setResolution(144)
        pdf.setPageSize(QPageSize(QPageSize.A4))
        pdf.setPageMargins(QMarginsF(), QPageLayout.Millimeter)
        pdf.setTitle('Abkant büküm föyü')
        pdf.setCreator('GOKWORKS')
        painter = QPainter(pdf)
        if not painter.isActive():
            raise OSError('PDF yazıcısı açılamadı.')
        try:
            sheet = _Sheet(pdf, painter, stop, result.excluded)
            for i, (step, checked) in enumerate(zip(plan.steps, result.steps), 1):
                sheet.start(f'Adım {i} / {len(plan.steps)}')
                frame = checked.first_hit or final_frames.get(i - 1)
                _draw_step(sheet, plan, step, checked, frame, rm_override, springback_material, workshop_rows)
        finally:
            painter.end()

    return atomic_write(Path(path), write, overwrite=overwrite, stop=stop)
