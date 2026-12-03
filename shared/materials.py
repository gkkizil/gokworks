"""One sheet-metal material catalog: name, aliases, density, Rm and source (S3).

The EN designation is the main name; older names used across GOKWORKS
(304, AISI 304, DX51D, 5754 …) are recognised as aliases. Densities come from
``modules.weight.materials`` (the reference for every tool); where another
module used a different value it is noted on the record with its source.

Rm (tensile strength) is the standard's range for the usual product form.
Mill certificates take precedence: the range is a planning value only.
Varsayılan, kullanıcı onayı bekliyor (malzeme adları ve eş adlar).
"""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Grade:
    name: str
    aliases: tuple
    density: float          # kg/m³
    rm_min: float           # MPa
    rm_max: float           # MPa
    source: str
    note: str = ''
    family: str = 'steel'   # k_factor families: steel, stainless, aluminium

    @property
    def names(self):
        return (self.name, *self.aliases)


GRADES = (
    Grade('S235JR', ('S235', 'St37', 'ST 37'), 7850, 360, 510, 'EN 10025-2, t < 100 mm'),
    Grade('S275JR', ('S275', 'St44'), 7850, 410, 580, 'EN 10025-2 (t < 3 mm: 430–580; t ≥ 3 mm: 410–560)'),
    Grade('S355JR', ('S355', 'St52', 'ST 52'), 7850, 470, 680,
          'EN 10025-2 (t < 3 mm: 510–680; 3–100 mm: 470–630)'),
    Grade('DC01 (DKP)', ('DC01', 'DKP'), 7850, 270, 410, 'EN 10130'),
    Grade('DX51D+Z', ('DX51D', 'DX51D+Z (galvaniz)', 'Galvaniz'), 7850, 270, 500, 'EN 10346',
          'Çelik taban; çinko kaplama yoğunluğa ayrıca eklenmez.'),
    Grade('1.4301 (AISI 304)', ('1.4301', 'AISI 304', '304', 'X5CrNi18-10'), 7916, 520, 750,
          'EN 10088-2 (sıcak hadde levha 520–720; soğuk hadde 540–750)',
          'Yoğunluk ağırlık modülünden; Nesting kataloğu aynı değeri kullanır.', 'stainless'),
    Grade('1.4401 (AISI 316)', ('1.4401', 'AISI 316', '316', 'X5CrNiMo17-12-2'), 8000, 520, 680,
          'EN 10088-2 (sıcak hadde levha 520–670; soğuk hadde 530–680)', family='stainless'),
    Grade('EN AW-5754', ('5754', 'AlMg3', 'EN AW-5754 H111'), 2700, 190, 240, 'EN 485-2, O/H111',
          'Nesting kataloğundaki eski değer 2660 kg/m³ (Hydro); ağırlık modülünün 2700 kg/m³ değeri esas alındı.', 'aluminium'),
    Grade('EN AW-5083', ('5083', 'AlMg4,5Mn'), 2660, 275, 350, 'EN 485-2, O/H111',
          'Ağırlık modülünde ayrı kayıt yok; Hydro yoğunluğu kullanıldı.', 'aluminium'),
)


def _key(name):
    return re.sub(r'\s+', ' ', str(name)).strip().casefold()


_INDEX = {}
for _grade in GRADES:
    for _name in _grade.names:
        _INDEX.setdefault(_key(_name), _grade)


def find(name):
    """Catalog grade for a name or alias (case and spacing ignored), or None."""
    if name is None:
        return None
    grade = _INDEX.get(_key(name))
    if grade is None:
        # 'S235JR+AR', 'AISI 304 2B': the longest known name the text starts with.
        text = _key(name)
        candidates = [(len(k), g) for k, g in _INDEX.items() if text.startswith(k+' ') or text.startswith(k+'+')]
        grade = max(candidates, key=lambda item: item[0])[1] if candidates else None
    return grade


def canonical(name):
    """Main catalog name for a known material; unknown names are returned unchanged."""
    grade = find(name)
    return grade.name if grade else name


def material_key(name):
    """Comparable catalog grade or normalized text for an unknown material."""
    return _key(canonical(name))


def same_material(first, second):
    """Whether two names mean the same grade (aliases count); unknown names compare as text."""
    return material_key(first) == material_key(second)


# SolidWorks (or supplier) material names → catalog names, edited by the user and
# kept in the application settings under this key.
MAP_KEY = 'material_map'


def clean_mapping(value):
    """Settings value → {source name: catalog/project name}; invalid entries are dropped."""
    if not isinstance(value, dict):
        return {}
    return {str(k).strip(): str(v).strip() for k, v in value.items()
            if isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip()}


def map_name(name, mapping=None):
    """User mapping first (case-insensitive), then the catalog main name, else the text itself."""
    if name is None:
        return name
    mapping = clean_mapping(mapping or {})
    wanted = _key(name)
    for source, target in mapping.items():
        if _key(source) == wanted:
            return canonical(target)
    return canonical(str(name).strip())


def family(name, mapping=None):
    """k_factor material family for a name, or None when unknown."""
    grade = find(map_name(name, mapping))
    return grade.family if grade else None
