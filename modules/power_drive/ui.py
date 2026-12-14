"""Power–speed calculator page: animated application cards, per-application form, live sketch."""

import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QScrollArea,
                               QSizePolicy, QWidget)

from gui_qt.calculations import CalculationPage
from gui_qt.components import Disclosure, card, label, section_header
from gui_qt.theme import COLORS
from . import rules
from .sketches import paint

STATIC_T = 1.3     # frame shown when motion is off or a card is idle
GUIDE = ('<b>1. Uygulamayı seçin.</b> Üstteki kartlardan makinenize en yakın olanı tıklayın; '
         'sol tarafta yalnız o uygulamanın değerleri görünür.<br>'
         '<b>2. Değerleri girin.</b> Alanın üzerinde durunca değerin ne olduğu ve nereden alınacağı yazar.<br>'
         '<b>3. Sonucu okuyun.</b> Gereken motor gücü, redüktör çıkış devri ve momenti, önerilen motor ve '
         'tahvil oranı sağda çıkar. Kalkış, fren ve atalet değerleri <i>Hesap ayrıntıları</i> tablosundadır.<br>'
         '<b>4. Motoru ve freni isterseniz kendiniz seçin.</b> <i>Motor ve fren</i> bölümünde otomatik seçimi '
         'değiştirerek kalkış süresini ve duruş yolunu karşılaştırın.')
COMMON = ('<b>Motor seçimi:</b> gereken gücü karşılayan en küçük standart motor (0,18–37 kW).<br>'
          '<b>Çıkış momenti:</b> <b>M2 = 9550·P/n2</b>, <b>tahvil:</b> <b>i = ns/n2</b><br>'
          '<b>Kalkış:</b> <b>ta = (Jm + Jx/η)·ns / (9,55·(Mk − Ml))</b>, '
          '<b>Jx = 91,2·m·v²/ns²</b> (doğrusal hareket)<br>'
          '<b>Atalet faktörü:</b> <b>Fi = Jx/Jm</b> → U &lt; 0,25 ≤ M &lt; 3 ≤ H<br>'
          '<b>Fren:</b> <b>Mb ≥ 2·Ml</b>; duruşta <b>Δn = 9,55·Ml·η²·t2/(Jt + Jx·η)</b>')


def short(value):
    return f'{value:g}'.replace('.', ',')


def num(value):
    if isinstance(value, str):
        return value
    size = abs(value)
    digits = 0 if size >= 100 else 1 if size >= 10 else 2 if size >= 1 else 3
    text = f'{value:,.{digits}f}'.replace(',', ' ').replace('.', ',')
    return text


class AppCard(QAbstractButton):
    """Selectable application tile with a small animated sketch."""

    def __init__(self, app, gallery, parent):
        super().__init__(parent)
        self.app, self.gallery = app, gallery
        self.hovered = False
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(QSize(150, 118))
        self.setToolTip(f'<b>{app.title}</b><br>{app.summary}')
        self.setAccessibleName(app.title)
        self.setAccessibleDescription(app.summary)

    def enterEvent(self, event):
        self.hovered = True
        self.gallery.wake()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def moving(self):
        return self.gallery.animate and (self.isChecked() or self.hovered)

    def paintEvent(self, event):
        colors = COLORS.get(self.gallery.appearance, COLORS['dark'])
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        background = colors['selected'] if self.isChecked() else colors['hover'] if self.hovered else colors['panel']
        border = colors['accent'] if self.isChecked() else colors['border_strong'] if self.hovered else colors['border']
        p.setBrush(QColor(background))
        p.setPen(QPen(QColor(border), 2 if self.isChecked() else 1))
        p.drawRoundedRect(rect, 6, 6)
        if self.hasFocus():
            p.setPen(QPen(QColor(colors['focus']), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(3, 3, -3, -3), 4, 4)
        t = self.gallery.clock() if self.moving() else STATIC_T
        paint(p, QRectF(8, 6, rect.width() - 14, 74), self.app.key, t, self.gallery.appearance)
        font = QFont(self.font())
        font.setBold(self.isChecked())
        p.setFont(font)
        p.setPen(QColor(colors['text']))
        p.drawText(QRectF(8, 82, rect.width() - 14, 32), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                   self.app.title)


class Gallery(QScrollArea):
    """Horizontal strip of application cards; only the selected and hovered cards move."""
    selected = Signal(str)

    def __init__(self, apps, parent=None):
        super().__init__(parent)
        self.appearance = 'dark'
        self.animate = True
        self._origin = time.monotonic()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        strip = QWidget()
        row = QHBoxLayout(strip)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(8)
        self.group = QButtonGroup(self)
        self.cards = {}
        for app in apps:
            card_ = AppCard(app, self, strip)
            self.cards[app.key] = card_
            self.group.addButton(card_)
            row.addWidget(card_)
            card_.toggled.connect(lambda on, key=app.key: on and self.selected.emit(key))
        row.addStretch()
        self.setWidget(strip)
        self.setFixedHeight(118 + 6 + self.horizontalScrollBar().sizeHint().height())
        self.setAccessibleName('Uygulama seçimi')
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._tick)

    def clock(self):
        return time.monotonic() - self._origin

    def select(self, key):
        card_ = self.cards[key]
        card_.setChecked(True)
        self.ensureWidgetVisible(card_, 16, 0)

    def set_animate(self, on):
        self.animate = bool(on)
        if self.animate:
            self.wake()
        else:
            self.timer.stop()
        for card_ in self.cards.values():
            card_.update()

    def wake(self):
        if self.animate and self.isVisible() and not self.timer.isActive():
            self.timer.start()

    def _tick(self):
        moving = [c for c in self.cards.values() if c.moving()]
        if not moving or not self.isVisible():
            self.timer.stop()
        for card_ in moving:
            card_.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.wake()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)


class LiveSketch(QWidget):
    """Large animated sketch of the selected application with its key results."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.key = 'conveyor'
        self.appearance = 'dark'
        self.animate = True
        self.values = ()
        self._origin = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.update)
        self.setMinimumSize(280, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_state(self, key, values, appearance, animate):
        self.key, self.values, self.appearance, self.animate = key, tuple(values), appearance, animate
        self.setAccessibleName('Canlı şema: ' + rules.BY_KEY[key].title)
        self.setAccessibleDescription(' · '.join(values))
        self._sync()
        self.update()

    def _sync(self):
        if self.animate and self.isVisible():
            self.timer.start()
        else:
            self.timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        colors = COLORS.get(self.appearance, COLORS['dark'])
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(colors['canvas']))
        chips = 28 if self.values else 0
        area = QRectF(self.rect()).adjusted(16, 12 + chips, -16, -12)
        t = time.monotonic() - self._origin if self.animate else STATIC_T
        paint(p, area, self.key, t, self.appearance)
        x = 12.
        font = QFont(self.font())
        p.setFont(font)
        metrics = p.fontMetrics()
        for text in self.values:
            width = metrics.horizontalAdvance(text) + 16
            if x + width > self.width() - 8:
                break
            p.setPen(QPen(QColor(colors['border']), 1))
            p.setBrush(QColor(colors['panel']))
            p.drawRoundedRect(QRectF(x, 8, width, 22), 11, 11)
            p.setPen(QColor(colors['text']))
            p.drawText(QRectF(x, 8, width, 22), Qt.AlignCenter, text)
            x += width + 6


class PowerDrivePage(CalculationPage):
    def __init__(self, context):
        super().__init__(context, 'Güç–devir hesabı',
                         'Makine uygulamasının gerektirdiği motor gücünü, redüktör devrini ve momentini '
                         'hesaplayın.', 'power_drive_')
        key = self.settings.get('power_drive_app', rules.APPS[0].key)
        self.app_key = key if key in rules.BY_KEY else rules.APPS[0].key
        animate = self.settings.get('power_drive_animate', True) is not False

        heading = section_header('Uygulama')
        self.animate_box = QCheckBox('Hareketli şemalar')
        self.animate_box.setChecked(animate)
        self.animate_box.setToolTip('Kartlardaki ve şemadaki hareketi açar ya da kapatır.')
        self.animate_box.toggled.connect(self.set_animate)
        heading.layout().addWidget(self.animate_box)
        self.gallery = Gallery(rules.APPS)
        self.gallery.appearance = context.appearance
        self.gallery.animate = animate
        index = self.layout.indexOf(self.compact_headline)
        self.layout.insertWidget(index, heading)
        self.layout.insertWidget(index + 1, self.gallery)

        form = self.form
        self.rows = {}       # app key -> widgets to show
        for app in rules.APPS:
            header = section_header(app.title)
            form.form.addRow(header)
            widgets = [header]
            for field in app.fields:
                name = f'{app.key}__{field.key}'
                widget = (form.combo(name, field.label, field.choices, field.default) if field.choices
                          else form.text(name, field.label, field.default))
                if field.help:
                    widget.setToolTip(field.help)
                widgets.append(widget)
            self.rows[app.key] = widgets
        self.motor_header = section_header('Motor ve fren')
        form.form.addRow(self.motor_header)
        form.combo('motor_speed', 'Motor devri · 1/min', tuple(str(s) for s in rules.MOTOR_SPEEDS))
        form.fields['motor_speed'].setToolTip('Asenkron motorun anma devri: 1400 (4 kutup), 2800 (2 kutup), '
                                              '900 (6 kutup).')
        form.combo('motor_power', 'Motor gücü · kW',
                   (rules.AUTO,) + tuple(short(p) for p in rules.STANDARD_POWERS))
        form.fields['motor_power'].setToolTip('Otomatik: gereken gücü karşılayan en küçük standart motor. '
                                              'Kalkış süresini kısaltmak için bir üst gücü seçebilirsiniz.')
        form.combo('brake', 'Fren momenti · Nm', (rules.AUTO,) + tuple(short(b) for b in rules.BRAKES))
        form.fields['brake'].setToolTip('Otomatik: yük momentinin en az iki katı olan en küçük fren.')
        form.combo('braking', 'Frenleme', rules.BRAKING)
        form.fields['braking'].setToolTip('Ani frenleme: fren bobini doğru akım tarafından kesilir, fren '
                                          'daha çabuk kapanır.')

        guide, guide_layout = card('Nasıl kullanılır?')
        guide_layout.addWidget(self.rich(GUIDE))
        self.extra_layout.addWidget(guide)
        self.formulas = self.rich('')
        self.extra_layout.addWidget(Disclosure('Formüller', self.formulas))
        self.scope = self.rich('')
        self.extra_layout.addWidget(Disclosure('Kabuller ve kapsam', self.scope))

        self.sketch = LiveSketch()
        self.sketch.setMaximumHeight(440)
        self.diagram_tabs.addTab(self.sketch, 'Canlı şema')
        self.fit_button.hide()       # the live sketch always fits itself
        self.details.setTextFormat(Qt.RichText)

        self.gallery.selected.connect(self.select_app)
        self.gallery.select(self.app_key)
        self.show_app_fields()
        self.update_result()

    @staticmethod
    def rich(text):
        widget = label(text, 'muted')
        widget.setTextFormat(Qt.RichText)
        return widget

    # ---- selection ------------------------------------------------------------
    def select_app(self, key):
        if key == self.app_key and self.rows[key][0].isVisible():
            return
        self.app_key = key
        self.settings.set('power_drive_app', key)
        self.show_app_fields()
        self.update_result()

    def show_app_fields(self):
        for key, widgets in self.rows.items():
            for widget in widgets:
                self.form.form.setRowVisible(widget, key == self.app_key)
        app = rules.BY_KEY[self.app_key]
        braked = app.dynamics == 'braked'
        for name in ('brake', 'braking'):
            self.form.show_field(name, braked)
        self.formulas.setText(app.formulas + '<br><br>' + COMMON)
        self.scope.setText(app.scope + '<br><br>Hesap yöntemi redüktör üreticilerinin uygulama örnekleri '
                           've motor/fren tablolarıyla aynı yoldadır; sonuç ön boyutlandırmadır.')

    def set_animate(self, on):
        self.settings.set('power_drive_animate', bool(on))
        self.gallery.set_animate(on)
        self.sketch.animate = bool(on)
        self.sketch._sync()
        self.sketch.update()

    def theme_changed(self):
        self.gallery.appearance = self.context.appearance
        for card_ in self.gallery.cards.values():
            card_.update()
        super().theme_changed()

    # ---- result ---------------------------------------------------------------
    def app_values(self):
        values = self.form.values()
        prefix = self.app_key + '__'
        return {name[len(prefix):]: value for name, value in values.items() if name.startswith(prefix)}

    def update_result(self):
        values = self.form.values()
        try:
            result = rules.evaluate(self.app_key, self.app_values(), values['motor_speed'],
                                    values['motor_power'], values['brake'], values['braking'])
        except (ValueError, ZeroDivisionError, OverflowError) as error:
            self.invalid(error)
            self.details.clear()
            self.sketch.set_state(self.app_key, (), self.context.appearance, self.gallery.animate)
            return
        self.result = result
        out = result.output
        self.headline.setText(f'{num(out.power_kw)} kW · {num(out.speed_rpm)} 1/min')
        motor = (f'Motor {num(result.selected_kw)} kW, {result.motor_speed} 1/min'
                 if result.selected_kw is not None else 'Motor tablosu dışında (> 37 kW)')
        self.summary.setText(f'{motor} · redüktör i ≈ {num(result.ratio)} · çıkış momenti '
                             f'M2 = {num(result.output_torque_nm)} Nm')
        lines = []
        if result.start is not None:
            lines.append(f'Kalkış süresi ≈ <b>{num(result.start.time_s)} s</b>')
        if result.braked is not None:
            up = result.braked.up
            lines.append(f'Fren <b>{num(result.braked.brake_nm)} Nm</b> · kalkış {num(up.accel_s)} s · '
                         f'duruş {num(up.brake_s)} s, {num(up.brake_mm)} mm')
        if result.load_class:
            lines.append(f'Yük sınıfı <b>{result.load_class}</b> (Fi = {num(result.inertia_factor)})')
        warn = COLORS.get(self.context.appearance, COLORS['dark'])['warning']
        lines += [f'<span style="color:{warn}">⚠ {text}</span>' for text in result.warnings]
        self.details.setText('<br>'.join(lines))
        self.set_status(result.warnings[0] if result.warnings else 'Hesap güncel.', False)
        chips = [f'P {num(out.power_kw)} kW', f'n₂ {num(out.speed_rpm)} 1/min',
                 f'M₂ {num(result.output_torque_nm)} Nm']
        if result.selected_kw is not None:
            chips.append(f'Motor {num(result.selected_kw)} kW')
        self.sketch.set_state(self.app_key, chips, self.context.appearance, self.gallery.animate)
        self.present(self.report_rows(result))

    def report_rows(self, result):
        out = result.output
        rows = [('Uygulama', result.app.title)]
        rows += [(name, num(value)) for name, value in out.rows]
        rows += [('Gereken motor gücü · kW', num(out.power_kw)),
                 ('Redüktör çıkış devri n2 · 1/min', num(out.speed_rpm)),
                 ('Redüktör çıkış momenti M2 · Nm', num(result.output_torque_nm)),
                 ('Motor devri ns · 1/min', str(result.motor_speed)),
                 ('Önerilen tahvil i = ns/n2', num(result.ratio)),
                 ('Seçilen motor · kW', num(result.selected_kw) if result.selected_kw is not None else '> 37')]
        if result.inertia_factor is not None:
            rows += [('Atalet faktörü Fi = Jx/Jm', num(result.inertia_factor)), ('Yük sınıfı', result.load_class)]
        if result.start is not None:
            rows += [('Motora indirgenmiş yük ataleti Jx · kg·m²', num(result.start.load_inertia_motor)),
                     ('Kalkış süresi · s', num(result.start.time_s))]
        braked = result.braked
        if braked is not None:
            rows += [('Fren momenti · Nm', num(braked.brake_nm)), ('Yük momenti (motor mili) · Nm',
                                                                     num(braked.load_torque_nm)),
                     ('Fren kapanma süresi · s', num(braked.switching_s))]
            names = ('Yukarı / ileri', 'Aşağı / geri')
            for name, motion in zip(names, (braked.up, braked.down)):
                if motion is None:
                    continue
                rows += [(f'{name} · kalkış süresi · s', num(motion.accel_s)),
                         (f'{name} · kalkış yolu · mm', num(motion.accel_mm)),
                         (f'{name} · duruş süresi · s', num(motion.brake_s)),
                         (f'{name} · duruş yolu · mm', num(motion.brake_mm))]
        rows += [('Uyarı', text) for text in result.warnings]
        return rows
