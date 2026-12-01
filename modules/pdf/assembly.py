"""Aktif montajdaki parçaların teknik resimlerini bul (SolidWorks'te açık montaj).

Bir parçanın (veya alt montajın) teknik resmi, SolidWorks alışkanlığıyla aynı adı taşıyan
.SLDDRW dosyasıdır: önce modelin kendi klasöründe, sonra ana montaj klasörünün altında aranır.
Bastırılmış bileşenler ve onların alt dalları atlanır; kaynak dosyalar açılmaz ve kaydedilmez.
"""

import os
from pathlib import Path

ASSEMBLY = 2  # swDocASSEMBLY
SUPPRESSED = 0  # swComponentSuppressed


def _value(obj, name):
    value = getattr(obj, name)
    if hasattr(value, '_oleobj_'):
        return value
    return value() if callable(value) else value


def assembly_models(app, stop_event=None):
    """(ana montaj yolu, [montaj + bileşen model yolları]) — ağaç sırasıyla, tekil."""
    assembly = _value(app, 'ActiveDoc')
    if assembly is None:
        raise RuntimeError('SolidWorks\'te açık bir belge yok. Teknik resimlerini almak istediğiniz montajı açın.')
    if _value(assembly, 'GetType') != ASSEMBLY:
        raise RuntimeError('Aktif belge bir montaj değil. SolidWorks\'te montaj penceresini öne getirip tekrar tarayın.')
    top = str(_value(assembly, 'GetPathName') or '')
    if not top:
        raise RuntimeError('Aktif montaj henüz kaydedilmemiş; teknik resimleri bulmak için montajı kaydedin.')
    configuration = assembly.ConfigurationManager.ActiveConfiguration
    root = configuration.GetRootComponent3(True) if configuration is not None else None
    if root is None:
        raise RuntimeError('Montaj bileşen ağacı okunamadı.')
    models, seen = [top], {_key(top)}
    stack = list(reversed(list(_value(root, 'GetChildren') or ())))
    while stack:
        if stop_event is not None and stop_event.is_set():
            break
        component = stack.pop()
        if _value(component, 'GetSuppression') == SUPPRESSED:
            continue
        path = str(_value(component, 'GetPathName') or '')
        if path and _key(path) not in seen:
            seen.add(_key(path)); models.append(path)
        if path.lower().endswith('.sldasm'):
            stack.extend(reversed(list(_value(component, 'GetChildren') or ())))
    return top, models


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def _drawings_in(folder, recursive):
    """{model adı (küçük harf): [teknik resim yolları]}"""
    found = {}
    try:
        walker = os.walk(folder) if recursive else [(str(folder), [], os.listdir(folder))]
        for current, folders, names in walker:
            folders.sort(key=str.casefold)
            for name in names:
                if name.casefold().endswith('.slddrw') and not name.startswith('~$'):
                    found.setdefault(Path(name).stem.casefold(), []).append(str(Path(current) / name))
    except OSError:
        pass
    return found


def match_drawings(top, models):
    """Her model için aynı adlı teknik resim: (teknik resimler, teknik resmi bulunamayan modeller)."""
    around_assembly = _drawings_in(Path(top).parent, True)
    folders = {}
    drawings, missing, taken = [], [], set()
    for model in models:
        folder = Path(model).parent
        if folder not in folders:
            folders[folder] = _drawings_in(folder, False)
        stem = Path(model).stem.casefold()
        candidates = folders[folder].get(stem) or around_assembly.get(stem) or []
        if not candidates:
            missing.append(model); continue
        drawing = sorted(candidates, key=str.casefold)[0]
        if _key(drawing) not in taken:
            taken.add(_key(drawing)); drawings.append(drawing)
    return drawings, missing


def flat_destinations(drawings, output):
    """Montajdan gelen resimler farklı klasörlerde olabilir: hepsi çıktı klasörüne yan yana; ad çakışırsa klasör adı eklenir."""
    names, result = {}, {}
    for drawing in drawings:
        names.setdefault(Path(drawing).stem.casefold(), []).append(drawing)
    for drawing in drawings:
        stem = Path(drawing).stem
        if len(names[stem.casefold()]) > 1:
            stem = f'{stem} ({Path(drawing).parent.name})'
        result[drawing] = Path(output) / f'{stem}.pdf'
    return result


def scan_active_assembly(events, stop):
    """Arayüz işi: aktif montajı oku, teknik resimleri bul; PDF aktarımı yapmaz."""
    import pythoncom
    from solidworks.connection import connect_to_solidworks
    pythoncom.CoInitialize()
    app = None
    try:
        events.put(('phase', 'Aktif montaj okunuyor…'))
        app = connect_to_solidworks()
        top, models = assembly_models(app, stop)
        events.put(('phase', 'Teknik resimler aranıyor…'))
        drawings, missing = match_drawings(top, models)
        events.put(('files', drawings))
        events.put(('assembly_scan', dict(assembly=top, models=len(models), drawings=drawings, missing=missing)))
        events.put(('done', dict(state='cancelled' if stop is not None and stop.is_set() else 'assembly',
                                 total=len(drawings))))
    finally:
        app = None
        pythoncom.CoUninitialize()
