"""Validated nominal contours, analytic entities when available; no CAM toolpath claims."""

from io import StringIO
import csv
import math
from pathlib import Path
import tempfile
import os

import ezdxf
from ezdxf.math import Matrix44
from shapely.geometry import LineString
from shapely import affinity, union_all
from shapely.strtree import STRtree

from modules.nesting.geometry import placed, rings
from modules.nesting.validation import validate_result
from modules.nesting.dxf_import import check_cancel, flatten_entity
from modules.nesting.cutting import contour_plan
from modules.nesting import cut_advice
from modules.nesting.labels import LAYER as LABEL_LAYER, make_label
from modules.nesting.marking import LAYER as MARKING_LAYER, label_strokes, placement_mark
from modules.nesting.sparrow_files import filesystem_call

LAYERS = {'SHEET_BOUNDARY': 8, 'PART_OUTER': 7, 'PART_INNER': 1, 'PART_LABELS': 3, 'PART_REFERENCE': 4}


def _write_csv(path, headers, rows):
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.writer(stream,delimiter=';')
        writer.writerow(headers)
        # Labels and templates can contain spreadsheet formula prefixes.
        writer.writerows([["'"+v if isinstance(v,str) and v.lstrip().startswith(('=', '+', '-', '@')) else v
                           for v in row] for row in rows])


def export_dxf(project, result, directory, *, separate=True, stop=None, labels=False, advice_tabs=0):
    if type(advice_tabs) is not int or not 0 <= advice_tabs <= cut_advice.MAX_TABS:
        raise ValueError(f'Mikro bağlantı sayısı 0–{cut_advice.MAX_TABS} arasında bir tam sayı olmalı.')
    validate_result(project, result, stop=stop)
    directory = Path(directory)
    if directory.exists():
        raise FileExistsError('DXF için henüz bulunmayan yeni bir çıktı klasörü seçin.')
    directory.parent.mkdir(parents=True, exist_ok=True)
    # Whole export is published only after every sheet has been checked.
    with tempfile.TemporaryDirectory(prefix='.gokworks-nest-', dir=directory.parent) as tmp:
        tmp = Path(tmp); documents = {}; outputs = []; cut_rows = []; mark_rows = []; marks = {}
        label_rows = []
        missing_leads = missing_tabs = 0
        has_marking = any(part.has_marking for part in project.parts)
        keys = list(dict.fromkeys((p.sheet_id, p.sheet_number) for p in result.placements))
        for index, key in enumerate(keys, 1):
            check_cancel(stop)
            sheet = project.sheet(key[0]); offset = 0 if separate else sum(project.sheet(k[0]).width+100 for k in keys[:index-1])
            document_key = key if separate else 'all'
            if document_key not in documents:
                doc = ezdxf.new('R2018'); doc.units = ezdxf.units.MM
                doc.appids.new('GOKWORKS_NEST')
                for name, color in LAYERS.items():
                    doc.layers.new(name, dxfattribs={'color': color, 'plot': int(name in ('PART_OUTER', 'PART_INNER'))})
                if has_marking:
                    doc.layers.new(MARKING_LAYER,dxfattribs={'color': 6, 'plot': 1})
                    doc.appids.new('GOKWORKS_MARK')
                if labels:
                    doc.layers.new(LABEL_LAYER, dxfattribs={'color': 6, 'plot': 1})
                if advice_tabs:
                    for layer in cut_advice.LAYERS:
                        doc.layers.new(layer, dxfattribs={'color': 4, 'plot': 0})
                documents[document_key] = doc
            doc = documents[document_key]; model = doc.modelspace()
            for _,coords in rings(sheet.polygon):
                model.add_lwpolyline([(x+offset,y) for x,y in coords[:-1]],
                                     close=True,dxfattribs={'layer':'SHEET_BOUNDARY'})
            entity_groups = {}; mark_number = 0
            if advice_tabs:
                stock_outline = affinity.translate(sheet.polygon, offset, 0)
                placed_indices = {}
                shapes = []
            for placement_index,placement in enumerate(result.placements):
                if (placement.sheet_id,placement.sheet_number) != key:
                    continue
                check_cancel(stop)
                part = project.part(placement.part_id)
                if advice_tabs:
                    placed_indices[placement_index] = len(shapes)
                    shapes.append(affinity.translate(placed(part, placement), offset, 0))
                transform = Matrix44.chain(Matrix44.scale(1, -1 if placement.mirrored else 1, 1),
                                           Matrix44.z_rotate(math.radians(placement.angle)),
                                           Matrix44.translate(placement.x+offset, placement.y, 0))
                if part.original_dxf:
                    source = ezdxf.read(StringIO(part.original_dxf))
                    boundaries = [LineString(coords) for _,coords in rings(part.polygon)]
                    entities = list(source.modelspace())
                    if not entities:
                        raise ValueError(part.code + ': saklanan DXF konturları boş.')
                    outlines = []
                    for entity in entities:
                        if entity.dxftype() not in ('LINE','ARC','CIRCLE','LWPOLYLINE','POLYLINE','SPLINE','ELLIPSE'):
                            raise ValueError('Saklanan DXF içinde kesim dışı nesne var.')
                        vertices,_,_ = flatten_entity(entity,max(part.curve_tolerance,.001),stop=stop)
                        points = [(v.x, v.y) for v in vertices]
                        curve = LineString(points)
                        outlines.append(curve)
                        tolerance = max(.002,2*part.curve_tolerance+2*part.join_tolerance)
                        matches = [i for i,r in enumerate(boundaries)
                                   if curve.difference(r.buffer(tolerance)).length < .002]
                        if len(matches) != 1:
                            raise ValueError(part.code + ': saklanan DXF ile doğrulanan kesim konturu eşleşmiyor veya birden çok kontura eşleşiyor; yeniden içe aktarın.')
                        entity = entity.copy(); entity.transform(transform)
                        entity_groups.setdefault((placement_index,matches[0]),[]).append(entity)
                    expected = part.polygon.boundary
                    actual = union_all(outlines); error = part.curve_tolerance+2*part.join_tolerance+1e-6
                    if not expected.difference(actual.buffer(error)).is_empty or not actual.difference(expected.buffer(error)).is_empty:
                        raise ValueError(part.code + ': saklanan DXF ile doğrulanan kontur eşleşmiyor; yeniden içe aktarın.')
                model.add_text(part.code, dxfattribs={'height': min(8, max(1, sheet.width/200)), 'layer': 'PART_LABELS'}).set_placement(
                    (placement.x+offset, placement.y))
                model.add_point((placement.x+offset, placement.y), dxfattribs={'layer': 'PART_REFERENCE'})
                mark = placement_mark(project,part,placement,cache=marks)
                if mark is not None:
                    mark_number += 1
                    for stroke in mark.strokes.geoms:
                        check_cancel(stop)
                        entity = model.add_lwpolyline([(x+offset,y) for x,y in stroke.coords],
                                                      dxfattribs={'layer': MARKING_LAYER})
                        entity.set_xdata('GOKWORKS_MARK',[(1071,index),(1071,mark_number),(1071,placement.instance)])
                    mark_rows.append((index,mark_number,part.code,placement.instance,mark.text,
                                      round(mark.strokes.length,3),MARKING_LAYER))
                if labels:
                    label = make_label(project, part, placement)
                    try:
                        strokes = label_strokes(project, part, placement, label.lines,
                                                mark.strokes if mark is not None else None)
                        status = 'Yazıldı' if strokes is not None else 'Parça içine sığmadı'
                    except ValueError as error:
                        strokes, status = None, str(error)
                    if strokes is not None:
                        for stroke in strokes.geoms:
                            check_cancel(stop)
                            model.add_lwpolyline([(x+offset, y) for x, y in stroke.coords],
                                                 dxfattribs={'layer': LABEL_LAYER})
                    label_rows.append((index, label.code, label.instance, label.material,
                                       label.thickness, label.project, status))
            if advice_tabs:
                obstacles = STRtree(shapes)
            for contour in contour_plan(project,result,key,stop=stop):
                check_cancel(stop)
                placement=result.placements[contour.placement_index]
                part=project.part(placement.part_id)
                layer='PART_INNER' if contour.inner else 'PART_OUTER'
                entities=entity_groups.get((contour.placement_index,contour.ring_index))
                if part.original_dxf:
                    if not entities:
                        raise ValueError(part.code + ': özgün DXF içinde bir kesim konturu eksik.')
                    for entity in entities:
                        entity.dxf.layer=layer
                        entity.set_xdata('GOKWORKS_NEST',[(1071,index),(1071,contour.sequence)])
                        model.add_entity(entity)
                else:
                    entity=model.add_lwpolyline([(x+offset,y) for x,y in contour.coordinates[:-1]],
                                               close=True,dxfattribs={'layer':layer})
                    entity.set_xdata('GOKWORKS_NEST',[(1071,index),(1071,contour.sequence)])
                cut_rows.append((index,contour.sequence,part.code,placement.instance,
                                 'İç kontur' if contour.inner else 'Dış kontur',layer))
                if advice_tabs:
                    ring = cut_advice.contour_ring(contour.coordinates, offset)
                    lead = cut_advice.lead_line(ring, contour.inner, entities, stock_outline, obstacles,
                                                placed_indices[contour.placement_index], max(.001, part.geometry_error))
                    if lead is None:
                        missing_leads += 1
                    else:
                        model.add_line(lead.coords[0], lead.coords[-1], dxfattribs={'layer': cut_advice.LEAD_LAYER})
                    if not contour.inner:
                        tabs = cut_advice.microjoints(ring, advice_tabs, lead)
                        missing_tabs += advice_tabs-len(tabs)
                        for tab in tabs:
                            model.add_lwpolyline(list(tab.coords), dxfattribs={'layer': cut_advice.TAB_LAYER})
        for index, doc in enumerate(documents.values(), 1):
            check_cancel(stop)
            filename = f'Levha-{index:03d}.dxf' if separate else 'Tum-levhalar.dxf'
            path = tmp/filename; doc.saveas(path)
            check = ezdxf.readfile(path)
            if check.audit().has_errors:
                raise ValueError('Dışa aktarılan DXF doğrulaması başarısız.')
            outputs.append(filename)
        _write_csv(tmp/'KESIM-SIRASI.csv',('Plaka','Kontur sırası','Parça','Örnek','Kontur türü','DXF katmanı'),cut_rows)
        if mark_rows:
            _write_csv(tmp/'MARKALAMA.csv',('Plaka','Sıra','Parça','Örnek','Metin','İz uzunluğu · mm','DXF katmanı'),mark_rows)
        if labels:
            _write_csv(tmp/'ETIKETLER.csv', ('Plaka', 'Parça', 'Örnek', 'Malzeme', 'Kalınlık', 'Proje', 'Durum'), label_rows)
        marking_notes = (
            'PART_MARKING tek çizgili markalama geometrisidir. CAM içinde bu katmanı markalama işlemine eşleyin.\n'
            'MARKALAMA.csv levha ve parça bazında izleri listeler. Markalamayı kesimden önce çalıştırın.\n'
            if mark_rows else '')
        if labels:
            marking_notes += ('ETIKET markalama katmanıdır. CAM içindeki markalama işlemine eşleyin.\n'
                              'ETIKETLER.csv yazılan ve yer bulunamadığı için atlanan etiketleri listeler.\n')
        if advice_tabs:
            marking_notes += (
                'GIRIS_ONERI ve MIKRO_BAGLANTI_ONERI katmanları grafik öneridir. CAM içinde kesim '
                'ayarlarına dönüştürün ve doğrulayın. Nominal konturlar eksiksiz yazıldı.\n'
                f'Giriş önerisi verilemeyen kontur: {missing_leads}. '
                f'Yerleştirilemeyen mikro bağlantı önerisi: {missing_tabs}.\n')
        (tmp/'KESIM-NOTLARI.txt').write_text(
            'GOKWORKS · NOMİNAL BİTMİŞ PARÇA KONTURLARI · birim mm\n'
            'PART_OUTER/PART_INNER kesim geometrisidir. SHEET_BOUNDARY, PART_LABELS ve PART_REFERENCE operatör bilgisidir.\n'
            + marking_notes +
            f'Kerf {project.options.kerf:g} mm: çizgiye CAM takım telafisi UYGULANMADI; tezgâhta ayarlayın.\n'
            'Çarpışma mesafesi max(parça aralığı, kerf) + eğri hata paylarıdır. Ortak kesim yoktur.\n'+
            ('Sparrow dış konturları kullanır; delik içine başka parça yerleştirilmez.\n' if result.engine=='Sparrow' else
             'Uygun delik içleri otomatik yerleşim alanı olarak değerlendirilir.\n')+
            'KESIM-SIRASI.csv önerilen kontur sırasıdır; DXF kesim nesneleri bu sırayla yazıldı.\n'
            'Önce delik içindeki küçük parçalar ve kendi iç konturları, sonra onları çevreleyen delik ve dış konturlar kesilir.\n'
            'Bu dosya CAM takım yolu değildir. CAM yazılımı nesneleri yeniden sıralayabilir; kontur sırasını CAM içinde uygulayın.\n'
            'Özgün DXF eğrileri korunur; özgün geometri yoksa aşağıdaki kiriş toleransları geçerlidir.\n'
            + '\n'.join(f'{p.code}: eğri {p.curve_tolerance:g} mm; uç hareketi {p.endpoint_error:g} mm; kaynak SHA256 {p.source_sha256}' for p in project.parts)
            + '\nMotor: '+result.engine+' '+result.engine_version+' · Matematiksel optimum garantisi yok.\n', encoding='utf-8')
        def publish():
            check_cancel(stop)
            os.rename(tmp,directory)

        filesystem_call(publish)
    return [directory/name for name in outputs]
