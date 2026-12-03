"""Approximate room-temperature stock densities; user edits belong to the project."""

from dataclasses import replace

from modules.nesting.models import Material, Project, Sheet, uid
from modules.weight.materials import MATERIALS as WEIGHT_DENSITIES, MATERIAL_SOURCES as WEIGHT_SOURCES
from shared.materials import find, map_name, material_key, same_material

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
    """Used aliases with their surviving material first, preferring physical stock."""
    used = {item.material for item in (*project.parts, *project.sheets)}
    with_sheets = {sheet.material for sheet in project.sheets}
    in_stock = {sheet.material for sheet in project.sheets if sheet.stock > 0}
    groups = {}
    for material in project.materials:
        if material.id in used:
            groups.setdefault(material_key(material.name), []).append(material)
    return [sorted(group, key=lambda m: (m.id not in in_stock, m.id not in with_sheets))
            for group in groups.values() if len(group) > 1]


def merge_aliases(project, imports, replacements):
    """Build a project-local merge, including related price and retry records."""
    materials = [m for m in project.materials if m.id not in replacements]
    names_by_id = {m.id: m.name for m in materials}
    names = {m.name.strip().casefold(): m.id for m in project.materials}
    names.update((m.id.strip().casefold(), m.id) for m in project.materials)
    kept = set(replacements.values())
    prices = {}
    for row in project.operations.price_table:
        name = row['material'].strip().casefold()
        old_id = names.get(name)
        target = replacements.get(old_id, old_id)
        material = names_by_id[target] if target in kept else row['material']
        key = (material.strip().casefold(), round(row['thickness'], 6))
        prefer = old_id == target
        if key not in prices or (prefer and not prices[key][0]):
            prices[key] = (prefer, dict(row, material=material))
    operations = replace(project.operations, price_table=[row for _, row in prices.values()])

    def remap(item):
        target = replacements.get(item.material)
        return replace(item, material=target) if target is not None else item

    merged = replace(project, materials=materials, parts=[remap(p) for p in project.parts],
                     sheets=[remap(s) for s in project.sheets], operations=operations)
    updated_imports = []
    for entry in imports:
        target = replacements.get(entry['options'].get('material'))
        updated_imports.append(dict(entry, options=dict(entry['options'], material=target))
                               if target is not None else entry)
    return merged, updated_imports


def merge_materials(project, keep, others):
    """Merge one alias group through the same project-local rules."""
    replacements = {key: keep for key in others if key != keep}
    if keep not in {m.id for m in project.materials} or not replacements:
        raise ValueError('Birleştirilecek malzeme bulunamadı.')
    merged, _ = merge_aliases(project, (), replacements)
    project.materials, project.parts, project.sheets = merged.materials, merged.parts, merged.sheets
    project.operations = merged.operations
