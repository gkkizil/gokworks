"""Nesting side of the DXF/DWG transfer list (S2), without Qt.

For files chosen for import, the nearest ``GOKWORKS-aktarim.json`` in a parent
folder supplies thickness, quantity and material ahead of the file name. An
entry whose SHA-256 no longer matches is not used and is reported.

Counts (H1): the list carries the production count (sets/spares applied at the
DXF/DWG export) and the assembly count. A Nesting project applies its own sets
and spares to demand counts, so the assembly count is used when the project
has sets/spares or adopts the list's; otherwise the production count is used
as it is and the user is told not to enter sets/spares again.
"""

from pathlib import Path
from typing import NamedTuple

from shared.order_quantity import OrderQuantity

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


class Listed(NamedTuple):
    values: dict      # {file: import overrides}
    warnings: list
    bends: dict       # {file: bends per piece}
    order: object     # OrderQuantity the empty project takes from the list, or None


def _order(entry):
    """Sets/spares the export applied to this entry (None: none, or unknown)."""
    if entry.get('order'):
        return OrderQuantity.from_data(entry['order'])
    return None


def listed_values(files, project, mapping=None):
    """Import overrides, warnings, bend counts and an order to adopt, from transfer lists."""
    groups = {}
    for file in files:
        folder = list_folder(file)
        if folder is not None:
            groups.setdefault(folder, []).append(file)
    found_all, warnings, bends = {}, [], {}
    for folder, members in groups.items():
        try:
            found, notes = lookup(folder, members)
        except ValueError as error:
            warnings.append(str(error)); continue
        warnings.extend(notes)
        found_all.update(found)
    ordered = {file: entry for file, entry in found_all.items()
               if entry['quantity'] != entry['assembly_quantity'] or _order(entry) is not None}
    orders = {_order(entry) for entry in ordered.values()}
    adopt = None
    if (project.order.is_default and not project.parts and ordered and len(ordered) == len(found_all)
            and len(orders) == 1 and None not in orders
            and all(entry['assembly_quantity'] >= 1 for entry in ordered.values())):
        adopt = next(iter(orders))
    applied = adopt or (None if project.order.is_default else project.order)
    values, kept_total, differs = {}, [], []
    for file, entry in found_all.items():
        quantity = entry['quantity']
        if file in ordered:
            if applied is not None and entry['assembly_quantity'] >= 1:
                quantity = entry['assembly_quantity']        # the project applies sets/spares once
                if _order(entry) not in (None, applied):
                    differs.append(Path(file).name)
            else:
                kept_total.append(Path(file).name)
        options = dict(thickness=entry['thickness_mm'], quantity=quantity)
        material = resolve(project, entry['catalog_material'] or entry['material'], mapping)
        if material is not None:
            options['material'] = material
        elif entry['material']:
            warnings.append(f"{Path(file).name}: malzeme '{entry['material']}' Nesting projesinde yok; varsayılan malzeme kullanılır.")
        values[str(file)] = options
        if entry.get('bend_count') is not None:
            bends[str(file)] = entry['bend_count']
    if adopt is not None:
        warnings.insert(0, f'Takım/yedek aktarım listesinden alındı ({adopt.describe()}); Adet sütunu montaj adedini gösterir.')
    elif kept_total:
        warnings.append(f'{len(kept_total)} dosyanın adedine DXF/DWG aktarımında takım/yedek uygulanmış; '
                        "bu adetler toplamdır, Nesting'de ayrıca takım/yedek girmeyin.")
    if differs:
        warnings.append(f'{len(differs)} dosya DXF/DWG aktarımında farklı takım/yedekle çıkarılmış; '
                        f'Nesting projesinin ayarı ({applied.describe()}) uygulandı: ' + ', '.join(differs[:5]))
    return Listed(values, warnings, bends, adopt)
