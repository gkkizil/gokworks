"""Recover physical stock from an independently verified cutting layout."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from math import cos, pi

from shapely import union_all

from .core.toolpath_geometry import CHORD_ERROR
from .dxf_import import check_cancel
from .geometry import placed, polygons
from .models import Sheet, number
from .production import verified_programs
from .validation import validate_result


@dataclass(frozen=True)
class CutStock:
    key: str
    digest: str
    consumed: tuple[tuple[str, int], ...]
    remnants: tuple[Sheet, ...]
    cam_signature: str | None = None
    tab_count: int = 0


def cut_key(result):
    if result.production_id is not None:
        return result.production_id
    # Saved plans from before production IDs must also be repeatable. Exclude
    # accounting fields and keep one identity across a reprice or reopened file.
    poses = sorted((p.sheet_id,p.sheet_number,p.part_id,p.instance,p.x,p.y,p.angle) + ((True,) if p.mirrored else ())
                   for p in result.placements)
    return sha256(json.dumps((result.timestamp,poses),allow_nan=False).encode()).hexdigest()[:32]


def recover_stock(project, result, *, minimum_area, minimum_width, extra_clearance=0., stop=None, progress=None):
    """Return reusable connected material components and occupied sheet counts."""
    validate_result(project,result,stop=stop)
    minimum_area = number(minimum_area,'Asgari artık alanı')
    minimum_width = number(minimum_width,'Asgari kullanılabilir açıklık')
    extra_clearance = number(extra_clearance,'Ek kesim rezervi')
    key = cut_key(result)
    used = defaultdict(list)
    parts = {part.id:part for part in project.parts}
    for row in result.placements:
        check_cancel(stop)
        part = parts[row.part_id]
        cut = placed(part,row)
        # The downstream CAM can put the full kerf outside the finished part.
        allowance = project.options.kerf+part.geometry_error+extra_clearance
        if allowance:
            # Expand by the sagitta of a 16-segment quadrant so the polygonal
            # cutter offset covers the round swept area at convex corners.
            cut = cut.buffer(allowance/cos(pi/64),quad_segs=16)
        used[row.sheet_id,row.sheet_number].append(cut)

    programs = verified_programs(project,result,stop=stop,progress=progress)
    for plate in programs:
        removed = used[plate.stock_id,plate.stock_number]
        for cut in plate.toolpath.passes:
            for _,curve in cut.strokes:
                check_cancel(stop)
                # Cover the analytic arc and the chordal round caps on its swept kerf.
                allowance = plate.kerf/2+extra_clearance+(CHORD_ERROR if curve.arc else 0.)
                removed.append(curve.line.buffer(allowance/cos(pi/64),quad_segs=16))

    stock = []
    counts = Counter()
    sheets = {sheet.id:sheet for sheet in project.sheets}
    for (sheet_id,number_on_sheet),removed in sorted(used.items()):
        check_cancel(stop)
        source = sheets[sheet_id]
        counts[sheet_id] += 1
        material = source.polygon.difference(union_all(removed))
        pieces = sorted(polygons(material),key=lambda shape:(-shape.area,shape.bounds))
        for index,outline in enumerate(pieces,1):
            check_cancel(stop)
            if outline.area<minimum_area or (minimum_width and outline.buffer(-minimum_width/2).is_empty):
                continue
            identity = sha256(f'{key}/{sheet_id}/{number_on_sheet}/{index}'.encode()).hexdigest()[:32]
            title = f'Artık {key[:6]} · {source.name} / {number_on_sheet}-{index}'
            sheet = replace(source,id=identity,name=title,stock=1,
                            price_sheet=source.price_sheet*outline.area/source.area)
            stock.append(sheet.with_outline(outline,geometry_error=source.geometry_error))
    record = result.cam_record
    return CutStock(key,result.digest,tuple(sorted(counts.items())),tuple(stock),
                    record.signature if record else None,sum(p.toolpath.tab_count for p in programs))
