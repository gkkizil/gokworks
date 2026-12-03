"""BOM-position part numbers for the naming tool (B2).

Template fields: {proje} (project code), {montaj} (assembly position: 0 = top
assembly, then its sub-assemblies in BOM order), {sira} (the part's position
inside that assembly). Python format specs are allowed ({montaj:02}). A part
used in several assemblies takes its first position (top-down, BOM order).
Purchased / standard parts keep their names. Default template
``{proje}-{montaj:02}-{sira:03}`` — varsayılan, kullanıcı onayı bekliyor.
Writing the "Parça No" property touches only the new package files and needs a
live SOLIDWORKS check (COM calls are tested with doubles).
"""

from pathlib import PureWindowsPath
import string

# modules.bom.exporter / modules.naming.exporter load pywin32: imported only when numbering,
# so opening the naming page stays light (tests/test_lazy_pages_gui.py).

DEFAULT_TEMPLATE = '{proje}-{montaj:02}-{sira:03}'
FIELDS = {'proje', 'montaj', 'sira'}
PROPERTY = 'Parça No'


def purchased_by_path(path):
    """Toolbox and SOLIDWORKS library folders hold standard (bought) parts."""
    text = str(path).replace('/', '\\').casefold()
    return '\\toolbox\\' in text or '\\solidworks data\\' in text


def validate_template(template):
    try:
        names = {field for _, field, _, _ in string.Formatter().parse(template) if field is not None}
    except ValueError:
        raise ValueError('Parça no şablonu biçimi geçersiz.') from None
    if not names or not names <= FIELDS:
        raise ValueError('Parça no şablonunda yalnız {proje}, {montaj} ve {sira} kullanılabilir.')
    if '{sira' not in template:
        raise ValueError('Parça no şablonu {sira} içermeli; yoksa numaralar çakışır.')
    return template


def numbers(snapshot, template=DEFAULT_TEMPLATE, project='', *, purchased=purchased_by_path):
    """{path key: part number} for parts and sub-assemblies by BOM position."""
    from modules.bom.exporter import name_key
    from modules.naming.exporter import path_key
    validate_template(template)
    docs = {path_key(doc.path): doc for doc in snapshot.documents}
    root = docs.get(path_key(snapshot.root))
    if root is None or root.kind != 'Montaj':
        raise ValueError('Parça numarası için kaynak bir montaj olmalı.')

    def children(doc):
        refs = [docs[path_key(ref)] for ref in doc.dependencies if path_key(ref) in docs]
        refs = [ref for ref in refs if ref.kind in ('Parça', 'Montaj')]
        return sorted(dict.fromkeys(refs, None), key=lambda d: (d.kind != 'Montaj', name_key(PureWindowsPath(d.path).stem)))

    assemblies, queue, seen = [], [root], set()
    while queue:                                   # breadth first: 0 = top, then sub-assemblies
        doc = queue.pop(0)
        if path_key(doc.path) in seen:
            continue
        seen.add(path_key(doc.path)); assemblies.append(doc)
        queue.extend(child for child in children(doc) if child.kind == 'Montaj')
    result = {}
    for position, assembly in enumerate(assemblies):
        order = 0
        for child in children(assembly):
            key = path_key(child.path)
            if key in result or child is root or purchased(child.path):
                continue
            order += 1
            result[key] = template.format(proje=project, montaj=position, sira=order)
    return result


def stamp(app, entries, numbers_by_source, *, stop=None):
    """Write "Parça No" into the copied files only; returns (written, [errors]). Live check needed."""
    from modules.naming.exporter import path_key
    written, errors = 0, []
    for entry in entries:
        value = numbers_by_source.get(path_key(entry.source))
        if value is None or PureWindowsPath(entry.destination).suffix.lower() not in ('.sldprt', '.sldasm'):
            continue
        if stop is not None and stop.is_set():
            break
        kind = 1 if entry.destination.lower().endswith('.sldprt') else 2
        try:
            model = app.OpenDoc6(entry.destination, kind, 1, '', 0, 0)
            model = model[0] if isinstance(model, tuple) else model
            if model is None:
                raise RuntimeError('dosya açılamadı')
            manager = model.Extension.CustomPropertyManager('')
            manager.Add3(PROPERTY, 30, value, 2)          # text, replace the value
            saved = model.Save3(1, 0, 0)
            saved = saved[0] if isinstance(saved, tuple) else saved
            if saved is False:
                raise RuntimeError('kaydedilemedi')
            app.CloseDoc(PureWindowsPath(entry.destination).name)
            written += 1
        except Exception as error:
            errors.append(f'{PureWindowsPath(entry.destination).name}: {error}')
    return written, errors
