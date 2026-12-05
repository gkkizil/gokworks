"""Export a separate DXF and ordered cutting/estimation tables from one CAM plan."""

from io import StringIO
from math import isfinite, pi, tan
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf

from .accounting import estimate_toolpath
from .core.postprocessor import PlateProgram
from .core.toolpath import plan_cutting
from .core.toolpath_geometry import EPS
from .dxf_export import _write_csv
from .dxf_import import check_cancel
from .geometry import rings
from .production import CamRecord, program_signature
from .sparrow_files import filesystem_call


LAYERS = {'CUT_INNER': 1, 'CUT_OUTER': 7, 'CUT_SHARED': 2, 'LEAD_IN': 3, 'LEAD_OUT': 4,
          'RAPID': 5, 'SHEET_BOUNDARY': 8}
MOTION_NAMES = {'lead_in': 'Giriş', 'lead_out': 'Çıkış', 'inner': 'İç kontur',
                'outer': 'Dış kontur', 'shared': 'Ortak kesim', 'rapid': 'Boş hareket'}


def _source_circles(project, stop):
    circles = {}
    for part in project.parts:
        check_cancel(stop)
        if not part.original_dxf:
            continue
        shapes = ezdxf.read(StringIO(part.original_dxf)).modelspace()
        for circle in shapes.query('CIRCLE'):
            center = circle.ocs().to_wcs(circle.dxf.center)
            radius = circle.dxf.radius
            if not all(isfinite(value) for value in (*center,radius)) or radius<=0:
                raise ValueError(f'{part.code} · Saklanan daire geometrisi geçersiz.')
            circles.setdefault(part.id,[]).append(((center.x,center.y),radius))
    return circles


def _entity(model, curve, layer, *, directed=False):
    attrs = {'layer':layer}
    if curve.arc:
        arc = curve.arc
        if abs(abs(arc.sweep)-2*pi)<=EPS:
            if directed:
                bulge = 1. if arc.sweep>0 else -1.
                return model.add_lwpolyline([(*curve.start,bulge),(*arc.point(.5),bulge)],
                                            format='xyb',close=True,dxfattribs=attrs)
            return model.add_circle(arc.center,arc.radius,dxfattribs=attrs)
        return model.add_lwpolyline([(*curve.start,tan(arc.sweep/4)),(*curve.end,0.)],
                                    format='xyb',dxfattribs=attrs)
    coords = list(curve.line.coords)
    if len(coords)==2:
        return model.add_line(*coords,dxfattribs=attrs)
    closed = coords[0]==coords[-1]
    return model.add_lwpolyline(coords[:-1] if closed else coords,close=closed,dxfattribs=attrs)


def _add_sheet(project, result, sheet, plate, stop):
    doc = ezdxf.new('R2018'); doc.units = ezdxf.units.MM
    doc.appids.new('GOKWORKS_CAM')
    for name,color in LAYERS.items():
        doc.layers.new(name,dxfattribs={'color':color,'plot':int(name not in ('RAPID','SHEET_BOUNDARY'))})
    model = doc.modelspace()
    for _,coords in rings(sheet.polygon):
        model.add_lwpolyline(coords[:-1],close=True,dxfattribs={'layer':'SHEET_BOUNDARY'})
    rows = []
    names_by_pass = {}
    for move in plate.motions():
        check_cancel(stop)
        if move.pass_number not in names_by_pass:
            copies = [result.placements[owner] for owner in move.owners]
            names_by_pass[move.pass_number] = ' / '.join(f'{project.part(p.part_id).code} #{p.instance}' for p in copies)
        layer = move.kind.upper()
        if move.kind in ('inner', 'outer', 'shared'):
            layer = 'CUT_'+layer
        curve = move.curve
        directed = len(plate.toolpath.passes[move.pass_number-1].strokes)>1
        entity = _entity(model,curve,layer,directed=directed)
        entity.set_xdata('GOKWORKS_CAM',[(1071,move.pass_number),(1071,move.step)])
        rows.append((plate.number,move.pass_number,move.step,MOTION_NAMES[move.kind],move.cutting,move.pierce,
                     names_by_pass[move.pass_number],*curve.start,*curve.end,curve.length,layer))
    return doc,rows


def plate_programs(project, result, settings, *, stop=None, progress=None):
    count = len({(p.sheet_id,p.sheet_number) for p in result.placements})
    if progress:
        progress(0,count,'Takım yolu için konturlar doğrulanıyor…')
    circles = _source_circles(project,stop)
    for index,(key,plan) in enumerate(plan_cutting(project,result,settings,circles=circles,stop=stop),1):
        sheet = project.sheet(key[0])
        yield PlateProgram(index,*key,sheet.material,sheet.thickness,project.options.kerf,plan)
        if progress:
            progress(index,count,f'{index}/{count} levhanın takım yolu doğrulandı')


def export_cam(project, result, directory, settings, *, stop=None, progress=None, with_record=False):
    directory = Path(directory)
    if directory.exists():
        raise FileExistsError('Takım yolu için henüz bulunmayan bir çıktı klasörü seçin.')
    directory.parent.mkdir(parents=True,exist_ok=True)
    moves, estimates, filenames, programs = [], [], [], []
    with TemporaryDirectory(prefix='.gokworks-cam-',dir=directory.parent) as temp:
        stage = Path(temp)
        for plate in plate_programs(project,result,settings,stop=stop,progress=progress):
            check_cancel(stop)
            sheet = project.sheet(plate.stock_id)
            plan = plate.toolpath
            doc,rows = _add_sheet(project,result,sheet,plate,stop)
            name = f'Takim-Yolu-{plate.number:03d}.dxf'
            doc.saveas(stage/name)
            if ezdxf.readfile(stage/name).audit().has_errors:
                raise ValueError('Dışa aktarılan takım yolu DXF doğrulamasını geçemedi.')
            filenames.append(name)
            moves.extend(rows)
            stats = estimate_toolpath(project,sheet,plan,settings.rapid_speed)
            estimates.append((plate.number,sheet.name,plate.stock_number,project.material(sheet.material).name,sheet.thickness,
                              plan.tab_count,plan.shared_mm,stats['cut_mm'],stats['rapid_mm'],stats['pierces'],
                              stats['cut_speed'],stats['rapid_speed'],stats['dwell'],stats['cut_seconds'],
                              stats['rapid_seconds'],stats['pierce_seconds'],stats['total_seconds'],
                              stats['cut_cost'],stats['pierce_cost'],stats['cut_cost']+stats['pierce_cost']))
            if with_record:
                programs.append(plate)
        record = CamRecord(settings,program_signature(programs,settings,stop)) if with_record else None
        _write_csv(stage/'KESIM-YOLU.csv',('Levha','Geçiş','Adım','Hareket','Kesim açık','Delme','Parçalar',
                                         'Başlangıç X mm','Başlangıç Y mm','Bitiş X mm','Bitiş Y mm','Uzunluk mm','DXF katmanı'),moves)
        _write_csv(stage/'KESIM-HESABI.csv',('Levha','Sac adı','Fiziksel stok no','Malzeme','Kalınlık mm','Mikro bağlantı',
                                            'Ortak yol mm','Kesim yolu mm','Boş hareket mm','Delme',
                                            'Kesim hızı m/dk','Boş hareket hızı m/dk','Delme başı sn','Kesim sn',
                                            'Boş hareket sn','Delme sn','Toplam sn','Kesim TL','Delme TL','Kesim + delme TL'),estimates)
        (stage/'KESIM-YOLU-NOTLARI.txt').write_text(
            'GOKWORKS · TELAFİLİ KESİCİ MERKEZ YOLU · birim mm\n'
            f'Kesim genişliği {project.options.kerf:g} mm; merkez yolu radyal {project.options.kerf/2:g} mm telafili.\n'
            'CAM aktarımında bu katmanlara ikinci kerf telafisi uygulamayın. Nominal parçalar için ayrı DXF menüsünü kullanın.\n'
            'CUT_INNER, CUT_OUTER ve CUT_SHARED kesim katmanlarıdır. LEAD_IN ve LEAD_OUT kesime dahildir.\n'
            'RAPID ve SHEET_BOUNDARY kesim dışı katmanlardır. KESIM-YOLU.csv sıra, yön ve her ateşlemenin başladığı noktayı içerir.\n'
            'Mikro bağlantılar kesim yolundaki açık aralıklardır. Bağlantıdan sonra yeniden ateşleme delme hesabına dahildir.\n'
            'Giriş ve çıkış, konturun ilk ve son kesim geçişine uygulanır. Ortak hat uygun olduğunda iki parça için bir kez yazılır.\n'
            f'Ortak hat için merkez yolu kayma sınırı taraf başına {settings.common_shift:g} mm.\n'
            'İlk boş hareket levha sıfırından ölçülür. Sıra iç kontur önceliği, yerel ısı mesafesi ve boş hareketi gözetir.\n'
            'Dairesel merkez yolları ve giriş/çıkış yayları analitiktir. Diğer eğriler içe aktarma toleransı içinde çokgen yol olarak yazılır.\n'
            'KESIM-HESABI.csv kesim hızını ve delme süresini malzeme/kalınlık tablosundan alır. Eksik süre bileşenleri boş bırakılır.\n'
            'Süreler sabit hız tahminidir. İvmelenme, kurulum, takım değişimi ve iş sonu dönüşü hesaba dahil değildir.\n',encoding='utf-8')
        def publish():
            check_cancel(stop)
            if directory.exists():
                raise FileExistsError('Takım yolu için henüz bulunmayan bir çıktı klasörü seçin.')
            os.rename(stage,directory)

        filesystem_call(publish)
    paths = [directory/name for name in filenames]
    return (paths,record) if with_record else paths
