"""Preserve the existing JSON preferences; use QSettings for Qt window state."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
from datetime import datetime

from PySide6.QtCore import QLockFile, QObject, QSettings, QTimer
from shared.settings import SETTINGS_PATH, load_settings, save_settings, strict_loads

_MISSING = object()


class SettingsStore(QObject):
    def __init__(self, path=SETTINGS_PATH, parent=None):
        super().__init__(parent)
        self.path = Path(path)
        self.values = load_settings(self.path)
        self._saved = deepcopy(self.values)
        self.qt = QSettings(str(self.path.with_suffix('.qt.ini')), QSettings.IniFormat)
        self.dirty = False
        self.last_error = ''
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(180)
        self.timer.timeout.connect(self.flush)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        if self.values.get(key) != value:
            self.values[key] = value
            self.dirty = True
            self.timer.start()

    def current(self, key, default=None):
        """Refresh a persisted key without disturbing a pending local edit."""
        if self.values.get(key,_MISSING)==self._saved.get(key,_MISSING):
            try:
                latest = strict_loads(self.path.read_text(encoding='utf-8'))
            except FileNotFoundError:
                latest = {}
            if not isinstance(latest,dict):
                raise ValueError('Ayar dosyası bir JSON nesnesi olmalı.')
            if key in latest:
                self.values[key] = latest[key]
                self._saved[key] = deepcopy(latest[key])
            else:
                self.values.pop(key,None)
                self._saved.pop(key,None)
        return self.get(key,default)

    def commit(self, key, value):
        """Publish one change or restore that key if the write fails."""
        before = self.values.get(key,_MISSING)
        was_dirty = self.dirty
        self.set(key,value)
        if self.flush():
            return True
        if before is _MISSING:
            self.values.pop(key,None)
        else:
            self.values[key] = before
        self.dirty = was_dirty
        self.timer.stop()
        return False

    def flush(self):
        self.timer.stop()
        if not self.dirty:
            return True
        lock = QLockFile(str(self.path)+'.lock')
        acquired = False
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            acquired = lock.tryLock(500)
            if not acquired:
                raise OSError('Ayar dosyası başka bir GOKWORKS oturumu tarafından yazılıyor.')
            latest = {}
            if self.path.exists():
                try:
                    latest = strict_loads(self.path.read_text(encoding='utf-8'))
                    if not isinstance(latest, dict):
                        raise ValueError('Settings root is not an object')
                except (ValueError, UnicodeError):
                    backup = self.path.with_name(f'{self.path.stem}.invalid-{datetime.now():%Y%m%d-%H%M%S-%f}.json')
                    shutil.copy2(self.path, backup)
                    latest = {}
            for key in self.values.keys() | self._saved.keys():
                before = self._saved.get(key,_MISSING)
                after = self.values.get(key,_MISSING)
                if after==before:
                    continue
                persisted = latest.get(key,_MISSING)
                if persisted!=before:
                    raise OSError(f'Ayar başka bir GOKWORKS oturumunda değişti ({key}).')
                if after is _MISSING:
                    latest.pop(key,None)
                else:
                    latest[key] = after
            save_settings(latest, self.path)
            # Compare future updates against their JSON form (e.g. coordinate
            # tuples are lists on disk).
            self.values = json.loads(json.dumps(latest,ensure_ascii=False))
            self._saved = deepcopy(self.values)
            self.qt.setValue('migration/schema', 1)
            self.qt.sync()
            self.dirty = False
            self.last_error = ''
            return True
        except (OSError, ValueError, TypeError) as error:
            self.last_error = str(error)
            return False
        finally:
            if acquired:
                lock.unlock()
