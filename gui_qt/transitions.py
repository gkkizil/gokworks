"""Subtle page transition for the workspace stack.

A translucent tint fades from the newly selected page. The content remains
visible and interactive from the first paint, including native 3D previews.
"""

import os

from PySide6.QtCore import Property, QEasingCurve, QElapsedTimer, QEvent, QObject, QPropertyAnimation, QTimer, Qt
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import QApplication, QWidget

DURATION_MS = 110
_START_OPACITY = 0.24
_MAX_START_LAG_MS = 40
_HEADLESS = ('offscreen', 'minimal')


class _Veil(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self._opacity = 0.0
        self.color = QColor(Qt.transparent)   # set to the theme bg before each fade
        self.hide()

    def get_opacity(self):
        return self._opacity

    def set_opacity(self, value):
        if self._opacity != value:
            self._opacity = float(value)
            if self.isVisible():
                self.update()

    def paintEvent(self, event):
        if self._opacity <= 0:
            return
        painter = QPainter(self)
        color = QColor(self.color)
        color.setAlphaF(self._opacity)
        painter.fillRect(self.rect(), color)


class PageTransition(QObject):
    """Fade a tint without delaying display of the stack's new page."""

    def __init__(self, stack, enabled=True):
        super().__init__(stack)
        self.stack = stack
        self.enabled = bool(enabled)
        # Automated/headless runs grab windows right after navigation; keep
        # them deterministic unless a test opts in explicitly.
        self.headless_allowed = False
        self.veil = _Veil(stack)
        self.animation = QPropertyAnimation(self, b'opacity', self)
        self.animation.setDuration(DURATION_MS)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.animation.setStartValue(_START_OPACITY)
        self.animation.setEndValue(0.0)
        self.animation.finished.connect(self.veil.hide)
        self.clock = QElapsedTimer()
        self.start_timer = QTimer(self)
        self.start_timer.setSingleShot(True)
        self.start_timer.timeout.connect(self._start)
        stack.installEventFilter(self)

    def _get(self):
        return self.veil.get_opacity()

    def _set(self, value):
        self.veil.set_opacity(value)

    opacity = Property(float, _get, _set)

    def active(self):
        if not self.enabled or not self.stack.isVisible():
            return False
        if self.headless_allowed:
            return True
        if os.environ.get('GOKWORKS_PAGE_TRANSITIONS', '1') == '0':
            return False
        return QApplication.platformName() not in _HEADLESS

    def play(self, color):
        """Start the fade over the page that is now current."""
        if not self.active():
            self.stop()
            return False
        if self.clock.isValid():
            if self.clock.restart() < DURATION_MS:
                self.stop()
                return False
        else:
            self.clock.start()
        self.veil.color = QColor(color)
        self.veil.setGeometry(self.stack.rect())
        self.animation.stop()
        self.veil.set_opacity(_START_OPACITY)
        self.veil.show()
        self.veil.raise_()
        # Rapid requests switch directly. A busy event loop also drops the
        # cosmetic animation instead of drawing extra full-stack frames.
        self.start_timer.start(0)
        return True

    def _start(self):
        if self.veil.isVisible() and self.clock.elapsed() < _MAX_START_LAG_MS:
            self.animation.start()
        else:
            self.stop()

    def stop(self):
        self.start_timer.stop()
        self.animation.stop()
        self.veil.hide()
        self.veil.set_opacity(0.0)

    def eventFilter(self, watched, event):
        if watched is self.stack:
            if event.type() == QEvent.Resize and self.veil.isVisible():
                self.veil.setGeometry(self.stack.rect())
            elif event.type() == QEvent.Hide:
                self.stop()
                self.clock.invalidate()
        return super().eventFilter(watched, event)
