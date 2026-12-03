"""Custom properties, material and production type of BOM parts (B1), without Qt.

Every part type comes with the evidence it was decided on; nothing is guessed
silently. Order of evidence: Toolbox → a make/buy custom property → sheet-metal
body → weldment → otherwise machined ("talaşlı", by default, said so).
Canlı SolidWorks doğrulaması gerekli: COM erişimleri sahte nesnelerle test edildi.
"""

from dataclasses import dataclass

SHEET, PROFILE, PURCHASED, MACHINED, UNKNOWN = 'Sac', 'Profil', 'Satınalma / standart', 'Talaşlı', 'Bilinmiyor'
KINDS = (SHEET, PROFILE, PURCHASED, MACHINED, UNKNOWN)
BUY_PROPERTIES = ('Tedarik', 'Temin', 'Satınalma', 'Make/Buy', 'MakeBuy', 'Purchased', 'Kaynak türü')
BUY_WORDS = ('satın', 'satin', 'buy', 'purchase', 'standart', 'standard', 'hazır', 'katalog')


@dataclass(frozen=True)
class Attributes:
    material: str = ''
    kind: str = UNKNOWN
    evidence: str = ''
    properties: tuple = ()        # ((name, value), …) in the requested order
    note: str = ''

    def value(self, name):
        return dict(self.properties).get(name, '')


def _get(obj, name, *args):
    """Property or method, COM-style; None when missing or failing."""
    try:
        value = getattr(obj, name)
    except Exception:
        return None
    if callable(value):
        try:
            return value(*args)
        except Exception:
            return None
    return value


def _text(value):
    if isinstance(value, (tuple, list)):
        value = value[0] if value else ''
    return '' if value is None else str(value).strip()


def read_property(model, configuration, name):
    """Resolved custom property: configuration-specific first, then file level."""
    extension = _get(model, 'Extension')
    for scope in (configuration, ''):
        manager = _get(extension, 'CustomPropertyManager', scope)
        if manager is None:
            continue
        result = _get(manager, 'Get6', str(name), False, '', '', False, False)
        # pywin32: (status, raw, resolved, was_resolved, linked); status 0 = not found.
        if isinstance(result, (tuple, list)) and len(result) >= 3 and result[0] not in (0, None):
            resolved = _text(result[2]) or _text(result[1])
            if resolved:
                return resolved
    return ''


def read_material(model, configuration):
    value = _get(model, 'GetMaterialPropertyName2', configuration, '')
    return _text(value)


def _is_sheet_metal(model):
    for body in _get(model, 'GetBodies2', 0, True) or ():
        if _get(body, 'IsSheetMetal') is True:
            return True
    return False


def classify(model, configuration, properties):
    """(kind, evidence) for one part document."""
    toolbox = _get(_get(model, 'Extension'), 'ToolboxPartType')
    if isinstance(toolbox, int) and not isinstance(toolbox, bool) and toolbox > 0:
        return PURCHASED, 'SolidWorks Toolbox parçası'
    for name in BUY_PROPERTIES:
        value = properties.get(name) or read_property(model, configuration, name)
        if value and any(word in value.casefold() for word in BUY_WORDS):
            return PURCHASED, f'Özel özellik {name} = {value}'
    if _is_sheet_metal(model):
        return SHEET, 'Sac metal gövdesi (IsSheetMetal)'
    if _get(model, 'IsWeldment') is True:
        return PROFILE, 'Kaynaklı yapı / profil (IsWeldment)'
    return MACHINED, 'Sac, profil veya satınalma kanıtı yok; talaşlı imalat varsayıldı'


def read(component, configuration, names=(), stop=None):
    """Attributes of the part behind an assembly component; never raises for COM gaps."""
    model = _get(component, 'GetModelDoc2')
    if model is None:
        return Attributes(note='Parça belgesi yüklü değil (lightweight); özellik okunamadı. Tam çözümleme seçin.')
    values = {}
    for name in names:
        if stop is not None and stop.is_set():
            break
        values[name] = read_property(model, configuration, name)
    kind, evidence = classify(model, configuration, values)
    return Attributes(read_material(model, configuration), kind, evidence, tuple((n, values.get(n, '')) for n in names))


def parse_names(text):
    """'Tedarikçi; Malzeme kodu' → ('Tedarikçi', 'Malzeme kodu'); duplicates removed."""
    names = []
    for name in str(text or '').split(';'):
        name = name.strip()
        if name and name.casefold() not in (n.casefold() for n in names):
            names.append(name)
    if len(names) > 30:
        raise ValueError('En fazla 30 özel özellik sütunu seçilebilir.')
    return tuple(names)
