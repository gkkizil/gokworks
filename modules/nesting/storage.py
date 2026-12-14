"""Versioned, embedded geometry projects; original DXF paths need not exist."""

from dataclasses import asdict
import json
from pathlib import Path

from shared.files import atomic_write
from modules.nesting.models import (Project, Material, Part, Sheet, Options, Operations, Result, Placement, Marking,
                                    number, integer, validate_price_table)
from modules.nesting.validation import validate_result
from shared.order_quantity import OrderQuantity

# Version 2 adds sets/spares, 3 adds explicit production totals from mixed lists,
# 4 adds piercing durations, 5 adds physical placement rules, 6 adds CAM records.
VERSIONS = (1, 2, 3, 4, 5, 6)


def _project_version(project, imports, result=None):
    if result is not None and result.cam_record is not None:
        return 6
    if (any(p.priority or p.rotation_mode != 'project' or p.allow_mirror or p.grain_angle is not None
            for p in project.parts) or any(s.grain_angle is not None for s in project.sheets)):
        return 5
    if any('piercing_seconds' in row for row in project.operations.price_table):
        return 4
    if any(p.quantity_is_total for p in project.parts) or any(e.get('quantity_is_total') for e in imports):
        return 3
    return 2 if project.uses_extended_schema() else 1


def save_project(project, path, result=None, *, overwrite=False, stop=None, imports=None):
    project.validate(require_work=False)
    if result is not None:
        validate_result(project, result, complete=False, stop=stop)
    from modules.nesting.accounting import calculate
    result_data = asdict(result) if result else None
    if result_data is not None and result.production_id is None:
        result_data.pop('production_id')
    if result_data is not None:
        if result.cam_record is None:
            result_data.pop('cam_record')
        for pose in result_data['placements']:
            if not pose['mirrored']:
                pose.pop('mirrored')
    imports = validate_imports(imports) if imports is not None else None
    payload = dict(format='GOKWORKS-NESTING', version=_project_version(project, imports or (), result), unit='mm',
                   project=project.to_data(),
                   result=result_data,
                   accounting=calculate(project, result, complete=False, stop=stop) if result else None)
    if imports is not None:
        payload['import_sources'] = imports
    return atomic_write(path, lambda tmp: tmp.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False),
                                                        encoding='utf-8'), overwrite=overwrite, stop=stop)


def validate_imports(entries):
    if not isinstance(entries,list) or len(entries) > 10000:
        raise ValueError('DXF yükleme listesi geçersiz.')
    ids = set()
    for entry in entries:
        if (not isinstance(entry,dict) or not isinstance(entry.get('id'),str) or not entry['id'] or entry['id'] in ids
                or not isinstance(entry.get('source'),str) or not isinstance(entry.get('detail'),str)
                or entry.get('status') not in ('pending','running','success','error','cancelled','review')
                or not isinstance(entry.get('options'),dict)):
            raise ValueError('DXF yükleme kaydı geçersiz.')
        ids.add(entry['id'])
        if (not isinstance(entry.get('part_ids',[]),list)
                or not all(isinstance(k,str) and k for k in entry.get('part_ids',[]))
                or not isinstance(entry.get('part_code',''),str)
                or type(entry.get('quantity_is_total', False)) is not bool):
            raise ValueError('DXF parça bağlantısı geçersiz.')
        for key in ('contour_review','contour_approval'):
            if key not in entry: continue
            review = entry[key]
            if (not isinstance(review,dict) or set(review) not in ({'sha256','count','quantity'}, {'sha256','count','quantity','drawing_parts'})
                    or not isinstance(review['sha256'],str) or len(review['sha256'])!=64
                    or any(c not in '0123456789abcdef' for c in review['sha256'])
                    or type(review['count']) is not int or review['count']<(1 if 'drawing_parts' in review else 2)
                    or type(review['quantity']) is not int):
                raise ValueError('DXF bağımsız parça onayı geçersiz.')
            integer(review['quantity'],'Adet')
            if 'drawing_parts' in review:
                parts = review['drawing_parts']
                if not isinstance(parts,list) or len(parts)!=review['count'] or len(parts)>10000:
                    raise ValueError('Toplu çizim parça listesi geçersiz.')
                for part in parts:
                    if (not isinstance(part,dict) or set(part)!={'code','quantity','width','height'}
                            or not isinstance(part['code'],str) or not part['code'] or type(part['quantity']) is not int):
                        raise ValueError('Toplu çizim parça kaydı geçersiz.')
                    integer(part['quantity'],'Çizimdeki adet')
                    for key in ('width','height'): number(part[key],'Çizimdeki ölçü',positive=True)
        options = entry['options']
        if set(options)-{'material','thickness','quantity','unit','tolerance','join_tolerance','excluded_layers','marking_layers','grouped','drawing_layout','bend_marking'}:
            raise ValueError('DXF yükleme seçenekleri desteklenmiyor.')
        for key in ('thickness','tolerance','join_tolerance'):
            if key in options: options[key] = number(options[key],key,positive=True)
        if 'quantity' in options: options['quantity'] = integer(options['quantity'],'Adet')
        if (options.get('unit') not in (None,'mm','cm','inch') or not isinstance(options.get('material','S235JR'),str)
                or type(options.get('grouped',False)) is not bool or type(options.get('drawing_layout',False)) is not bool
                or type(options.get('bend_marking',False)) is not bool
                or any(not isinstance(options.get(key,[]),list) or not all(isinstance(layer,str) for layer in options.get(key,[]))
                       for key in ('excluded_layers','marking_layers'))):
            raise ValueError('DXF birim, malzeme veya katman seçeneği geçersiz.')
    return entries


def operations(raw):
    raw = dict(raw)
    raw['price_table'] = validate_price_table(raw.get('price_table', []))
    return Operations(**raw)


def load_project(path, *, with_imports=False):
    path = Path(path)
    if path.stat().st_size > 100*1024*1024:
        raise ValueError('Nesting projesi 100 MB sınırını aşıyor.')
    def invalid(value):
        raise ValueError('JSON içinde sonlu olmayan sayı.')
    try:
        data = json.loads(path.read_text(encoding='utf-8'), parse_constant=invalid)
        if data.get('format') != 'GOKWORKS-NESTING' or type(data.get('version')) is not int or data['version'] not in VERSIONS or data.get('unit') != 'mm':
            raise ValueError('Nesting proje biçimi veya sürümü desteklenmiyor.')
        raw = data['project']
        options = dict(raw['options'])
        # Missing metadata in old files means the old NFP hash contract.
        options.setdefault('engine','GOKWORKS NFP')
        parts = []
        for record in raw['parts']:
            part = dict(record)
            if part.get('marking') is not None:
                part['marking'] = Marking(**part['marking'])
            parts.append(Part(**part))
        project = Project(raw['name'], [Material(**m) for m in raw['materials']], parts,
                          [Sheet(**s) for s in raw['sheets']], Options(**options), operations(raw['operations']),
                          OrderQuantity.from_data(raw.get('order')))
        imports = validate_imports(data.get('import_sources',[]))
        project.validate(require_work=False)
        result = None
        if data.get('result'):
            r = dict(data['result']); r['placements'] = [Placement(**p) for p in r['placements']]
            if r.get('cam_record') is not None:
                from .core.toolpath import CutSettings
                from .production import CamRecord

                record = dict(r['cam_record'])
                record['settings'] = CutSettings(**record['settings'])
                r['cam_record'] = CamRecord(**record)
            result = Result(**r)
            validate_result(project, result, complete=False)
        if data['version'] < _project_version(project, imports, result):
            raise ValueError('Nesting proje sürümü kaydedilen proje ayarlarını desteklemiyor.')
        if with_imports: return project, result, imports
        return project, result
    except (KeyError, TypeError, StopIteration, AttributeError) as error:
        raise ValueError('Nesting proje içeriği eksik veya hatalı.') from error
