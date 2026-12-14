"""Independent verification; no NFP caches or placement candidate code reused."""

from collections import Counter, defaultdict
import math
import re

from shapely import affinity
from shapely.strtree import STRtree

from modules.nesting.rotations import angle_allowed
from modules.nesting.core.orientation import orient_geometry

EPS = 1e-6


def edge_clearance(options, part, sheet):
    return options.margin+part.geometry_error+options.kerf/2+sheet.geometry_error


def inside_stock(geometry, sheet, margin, outline=None, boundary=None):
    if outline is not None:
        return outline.covers(geometry) and geometry.distance(boundary)+EPS>=margin
    left, bottom, right, top = geometry.bounds
    return (left>=margin-EPS and bottom>=margin-EPS
            and right<=sheet.width-margin+EPS and top<=sheet.height-margin+EPS)


def parts_conflict(geometry, other, required):
    return geometry.distance(other)+EPS<required or geometry.intersection(other).area>EPS


def validate_result(project, result, *, complete=True, stop=None):
    project.validate()
    if any(type(getattr(result,key)) is not bool for key in ('stopped','timed_out')):
        raise ValueError('Yerleşim durdurma ve süre bilgisi doğru/yanlış olmalı.')
    if result.production_id is not None and (not isinstance(result.production_id,str)
            or not re.fullmatch('[0-9a-f]{32}',result.production_id)):
        raise ValueError('Kesim fişi kimliği geçersiz.')
    if result.digest != project.fingerprint():
        raise ValueError('Ayarlar veya parçalar değişti. Yeniden otomatik yerleşim yapın.')
    if complete and result.unplaced:
        raise ValueError(f'{len(result.unplaced)} parça yerleşmedi. Sac stokunu/ölçüsünü ve yerleşim koşullarını kontrol edin.')
    from modules.nesting.dxf_import import check_cancel
    parts = {part.id:part for part in project.parts}
    sheets = {sheet.id:sheet for sheet in project.sheets}
    groups = defaultdict(list); counts = Counter(); instances = set(); stocks = defaultdict(set)
    contours = {}; orientations = {}
    remnants = {s.id:s.polygon for s in project.sheets if s.geometry is not None}
    stock_edges = {key:outline.boundary for key,outline in remnants.items()}
    for p in result.placements:
        check_cancel(stop)
        if p.part_id not in parts or p.sheet_id not in sheets:
            raise ValueError('Yerleşimde tanımsız parça veya sac kimliği.')
        part, sheet = parts[p.part_id], sheets[p.sheet_id]
        if type(p.sheet_number) is not int or p.sheet_number < 1:
            raise ValueError('Geçersiz levha numarası.')
        if not all(math.isfinite(v) for v in (p.x, p.y, p.angle)):
            raise ValueError('Sonlu olmayan yerleşim koordinatı.')
        if part.material != sheet.material or not math.isclose(part.thickness, sheet.thickness, abs_tol=1e-7):
            raise ValueError('Parça malzemesi veya kalınlığı sacla eşleşmiyor.')
        if type(p.mirrored) is not bool or (p.mirrored and not part.allow_mirror):
            raise ValueError(part.code + ': aynalama izni yok veya ayna kaydı geçersiz.')
        if not angle_allowed(part, project.options, p.angle, sheet, mirrored=p.mirrored):
            raise ValueError('İzin verilmeyen dönüş açısı / hadde yönü.')
        if type(p.instance) is not int or not 1 <= p.instance <= part.quantity or (part.id, p.instance) in instances:
            raise ValueError('Yinelenmiş veya geçersiz parça örneği.')
        instances.add((part.id, p.instance)); counts[part.id] += 1
        stocks[sheet.id].add(p.sheet_number)
        # Reuse nominal rotations within this independent validation only.
        # Each placement is still translated and checked at full precision.
        key = (part.id, p.angle, p.mirrored)
        if key not in orientations:
            if part.id not in contours:
                contours[part.id] = part.polygon
            orientations[key] = orient_geometry(contours[part.id], p.angle, p.mirrored)
        geometry = affinity.translate(orientations[key],p.x,p.y)
        margin = edge_clearance(project.options,part,sheet)
        if not inside_stock(geometry,sheet,margin,remnants.get(sheet.id),stock_edges.get(sheet.id)):
            detail = 'artık sac sınırı veya boşluğu için ' if sheet.id in remnants else 'sac '
            raise ValueError(part.code + ': ' + detail + 'kenar payı aşıldı.')
        collision = geometry
        groups[(sheet.id, p.sheet_number)].append((collision, part))
    for rows in groups.values():
        shapes = [g for g,_ in rows]; tree = STRtree(shapes)
        largest_error = max(part.geometry_error for _,part in rows)
        for i,(collision,part) in enumerate(rows):
            check_cancel(stop)
            search = max(project.options.gap,project.options.kerf)+part.geometry_error+largest_error+EPS
            for j in tree.query(collision,predicate='dwithin',distance=search):
                if j <= i: continue
                other,other_part = rows[j]
                required = max(project.options.gap,project.options.kerf)+part.geometry_error+other_part.geometry_error
                if parts_conflict(collision,other,required):
                    raise ValueError(part.code + ': parça çakışması veya yetersiz kesim aralığı.')
    for sheet_id, used in stocks.items():
        if len(used) > sheets[sheet_id].stock:
            raise ValueError('Sac stok adedi aşıldı.')
    expected = sum(p.quantity for p in project.parts)
    if any(counts[p.id] > p.quantity for p in project.parts) or len(result.placements)+len(result.unplaced) != expected:
        raise ValueError('İstenen adet ile yerleşen / yerleşmeyen adet toplamı tutarsız.')
    missing = Counter({p.id:p.quantity-counts[p.id] for p in project.parts if p.quantity != counts[p.id]})
    if Counter(result.unplaced) != missing:
        raise ValueError('Yerleşmeyen parça kimlikleri veya adetleri tutarsız.')
    return True
