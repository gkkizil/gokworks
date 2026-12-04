"""Proposals for editing a layout with the same stock and contour rules as nesting."""

from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timezone

from . import ENGINE_VERSION
from .geometry import rotated
from .models import Placement, Result, uid
from .rotations import allowed_angles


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
