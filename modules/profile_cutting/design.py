"""Building blocks of the profile-cutting / stock workspace.

One visual language for the six tabs: a stat strip (metrics in one panel separated by
hairlines), small-caps captions, key/value inspectors, a workflow stepper, state pills in
tables and an action bar. Colours come from ``gui_qt.theme.COLORS``; the matching style
rules live in the shared stylesheet (``statStrip``, ``pcPanel``, ``pcEntry`` …).
"""
from PySide6.QtCore import Qt, QRectF, QPointF, Signal, QSize
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QFontMetrics
from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy,
                               QStyledItemDelegate, QStyleOptionViewItem, QStyle, QApplication)

from gui_qt.components import label
from gui_qt.theme import COLORS


def restyle(widget):
    widget.style().unpolish(widget); widget.style().polish(widget)


def caption(text):
    """Section caption in the shared section-header style: 'Stok', 'Ham çubuk' …"""
    widget = label(text, wrap=False)
    widget.setProperty('pcCaption', True)
    return widget


def big(text=''):
    widget = label(text, wrap=True); widget.setProperty('pcBig', True)
    return widget


def headline(text=''):
    widget = label(text); widget.setProperty('pcHeadline', True)
    return widget


def count_chip(text=''):
    widget = QLabel(text); widget.setProperty('pcCount', True)
    widget.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return widget


def badge(text='', tone='muted'):
    widget = QLabel(text); widget.setProperty('pcBadge', tone)
    widget.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return widget


def set_badge(widget, text, tone):
    widget.setText(text); widget.setVisible(bool(text))
    if widget.property('pcBadge') != tone:
        widget.setProperty('pcBadge', tone); restyle(widget)


def frame(kind, *, margins=(12, 10, 12, 10), spacing=8, horizontal=False):
    """Panel frame of a given kind: 'pcPanel', 'pcEntry', 'pcBand' or 'pcActionBar'."""
    widget = QFrame(); widget.setProperty(kind, True)
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(widget)
    layout.setContentsMargins(*margins); layout.setSpacing(spacing)
    return widget, layout


def tab_header(title, hint='', *trailing):
    """Tab heading: semibold title with a one-line muted explanation; optional controls on the right."""
    row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(2, 0, 0, 0); h.setSpacing(8)
    texts = QVBoxLayout(); texts.setSpacing(1)
    row.title = headline(title); texts.addWidget(row.title)
    if hint:
        row.hint = label(hint, 'muted'); texts.addWidget(row.hint)
    h.addLayout(texts, 1)
    for widget in trailing: h.addWidget(widget, 0, Qt.AlignBottom)
    return row


def rule():
    line = QFrame(); line.setProperty('separator', True); line.setFixedHeight(1)
    return line


def vrule():
    line = QFrame(); line.setProperty('separator', True); line.setFrameShape(QFrame.VLine)
    line.setFixedWidth(1); line.setProperty('vertical', True)
    return line


# ---- stat strip ----------------------------------------------------------------------------------
class Kpi(QFrame):
    """One metric as a compact property row (label left, value right) with a muted
    detail line. ``set`` keeps the API the pages already use."""
    def __init__(self, title):
        super().__init__()
        self.setProperty('stat', True)
        layout = QVBoxLayout(self); layout.setContentsMargins(10, 6, 10, 6); layout.setSpacing(1)
        row = QHBoxLayout(); row.setSpacing(6)
        self.caption = label(title, wrap=False); self.caption.setProperty('pcKey', True)
        self.value = label('', wrap=False); self.value.setProperty('pcValue', True)
        self.value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.detail = label('', wrap=False); self.detail.setProperty('statDetail', True)
        row.addWidget(self.caption); row.addStretch(1); row.addWidget(self.value)
        layout.addLayout(row); layout.addWidget(self.detail)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setMinimumWidth(96)
        self.appearance = None

    def set(self, value, detail='', *, tone=None, tip=''):
        # The detail line keeps its height when empty so every metric stays the same size;
        # long details are elided and shown whole in the tooltip.
        self.value.setText('' if value in ('—', '-') else value)   # no placeholder dash: the row stays quiet
        self.full_detail = detail
        self._elide()
        self.setToolTip(tip or detail)
        tone = tone or ''
        if (self.value.property('tone') or '') != tone:
            self.value.setProperty('tone', tone); restyle(self.value)

    def _elide(self):
        text = getattr(self, 'full_detail', '') or ' '
        width = max(40, self.width() - 28)
        self.detail.setText(self.detail.fontMetrics().elidedText(text, Qt.ElideRight, width))

    def resizeEvent(self, event):
        super().resizeEvent(event); self._elide()


def kpi_row(*titles, appearance=None):
    """A single panel holding the metrics side by side, divided by hairlines."""
    widget = QFrame(); widget.setProperty('statStrip', True)
    grid = QGridLayout(widget); grid.setContentsMargins(0, 0, 0, 0); grid.setSpacing(0)
    cards = [Kpi(t) for t in titles]
    for i, c in enumerate(cards):
        c.appearance = appearance
        if i == len(cards) - 1: c.setProperty('stat', 'last')
        grid.addWidget(c, 0, i); grid.setColumnStretch(i, 1)
    widget.cards = cards
    widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return widget


# ---- key / value inspector -----------------------------------------------------------------------
class KeyValues(QWidget):
    """Two-column property list: muted key on the left, value on the right."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = QGridLayout(self); self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(12); self.grid.setVerticalSpacing(5)
        self.grid.setColumnStretch(1, 1)
        self.rows = []

    def set_rows(self, rows):
        """rows: [(key, value)]; a value may be '' to show an em dash."""
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.rows = list(rows)
        for i, (key, value) in enumerate(self.rows):
            k = label(key, wrap=False); k.setProperty('pcKey', True)
            v = label(str(value) if value not in (None, '') else '—'); v.setProperty('pcValue', True)
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.grid.addWidget(k, i, 0, Qt.AlignLeft | Qt.AlignTop); self.grid.addWidget(v, i, 1)

    def text(self):
        return '\n'.join(f'{k}: {v}' for k, v in self.rows)


class ItemList(QWidget):
    """Compact list of lines with a leading title and a muted trailing note."""
    def __init__(self, parent=None, *, stacked=False):
        super().__init__(parent)
        self.body = QVBoxLayout(self); self.body.setContentsMargins(0, 0, 0, 0); self.body.setSpacing(6 if stacked else 4)
        self.lines, self.stacked = [], stacked

    def set_items(self, items, empty=''):
        """items: [(primary, secondary)]"""
        while self.body.count():
            item = self.body.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.lines = list(items)
        if not self.lines:
            self.body.addWidget(label(empty, 'muted')); return
        for primary, secondary in self.lines:
            if self.stacked:
                row = QWidget(); v = QVBoxLayout(row); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
                a = label(primary, wrap=False); a.setProperty('pcValue', True); v.addWidget(a)
                if secondary: v.addWidget(label(secondary, 'muted'))
                self.body.addWidget(row); continue
            row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(8)
            a = label(primary, wrap=False); a.setProperty('pcValue', True)
            b = label(secondary, 'muted', wrap=False); b.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            h.addWidget(a); h.addWidget(b, 1)
            self.body.addWidget(row)

    def text(self):
        return '\n'.join(f'{a} · {b}' for a, b in self.lines)


# ---- workflow stepper ----------------------------------------------------------------------------
class Stepper(QWidget):
    """① Kesim listesi —— ② Kesim planı —— ③ Stoktan düş. Done steps get a tick; click to go there."""
    stepClicked = Signal(int)

    def __init__(self, steps, appearance, parent=None):
        super().__init__(parent)
        self.steps, self.appearance = list(steps), appearance
        self.done, self.current, self._hover = set(), 0, None
        self.setMouseTracking(True); self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(34)
        self.setAccessibleName('İş akışı: ' + ' → '.join(t for t, _ in self.steps))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_state(self, current, done):
        current, done = int(current), set(done)
        if (current, done) != (self.current, self.done):
            self.current, self.done = current, done; self.update()

    def sizeHint(self):
        return QSize(640, 34)

    def _layout(self):
        font = QFont(self.font()); font.setPointSizeF(max(8.0, font.pointSizeF())); font.setWeight(QFont.DemiBold)
        fm = QFontMetrics(font)
        x, out = 0.0, []
        for i, (title, hint) in enumerate(self.steps):
            w = 22 + 8 + fm.horizontalAdvance(title) + (12 + QFontMetrics(self.font()).horizontalAdvance(hint) if hint else 0)
            out.append(QRectF(x, 0, w, self.height())); x += w + 56
        return font, out

    def paintEvent(self, event):
        c = COLORS[self.appearance()]
        painter = QPainter(self); painter.setRenderHint(QPainter.Antialiasing)
        font, rects = self._layout()
        mid = self.height() / 2
        for i, ((title, hint), rect) in enumerate(zip(self.steps, rects)):
            done, current = i in self.done, i == self.current
            if i:
                prev = rects[i - 1]
                pen = QPen(QColor(c['accent'] if (i - 1) in self.done else c['border_strong']), 1.4)
                painter.setPen(pen); painter.drawLine(int(prev.right() + 12), int(mid), int(rect.left() - 12), int(mid))
            dot = QRectF(rect.left(), mid - 11, 22, 22)
            if done:
                painter.setPen(Qt.NoPen); painter.setBrush(QColor(c['accent'])); painter.drawEllipse(dot)
                pen = QPen(QColor(c['on_accent']), 2); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
                painter.setPen(pen)
                painter.drawPolyline([dot.topLeft() + QPointF(x, y) for x, y in ((6.5, 11.5), (9.5, 14.5), (15.5, 8))])
            else:
                painter.setBrush(QColor(c['selected'] if current else c['panel']))
                painter.setPen(QPen(QColor(c['accent'] if current else c['border_strong']), 1.4))
                painter.drawEllipse(dot)
                painter.setPen(QColor(c['text'] if current else c['muted']))
                f = QFont(font); painter.setFont(f); painter.drawText(dot, Qt.AlignCenter, str(i + 1))
            painter.setFont(font)
            painter.setPen(QColor(c['text'] if (current or done) else c['muted']))
            text_rect = QRectF(dot.right() + 8, 0, rect.width(), self.height())
            painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, title)
            if hint:
                painter.setFont(self.font()); painter.setPen(QColor(c['muted']))
                hx = dot.right() + 8 + QFontMetrics(font).horizontalAdvance(title) + 12
                painter.drawText(QRectF(hx, 0, rect.width(), self.height()), Qt.AlignLeft | Qt.AlignVCenter, hint)
            if self._hover == i:
                painter.setPen(QPen(QColor(c['accent']), 1)); painter.setBrush(Qt.NoBrush)
                painter.drawLine(int(dot.right() + 8), int(mid + 10),
                                 int(dot.right() + 8 + QFontMetrics(font).horizontalAdvance(title)), int(mid + 10))
        painter.end()

    def _hit(self, pos):
        _, rects = self._layout()
        return next((i for i, r in enumerate(rects) if r.contains(pos)), None)

    def mouseMoveEvent(self, event):
        hit = self._hit(event.position())
        if hit != self._hover: self._hover = hit; self.update()

    def leaveEvent(self, event):
        self._hover = None; self.update()

    def mouseReleaseEvent(self, event):
        hit = self._hit(event.position())
        if hit is not None and event.button() == Qt.LeftButton: self.stepClicked.emit(hit)


# ---- state pills in tables -----------------------------------------------------------------------
STATE_TOKENS = {'Normal': 'success', 'Kritik': 'warning', 'Tükendi': 'danger', 'Rezerve': 'accent',
                'Stokta': 'success', 'Eski': 'warning', 'Aktif': 'success', 'Pasif': 'muted',
                'Geri': 'muted', 'Ters': 'muted', 'Açık': 'accent', 'Kesildi': 'success', 'İptal': 'muted'}


def state_token(text):
    return STATE_TOKENS.get(str(text or '').split(' ')[0])


class StateDelegate(QStyledItemDelegate):
    """Draws the 'state' column as a tinted pill (Normal / Kritik / Tükendi …)."""
    def __init__(self, appearance, key='state', parent=None):
        super().__init__(parent); self.appearance, self.key = appearance, key

    def _state(self, index):
        model = index.model()
        source = model.sourceModel() if hasattr(model, 'sourceModel') else model
        columns = getattr(source, 'columns', None)
        if not columns or columns[index.column()].key != self.key: return None, ''
        text = str(index.data(Qt.DisplayRole) or '')
        return state_token(text), text

    def paint(self, painter, option, index):
        token, text = self._state(index)
        if not token:
            return super().paint(painter, option, index)
        opt = QStyleOptionViewItem(option); self.initStyleOption(opt, index); opt.text = ''
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        color = QColor(COLORS[self.appearance()][token])
        font = QFont(opt.font); font.setWeight(QFont.DemiBold)
        fm = QFontMetrics(font)
        h = min(opt.rect.height() - 6, fm.height() + 4)
        w = min(opt.rect.width() - 10, fm.horizontalAdvance(text) + 16)
        rect = QRectF(opt.rect.left() + 6, opt.rect.center().y() - h / 2 + 0.5, w, h)
        fill = QColor(color); fill.setAlphaF(0.14)
        painter.save(); painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen); painter.setBrush(fill); painter.drawRoundedRect(rect, h / 2, h / 2)
        painter.setPen(color); painter.setFont(font)
        painter.drawText(rect, Qt.AlignCenter, fm.elidedText(text, Qt.ElideRight, int(w - 10)))
        painter.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        token, _ = self._state(index)
        return QSize(size.width() + 18, size.height()) if token else size
