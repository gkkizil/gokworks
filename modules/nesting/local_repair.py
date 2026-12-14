"""Propose small repairs on a material occupancy map and verify the real contours."""

from collections import Counter
from dataclasses import replace
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely import affinity, prepare

from .geometry import polygons, violates_clearance
from .models import Placement
from .rotations import search_angles
from .core.orientation import orient_geometry
from .validation import validate_result


class _PlacementSearch:
    def __init__(self, project, pitch, checkpoint):
        self.options = project.options
        self.checkpoint = checkpoint
        self.pitch = pitch
        self.parts = {p.id: p for p in project.parts}
        self.shapes = {}
        self.area = {}
        for part in project.parts:
            checkpoint()
            shape = part.polygon
            self.shapes[part.id] = shape
            self.area[part.id] = shape.area
        self.rotations = {}
        self.masks = {}
        self.poses = {}

    def _paint(self, image, shape, left, bottom):
        draw = ImageDraw.Draw(image)
        for polygon in polygons(shape):
            self.checkpoint()
            draw.polygon([((x-left)/self.pitch, (y-bottom)/self.pitch)
                          for x,y in polygon.exterior.coords], fill=1)
            for ring in polygon.interiors:
                draw.polygon([((x-left)/self.pitch, (y-bottom)/self.pitch)
                              for x,y in ring.coords], fill=0)

    def _rotated(self, key):
        if key not in self.rotations:
            part_id, angle, mirrored = key
            self.rotations[key] = orient_geometry(self.shapes[part_id], angle, mirrored)
        return self.rotations[key]

    def _occupancy(self, sheet, rows):
        pitch = self.pitch
        width, height = math.ceil(sheet.width/pitch)+1, math.ceil(sheet.height/pitch)+1
        grid = np.zeros((height,width),dtype=np.float32)
        fixed = []
        for row in rows:
            self.checkpoint()
            key = (row.part_id,row.angle,row.mirrored,row.x,row.y,sheet.id)
            if key not in self.poses:
                shape = affinity.translate(self._rotated(key[:3]),row.x,row.y)
                prepare(shape)
                left,bottom,right,top = shape.bounds
                x,y = max(0,math.floor(left/pitch)),max(0,math.floor(bottom/pitch))
                right,top = min(width,math.ceil(right/pitch)+1),min(height,math.ceil(top/pitch)+1)
                pixels = None
                if right>x and top>y:
                    image = Image.new('L',(right-x,top-y))
                    # Rasterize each part separately so holes cannot erase neighbors.
                    self._paint(image,shape,x*pitch,y*pitch)
                    pixels = np.asarray(image)
                self.poses[key] = shape,x,y,right,top,pixels
            shape,x,y,right,top,pixels = self.poses[key]
            fixed.append((row,shape,shape.bounds,self.parts[row.part_id].geometry_error))
            if pixels is not None:
                grid[y:top,x:right] += pixels
        # Keep coarse proposals clear of nominal spacing when the grid can
        # represent it. A bounded dilation only affects proposal ranking.
        gap = max(self.options.gap,self.options.kerf)
        radius = max(0,math.ceil(min(8.,gap/pitch))-1)
        if radius:
            occupied = Image.fromarray((grid>0).astype(np.uint8))
            grid = np.asarray(occupied.filter(ImageFilter.MaxFilter(2*radius+1)),dtype=np.float32)
        return grid,fixed

    def _blockers(self, moving, fixed, clearance, limit):
        x0,y0,x1,y1 = moving.bounds
        blockers = []
        for row,shape,(a,b,c,d),error in fixed:
            gap = clearance+error
            if x0>=c+gap or a>=x1+gap or y0>=d+gap or b>=y1+gap:
                continue
            if violates_clearance(shape,moving,gap):
                blockers.append(row)
                if len(blockers)>limit:
                    break
        return blockers

    def positions(self, part, instance, sheet, number, rows, *, eject=0):
        """Rank nearby translations by approximate overlap, then test exact blockers."""
        self.checkpoint()
        grid,fixed = self._occupancy(sheet,rows)
        height,width = grid.shape
        spectrum = np.fft.rfft2(grid)
        pitch = self.pitch
        edge = self.options.margin+self.options.kerf/2+sheet.geometry_error+part.geometry_error
        clearance = max(self.options.gap,self.options.kerf)+part.geometry_error
        seed_angles = Counter((row.angle,row.mirrored) for row in rows if row.part_id==part.id)
        variants = ((False, True) if part.allow_mirror else (False,))
        allowed = [(angle,mirror) for mirror in variants
                   for angle in search_angles(part,self.options,sheet,mirrored=mirror)[:12]]
        angles = list(dict.fromkeys([*(pose for pose,_ in seed_angles.most_common(8)),*allowed]))
        proposals = []
        low = math.ceil(edge/pitch)
        for angle,mirrored in angles[:(24 if eject or part.allow_mirror else 12)]:
            self.checkpoint()
            key = (part.id,angle,mirrored)
            shape = self._rotated(key)
            x0,y0,x1,y1 = shape.bounds
            span_x,span_y = x1-x0,y1-y0
            if span_x+2*edge>sheet.width or span_y+2*edge>sheet.height:
                continue
            w,h = math.ceil(span_x/pitch)+1,math.ceil(span_y/pitch)+1
            right = min(width-w,math.floor((sheet.width-edge-span_x)/pitch))
            top = min(height-h,math.floor((sheet.height-edge-span_y)/pitch))
            if right<low or top<low:
                continue
            if key not in self.masks:
                image = Image.new('L',(w,h))
                self._paint(image,shape,x0,y0)
                self.masks[key] = np.asarray(image,dtype=np.float32)
            mask = self.masks[key]
            # Only translations fully inside the plate are examined. This
            # discards the circular-convolution wraparound at the boundaries.
            correlation = np.fft.rfft2(mask[::-1,::-1],s=grid.shape,axes=(0,1))
            overlap = np.fft.irfft2(spectrum*correlation,s=grid.shape,axes=(0,1))
            costs = np.rint(overlap[h-1+low:h+top,w-1+low:w+right])
            for _ in range(8 if eject else 5):
                self.checkpoint()
                y,x = np.unravel_index(costs.argmin(),costs.shape)
                cost = costs[y,x]
                if not np.isfinite(cost) or (not eject and cost>6):
                    break
                costs[max(0,y-2):y+3,max(0,x-2):x+3] = np.inf
                px,py = (x+low)*pitch-x0,(y+low)*pitch-y0
                moving = affinity.translate(shape,px,py)
                blockers = self._blockers(moving,fixed,clearance,eject)
                if len(blockers)<=eject:
                    row = Placement(part.id,instance,sheet.id,number,px,py,angle,mirrored)
                    rank = (sum(self.area[old.part_id] for old in blockers),len(blockers),y,x)
                    if not blockers:
                        yield rank,row,blockers
                        if not eject:
                            return
                    else:
                        proposals.append((rank,row,blockers))
        yield from sorted(proposals,key=lambda proposal:proposal[0])


def _insert_with_ejection(search, grouped, stock, part, instance):
    candidates = [proposal for key,sheet in stock
                  for proposal in search.positions(part,instance,sheet,key[1],grouped[key],eject=3)]
    tried = set()
    for _,row,blockers in sorted(candidates,key=lambda candidate:candidate[0]):
        search.checkpoint()
        removed = frozenset((old.part_id,old.instance) for old in blockers)
        key = (row.sheet_id,row.sheet_number)
        if (key,removed) in tried:
            continue
        if len(tried)>=10:
            break
        tried.add((key,removed))
        draft = {plate:[old for old in rows if (old.part_id,old.instance) not in removed]
                 for plate,rows in grouped.items()}
        draft[key].append(row)
        for old in sorted(blockers,key=lambda item:search.area[item.part_id],reverse=True):
            moving = search.parts[old.part_id]
            for plate,sheet in stock:
                if abs(sheet.thickness-moving.thickness)>1e-7:
                    continue
                fit = next(search.positions(moving,old.instance,sheet,plate[1],draft[plate]),None)
                if fit is not None:
                    draft[plate].append(fit[1])
                    break
            else:
                break
        else:
            return [p for rows in draft.values() for p in rows]
    return None


def repair_unplaced(project, incumbent, checkpoint, stop=None):
    """Yield independently verified gains without changing the input placements."""
    sheets = {sheet.id: sheet for sheet in project.sheets}
    active = [sheets[key] for key in {p.sheet_id for p in incumbent.placements}
              if sheets[key].geometry is None]
    if not active:
        return
    pitch = max(max(sheet.width,sheet.height) for sheet in active)/250
    if not pitch:
        return
    search = _PlacementSearch(project,pitch,checkpoint)
    while incumbent.unplaced:
        checkpoint()
        grouped = {}
        for row in incumbent.placements:
            grouped.setdefault((row.sheet_id,row.sheet_number),[]).append(row)
        pending_counts = Counter(incumbent.unplaced)
        families = sorted(pending_counts,key=lambda key:(search.area[key],-pending_counts[key]))
        for part_id in families:
            part = search.parts[part_id]
            compatible = [(key,sheets[key[0]]) for key in grouped
                          if sheets[key[0]].geometry is None and sheets[key[0]].material==part.material
                          and abs(sheets[key[0]].thickness-part.thickness)<=1e-7]
            if not compatible:
                continue
            used = {row.instance for row in incumbent.placements if row.part_id==part_id}
            instance = next(i for i in range(1,part.quantity+1) if i not in used)
            placements = _insert_with_ejection(search,grouped,compatible,part,instance)
            if placements is None:
                continue
            pending = incumbent.unplaced.copy()
            pending.remove(part_id)
            incumbent = replace(incumbent,placements=placements,unplaced=pending)
            validate_result(project,incumbent,complete=False,stop=stop)
            yield incumbent
            break
        else:
            return
