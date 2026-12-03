"""Read-only, instance-aware assembly traversal and atomic XLSX export."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import os
import math
from pathlib import Path, PureWindowsPath
import re
from tempfile import NamedTemporaryFile
from time import monotonic

from modules.dxf_dwg import exporter as sw
from solidworks.connection import connect_to_solidworks

pythoncom, win32com = sw.pythoncom, sw.win32com


class Cancelled(Exception):
    pass


def _check_cancel(stop_event):
    if stop_event is not None and stop_event.is_set():
        raise Cancelled()


def name_key(value):
    """Turkish alphabet, numeric segments: Parça 2 precedes Parça 10."""
    alphabet = 'abcçdefgğhıijklmnoöprsştuüvyz'
    text = str(value).replace('I', 'ı').replace('İ', 'i').casefold()
    return tuple((0, int(chunk)) if chunk.isdecimal() else
                 (1, tuple(alphabet.index(c) if c in alphabet else ord(c)+100 for c in chunk))
                 for chunk in re.split(r'(\d+)', text) if chunk)


@dataclass(frozen=True)
class Part:
    name: str
    path: str
    configuration: str
    quantity: int
    mass_kg: float | None = None
    total_mass_kg: float | None = None
    mass_note: str = ''
    # B1: read only when requested; empty for older callers.
    material: str = ''
    part_type: str = ''      # production type (Sac, Profil, …); 'kind' is the tree's Parça/Montaj
    evidence: str = ''
    properties: tuple = ()
    attribute_note: str = ''


@dataclass(frozen=True)
class Node:
    number: str
    parent: str
    level: int
    name: str
    instance: str
    kind: str
    path: str
    configuration: str
    mass_kg: float | None = None
    mass_note: str = ''


@dataclass(frozen=True)
class Result:
    assembly: str
    configuration: str
    parts: tuple
    tree: tuple
    suppressed: int
    excluded: int
    include_excluded: bool
    mass_included: bool = True
    property_names: tuple = ()

    @property
    def total_parts(self):
        return sum(part.quantity for part in self.parts)

    @property
    def total_mass_kg(self):
        if not self.mass_included:
            return None
        # An incomplete sum must not look like the weight of the whole BOM.
        if any(part.total_mass_kg is None for part in self.parts):
            return None
        return math.fsum(part.total_mass_kg for part in self.parts)

    @property
    def missing_mass_parts(self):
        if not self.mass_included:
            return 0
        return sum(node.kind == 'Parça' and node.mass_kg is None for node in self.tree)


class _MassReader:
    """Read live occurrence mass without selecting or switching documents.

    GetModelDoc2 can point at a different active part configuration. Use the
    assembly's IMassProperty2 with exactly one component instead. Reuse the
    calculator, but never cache by file/config: assembly cuts can make two
    occurrences of the same part weigh differently.
    """
    def __init__(self, assembly):
        self.properties = None
        self.error = ''
        try:
            extension = sw._value(assembly, 'Extension')
            properties = sw._value(extension, 'CreateMassProperty2')
            if properties is None:
                raise RuntimeError('SolidWorks ağırlık hesaplayıcısını oluşturamadı.')
            properties.UseSystemUnits = True  # meters, radians, kilograms
            properties.IncludeHiddenBodiesOrComponents = True
            self.properties = properties
        except Exception as error:
            self.error = f'SolidWorks ağırlık API’sine erişilemiyor: {error}'

    def read(self, component, stop_event=None):
        _check_cancel(stop_event)
        if self.properties is None:
            return None, self.error
        try:
            properties = self.properties
            items = (component,)
            if hasattr(component, '_oleobj_'):
                # Preserve IDispatch entries in the SAFEARRAY on pywin32;
                # plain Python doubles use the same logical one-item list.
                items = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, items)
            properties.SelectedItems = items
            selected = sw._value(properties, 'SelectedItems')
            if not isinstance(selected, (tuple, list)) or len(selected) != 1:
                raise RuntimeError('Ağırlık hesabı tek bileşenle sınırlandırılamadı.')
            for member in ('Name2', 'GetPathName', 'ReferencedConfiguration'):
                if sw._value(selected[0], member) != sw._value(component, member):
                    raise RuntimeError('Ağırlık hesabında farklı bir bileşen seçildi.')
            if not sw._value(properties, 'UseSystemUnits'):
                raise RuntimeError('Ağırlık birimi kilogram olarak ayarlanamadı.')
            if not sw._value(properties, 'Recalculate'):
                raise RuntimeError('SolidWorks ağırlığı hesaplayamadı.')
            value = sw._value(properties, 'Mass')
            if isinstance(value, bool) or value is None:
                raise ValueError('Geçerli bir ağırlık değeri alınamadı.')
            mass = float(value)
            if not math.isfinite(mass) or mass < 0:
                raise ValueError('Geçerli bir ağırlık değeri alınamadı.')
        except Exception as error:
            return None, f'Ağırlık okunamadı: {error}'
        _check_cancel(stop_event)
        return mass, ''


def _weighted_part(original, occurrences):
    masses = [mass for mass, _ in occurrences]
    if any(mass is None for mass in masses):
        note = next(note for mass, note in occurrences if mass is None)
        return Part(*original, len(masses), mass_note=note)
    unit = masses[0] if all(math.isclose(mass, masses[0], rel_tol=1e-9, abs_tol=1e-12)
                            for mass in masses) else None
    note = '' if unit is not None else 'Bileşen örneklerinin ağırlıkları farklı.'
    return Part(*original, len(masses), unit, math.fsum(masses), note)


def _roll_up_mass(tree):
    """Assembly rows sum included leaf occurrences; never add them twice."""
    totals = {}
    weighted = []
    for node in reversed(tree):
        if node.kind == 'Montaj':
            children = totals.get(node.number, [])
            mass = None if any(value is None for value in children) else math.fsum(children)
            node = replace(node, mass_kg=mass,
                           mass_note='Alt parçalardan bazılarının ağırlığı okunamadı.' if mass is None else '')
        weighted.append(node)
        totals.setdefault(node.parent, []).append(node.mass_kg)
    return tuple(reversed(weighted))


def _assembly(app, *, require_resolve=True):
    model = sw._value(app, 'ActiveDoc')
    if model is None or sw._value(model, 'GetType') != sw.ASSEMBLY:
        raise RuntimeError("BOM için SolidWorks'te ana montajı etkinleştirin.")
    api = model
    if require_resolve and not hasattr(api, 'ResolveAllLightWeightComponents'):
        for interface in ('IAssemblyDoc', 'AssemblyDoc'):
            try:
                api = win32com.client.CastTo(model, interface)
                if hasattr(api, 'ResolveAllLightWeightComponents'):
                    break
            except Exception:
                continue
        else:
            raise RuntimeError('SolidWorks montaj API’sine erişilemiyor.')
    return model, api


def _excluded(component):
    if hasattr(component, 'GetExcludeFromBOM2'):
        values = component.GetExcludeFromBOM2(1, None)  # swThisConfiguration
        if not isinstance(values, (tuple, list)) or len(values) != 1:
            raise RuntimeError('Bileşenin aktif konfigürasyondaki BOM dışı durumu okunamadı.')
        return bool(values[0])
    # Documented legacy property for older dispatch interfaces.
    return bool(sw._value(component, 'ExcludeFromBOM'))


def collect(app, stop_event=None, *, include_excluded=False, progress=None,
            include_mass=True, resolve_lightweight=True, read_attributes=False, property_names=()):
    """Count each physical occurrence; never deduplicate subassembly traversal.

    Hidden components are included; suppressed branches are omitted. Excluded
    BOM components and their descendants are omitted unless explicitly enabled.
    No feature edits, configuration switches, file saves or document closes.
    """
    _check_cancel(stop_event)
    # Mass calculation needs resolved geometry; the metadata-only path does not.
    resolve_lightweight = resolve_lightweight or include_mass or read_attributes
    last_progress = 0.0
    def report(text, *, force=False):
        nonlocal last_progress
        now = monotonic()
        if progress and (force or now-last_progress >= .25):
            progress(text); last_progress = now
        _check_cancel(stop_event)
    assembly, api = _assembly(app, require_resolve=resolve_lightweight)
    if resolve_lightweight:
        report('Lightweight bileşenler SolidWorks tarafından çözümleniyor…', force=True)
        resolved = api.ResolveAllLightWeightComponents(True)
        if resolved not in (0, 2):
            raise RuntimeError(f'Montaj bileşenleri çözümlenemedi. API hata kodu: {resolved}')
    report('Montaj ağacı ve parça adetleri okunuyor…', force=True)
    config = assembly.ConfigurationManager.ActiveConfiguration
    if hasattr(config, 'IsSpeedPak') and sw._value(config, 'IsSpeedPak'):
        raise RuntimeError('SpeedPak yerine tam montaj konfigürasyonunu etkinleştirin.')
    root = config.GetRootComponent3(resolve_lightweight)
    if root is None:
        raise RuntimeError('Montaj bileşen ağacı okunamadı. Okuma modu olarak “Tam çözümleme · ağırlıksız” seçin.')
    configuration = str(sw._value(config, 'Name'))
    assembly_name = str(sw._document_name(assembly))
    masses, originals, tree, components = {}, {}, [], {}
    reader = _MassReader(assembly) if include_mass else None
    suppressed = excluded = visited = inspected = 0
    root_key = sw._part_key(assembly_name, configuration)
    # Sibling records are read once and sorted before entering the traversal.
    def children(component):
        nonlocal suppressed, excluded, inspected
        records = []
        report(f'Ürün ağacı okunuyor · {visited} bileşen')
        for child in sw._value(component, 'GetChildren') or ():
            _check_cancel(stop_event)
            inspected += 1
            report(f'Bileşen bilgileri okunuyor · {inspected} kayıt')
            state = sw._value(child, 'GetSuppression')
            if state == 0:
                suppressed += 1
                continue
            if state not in ((2, 3) if resolve_lightweight else (1, 2, 3, 4)):
                raise RuntimeError('Çözümlenmemiş bileşen var; eksik BOM oluşturulmadı.')
            if not include_excluded and _excluded(child):
                excluded += 1
                continue
            path = str(sw._value(child, 'GetPathName') or '')
            ref = str(sw._value(child, 'ReferencedConfiguration') or '')
            if not path or not ref:
                raise RuntimeError('Bir bileşenin dosya yolu veya konfigürasyonu okunamadı.')
            filename = PureWindowsPath(path)
            kind = {'.sldprt': 'Parça', '.sldasm': 'Montaj'}.get(filename.suffix.lower())
            if kind is None:
                raise RuntimeError(f'Tanınmayan bileşen dosyası: {path}')
            # Lightweight leaf metadata can be counted without loading geometry.
            # Never treat an unloaded/lightweight subassembly as an empty branch.
            if not resolve_lightweight and kind == 'Montaj' and state in (1, 4):
                raise RuntimeError(f'Alt montaj henüz tam yüklenmemiş: {path}. '
                                   'Okuma modu olarak “Tam çözümleme · ağırlıksız” seçin; eksik BOM oluşturulmadı.')
            instance = str(sw._value(child, 'Name2'))
            records.append((child, path, ref, filename.stem, instance, kind))
        return sorted(records, key=lambda r: (name_key(r[3]), name_key(r[2]), r[1], name_key(r[4])))

    stack = [(record, str(index), '', 1, frozenset((root_key,)))
             for index, record in reversed(list(enumerate(children(root), 1)))]
    while stack:
        _check_cancel(stop_event)
        (component, path, ref, name, instance, kind), number, parent, level, ancestors = stack.pop()
        key = sw._part_key(path, ref)
        if kind == 'Parça':
            report(f'{"Ağırlık hesaplanıyor" if include_mass else "Parça sayılıyor"} · {visited+1} · {name}')
            mass, note = reader.read(component, stop_event) if reader else (None, 'Ağırlık hesaplanmadı.')
            tree.append(Node(number, parent, level, name, instance, kind, path, ref, mass, note))
            masses.setdefault(key, []).append((mass, note))
            originals.setdefault(key, (name, path, ref))
            components.setdefault(key, component)
        else:
            tree.append(Node(number, parent, level, name, instance, kind, path, ref))
            if key in ancestors:
                raise RuntimeError(f'Montaj ağacında döngü bulundu: {path}')
            if sw._value(component, 'GetModelDoc2') is None:
                raise RuntimeError(f'Alt montaj yüklenmemiş: {path}. “Tam çözümleme · ağırlıksız” seçin.')
            if hasattr(component, 'IsSpeedPak') and sw._value(component, 'IsSpeedPak'):
                raise RuntimeError(f'SpeedPak alt montajın tam ağacını açın: {path}')
            stack.extend((record, f'{number}.{index}', number, level+1, ancestors | {key})
                         for index, record in reversed(list(enumerate(children(component), 1))))
        visited += 1
    _check_cancel(stop_event)
    weighted = {key: _weighted_part(originals[key], values) for key, values in masses.items()}
    if read_attributes:
        from .attributes import read as read_part
        for index, key in enumerate(weighted, 1):
            report(f'Malzeme, özel özellik ve üretim türü okunuyor · {index}/{len(weighted)}')
            found = read_part(components[key], originals[key][2], property_names, stop_event)
            weighted[key] = replace(weighted[key], material=found.material, part_type=found.kind, evidence=found.evidence,
                                    properties=found.properties, attribute_note=found.note)
    parts = tuple(sorted(weighted.values(), key=lambda p: (name_key(p.name), name_key(p.configuration), p.path)))
    tree = _roll_up_mass(tree) if include_mass else tuple(
        replace(node, mass_note='Ağırlık hesaplanmadı.') for node in tree)
    return Result(assembly_name, configuration, parts, tree, suppressed, excluded, include_excluded, include_mass,
                  tuple(property_names) if read_attributes else ())


def export_excel(result, destination, stop_event=None, *, previews=None, order=None):
    """Write literal strings and numeric quantities; replace only after success."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from shared.report_style import autofit, print_setup, style_header

    _check_cancel(stop_event)
    destination = Path(destination)
    if destination.suffix.lower() != '.xlsx':
        raise ValueError('Excel dosyası .xlsx uzantılı olmalı.')
    if max(len(result.parts), len(result.tree)) > 1048572:
        raise ValueError('Excel satır sınırı aşıldı; dosya oluşturulmadı.')
    book = Workbook()
    book.remove(book.active)
    created = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3)))
    def sheet(title, headers, rows, widths):
        ws = book.create_sheet(title)
        ws.append([title])
        ws.append([result.assembly, result.configuration, created.strftime('%d.%m.%Y %H:%M')])
        ws.append([f'Bastırılmış dal: {result.suppressed}', f'BOM dışı dal: {result.excluded}',
                   'BOM dışında bırakılanlar dahil' if result.include_excluded else 'BOM dışında bırakılanlar hariç'])
        ws.append(headers)
        for values in rows:
            _check_cancel(stop_event)
            ws.append(values)
        # Names and paths are user-controlled strings, never Excel formulas.
        for row in ws:
            _check_cancel(stop_event)
            for cell in row:
                _check_cancel(stop_event)
                if isinstance(cell.value, str):
                    cell.data_type = 's'
                cell.alignment = Alignment(vertical='top')
        style_header(ws, 4)
        ws['A1'].font = Font(size=16, bold=True)
        ws.freeze_panes = 'A5'
        ws.auto_filter.ref = f'A4:{get_column_letter(len(headers))}{max(4, ws.max_row)}'
        autofit(ws, first_row=4, max_width=60)
        for index, width in enumerate(widths, 1):          # image column keeps room for the picture
            if headers[index-1].startswith('Kaynak parça'):
                ws.column_dimensions[get_column_letter(index)].width = width
        print_setup(ws, f'{title} · {result.assembly}', 4, len(headers))
        return ws
    temporary = None
    try:
        unknown_mass = 'Okunamadı' if result.mass_included else 'Hesaplanmadı'
        image_headers = ['Kaynak parça · izometrik'] if previews is not None else []
        image_widths = (28,) if previews is not None else ()
        part_sheet = sheet('Parça listesi', ['Sıra', 'Parça adı', 'Adet', 'Konfigürasyon', 'Dosya adı', 'Dosya yolu',
                          'Birim ağırlık (kg)', 'Toplam ağırlık (kg)', 'Ağırlık durumu']+image_headers,
              ([i, p.name, p.quantity, p.configuration, PureWindowsPath(p.path).name, p.path,
                p.mass_kg if p.mass_kg is not None else 'Değişken' if p.total_mass_kg is not None else unknown_mass,
                p.total_mass_kg if p.total_mass_kg is not None else unknown_mass,
                p.mass_note or (unknown_mass if p.total_mass_kg is None else 'Okundu')]
               for i, p in enumerate(result.parts, 1)), (8, 34, 10, 28, 40, 80, 22, 22, 65)+image_widths)
        attributes = any(p.part_type for p in result.parts)
        ordered = order is not None and not order.is_default
        extra_headers = (['Toplam adet'] if ordered else []) + (
            ['Malzeme', 'Üretim türü', 'Tür kanıtı', *result.property_names] if attributes else [])
        def extra(p):
            return ([order.total(p.quantity)] if ordered else []) + (
                [p.material, p.part_type, p.evidence or p.attribute_note, *(dict(p.properties).get(n, '') for n in result.property_names)]
                if attributes else [])
        if extra_headers:
            # After the image column, which keeps its place for older readers of the file.
            first = part_sheet.max_column+1 if previews is None else 11
            for offset, title in enumerate(extra_headers):
                part_sheet.cell(4, first+offset, title)
            for row, p in enumerate(result.parts, 5):
                for offset, value in enumerate(extra(p)):
                    part_sheet.cell(row, first+offset, value)
            style_header(part_sheet, 4)
        if ordered:
            part_sheet.cell(2, 4, f'Takım ve yedek: {order.describe()}; Toplam adet sütunu kesilecek/alınacak adettir.')
        if attributes:
            from .attributes import KINDS
            for kind in KINDS:
                rows = [p for p in result.parts if p.part_type == kind]
                if rows:
                    sheet(kind[:31].replace('/', '-'), ['Sıra', 'Parça adı', 'Adet', *(['Toplam adet'] if ordered else []),
                          'Konfigürasyon', 'Malzeme', 'Tür kanıtı', *result.property_names, 'Dosya yolu'],
                          ([i, p.name, p.quantity, *([order.total(p.quantity)] if ordered else []), p.configuration,
                            p.material, p.evidence or p.attribute_note, *(dict(p.properties).get(n, '') for n in result.property_names),
                            p.path] for i, p in enumerate(rows, 1)), ())
        tree_sheet = sheet('Ürün ağacı', ['Pozisyon', 'Üst pozisyon', 'Seviye', 'Parça / montaj adı',
                            'Bileşen örneği', 'Tür', 'Adet', 'Konfigürasyon', 'Dosya yolu',
                            'Ağırlık (kg)', 'Ağırlık durumu']+image_headers,
              ([n.number, n.parent, n.level, n.name, n.instance, n.kind, 1, n.configuration, n.path,
                n.mass_kg if n.mass_kg is not None else unknown_mass,
                n.mass_note or (unknown_mass if n.mass_kg is None else
                               'Listelenen alt parçaların toplamı' if n.kind == 'Montaj' else 'Okundu')]
               for n in result.tree), (16, 16, 10, 34, 40, 12, 10, 28, 80, 22, 65)+image_widths)
        for ws, columns in ((part_sheet, (7, 8)), (tree_sheet, (10,))):
            for row in ws.iter_rows(min_row=5):
                _check_cancel(stop_event)
                for column in columns:
                    row[column-1].number_format = '0.000'
            # Metadata stays outside the filterable rows. Use the flat list to
            # avoid summing both subassemblies and their children.
            ws.cell(1, 4, 'BOM toplam ağırlığı (kg)')
            total_cell = ws.cell(1, 5, result.total_mass_kg if result.total_mass_kg is not None else
                                 'Eksik ağırlık bilgisi' if result.mass_included else 'Hesaplanmadı')
            total_cell.number_format = '0.000'
            ws.cell(2, 4, 'Alt montaj ağırlıkları, listelenen alt parçaların toplamıdır.' if result.mass_included
                    else 'Bu dosya ağırlık hesabı yapılmadan oluşturuldu.')
            ws.cell(3, 4, f'Ağırlığı okunamayan parça adedi: {result.missing_mass_parts}' if result.mass_included
                    else 'Ağırlık hesabı kullanıcı tarafından atlandı.')
        tree_sheet.sheet_properties.outlinePr.summaryBelow = False
        for row, node in enumerate(result.tree, 5):
            _check_cancel(stop_event)
            tree_sheet.row_dimensions[row].outlineLevel = min(node.level-1, 7)
            tree_sheet.cell(row, 4).alignment = Alignment(indent=min(node.level-1, 250))
            if node.kind == 'Montaj':
                for cell in tree_sheet[row]:
                    cell.font = Font(bold=True, color='177C65')
                    cell.fill = PatternFill('solid', fgColor='E7F4EE')
        if previews is not None:
            from io import BytesIO
            from openpyxl.drawing.image import Image
            from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor, AnchorMarker
            from openpyxl.drawing.xdr import XDRPositiveSize2D
            from openpyxl.utils.units import pixels_to_EMU
            for ws, records, column in ((part_sheet, result.parts, 10), (tree_sheet, result.tree, 12)):
                ws.cell(2, column, 'Dosya ve konfigürasyona göre izometrik görünüş')
                ws.cell(3, column, 'Kaynak parça geometrisi; montaj bağlamındaki kesimler dahil değildir.')
                ws.cell(3, column).alignment = Alignment(wrap_text=True, vertical='top')
                for row, item in enumerate(records, 5):
                    _check_cancel(stop_event)
                    cell = ws.cell(row, column)
                    if getattr(item, 'kind', 'Parça') != 'Parça':
                        cell.value = 'Alt montaj'
                        continue
                    preview = previews.get(sw._part_key(item.path, item.configuration))
                    if preview is None or not preview.png:
                        cell.value = preview.note if preview is not None else 'Görsel alınamadı'
                        cell.data_type = 's'
                        cell.alignment = Alignment(wrap_text=True, vertical='center')
                    else:
                        image = Image(BytesIO(preview.png))
                        image.width, image.height = 160, 121
                        image.anchor = OneCellAnchor(
                            _from=AnchorMarker(col=column-1, row=row-1,
                                               colOff=pixels_to_EMU(8), rowOff=pixels_to_EMU(8)),
                            ext=XDRPositiveSize2D(pixels_to_EMU(160), pixels_to_EMU(121)))
                        ws.add_image(image)
                    ws.row_dimensions[row].height = 108
        _check_cancel(stop_event)
        with NamedTemporaryFile(dir=destination.parent, prefix='.gokworks-bom-', suffix='.xlsx', delete=False) as stream:
            temporary = Path(stream.name)
        book.save(temporary)
        _check_cancel(stop_event)
        os.replace(temporary, destination)
    finally:
        book.close()
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def export_worker(result, destination, events, stop_event, *, include_images=True, order=None):
    """Write the complete BOM, optionally capturing CAD images in this worker."""
    try:
        _check_cancel(stop_event)
        previews = None
        if include_images:
            from .images import collect_previews
            previews = collect_previews(result, stop_event,
                                        progress=lambda text: events.put(('bom_phase', text)))
        events.put(('bom_phase', 'İzometrik görseller Excel dosyasına yerleştiriliyor…'
                    if include_images else 'Excel dosyası hazırlanıyor…'))
        export_excel(result, destination, stop_event, previews=previews, order=order)
        outcome = dict(state='exported', path=str(destination))
        if previews is not None:
            images = sum(bool(previews.get(sw._part_key(part.path, part.configuration))
                              and previews[sw._part_key(part.path, part.configuration)].png) for part in result.parts)
            outcome.update(images=images, missing_images=len(result.parts)-images)
    except Cancelled:
        outcome = dict(state='cancelled')
    except Exception as error:
        outcome = dict(state='error', error=str(error))
    events.put(('bom_done', outcome))


def scan_worker(events, stop_event, *, include_excluded=False, include_mass=True, resolve_lightweight=True,
                read_attributes=False, property_names=()):
    initialized = False
    def phase(text):
        events.put(('bom_phase', text))
        flush = getattr(events, 'flush', None)
        if callable(flush): flush()
    try:
        _check_cancel(stop_event)
        if pythoncom is None or win32com is None:
            raise RuntimeError('Montaj taraması Windows, pywin32 ve açık SolidWorks oturumu gerektirir.')
        pythoncom.CoInitialize()
        initialized = True
        phase('Açık SolidWorks oturumuna bağlanılıyor…')
        result = collect(connect_to_solidworks(), stop_event, include_excluded=include_excluded,
                         progress=phase, include_mass=include_mass, resolve_lightweight=resolve_lightweight,
                         read_attributes=read_attributes, property_names=property_names)
        outcome = dict(state='completed', result=result)
    except Cancelled:
        outcome = dict(state='cancelled')
    except Exception as error:
        outcome = dict(state='error', error=str(error))
    finally:
        if initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception as error:
                outcome = dict(state='error', error=f'SolidWorks bağlantısı temizlenemedi: {error}')
        events.put(('bom_done', outcome))
