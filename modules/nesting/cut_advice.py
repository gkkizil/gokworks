"""DXF suggestions for leads and microjoints, with the cut entities kept intact.

CAM practices: https://www.hypertherm.com/solutions/technology/cam-software/laser-nesting-software/
https://www.sigmanest.com/en/supported-machine-types/laser
The dimensions below describe graphical suggestions, not machine parameters.
"""

from math import dist

from shapely.geometry import LineString, Polygon
from shapely.ops import substring


LEAD_LAYER = 'GIRIS_ONERI'
TAB_LAYER = 'MIKRO_BAGLANTI_ONERI'
LAYERS = (LEAD_LAYER, TAB_LAYER)
MAX_TABS = 24
DEFAULT_TABS = 3
TAB_WIDTH = 1.0
LEAD_LENGTHS = (3., 1.5, .75)


def _straight_spans(coordinates, entities):
    if entities is None:
        yield from zip(coordinates, coordinates[1:])
        return
    for entity in entities:
        segments = entity.virtual_entities() if entity.dxftype() in ('LWPOLYLINE', 'POLYLINE') else (entity,)
        for segment in segments:
            if segment.dxftype() == 'LINE':
                yield tuple(segment.dxf.start)[:2], tuple(segment.dxf.end)[:2]


def lead_line(ring, inner, entities, stock, obstacles, own_index, clearance):
    """Suggest one line whose approach is entirely on the waste side of a straight span."""
    spans = sorted(_straight_spans(tuple(ring.exterior.coords), entities),
                   key=lambda span: dist(*span), reverse=True)
    for start, end in spans:
        length = dist(start, end)
        if length < 3:
            break
        nx, ny = (start[1]-end[1])/length, (end[0]-start[0])/length
        for fraction in (.5, .25, .75):
            if min(fraction, 1-fraction)*length < 1:
                continue
            x, y = (start[i]+fraction*(end[i]-start[i]) for i in range(2))
            for sign in (1, -1):
                step_x, step_y = sign*nx, sign*ny
                for size in LEAD_LENGTHS:
                    if size <= 2*clearance:
                        continue
                    origin = (x+size*step_x, y+size*step_y)
                    near = (x+clearance*step_x, y+clearance*step_y)
                    approach = LineString((origin, near))
                    if not (ring.contains(approach) if inner else ring.disjoint(approach)):
                        continue
                    lead = LineString((origin, (x, y)))
                    if stock.covers(lead) and all(i == own_index for i in obstacles.query(lead, predicate='intersects')):
                        return lead
    return None


def microjoints(ring, count, lead):
    """Return non-overlapping, near-straight suggestions distributed around an outer ring."""
    outline = LineString(ring.exterior.coords)
    spacing = outline.length/count
    if spacing < 2*TAB_WIDTH:
        return []
    proposals = []
    for slot in range(count):
        for fraction in (.5, .25, .75):
            center = (slot+fraction)*spacing
            tab = substring(outline, center-TAB_WIDTH/2, center+TAB_WIDTH/2)
            if dist(tab.coords[0], tab.coords[-1]) < .98*TAB_WIDTH:
                continue  # The proposed gap would run through a corner.
            if lead is None or lead.distance(tab) >= TAB_WIDTH:
                proposals.append(tab)
                break
    return proposals


def contour_ring(coordinates, offset):
    return Polygon([(x+offset, y) for x, y in coordinates])
