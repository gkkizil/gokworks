"""Scaled cutting map of a whole plan: one row per pattern ("Desen A × 14"), zoomable, with tooltips."""
from decimal import Decimal

from PySide6.QtCore import Qt, QRectF, Signal, QSize
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QFontMetrics
from PySide6.QtWidgets import QWidget, QToolTip

from gui_qt.diagrams import palette
from .patterns import patterns
from .widgets import mm, bar_length

ROW, GAP, LEFT, RIGHT = 46, 10, 190, 120


class CutMap(QWidget):
    """Every pattern of the plan as a horizontal bar. Click a row to select its first bar."""
    barSelected = Signal(int)

    def __init__(self, appearance, parent=None):
        super().__init__(parent)
        self.appearance = appearance              # callable: current theme name
        self.plan, self.groups, self.selected = None, [], None
        self.resolve = lambda bar: ''
        self.keep_from = Decimal('500')
        self.zoom = 1.0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName('Kesim haritası: aynı desenli çubuklar bir satırda, ölçekli')
        self.setMinimumHeight(80)

    def set_plan(self, plan, *, resolve=None, keep_from=None):
        self.plan = plan
        self.groups = patterns(plan) if plan else []
        if resolve: self.resolve = resolve
        if keep_from is not None: self.keep_from = Decimal(str(keep_from))
        self.selected = 0 if self.groups else None
        self.setMinimumHeight(self._height()); self.updateGeometry(); self.update()

    def clear(self):
        self.set_plan(None)

    # ---- geometry -------------------------------------------------------------------------------
    def sizeHint(self):
        return QSize(int(LEFT + 600*self.zoom + RIGHT), self._height())

    def minimumSizeHint(self):
        return QSize(LEFT + 200 + RIGHT, 80)

    def _height(self):
        return max(80, 12 + len(self.groups)*(ROW+GAP))

    def _scale(self):
        longest = max((float(g['length']) for g in self.groups), default=1.0)
        span = max(200.0, (self.width()-LEFT-RIGHT)) * self.zoom
        return span/longest

    def _row_rect(self, i):
        return QRectF(0, 6 + i*(ROW+GAP), self.width(), ROW)

    def _segments(self, i):
        """[(rect, kind, text, tooltip)] for pattern i: trim, part, kerf, offcut/scrap."""
        g, plan = self.groups[i], self.plan
        scale, row = self._scale(), self._row_rect(i)
        top, height = row.top()+16, ROW-20
        x = LEFT + float(plan.trim)*scale
        result = []
        if Decimal(plan.trim):
            result.append((QRectF(LEFT, top, float(plan.trim)*scale, height), 'trim', '', f'Uç düzeltme {mm(plan.trim)} mm'))
        for n, cut in enumerate(g['cuts'], 1):
            shared = Decimal(getattr(cut, 'saving', '') or 0)
            if shared: x -= float(shared)*scale     # the shared miter overlaps the previous piece
            w = float(Decimal(cut.length)+Decimal(cut.allowance))*scale
            extra = f' + ilave {mm(cut.allowance)} mm' if Decimal(cut.allowance) else ''
            turned = f' · ÇEVİR (ortak gönye, {mm(shared)} mm kazanç)' if getattr(cut, 'flip', False) else ''
            result.append((QRectF(x, top, w, height), 'part' if n % 2 else 'part2', ('↻ ' if turned else '')+f'{mm(cut.length)}',
                           f'{n}. parça · {mm(cut.length)} mm{extra}' + (f' · {cut.label}' if cut.label else '') + turned))
            x += w
            k = float(plan.kerf)*scale
            if k: result.append((QRectF(x, top, max(k, 1.0), height), 'kerf', '', f'Testere payı {mm(plan.kerf)} mm'))
            x += k
        if g['remaining'] > 0:
            useful = g['remaining'] >= self.keep_from
            result.append((QRectF(x, top, float(g['remaining'])*scale, height), 'offcut' if useful else 'scrap',
                           mm(g['remaining']), ('Stoğa dönecek artık ' if useful else 'Fire ') + f'{mm(g["remaining"])} mm'))
        if Decimal(plan.trim):
            end = LEFT + float(g['length'])*scale
            result.append((QRectF(end-float(plan.trim)*scale, top, float(plan.trim)*scale, height), 'trim', '',
                           f'Uç düzeltme {mm(plan.trim)} mm'))
        return result

    # ---- painting ----------------------------------------------------------------------------------
    def paintEvent(self, event):
        c = palette(self.appearance())
        painter = QPainter(self); painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(c['canvas']))
        if not self.groups:
            painter.setPen(QColor(c['muted']))
            painter.drawText(self.rect(), Qt.AlignCenter, 'Kesim planı hesaplandığında çubuklar burada görünür.')
            return
        bold = QFont(self.font()); bold.setBold(True)
        small = QFont(self.font()); small.setPointSizeF(max(7.0, self.font().pointSizeF()-1))
        hatch = QColor(c['success']); scrap = QColor(c['danger'])
        for i, g in enumerate(self.groups):
            row = self._row_rect(i)
            if i == self.selected:
                painter.fillRect(row, QColor(c['selected']))
            painter.setPen(QColor(c['text'])); painter.setFont(bold)
            painter.drawText(QRectF(8, row.top()+2, LEFT-12, 18), Qt.AlignLeft | Qt.AlignVCenter,
                             f'Desen {g["name"]} × {len(g["bars"])}')
            first = self.plan.bars[g['bars'][0]]
            badge = self.resolve(first) if len(g['bars']) == 1 else (
                'Satın al' if not first.stock_id else f'{g["source"]} · {len(g["bars"])} adet')
            self._badge(painter, QRectF(8, row.top()+22, LEFT-16, 18), badge, c, first)
            painter.setFont(small); painter.setPen(QColor(c['muted']))
            painter.drawText(QRectF(LEFT, row.top(), 600, 15), Qt.AlignLeft | Qt.AlignVCenter,
                             f'{g["profile"]} · {mm(g["length"])} mm · {len(g["cuts"])} parça')
            for rect, kind, text, _tip in self._segments(i):
                if kind in ('part', 'part2'):
                    painter.setPen(QPen(QColor(c['accent']), 1))
                    fill = QColor(c['selected']) if kind == 'part' else QColor(c['accent']).lighter(185 if c['canvas'] > '#8' else 60)
                    painter.setBrush(fill); painter.drawRect(rect)
                elif kind == 'kerf':
                    painter.setPen(Qt.NoPen); painter.setBrush(QColor(c['muted'])); painter.drawRect(rect)
                elif kind == 'trim':
                    painter.setPen(Qt.NoPen); painter.setBrush(QColor(c['border_strong'])); painter.drawRect(rect)
                elif kind == 'offcut':
                    painter.setPen(QPen(hatch, 1)); painter.setBrush(QBrush(hatch, Qt.BDiagPattern)); painter.drawRect(rect)
                else:
                    painter.setPen(QPen(scrap, 1)); painter.setBrush(QBrush(scrap.lighter(150) if c['canvas'] > '#8' else scrap.darker(160)))
                    painter.drawRect(rect)
                if text and rect.width() > QFontMetrics(small).horizontalAdvance(text)+6:
                    painter.setPen(QColor(c['text'])); painter.setFont(small)
                    painter.drawText(rect, Qt.AlignCenter, text)
            end = LEFT + float(g['length'])*self._scale()
            painter.setPen(QColor(c['muted'])); painter.setFont(small)
            label = (('Artık ' if g['remaining'] >= self.keep_from else 'Fire ') + mm(g['remaining']) + ' mm') \
                if g['remaining'] > 0 else 'Artan yok'
            painter.drawText(QRectF(end+8, row.top()+16, RIGHT-10, ROW-20), Qt.AlignLeft | Qt.AlignVCenter, label)
        painter.end()

    def _badge(self, painter, rect, text, c, bar):
        kind = 'buy' if not bar.stock_id else ('offcut' if bar.source == 'Artık' else 'stock')
        color = QColor({'buy': c['warning'], 'offcut': c['success'], 'stock': c['accent']}[kind])
        metrics = QFontMetrics(painter.font())
        width = min(rect.width(), metrics.horizontalAdvance(text)+14)
        box = QRectF(rect.left(), rect.top(), width, rect.height())
        painter.setPen(QPen(color, 1)); painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(box, 4, 4)
        painter.setPen(color)
        painter.drawText(box.adjusted(6, 0, -6, 0), Qt.AlignLeft | Qt.AlignVCenter,
                         metrics.elidedText(text, Qt.ElideRight, int(box.width()-12)))

    # ---- interaction --------------------------------------------------------------------------------
    def _row_at(self, y):
        for i in range(len(self.groups)):
            if self._row_rect(i).contains(10, y): return i
        return None

    def mousePressEvent(self, event):
        i = self._row_at(event.position().y())
        if i is not None:
            self.selected = i; self.update()
            self.barSelected.emit(self.groups[i]['bars'][0])

    def keyPressEvent(self, event):
        if self.groups and event.key() in (Qt.Key_Down, Qt.Key_Up):
            step = 1 if event.key() == Qt.Key_Down else -1
            self.selected = max(0, min(len(self.groups)-1, (self.selected or 0)+step)); self.update()
            self.barSelected.emit(self.groups[self.selected]['bars'][0])
        else:
            super().keyPressEvent(event)

    def mouseMoveEvent(self, event):
        point = event.position()
        i = self._row_at(point.y())
        if i is None:
            QToolTip.hideText(); return
        for rect, _kind, _text, tip in self._segments(i):
            if rect.contains(point):
                g = self.groups[i]
                bars = ', '.join(str(b+1) for b in g['bars'][:12]) + ('…' if len(g['bars']) > 12 else '')
                QToolTip.showText(event.globalPosition().toPoint(), f'{tip}\nDesen {g["name"]} · çubuk {bars}', self)
                return
        QToolTip.hideText()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.zoom = max(0.5, min(6.0, self.zoom * (1.15 if event.angleDelta().y() > 0 else 1/1.15)))
            self.updateGeometry(); self.setMinimumWidth(int(LEFT + 400*self.zoom + RIGHT)); self.update()
            event.accept()
        else:
            super().wheelEvent(event)

    def resizeEvent(self, event):
        self.setMinimumHeight(self._height())
        super().resizeEvent(event)

    def select_bar(self, index):
        for i, g in enumerate(self.groups):
            if index in g['bars']:
                if self.selected != i: self.selected = i; self.update()
                return
