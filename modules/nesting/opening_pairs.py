"""Build exact host-and-insert pairs for an additional native search."""
from collections import Counter
from dataclasses import dataclass, replace
from math import cos, radians, sin

from shapely import affinity, union_all
from shapely.geometry import Polygon, mapping

from .geometry import polygons
from .models import uid
from .rotations import allowed_angles


@dataclass(frozen=True)
class OpeningPair:
    host_id: str
    insert_id: str
    dx: float
    dy: float


def build_pairs(options, parts, checkpoint):
    remaining = Counter({part.id:part.quantity for part in parts})
    geometry = {}
    openings = []
    for part in parts:
        checkpoint()
        shape = part.polygon
        geometry[part.id] = shape
        for polygon in polygons(shape):
            for ring in polygon.interiors:
                opening = Polygon(ring)
                openings.append((opening.area,part,opening))
    if not openings:
        return parts,{}

    paired = []
    templates = {}
    angles = {part.id:allowed_angles(part,options) for part in parts}
    sizes = {part.id:geometry[part.id].area for part in parts}
    candidates = sorted(parts,key=lambda part:sizes[part.id],reverse=True)
    gap = max(options.gap,options.kerf)
    for area,host,opening in sorted(openings,key=lambda entry:entry[0]):
        checkpoint()
        if not remaining[host.id]:
            continue
        center = opening.centroid
        for insert in candidates:
            checkpoint()
            if (not remaining[insert.id] or insert.id==host.id or sizes[insert.id]>=area
                    or angles[host.id]!=angles[insert.id] or host.allow_mirror or insert.allow_mirror
                    or host.grain_locked != insert.grain_locked or host.grain_angle != insert.grain_angle):
                continue
            shape = geometry[insert.id]
            left,bottom,right,top = shape.bounds
            dx,dy = center.x-(left+right)/2,center.y-(bottom+top)/2
            placed = affinity.translate(shape,dx,dy)
            clearance = gap+host.geometry_error+insert.geometry_error+1e-4
            if not opening.covers(placed) or placed.distance(opening.boundary)<clearance:
                continue
            quantity = min(remaining[host.id],remaining[insert.id])
            pair_id = uid()
            combined = union_all([geometry[host.id],placed])
            geometry_error = max(host.geometry_error,insert.geometry_error)
            paired.append(replace(host,id=pair_id,quantity=quantity,geometry=mapping(combined),
                                  curve_tolerance=geometry_error,endpoint_error=0.,original_dxf=None))
            templates[pair_id] = OpeningPair(host.id,insert.id,dx,dy)
            remaining[host.id] -= quantity
            remaining[insert.id] -= quantity
            break
    return [replace(part,quantity=remaining[part.id]) for part in parts if remaining[part.id]]+paired,templates


def expand_pairs(rows, templates, checkpoint):
    placements = []
    counts = Counter()
    for row in rows:
        checkpoint()
        template = templates.get(row.part_id)
        if template is None:
            pieces = [(row.part_id,row.x,row.y)]
        else:
            angle = radians(row.angle)
            c,s = cos(angle),sin(angle)
            x = row.x+template.dx*c-template.dy*s
            y = row.y+template.dx*s+template.dy*c
            pieces = [(template.host_id,row.x,row.y),(template.insert_id,x,y)]
        for part_id,x,y in pieces:
            counts[part_id] += 1
            placements.append(replace(row,part_id=part_id,instance=counts[part_id],x=x,y=y))
    return placements,counts
