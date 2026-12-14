"""One physical objective for the Sparrow seed and GOKWORKS improvements."""
from collections import defaultdict

from shapely.geometry import box
from .core.orientation import orient_geometry


def plate_strip_area(sheet, rows, bounds):
    """Occupied edge strip estimate, retaining either horizontal or vertical remnants."""
    poses = [(p, bounds(p.part_id, p.angle, True) if p.mirrored else bounds(p.part_id, p.angle))
             for p in rows]
    right = max((p.x + limits[2] for p, limits in poses), default=0.)
    top = max((p.y + limits[3] for p, limits in poses), default=0.)
    if sheet.geometry is not None:
        outline = sheet.polygon
        return min(outline.intersection(box(0,0,right,sheet.height)).area,
                   outline.intersection(box(0,0,sheet.width,top)).area)
    return min(sheet.height*right,sheet.width*top)


def layout_score(project, result, bounds=None):
    if bounds is None:
        parts = {p.id:p for p in project.parts}
        source = {}; cache = {}
        def bounds(part_id, angle, mirrored=False):
            key = (part_id,angle,mirrored)
            if key not in cache:
                if part_id not in source:
                    source[part_id] = parts[part_id].polygon
                cache[key] = orient_geometry(source[part_id], angle, mirrored).bounds
            return cache[key]
    groups = defaultdict(list)
    for p in result.placements: groups[(p.sheet_id,p.sheet_number)].append(p)
    sheets = {s.id:s for s in project.sheets}
    return (len(result.unplaced),len(groups),
            sum(sheets[key[0]].area for key in groups),
            sum(plate_strip_area(sheets[key[0]],rows,bounds) for key,rows in groups.items()))


def priority_counts(part_ids, priorities):
    counts = [0] * 9
    for part_id in part_ids:
        priority = priorities.get(part_id, 0)
        if priority:
            counts[9 - priority] += 1
    return tuple(counts)


def layout_rank(project, result, bounds=None):
    priorities = {part.id: part.priority for part in project.parts if part.priority}
    missing = priority_counts(result.unplaced, priorities) if priorities else ()
    return (missing, *layout_score(project, result, bounds))
