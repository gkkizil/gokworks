"""Nesting side of the DXF/DWG transfer list (S2), without Qt.

For files chosen for import, the transfer list of the nearest DXF/DWG output
folder above them supplies thickness, quantity and material ahead of the file
name. An entry whose SHA-256 no longer matches is not used and is reported.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from shared.order_quantity import OrderQuantity
from shared.transfer_list import exists, lookup
from .materials import resolve

MAX_DEPTH = 6


@dataclass
class ListedImport:
    values: dict
    warnings: list
    bends: dict
    order: OrderQuantity | None
    fixed_totals: set


class Listed(NamedTuple):
    values: dict
    warnings: list
    bends: dict
    order: OrderQuantity | None


def list_folder(path):
    """Folder of the nearest transfer list above ``path`` (or None)."""
    folder = Path(path).resolve().parent
    for _ in range(MAX_DEPTH):
        if exists(folder):
            return folder
        if folder.parent == folder:
            break
        folder = folder.parent
    return None


def listed_values(files, project, mapping=None):
    """Import overrides, warnings, bend counts and the order to adopt."""
    prepared = prepare_listed_import(files, project, mapping)
    return Listed(prepared.values, prepared.warnings, prepared.bends, prepared.order)


def prepare_listed_import(files, project, mapping=None):
    """Resolve matching entries before choosing a project-wide order."""
    groups = {}
    for file in files:
        folder = list_folder(file)
        if folder is not None:
            groups.setdefault(folder, []).append(file)
    entries, warnings = {}, []
    for folder, members in groups.items():
        try:
            found, notes = lookup(folder, members)
        except ValueError as error:
            warnings.append(str(error)); continue
        warnings.extend(notes)
        entries.update(found)

    orders = {OrderQuantity.from_data(entry['order']) if entry.get('order') is not None else None
              for entry in entries.values()}
    listed_order = next(iter(orders)) if len(orders) == 1 else None
    adopt, use_assembly, fixed_totals = None, False, set()
    if len(orders) > 1:
        # Varsayılan, kullanıcı onayı bekliyor (karışık takım/yedek değerleri).
        fixed_totals = set(entries)
        warnings.append('Seçilen aktarım satırlarında takım/yedek ayarları farklı veya eksik. '
                        'Proje ayarı korunur ve bu satırlarda listedeki toplam adetler kullanılır.')
    elif listed_order is not None and not project.order.is_default:
        use_assembly = True
        if project.order != listed_order:
            names = ', '.join(Path(file).name for file in list(entries)[:5])
            warnings.append('DXF/DWG aktarımında farklı takım/yedek kullanılmış. '
                            f'Bu dosyalarda Nesting projesinin ayarı ({project.order.describe()}) uygulanır: {names}')
    elif listed_order is not None and not project.parts:
        adopt, use_assembly = listed_order, True
        warnings.insert(0, f'Takım/yedek aktarım listesinden alındı ({adopt.describe()}). '
                           'Adet montaj adedini gösterir.')
    elif listed_order is not None:
        fixed_totals = set(entries)
        warnings.append('Bu dosyalarda toplam adetler korunur. Bu adetler için ayrıca takım/yedek girmeyin.')
    values, bends = {}, {}
    for file, entry in entries.items():
        options = dict(thickness=entry['thickness_mm'],
                       quantity=entry['assembly_quantity'] if use_assembly else entry['quantity'])
        material = resolve(project, entry['catalog_material'] or entry['material'], mapping)
        if material is not None:
            options['material'] = material
        elif entry['material']:
            warnings.append(f"{Path(file).name}: malzeme '{entry['material']}' Nesting projesinde yok; varsayılan malzeme kullanılır.")
        values[file] = options
        if entry.get('bend_count') is not None:
            bends[file] = entry['bend_count']
    if orders == {None} and project.order.is_default and any(
            e['quantity'] != e['assembly_quantity'] for e in entries.values()):
        warnings.append('Eski aktarım listesinde takım/yedek bilgisi yok. '
                        'Bu satırların adetleri toplamdır, ayrıca takım/yedek girmeyin.')
    return ListedImport(values, warnings, bends, adopt, fixed_totals)
