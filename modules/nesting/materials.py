"""Approximate room-temperature stock densities; user edits belong to the project."""

from dataclasses import replace

from modules.nesting.models import Material, Project, Sheet, uid
from modules.weight.materials import MATERIALS as WEIGHT_DENSITIES, MATERIAL_SOURCES as WEIGHT_SOURCES
from shared.materials import find, map_name, same_material

DENSITIES = (
    ('S235JR', WEIGHT_DENSITIES['S235JR'], WEIGHT_SOURCES['S235JR']),
    ('S355JR', WEIGHT_DENSITIES['S355JR'], WEIGHT_SOURCES['S355JR']),
    ('DX51D', WEIGHT_DENSITIES['DX51D+Z'], WEIGHT_SOURCES['DX51D+Z']+' · Çelik taban; kaplama ayrı hesaplanmaz.'),
    ('AISI 304', WEIGHT_DENSITIES['304'], WEIGHT_SOURCES['304']),
    ('AISI 316', WEIGHT_DENSITIES['316'], WEIGHT_SOURCES['316']),
    # S3: the weight tool's 2700 kg/m³ is the common value (Hydro 2660 kg/m³ is noted in the catalog).
    ('EN AW-5754', find('EN AW-5754').density, WEIGHT_SOURCES['5754']),
    ('EN AW-5083', 2660, 'https://www.hydro.com/en/global/aluminium/products/rolled-products/'),
)
SIZES = ((1000, 2000), (1250, 2500), (1500, 3000), (2000, 4000))


def resolve(project, name, mapping=None):
    """Project material id for a name from a file, SOLIDWORKS or another tool (S3).

    Exact id/name first, then the user's SOLIDWORKS mapping and catalog aliases
    (304 = AISI 304 = 1.4301). Saved ids never change, so old projects keep their
    results; new parts simply join the matching existing material. None if unknown.
    """
    if not name:
        return None
    text = str(name).strip().casefold()
    for material in project.materials:
        if text in (material.id.casefold(), material.name.casefold()):
            return material.id
    target = map_name(name, mapping)
    for material in project.materials:
        if same_material(target, material.name) or same_material(target, material.id):
            return material.id
    return None


def new_project():
    return Project(materials=[Material(name, name, density, source) for name, density, source in DENSITIES],
                   sheets=[Sheet(uid(), '1250 × 2500')])


def alias_groups(project):
    """Project materials naming the same catalog grade while two or more are in use (H2).

    Parts placed only on sheets of their own material id, so '304' parts never
    meet '1.4301 (AISI 304)' sheets. Returns [[Material, …], …]; the first
    member of each group is the one to keep (used by sheets, else listed first).
    """
    used = {item.material for item in (*project.parts, *project.sheets)}
    with_sheets = {sheet.material for sheet in project.sheets}
    groups = []
    for material in project.materials:
        for group in groups:
            if any(same_material(material.name, other.name) or same_material(material.id, other.id) for other in group):
                group.append(material); break
        else:
            groups.append([material])
    result = []
    for group in groups:
        members = [m for m in group if m.id in used]
        if len(members) >= 2:
            members.sort(key=lambda m: m.id not in with_sheets)      # stable: list order otherwise
            result.append(members)
    return result


def merge_materials(project, keep, others):
    """Move parts and sheets of ``others`` (ids) to ``keep`` and drop those materials."""
    others = set(others) - {keep}
    if keep not in {m.id for m in project.materials} or not others:
        raise ValueError('Birleştirilecek malzeme bulunamadı.')
    project.parts = [replace(p, material=keep) if p.material in others else p for p in project.parts]
    project.sheets = [replace(s, material=keep) if s.material in others else s for s in project.sheets]
    project.materials = [m for m in project.materials if m.id not in others]
