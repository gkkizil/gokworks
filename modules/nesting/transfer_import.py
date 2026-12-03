"""Nesting side of the DXF/DWG transfer list (S2), without Qt.

For files chosen for import, the nearest ``GOKWORKS-aktarim.json`` in a parent
folder supplies thickness, quantity and material ahead of the file name. An
entry whose SHA-256 no longer matches is not used and is reported.
"""

from pathlib import Path

from shared.transfer_list import NAME, lookup
from .materials import resolve

MAX_DEPTH = 6


def list_folder(path):
    """Folder of the nearest transfer list above ``path`` (or None)."""
    folder = Path(path).resolve().parent
    for _ in range(MAX_DEPTH):
        if (folder/NAME).is_file():
            return folder
        if folder.parent == folder:
            break
        folder = folder.parent
    return None


def listed_values(files, project, mapping=None):
    """({file: import overrides}, [warnings], {file: bends per piece}) from transfer lists."""
    groups = {}
    for file in files:
        folder = list_folder(file)
        if folder is not None:
            groups.setdefault(folder, []).append(file)
    values, warnings, bends = {}, [], {}
    for folder, members in groups.items():
        try:
            found, notes = lookup(folder, members)
        except ValueError as error:
            warnings.append(str(error)); continue
        warnings.extend(notes)
        for file, entry in found.items():
            options = dict(thickness=entry['thickness_mm'], quantity=entry['quantity'])
            material = resolve(project, entry['catalog_material'] or entry['material'], mapping)
            if material is not None:
                options['material'] = material
            elif entry['material']:
                warnings.append(f"{Path(file).name}: malzeme '{entry['material']}' Nesting projesinde yok; varsayılan malzeme kullanılır.")
            values[str(file)] = options
            if entry.get('bend_count') is not None:
                bends[str(file)] = entry['bend_count']
    return values, warnings, bends
