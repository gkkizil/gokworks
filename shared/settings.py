"""PDF ekranının klasör ve seçenek tercihleri."""

import json
import math
import os
from pathlib import Path

from shared.files import atomic_write, publish_atomic

SETTINGS_PATH = Path(os.environ.get("APPDATA", str(Path.home()))) / "GOKWORKS" / "settings.json"


def _publish(temporary, path):
    publish_atomic(temporary, path, overwrite=True)


def _reject_constant(name):
    raise ValueError(f'Non-finite JSON number {name} in settings')


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        _reject_constant(text)
    return value


def strict_loads(text):
    """Reject numbers/depths that cannot safely be saved as preferences again."""
    try:
        data = json.loads(text, parse_constant=_reject_constant, parse_float=_finite_float)
    except RecursionError as error:
        raise ValueError('Settings JSON nesting is too deep') from error
    # Python versions differ in how deeply the decoder can recurse. Settings
    # have only a few levels; keep the same safe limit on every platform and
    # do not recurse while inspecting an untrusted file.
    pending = [(data, 0)]
    while pending:
        value, depth = pending.pop()
        if isinstance(value, (dict, list)):
            if depth > 128:
                raise ValueError('Settings JSON nesting exceeds 128 levels')
            children = value.values() if isinstance(value, dict) else value
            pending.extend((child, depth + 1) for child in children)
    return data


def load_settings(path=SETTINGS_PATH):
    try:
        data = strict_loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data, path=SETTINGS_PATH):
    # Serialize before touching disk, and never claim an unrelated *.tmp file.
    content = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    atomic_write(path, lambda temporary: temporary.write_text(content, encoding='utf-8'),
                 overwrite=True, prefix='.gokworks-settings-')
