"""Açılış penceresi: uygulama arka planda yüklenirken küçük, çerçevesiz bir pencere.

Aynı çizim iki yerde kullanılır: EXE paketi açılırken gösterilen sabit görsel
(``render_png``; PyInstaller ``--splash``) ve Qt yüklenirken durum yazısı güncellenen
pencere (``SplashWindow``). Böylece iki aşama arasında görüntü değişmez.
"""

import math

from PySide6.QtCore import Qt, QRectF, QPointF, QSizeF
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QGuiApplication)
from PySide6.QtWidgets import QWidget

from .icons import ASSETS

WIDTH, HEIGHT = 600, 330
INK = dict(bg='#17181B', bg2='#1E2024', line='#2C2F35', text='#E8EAED', muted='#8E949E',
           accent='#4C9DFF', accent_dim='#1D3A5F', grid='#23262B')
TAGLINE = 'Mühendislik ve imalat araçları'


def _font(size, weight=QFont.Normal, spacing=0.0):
    font = QFont('Segoe UI'); font.setPixelSize(size); font.setWeight(weight)
    if spacing:
        font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return font


def _logo(painter, rect):
    """Logo, fitted into ``rect`` and resampled once to the exact device pixels it covers
    (scale × screen ratio), so it stays sharp at 100 %, 125 %, 150 % … and in the EXE image."""
    image = QImage(str(ASSETS / 'GOK_logo_dark_UI_1024.png'))
    if image.isNull():
        return
    target = QRectF(rect.topLeft(), QSizeF(image.size()).scaled(rect.size(), Qt.KeepAspectRatio))
    device = painter.transform().mapRect(target)
    ratio = painter.device().devicePixelRatioF() if painter.device() is not None else 1.0
    scaled = image.scaled(max(1, round(device.width() * ratio)), max(1, round(device.height() * ratio)),
                          Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    painter.save()
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawImage(target, scaled)
    painter.restore()


def _part(painter, center, scale, color, width=1.2):
    """Teknik çizim motifi: delikli, kanallı bir sac flanş (izometrik)."""
    def iso(x, y, z=0.0):
        return QPointF(center.x() + (x - y) * 0.866 * scale, center.y() + ((x + y) * 0.5 - z) * scale)

    pen = QPen(QColor(color), width); pen.setCosmetic(True); painter.setPen(pen); painter.setBrush(Qt.NoBrush)
    w, d, t = 120.0, 80.0, 6.0
    for z in (0.0, t):
        path = QPainterPath(iso(0, 0, z))
        for x, y in ((w, 0), (w, d), (0, d), (0, 0)):
            path.lineTo(iso(x, y, z))
        painter.drawPath(path)
    for x, y in ((w, 0), (w, d), (0, d)):
        painter.drawLine(iso(x, y, 0), iso(x, y, t))
    # bent flange along the back edge
    h = 46.0
    back = QPainterPath(iso(0, 0, t)); back.lineTo(iso(0, 0, t + h)); back.lineTo(iso(w, 0, t + h)); back.lineTo(iso(w, 0, t))
    painter.drawPath(back)
    painter.drawLine(iso(0, 6, t), iso(0, 6, t + h)); painter.drawLine(iso(0, 6, t + h), iso(0, 0, t + h))
    painter.drawLine(iso(0, 6, t + h), iso(w, 6, t + h)); painter.drawLine(iso(w, 6, t + h), iso(w, 0, t + h))
    # holes on the top face and the flange
    for x, y in ((24, 60), (60, 60), (96, 60), (24, 30), (96, 30)):
        hole = QPainterPath()
        for i in range(37):
            a = i / 36 * 2 * math.pi
            p = iso(x + 6 * math.cos(a), y + 6 * math.sin(a), t)
            hole.moveTo(p) if i == 0 else hole.lineTo(p)
        painter.drawPath(hole)
    slot = QPainterPath()
    for i in range(41):
        a = i / 40 * 2 * math.pi
        x = 60 + (14 if math.cos(a) > 0 else -14) + 5 * math.cos(a)
        p = iso(x, 0, t + 24 + 5 * math.sin(a))
        slot.moveTo(p) if i == 0 else slot.lineTo(p)
    painter.drawPath(slot)
    # dimension line
    dim = QPen(QColor(color), 0.8, Qt.DashLine); dim.setCosmetic(True); painter.setPen(dim)
    painter.drawLine(iso(0, d + 14, 0), iso(w, d + 14, 0))
    painter.drawLine(iso(0, d + 4, 0), iso(0, d + 18, 0)); painter.drawLine(iso(w, d + 4, 0), iso(w, d + 18, 0))


def paint(painter, style='grafit', status='Açılıyor…', progress=None, version=''):
    """Açılış penceresini ``painter`` üzerine çiz (WIDTH × HEIGHT). progress: None ya da 0–1."""
    painter.setRenderHint(QPainter.Antialiasing); painter.setRenderHint(QPainter.TextAntialiasing)
    rect = QRectF(0, 0, WIDTH, HEIGHT)
    clip = QPainterPath(); clip.addRoundedRect(rect, 10, 10)
    painter.fillPath(clip, QColor(INK['bg'])); painter.setClipPath(clip)
    accent = QColor(INK['accent'])

    if style == 'blok':
        panel = QRectF(0, 0, 230, HEIGHT)
        gradient = QLinearGradient(panel.topLeft(), panel.bottomRight())
        gradient.setColorAt(0, QColor('#2F7FE6')); gradient.setColorAt(1, QColor('#1A55A8'))
        painter.fillRect(panel, gradient)
        _part(painter, QPointF(112, 150), 0.95, '#FFFFFF', 1.0)
        painter.setOpacity(1)
        _logo(painter, QRectF(262, 40, 120, 42))
        painter.setPen(QColor(INK['text'])); painter.setFont(_font(26, QFont.DemiBold, 1.5))
        painter.drawText(QRectF(262, 100, 320, 36), Qt.AlignLeft | Qt.AlignVCenter, 'GOKWORKS')
        painter.setPen(QColor(INK['muted'])); painter.setFont(_font(13))
        painter.drawText(QRectF(262, 136, 320, 22), Qt.AlignLeft | Qt.AlignVCenter, TAGLINE)
        text_left, bar = 262, QRectF(262, 266, 306, 3)
    elif style == 'cizim':
        # one device pixel wide, not antialiased: a 1 px line on a pixel edge would smear over two
        painter.save(); painter.setRenderHint(QPainter.Antialiasing, False)
        grid = QPen(QColor(INK['grid']), 1); grid.setCosmetic(True); painter.setPen(grid)
        for x in range(0, WIDTH, 20):
            painter.drawLine(QPointF(x, 0), QPointF(x, HEIGHT))
        for y in range(0, HEIGHT, 20):
            painter.drawLine(QPointF(0, y), QPointF(WIDTH, y))
        painter.restore()
        glow = QLinearGradient(0, 0, WIDTH, 0)
        glow.setColorAt(0, QColor(INK['bg'])); glow.setColorAt(0.55, QColor(23, 24, 27, 230)); glow.setColorAt(1, QColor(23, 24, 27, 40))
        painter.fillRect(rect, glow)
        _part(painter, QPointF(446, 150), 1.05, INK['accent'], 1.3)
        _logo(painter, QRectF(36, 40, 120, 42))
        painter.setPen(QColor(INK['text'])); painter.setFont(_font(26, QFont.DemiBold, 1.5))
        painter.drawText(QRectF(36, 100, 300, 36), Qt.AlignLeft | Qt.AlignVCenter, 'GOKWORKS')
        painter.setPen(QColor(INK['muted'])); painter.setFont(_font(13))
        painter.drawText(QRectF(36, 136, 300, 22), Qt.AlignLeft | Qt.AlignVCenter, TAGLINE)
        text_left, bar = 36, QRectF(0, HEIGHT - 3, WIDTH, 3)
    else:   # grafit: sade, ortalanmış
        top = QLinearGradient(0, 0, 0, HEIGHT)
        top.setColorAt(0, QColor(INK['bg2'])); top.setColorAt(1, QColor(INK['bg']))
        painter.fillRect(rect, top)
        painter.fillRect(QRectF(0, 0, WIDTH, 3), accent)
        _logo(painter, QRectF(WIDTH / 2 - 75, 70, 150, 52))
        painter.setPen(QColor(INK['text'])); painter.setFont(_font(22, QFont.DemiBold, 6))
        painter.drawText(QRectF(0, 140, WIDTH, 34), Qt.AlignCenter, 'GOKWORKS')
        painter.setPen(QColor(INK['muted'])); painter.setFont(_font(13))
        painter.drawText(QRectF(0, 174, WIDTH, 22), Qt.AlignCenter, TAGLINE)
        text_left, bar = None, QRectF(WIDTH / 2 - 120, 262, 240, 3)

    # status + progress
    painter.setFont(_font(12)); painter.setPen(QColor(INK['muted']))
    if text_left is None:
        painter.drawText(QRectF(0, 236, WIDTH, 20), Qt.AlignCenter, status)
    else:
        painter.drawText(QRectF(text_left, bar.y() - 26 if style != 'cizim' else 252, 360, 20),
                         Qt.AlignLeft | Qt.AlignVCenter, status)
    painter.fillRect(bar, QColor(INK['line']))
    if progress is not None:
        painter.fillRect(QRectF(bar.x(), bar.y(), bar.width() * max(0.0, min(1.0, progress)), bar.height()), accent)
    footer = QRectF(text_left or 24, HEIGHT - 32, WIDTH - (text_left or 24) - 24, 18)
    painter.setFont(_font(10)); painter.setPen(QColor('#6B717B'))
    painter.drawText(footer, Qt.AlignLeft | Qt.AlignVCenter, '© 2026 Orhan Gökkızıl')
    if version:
        painter.drawText(footer, Qt.AlignRight | Qt.AlignVCenter, version)
    painter.setClipping(False)
    painter.setPen(QPen(QColor(255, 255, 255, 18), 1)); painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)


def render_image(style='grafit', status='Açılıyor…', progress=None, version='', scale=1.0, size=None):
    """The design drawn into an image of ``size`` pixels (default: the design size × ``scale``)."""
    width, height = size or (int(WIDTH * scale), int(HEIGHT * scale))
    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image); painter.scale(width / WIDTH, height / HEIGHT)
    paint(painter, style, status, progress, version)
    painter.end()
    return image


STYLE = 'cizim'
BOOT_STATUS = 'Açılıyor…'
# Size on screen, in physical pixels, of both opening stages. The EXE image is shown pixel for
# pixel (DPI-aware manifest), so it is drawn at this size; the Qt window takes the same physical
# size whatever the display scaling, so nothing jumps when it replaces the image. 1.25 × the
# design keeps it within PyInstaller's splash limit (760 × 480), where it would be resampled.
BOOT_WIDTH, BOOT_HEIGHT = 750, 412


def save_boot_image(path, style=STYLE):
    """EXE paketi açılırken (Python başlamadan) gösterilen görsel: assets/splash.png (PyInstaller ``--splash``).
    Tasarım değişirse: python -c "from gui_qt.splash import save_boot_image; save_boot_image('assets/splash.png')"

    Bu ekran saydamlığı tek bir anahtar renkle yapar; yarı saydam köşe pikselleri pembe saçak
    bırakmasın diye alfa ya tam saydam ya tam opak yapılır (yalnız yuvarlak köşelerde)."""
    from PySide6.QtGui import QGuiApplication as Application
    application = Application.instance() or Application([])
    image = render_image(style, BOOT_STATUS, None, '', size=(BOOT_WIDTH, BOOT_HEIGHT)).convertToFormat(QImage.Format_ARGB32)
    background = QColor(INK['bg'])
    corner = 16
    for x0 in (0, BOOT_WIDTH - corner):
        for y0 in (0, BOOT_HEIGHT - corner):
            for x in range(x0, x0 + corner):
                for y in range(y0, y0 + corner):
                    color = image.pixelColor(x, y)
                    if color.alpha() < 128:
                        image.setPixelColor(x, y, QColor(0, 0, 0, 0))
                    elif color.alpha() < 255:
                        a = color.alphaF()
                        mixed = QColor(int(color.red() * a + background.red() * (1 - a)),
                                       int(color.green() * a + background.green() * (1 - a)),
                                       int(color.blue() * a + background.blue() * (1 - a)))
                        image.setPixelColor(x, y, mixed)
    if not image.save(str(path)):
        raise RuntimeError(f'Açılış görseli yazılamadı: {path}')
    del application
    return path


def short_version():
    """'Derleme revizyonu 1a2b3c4d · …' → 'sürüm 1a2b3c4d'; kaynak çalıştırmada boş kalabilir."""
    import re
    try:
        from shared.app_info import version_text
        match = re.search(r'\b([0-9a-f]{8})\b', version_text())
    except Exception:
        match = None
    return f'sürüm {match.group(1)}' if match else ''


def close_boot_splash():
    """EXE paketi açılırken gösterilen PyInstaller açılış görselini kapat (yoksa sessizce geç)."""
    try:
        import pyi_splash
        pyi_splash.close()
    except Exception:
        pass


class SplashWindow(QWidget):
    """Qt yüklenirken gösterilen pencere; ``step`` durum yazısını ve çubuğu ilerletir."""

    def __init__(self, style=STYLE, version=''):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setObjectName('gokworksSplash'); self.setAccessibleName('GOKWORKS açılıyor')
        self.style_name, self.version = style, version
        self.status, self.progress = BOOT_STATUS, None
        screen = QGuiApplication.primaryScreen()
        ratio = screen.devicePixelRatio() if screen is not None else 1.0
        self.setFixedSize(round(BOOT_WIDTH / ratio), round(BOOT_HEIGHT / ratio))
        if screen is not None:     # centred on the whole screen, like the EXE image it replaces
            self.move(screen.geometry().center() - self.rect().center())

    def step(self, status, progress):
        self.status, self.progress = status, progress
        self.repaint()                     # the event loop is not running yet: paint now

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.scale(self.width() / WIDTH, self.height() / HEIGHT)
        paint(painter, self.style_name, self.status, self.progress, self.version)
        painter.end()
