"""Proposals for editing a layout with the same stock and contour rules as nesting."""

from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from math import hypot

from shapely import affinity
from shapely.ops import nearest_points
from shapely.strtree import STRtree

from . import ENGINE_VERSION
from .geometry import placed, rotated
from .models import Placement, Result, uid
from .rotations import allowed_angles
from .validation import EPS, edge_clearance, inside_stock, parts_conflict


class DragProbe:
    """Prepare the current plate once and test a translated copy during a drag."""

    def __init__(self, project, result, key, copy):
        parts = {part.id:part for part in project.parts}
        rows = [row for row in result.placements if (row.sheet_id,row.sheet_number)==key]
        selected = next(row for row in rows if (row.part_id,row.instance)==copy)
        moving = parts[selected.part_id]
        self.shape = placed(moving,selected)
        self.sheet = project.sheet(key[0])
        self.outline = self.sheet.polygon if self.sheet.geometry is not None else None
        self.boundary = self.outline.boundary if self.outline is not None else None
        self.margin = edge_clearance(project.options,moving,self.sheet)
        minimum = max(project.options.gap,project.options.kerf)+moving.geometry_error
        neighbors = [(placed(parts[r.part_id],r),minimum+parts[r.part_id].geometry_error)
                     for r in rows if r is not selected]
        self.tree = STRtree([shape for shape,_ in neighbors])
        self.clearances = [gap for _,gap in neighbors]
        self.search = max(self.clearances,default=0.)+EPS

    def _error(self, shape):
        if not inside_stock(shape,self.sheet,self.margin,self.outline,self.boundary):
            return 'Sac sınırı veya kenar payı aşıldı.'
        for i in self.tree.query(shape,predicate='dwithin',distance=self.search):
            if parts_conflict(shape,self.tree.geometries[i],self.clearances[i]):
                return 'Parça çakışması veya yetersiz kesim aralığı.'
        return ''

    @staticmethod
    def _shift(shape, target, gap, limit):
        distance = shape.distance(target)
        if distance<=EPS or not EPS<abs(distance-gap)<=limit:
            return None
        point, edge = nearest_points(shape,target)
        scale = (distance-gap)/distance
        return (edge.x-point.x)*scale,(edge.y-point.y)*scale

    def _snaps(self, shape, limit):
        if self.outline is None:
            left,bottom,right,top = shape.bounds
            for dx,dy in ((self.margin-left,0),(self.sheet.width-self.margin-right,0),
                          (0,self.margin-bottom),(0,self.sheet.height-self.margin-top)):
                if EPS<hypot(dx,dy)<=limit:
                    yield dx,dy,'Sac kenarına yakalandı.'
        elif self.outline.covers(shape):
            shift = self._shift(shape,self.boundary,self.margin,limit)
            if shift:
                yield *shift,'Artık sac kenarına yakalandı.'
        for i in self.tree.query(shape,predicate='dwithin',distance=self.search+limit):
            shift = self._shift(shape,self.tree.geometries[i],self.clearances[i],limit)
            if shift:
                yield *shift,'Parça aralığına yakalandı.'

    def preview(self, dx, dy, snap_limit):
        shape = affinity.translate(self.shape,dx,dy)
        if snap_limit:
            for sx,sy,hint in sorted(self._snaps(shape,snap_limit),key=lambda snap:(hypot(*snap[:2]),snap)):
                if not self._error(affinity.translate(shape,sx,sy)):
                    return dx+sx,dy+sy,'',hint
        return dx,dy,self._error(shape),''


def plate_choices(project, result):
    """List occupied plates and at most one unused plate per stock entry."""
    occupied = defaultdict(set)
    if result is not None:
        for row in result.placements:
            occupied[row.sheet_id].add(row.sheet_number)
    for sheet in project.sheets:
        used = occupied[sheet.id]
        numbers = set(used)
        if len(used)<sheet.stock:
            numbers.add(next(number for number in range(1,len(used)+2) if number not in used))
        for number in sorted(numbers):
            yield sheet,number,number in used


def layout(project, rows):
    counts = Counter(row.part_id for row in rows)
    missing = [part.id for part in project.parts for _ in range(part.quantity-counts[part.id])]
    return Result(project.fingerprint(),list(rows),missing,'Elle yerleşim',ENGINE_VERSION,0.,0,
                  datetime.now(timezone.utc).isoformat(),production_id=uid())


def centered(part, row, x, y):
    left,bottom,right,top = rotated(part,row.angle,row.mirrored).bounds
    return replace(row,x=x-(left+right)/2,y=y-(bottom+top)/2)


def new_copy(project, result, part_id, key, x, y):
    part = project.part(part_id)
    used = {row.instance for row in result.placements if row.part_id==part_id} if result else set()
    instance = next((number for number in range(1,part.quantity+1) if number not in used),None)
    if instance is None:
        raise ValueError(f'{part.code}: bütün kopyalar zaten yerleşti.')
    sheet = project.sheet(key[0])
    angles = allowed_angles(part,project.options,sheet)
    mirrored = False
    if angles == [] and part.allow_mirror:
        angles = allowed_angles(part,project.options,sheet,mirrored=True)
        mirrored = True
    if angles==[]:
        raise ValueError(f'{part.code}: hadde yönüne uygun dönüş açısı yok.')
    angle = 0. if angles is None or 0. in angles else angles[0]%360
    return centered(part,Placement(part_id,instance,*key,0.,0.,angle,mirrored),x,y)


def rotated_copy(project, row):
    part = project.part(row.part_id)
    angles = allowed_angles(part,project.options,project.sheet(row.sheet_id),mirrored=row.mirrored)
    if angles is None:
        angle = (row.angle+90)%360
    else:
        choices = {(value-row.angle)%360 for value in angles}
        distances = [value for value in choices if 1e-6<value<360-1e-6]
        if not distances:
            raise ValueError('Bu parça için başka bir dönüş açısı tanımlı değil.')
        angle = (row.angle+min(distances))%360
    left,bottom,right,top = rotated(part,row.angle,row.mirrored).bounds
    return centered(part,replace(row,angle=angle),row.x+(left+right)/2,row.y+(bottom+top)/2)
