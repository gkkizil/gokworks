"""Hydraulic result labels, schematic data and shared view widgets."""
import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from gui_qt.components import button, label
from gui_qt.theme import COLORS
from .core.units import convert
from .schematic import Node


PLAIN_ISSUES = {
    'HOT_OIL': ('Yağ soğutucusuz çok ısınıyor.', 'Soğutucu ekleyin (gücü aşağıdaki kartta) veya hareket sürelerini uzatıp basıncı azaltın.'),
    'COOLER': ('Yağı hedef sıcaklıkta tutmak için soğutucu gerekiyor.', 'Soğutucu kartındaki gücü üreticiyle seçin.'),
    'BUCKLING': ('Mil yük altında bükülebilir (burkulma).', 'Mil çapını büyütün veya bağlantı şeklini ayrıntılı ayarlarda kontrol edin.'),
    'VELOCITY': ('Hattaki yağ akış hızı önerilen aralığın dışında.', 'Hat ayarlarında iç çapı kontrol edin veya önerilen hızları uygulayın.'),
    'CAPACITY': ('Seçili pompa bu hareketlere yetişemiyor.', '“Önerilen pompa hacmini uygula” ile deneyin ya da hareket sürelerini uzatın.'),
    'RELIEF_LIMIT': ('Emniyet valfi ayarı pompanın sınırını aşıyor.', 'Pompa ve motor ayarlarında emniyet valfi değerini düşürün.'),
    'MOTOR_SMALL': ('Elle seçilen motorun gücü yetersiz.', 'Motor alanını boş bırakıp öneriyi kullanın veya daha güçlü motor seçin.'),
    'CYCLE_NOT_CLOSED': ('Silindir çevrim sonunda başlangıç yerine dönmüyor.', 'Hareketler adımında milin geri döneceği bir geri çekme ekleyin.'),
    'TANK_VOLUME': ('Çevrimdeki en düşük yağ hacmi yetersiz.', 'Tank ölçülerini veya başlangıç doluluğunu kontrol edin.'),
    'TANK_EMPTY': ('Silindir hareketi tanktaki yağı tüketiyor.', 'Tank hacmini ve başlangıç doluluğunu kontrol edin.'),
    'TANK_OVERFLOW': ('Geri dönen yağ tank hacmini aşıyor.', 'Tank hacmini ve başlangıç doluluğunu kontrol edin.'),
    'BUCKLING_LENGTH': ('Burkulma boyu silindirin açık boyundan kısa girilmiş.', 'Ayrıntılı ayarlarda burkulma boyunu açık silindirin pim arası boyu olarak girin.'),
}
SECTION_FOR_NODE = {'motor': 2, 'pump': 2, 'relief': 2, 'pipe': 3, 'tank': 4, 'cooler': 4, 'accumulator': 5}

ISSUE_NODE = {'HOT_OIL': 'cooler', 'COOLER': 'cooler', 'BUCKLING': 'cylinder', 'VELOCITY': 'pipe', 'CAPACITY': 'pump',
              'RELIEF_LIMIT': 'relief', 'MOTOR_SMALL': 'motor', 'CYCLE_NOT_CLOSED': 'cylinder', 'TANK_VOLUME': 'tank',
              'TANK_EMPTY': 'tank', 'TANK_OVERFLOW': 'tank',
              'ACC_SERIES': 'accumulator', 'BUCKLING_LENGTH': 'cylinder'}
def text_number(value, digits=3):
    """Display only: rounded with a decimal comma. The exact SI value stays in ``_shown``."""
    text = f'{value:.{digits}f}'
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return ('0' if text in ('-0', '') else text).replace('.', ',')


UNIT_TEXT = {'cm3/rev': 'cm³/dev', 'm3': 'm³', 'm2': 'm²'}


def show(value, unit=''):
    if value is None:
        return 'seri dışında'
    digits = 0 if abs(value) >= 100 else 1 if abs(value) >= 10 else 2
    unit = UNIT_TEXT.get(unit, unit)
    return (text_number(value, digits) + (' ' + unit if unit else '')).strip()


def schematic_nodes(project, result, rows):
    cycle, thermal = result.cycle, result.thermal
    own_motor = project.selected_motor is not None
    user_pipe = project.pipe.diameter is not None
    scenario = thermal.get('status') == 'scenario_only'
    target = convert(project.thermal.target, 'K', '°C')
    v = lambda name: show(rows[name][0], rows[name][1]) if name in rows else '—'
    worst = {}
    for issue in result.issues:
        node = ISSUE_NODE.get(issue.code)
        if node and issue.severity in ('critical', 'warning'):
            state = 'error' if issue.severity == 'critical' else 'warning'
            worst[node] = 'error' if 'error' in (state, worst.get(node)) else state
    if not cycle['demand_met']:
        worst['pump'] = 'error'
    state = lambda key: worst.get(key, 'success')
    why = lambda key: '\n'.join(PLAIN_ISSUES.get(i.code, (i.message,))[0] for i in result.issues
                                 if ISSUE_NODE.get(i.code) == key and i.severity in ('critical', 'warning'))
    hint = lambda key, text: (why(key) + '\n' if why(key) else '') + text + '\nTıklayınca ayarı açılır.'
    cylinder = project.cylinders[0]
    nodes = {
        'cylinder': Node(f'Ø{show(cylinder.bore * 1000)} / Ø{show(cylinder.rod * 1000)} · {show(cylinder.stroke * 1000, "mm")}',
                         '', state('cylinder'), hint('cylinder', 'Girdiğiniz silindir ölçüleri.')),
        'pump': Node(v('Maksimum gerekli pompa debisi'), 'gereken', state('pump'),
                     hint('pump', f'Gereken pompa hacmi: {v("Gerekli deplasman")} · mevcut: {show(project.pump.displacement * 1e6, "cm³/dev")}')),
        'motor': Node(v('Seçilen motor'), 'sizin' if own_motor else 'öneri', state('motor'),
                      hint('motor', f'En yüksek mil gücü: {v("Tepe mil gücü")} · RMS: {v("RMS mil gücü")}')),
        'relief': Node(v('Emniyet valfi ayarı'), 'öneri' if project.relief_pressure is None else 'sizin', state('relief'),
                       hint('relief', f'En yüksek gerekli basınç: {v("Maksimum gerekli basınç")}')),
        'pipe': Node(f'Ø{v("Boru/hortum iç çapı")} iç', 'sizin' if user_pipe else 'öneri', state('pipe'),
                     hint('pipe', f'Yağ hızı: {v("Gerçek hat hızı")} · basınç kaybı: {v("Hat basınç kaybı")}')),
        'cooler': Node(v('Gerekli soğutucu'), 'senaryo' if scenario else '', state('cooler'),
                       hint('cooler', f'Soğutucusuz yağ sıcaklığı: {v("Soğutucusuz denge")} · hedef: {show(target, "°C")}')),
        'tank': Node(f'{v("Gerekli kullanılabilir tank")} gerekli', f'{v("Mevcut kullanılabilir tank")} mevcut', state('tank'),
                     hint('tank', f'Çevrimdeki yağ hacmi {v("Çevrimde en düşük yağ hacmi")} ile {v("Çevrimde en yüksek yağ hacmi")} arasında.')),
        'accumulator': Node(v('Nominal akümülatör') if 'Nominal akümülatör' in rows and rows['Nominal akümülatör'][0] is not None
                            else v('Gerekli akümülatör'), 'ön boyut', worst.get('accumulator'),
                            hint('accumulator', 'Bağımsız ön boyutlandırma; pompa boyutunu kendiliğinden küçültmez.'),
                            present=result.accumulator.get('status') == 'calculated'),
    }
    return nodes


def polish(widget):
    widget.style().unpolish(widget); widget.style().polish(widget)


# ----------------------------------------------------------------------------- drawings
class CylinderDiagram(QWidget):
    """Kesit görünüşü: piston çapı (iç çap), mil çapı ve strok; gövde dış çapı ayrı gösterilir.

    Ölçekli değildir; piston/mil oranı girilen değerleri izler, odaklanılan ölçü vurgulanır.
    """

    def __init__(self, context):
        super().__init__(); self.context = context
        self.values = {'bore': 63., 'rod': 36., 'stroke': 300.}; self.focus = None
        self.setMinimumSize(320, 230); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setAccessibleName('Silindir ölçü çizimi: piston çapı silindirin iç çapıdır, mil çapı ve strok')

    def set_values(self, values, focus=None):
        self.values.update({k: v for k, v in values.items() if v}); self.focus = focus; self.update()

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(460, 250)

    def paintEvent(self, event):
        c = COLORS[self.context.appearance]
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        try:
            p.fillRect(self.rect(), QColor(c['canvas']))
            ink, muted, accent = QColor(c['text']), QColor(c['muted']), QColor(c['accent'])
            steel = QColor(c['border_strong']); oil = QColor(c['accent']); oil.setAlpha(28)
            small = QFont(self.font()); small.setPixelSize(11); p.setFont(small)
            w, h = self.width(), self.height()
            ratio = min(.85, max(.2, self.values['rod'] / max(self.values['bore'], 1e-9)))
            bore_h = min(96., h * .40); wall = 9.; cy = 30 + wall + bore_h / 2 + 6
            x0 = 26.; body = max(140., min(w * .52, w - 210)); x1 = x0 + body
            rod_h = max(8., bore_h * ratio); stroke_px = max(70., min(w - x1 - 70, body * .75))
            piston_x = x0 + body * .46; piston_w = 18.
            # barrel: wall section hatched, bore with oil
            p.setPen(Qt.NoPen); p.setBrush(oil); p.drawRect(QRectF(x0, cy - bore_h / 2, body, bore_h))
            p.setBrush(steel)
            for y in (cy - bore_h / 2 - wall, cy + bore_h / 2):
                p.drawRect(QRectF(x0, y, body, wall))
            p.drawRect(QRectF(x0 - 12, cy - bore_h / 2 - wall, 12, bore_h + 2 * wall))     # cap end
            gland = QRectF(x1, cy - bore_h / 2 - wall, 14, bore_h + 2 * wall)
            p.drawRect(gland)
            # piston and rod (retracted), rod extended ghost
            p.setBrush(QColor(c['muted'])); p.drawRect(QRectF(piston_x, cy - bore_h / 2, piston_w, bore_h))
            rod_end = x1 + 14 + 36
            p.setBrush(QColor(c['panel'])); p.setPen(QPen(ink, 1.2))
            p.drawRect(QRectF(piston_x + piston_w, cy - rod_h / 2, rod_end - piston_x - piston_w, rod_h))
            p.setPen(QPen(muted, 1, Qt.DashLine)); p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(rod_end, cy - rod_h / 2, stroke_px, rod_h))
            p.setPen(QPen(ink, 1.2)); p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(x0 - 12, cy - bore_h / 2 - wall, body + 26, bore_h + 2 * wall))

            def colour(key):
                return accent if self.focus == key else ink

            def arrow(a, b, pen):
                p.setPen(pen); p.drawLine(a, b)
                for tip, other in ((a, b), (b, a)):
                    d = QPointF(other.x() - tip.x(), other.y() - tip.y()); n = math.hypot(d.x(), d.y()) or 1
                    ux, uy = d.x() / n * 7, d.y() / n * 7
                    p.setBrush(pen.color()); p.setPen(Qt.NoPen)
                    p.drawPolygon(QPolygonF([tip, QPointF(tip.x() + ux - uy * .45, tip.y() + uy + ux * .45),
                                             QPointF(tip.x() + ux + uy * .45, tip.y() + uy - ux * .45)]))
                    p.setPen(pen)

            def width_pen(key):
                return QPen(colour(key), 2 if self.focus == key else 1.2)

            bold = QFont(small); bold.setBold(True)
            # piston diameter: inside the bore, wall to wall
            def text(rect, flags, value, font, pen):
                p.setFont(font); p.setPen(pen)
                p.drawText(rect, flags, p.fontMetrics().elidedText(value, Qt.ElideRight, int(rect.width())))

            bx = x0 + 14
            arrow(QPointF(bx, cy - bore_h / 2 + 1), QPointF(bx, cy + bore_h / 2 - 1), width_pen('bore'))
            text(QRectF(x0 - 12, 6, max(body, 160), 16), Qt.AlignLeft | Qt.AlignVCenter,
                 f"Ø{show(self.values['bore'])} piston çapı = iç çap", bold, colour('bore'))
            p.setPen(QPen(colour('bore'), 1, Qt.DotLine)); p.drawLine(QPointF(bx, 22), QPointF(bx, cy - bore_h / 2 - wall))
            # body outside diameter: not an input
            under = cy + bore_h / 2 + wall
            p.setPen(QPen(muted, 1, Qt.DotLine)); p.drawLine(QPointF(x0 + 30, under), QPointF(x0 + 30, under + 8))
            text(QRectF(x0 - 12, under + 8, body, 16), Qt.AlignLeft | Qt.AlignVCenter, 'Gövde dış çapı: girmeyin', small, muted)
            # rod diameter: on the exposed rod
            rx = x1 + 14 + 22
            arrow(QPointF(rx, cy - rod_h / 2 - 22), QPointF(rx, cy - rod_h / 2), width_pen('rod'))
            arrow(QPointF(rx, cy + rod_h / 2 + 22), QPointF(rx, cy + rod_h / 2), width_pen('rod'))
            text(QRectF(rx - 50, cy - rod_h / 2 - 40, 100, 16), Qt.AlignHCenter, f"Ø{show(self.values['rod'])} mil", bold, colour('rod'))
            # stroke: how far the rod end travels
            sy = cy + bore_h / 2 + wall + 38
            p.setPen(QPen(muted, 1, Qt.DotLine))
            for x in (rod_end, rod_end + stroke_px):
                p.drawLine(QPointF(x, cy + rod_h / 2 + 2), QPointF(x, sy + 6))
            arrow(QPointF(rod_end, sy), QPointF(rod_end + stroke_px, sy), width_pen('stroke'))
            text(QRectF(rod_end - 10, sy + 4, stroke_px + 20, 16), Qt.AlignHCenter, f"Strok {show(self.values['stroke'])} mm", bold, colour('stroke'))
            text(QRectF(rod_end - 4, sy - 20, stroke_px + 8, 14), Qt.AlignHCenter, 'uzamış hâli (kesikli)', small, muted)
            p.drawText(QRectF(8, h - 18, w - 16, 14), Qt.AlignLeft | Qt.AlignVCenter, 'Kesit görünüşü · ölçekli değildir')
        finally:
            p.end()


# ----------------------------------------------------------------------------- small building blocks
class Responsive(QWidget):
    """Side by side when wide, stacked when narrow."""

    def __init__(self, threshold, spacing=16):
        super().__init__(); self.threshold = threshold
        self.box = QBoxLayout(QBoxLayout.LeftToRight, self); self.box.setContentsMargins(0, 0, 0, 0); self.box.setSpacing(spacing)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        direction = QBoxLayout.TopToBottom if self.width() < self.threshold else QBoxLayout.LeftToRight
        if self.box.direction() != direction:
            self.box.setDirection(direction)


def panel(role=None):
    frame = QFrame(); frame.setProperty('card', True)
    if role:
        frame.setProperty('tone', role)
    box = QVBoxLayout(frame); box.setContentsMargins(12, 10, 12, 10); box.setSpacing(6)
    return frame, box


class ResultCard(QFrame):
    def __init__(self, title):
        super().__init__(); self.setProperty('card', True)
        box = QVBoxLayout(self); box.setContentsMargins(12, 10, 12, 10); box.setSpacing(3)
        head = QHBoxLayout(); head.setSpacing(6)
        self.title = label(title, 'section', wrap=False); head.addWidget(self.title); head.addStretch(1)
        self.tag = label('', 'muted', wrap=False); self.tag.setProperty('tag', True); head.addWidget(self.tag)
        box.addLayout(head)
        self.value = label('—', 'result', wrap=False); self.value.setTextInteractionFlags(Qt.TextSelectableByMouse); box.addWidget(self.value)
        self.lines = label('', None); self.lines.setTextFormat(Qt.PlainText); box.addWidget(self.lines)
        self.note = label('', 'muted'); box.addWidget(self.note)
        self.state = label('', 'muted'); self.state.hide(); box.addWidget(self.state)
        self.actions = QHBoxLayout(); self.actions.setContentsMargins(0, 4, 0, 0); box.addLayout(self.actions)
        box.addStretch(1)

    def fill(self, tag, value, lines, note, tip='', state=None):
        self.tag.setText(tag); self.value.setText(value); self.lines.setText('\n'.join(lines)); self.note.setText(note)
        self.setToolTip(tip)
        if state:
            role, text = state; self.state.setText(text); self.state.setProperty('role', role); polish(self.state); self.state.show()
        else:
            self.state.hide()


class IssueRow(QFrame):
    def __init__(self, severity, problem, action, target):
        super().__init__(); self.setProperty('issue', severity)
        box = QHBoxLayout(self); box.setContentsMargins(10, 6, 8, 6); box.setSpacing(10)
        tag = label('Kritik' if severity == 'critical' else 'Kontrol', 'error' if severity == 'critical' else 'warning', wrap=False)
        bold = QFont(tag.font()); bold.setBold(True); tag.setFont(bold); tag.setMinimumWidth(64)
        box.addWidget(tag, 0, Qt.AlignTop)
        text = QVBoxLayout(); text.setSpacing(1)
        text.addWidget(label(problem)); text.addWidget(label('Ne yapabilirsiniz: ' + action, 'muted'))
        box.addLayout(text, 1)
        self.go = None
        if target is not None:
            self.go = button('Göster →', target); self.go.setToolTip('İlgili alanı veya ayarı açar.')
            box.addWidget(self.go, 0, Qt.AlignVCenter)
