"""Transactional finite-stock repairs around a verified Sparrow layout.

Sparrow optimizes an infinite strip. These repairs optimize physical plates:
complete a constrained order, evacuate plates, and find smaller stock.
Only complete drafts are committed; the caller owns geometry and time limits.
"""
from collections import Counter, deque
from dataclasses import replace
import time

from .layout_score import plate_strip_area
from .models import Placement
from .rotations import angle_allowed


def refine_stock(project, plates, place, bounds, checkpoint, commit, *, pending=None):
    """Repair plates using a placement callback that polls the supplied guard."""
    parts = {p.id:p for p in project.parts}
    metrics = {}
    beam_width, max_rows, allowance = {'Hızlı': (4, 24, .12), 'Dengeli': (8, 48, .4),
                                     'Yüksek': (16, 64, .9)}[project.options.quality]

    def metric(row):
        if row.part_id not in metrics:
            shape = parts[row.part_id].polygon
            from .geometry import footprint
            x0,y0,x1,y1 = shape.bounds
            metrics[row.part_id] = (footprint(shape).area,shape.area,max(x1-x0,y1-y0))
        return metrics[row.part_id]

    def area(plate): return plate[0].area
    def capacity(plate):
        # A relaxed usable area: geometry error/pair gaps can only reduce it.
        edge = project.options.margin+project.options.kerf/2
        return min(area(plate),max(0.,plate[0].width-2*edge+2e-6)*max(0.,plate[0].height-2*edge+2e-6))
    def net(rows): return sum(metric(p)[1] for p in rows)
    def compatible(row, sheet):
        p = parts[row.part_id]
        return p.material==sheet.material and abs(p.thickness-sheet.thickness)<=1e-7

    def row_bounds(row):
        return bounds(row.part_id, row.angle, True) if row.mirrored else bounds(row.part_id, row.angle)

    def direction_fits(row, sheet):
        return angle_allowed(parts[row.part_id], project.options, row.angle, sheet, mirrored=row.mirrored)

    def normalize(draft):
        counts = Counter(); normalized = []
        for sheet,_,rows in draft:
            if not rows: continue
            counts[sheet.id] += 1; number = counts[sheet.id]
            normalized.append((sheet,number,[replace(p,sheet_id=sheet.id,sheet_number=number) for p in rows]))
        return normalized

    def accept(draft):
        nonlocal plates
        # No original placement/list is mutated, including during renumbering.
        plates = normalize(draft)
        commit(plates)

    def rigid_options(rows, guard):
        """Quarter turns preserve every clearance between the existing poses."""
        original = []
        for row in rows:
            guard()
            x0,y0,x1,y1 = row_bounds(row)
            pad = parts[row.part_id].geometry_error
            original.append((row,row.x+x0-pad,row.y+y0-pad,row.x+x1+pad,row.y+y1+pad))
        left = min(p[1] for p in original)
        bottom = min(p[2] for p in original)
        right = max(p[3] for p in original)
        top = max(p[4] for p in original)
        yield left,bottom,right,top,rows
        for turn in (90,270):
            rotated = []
            for row in rows:
                guard()
                angle = (row.angle+turn)%360
                x,y = (-row.y,row.x) if turn==90 else (row.y,-row.x)
                rotated.append(replace(row,x=x,y=y,angle=angle))
            else:
                if turn==90:
                    yield -top,left,-bottom,right,rotated
                else:
                    yield bottom,-right,top,-left,rotated

    def rigid_placement(options, sheet):
        if sheet.geometry is not None:
            return None
        edge = project.options.margin+project.options.kerf/2+sheet.geometry_error
        for left,bottom,right,top,rows in options:
            if (right-left+2*edge <= sheet.width+1e-7 and top-bottom+2*edge <= sheet.height+1e-7
                    and all(direction_fits(row, sheet) for row in rows)):
                dx,dy = edge-left,edge-bottom
                return [replace(row,x=row.x+dx,y=row.y+dy) for row in rows]
        return None

    def match_stock(group, sheets, deadline):
        """Assign intact plate layouts to the smallest compatible stock slots."""
        used = Counter(sheet.id for sheet,_,_ in group)
        original_area = sum(map(area,group))
        largest = max(map(area,group))
        if not any(sheet.geometry is None and used[sheet.id]<sheet.stock and sheet.area<largest
                   for sheet in sheets):
            return None
        assigned = {}
        options = {}
        poses = {}

        class YieldMatching(Exception):
            pass

        def guard():
            checkpoint()
            if time.monotonic()>=deadline:
                raise YieldMatching()

        def fitting_rows(sheet,index):
            source,_,rows = group[index]
            if sheet.id==source.id:
                return rows
            key = (sheet.id,index)
            if key not in poses:
                poses[key] = None
                if sheet.geometry is None and all(compatible(row,sheet) for row in rows):
                    if index not in options:
                        options[index] = tuple(rigid_options(rows,guard))
                    poses[key] = rigid_placement(options[index],sheet)
            return poses[key]

        def assign_next_slot(sheet):
            # An augmenting path can free a stock size that the next layout
            # needs. Every slot of a given stock type has the same neighbours.
            parents = {sheet.id:None}
            queue = deque([sheet])
            while queue:
                target = queue.popleft()
                for index in range(len(group)):
                    guard()
                    current = assigned.get(index)
                    if (current is not None and current.id in parents) or not fitting_rows(target,index):
                        continue
                    if current is None:
                        assigned[index] = target
                        while parents[target.id] is not None:
                            target,index = parents[target.id]
                            assigned[index] = target
                        return True
                    parents[current.id] = (target,index)
                    queue.append(current)
            return False

        try:
            for sheet in sheets:
                for _ in range(min(sheet.stock,len(group)-len(assigned))):
                    if not assign_next_slot(sheet):
                        break
                if len(assigned)==len(group):
                    if sum(s.area for s in assigned.values()) < original_area-1e-6:
                        return [(assigned[i],1,fitting_rows(assigned[i],i)) for i in range(len(group))]
                    return None
        except YieldMatching:
            return None
        return None

    def insert(rows, targets, precise, guard=checkpoint):
        draft = [(s,n,list(previous)) for s,n,previous in targets]
        for old in rows:
            guard()
            # More free material area is only a search order, never a fit test.
            choices = sorted(range(len(draft)),key=lambda i:area(draft[i])-net(draft[i][2]),reverse=True)
            for i in choices:
                sheet,number,previous = draft[i]
                if not compatible(old,sheet): continue
                point = place(parts[old.part_id],sheet,previous,precise,guard)
                guard()
                if point is not None:
                    x,y,angle,*orientation = point
                    previous.append(replace(old,sheet_id=sheet.id,sheet_number=number,x=x,y=y,angle=angle,
                                            mirrored=bool(orientation and orientation[0])))
                    break
            else:
                return None
        return draft

    def trim_stock(index, sheet, options, deadline):
        """Reserve a smaller sheet while relocating only the contour that overhangs it."""
        peers = [i for i,(s,_,_) in enumerate(plates) if i!=index and s.material==sheet.material]
        if not peers or time.monotonic()>=deadline:
            return None

        class YieldTrim(Exception):
            pass

        def guard():
            checkpoint()
            if time.monotonic()>=deadline:
                raise YieldTrim()

        edge = project.options.margin+project.options.kerf/2
        try:
            for left,bottom,right,top,rows in options:
                extents = []
                for row in rows:
                    guard()
                    x0,y0,x1,y1 = row_bounds(row)
                    pad = parts[row.part_id].geometry_error
                    extents.append((row,row.x+x0-pad,row.y+y0-pad,row.x+x1+pad,row.y+y1+pad))
                xs = [edge-left]
                ys = [edge-bottom]
                if right-left+2*edge > sheet.width:
                    xs.append(sheet.width-edge-right)
                if top-bottom+2*edge > sheet.height:
                    ys.append(sheet.height-edge-top)
                choices = []
                for dx in xs:
                    for dy in ys:
                        keep, move = [], []
                        for row,x0,y0,x1,y1 in extents:
                            guard()
                            if (x0+dx>=edge-1e-7 and y0+dy>=edge-1e-7
                                    and x1+dx<=sheet.width-edge+1e-7 and y1+dy<=sheet.height-edge+1e-7
                                    and direction_fits(row, sheet)):
                                keep.append(replace(row,x=row.x+dx,y=row.y+dy))
                            else:
                                move.append(row)
                        if keep and 1<=len(move)<=12:
                            choices.append((keep,move))
                for keep,move in sorted(choices,key=lambda option:len(option[1])):
                    guard()
                    indices = [index,*[i for i in peers if any(compatible(row,plates[i][0]) for row in move)]]
                    targets = [(sheet,1,keep),*[plates[i] for i in indices[1:]]]
                    relocated = insert(sorted(move,key=metric,reverse=True),targets,False,guard)
                    if relocated is not None:
                        replacements = dict(zip(indices,relocated))
                        return [replacements.get(i,plate) for i,plate in enumerate(plates)]
        except YieldTrim:
            return None
        return None

    def exchange(rows, targets):
        """Move a few small blockers out, insert the tail, then reinsert all.

        Keep the other placements fixed. This explores a different basin from a
        greedy full rebuild, without removing any instance from the final job.
        """
        if len(rows)>12: return None
        deadline = time.monotonic()+{'Hızlı':.03,'Dengeli':.1,'Yüksek':.25}[project.options.quality]
        limit = {'Hızlı':2,'Dengeli':6,'Yüksek':10}[project.options.quality]
        class YieldExchange(Exception):
            pass
        def guard():
            checkpoint()  # Never swallow the caller's cancellation/deadline.
            if time.monotonic()>=deadline: raise YieldExchange()
        tried = 0
        try:
            for index,(_,_,previous) in enumerate(targets):
                guard()
                if not previous or len(previous)>128: continue
                movable = sorted(previous,key=metric)[:max(4,limit-2)]
                groups = [tuple(movable[:n]) for n in (2,3,4) if len(movable)>=n]
                # Reserve attempts for pairs/groups as well as single blockers.
                batches = [(p,) for p in movable[:max(1,limit-min(3,len(groups)))]]
                batches = (batches+groups[:max(0,limit-1)])[:limit]
                for displaced in batches:
                    guard()
                    if tried>=limit: return None
                    tried += 1
                    identities = {(p.part_id,p.instance) for p in displaced}
                    cleared = [(s,n,[p for p in old if (p.part_id,p.instance) not in identities]
                                if i==index else list(old)) for i,(s,n,old) in enumerate(targets)]
                    draft = insert(rows,cleared,False,guard)
                    if draft is not None:
                        draft = insert(displaced,draft,False,guard)
                        if draft is not None: return draft
        except YieldExchange:
            return None
        return None

    def beam_rebuild(order, empty, deadline, width):
        """Keep alternative physical plate assignments until all copies fit.

        Inspired by PackingSolver's bounded irregular tree search. Each child
        uses our existing contour placement and this repair never opens stock.
        """
        class YieldBeam(Exception):
            pass

        def guard():
            checkpoint()
            if time.monotonic() >= deadline:
                raise YieldBeam()

        def poses(rows):
            return tuple(sorted((p.part_id, p.angle, p.mirrored, p.x, p.y) for p in rows))

        def rank(plates):
            occupied = [p for p in plates if p[2]]
            return (len(occupied),
                    sum(plate_strip_area(sheet, rows, bounds) for sheet, _, rows in occupied),
                    -sum((capacity(p) - net(p[2]))**2 for p in plates))

        frontier = [tuple((s, n, ()) for s, n, _ in empty)]
        tested = {}
        try:
            for old in order:
                children = {}
                for state in frontier:
                    equivalent_targets = set()
                    for index, (sheet, number, previous) in enumerate(state):
                        guard()
                        if not compatible(old, sheet) or net(previous) + metric(old)[1] > capacity(state[index]) + 1e-6:
                            continue
                        key = (sheet.id, poses(previous))
                        if key in equivalent_targets:
                            continue
                        equivalent_targets.add(key)
                        query = (old.part_id, key)
                        if query not in tested:
                            tested[query] = place(parts[old.part_id],sheet,previous,False,guard)
                        guard()
                        point = tested[query]
                        if point is None:
                            continue
                        x, y, angle, *orientation = point
                        placed = replace(old, sheet_id=sheet.id, sheet_number=number, x=x, y=y, angle=angle,
                                         mirrored=bool(orientation and orientation[0]))
                        child = state[:index] + ((sheet, number, (*previous, placed)),) + state[index+1:]
                        signature = tuple(sorted((s.id, poses(rows)) for s, _, rows in child))
                        children.setdefault(signature, child)
                if not children:
                    return None
                frontier = sorted(children.values(), key=rank)[:width]
        except YieldBeam:
            return None
        return list(frontier[0])

    def rebuild(rows, targets, *, precise=True):
        orders = [sorted(rows,key=lambda p:(metric(p)[0],metric(p)[1]),reverse=True),
                  sorted(rows,key=lambda p:(metric(p)[2],metric(p)[0]),reverse=True)]
        unique = []; seen = set()
        for order in orders:
            key = tuple((p.part_id,p.instance) for p in order)
            if key not in seen: unique.append(order); seen.add(key)
        empty = [(s,n,[]) for s,n,_ in targets]
        for order in unique:
            checkpoint()
            draft = insert(order,empty,False)
            if draft is not None: return draft
        if 2 <= len(targets) <= 12 and len(rows) <= max_rows:
            deadline = time.monotonic() + allowance
            for order in unique:
                draft = beam_rebuild(order, empty, deadline, beam_width)
                if draft is not None: return draft
        if precise:
            for order in unique:
                checkpoint()
                draft = insert(order,empty,True)
                if draft is not None: return draft
        return None

    if pending is not None:
        # Group unplaced copies by their stock requirements. Their coordinates
        # are supplied by rebuild before any draft can be published.
        groups = {}
        for part, instance in pending:
            checkpoint()
            groups.setdefault((part.material,part.thickness), []).append(
                Placement(part.id,instance,'',0,0.,0.,0.))
        for missing in groups.values():
            checkpoint()
            used = Counter(s.id for s,_,_ in plates)
            if any(compatible(missing[0],s) and used[s.id]<s.stock for s in project.sheets):
                continue
            indices = [i for i,(s,_,_) in enumerate(plates) if compatible(missing[0],s)]
            if not 2 <= len(indices) <= 12:
                continue
            targets = [plates[i] for i in indices]
            pool = missing + [p for _,_,rows in targets for p in rows]
            if len(pool)>max_rows or net(pool)>sum(capacity(p) for p in targets)+len(pool)*1e-6:
                continue
            draft = rebuild(pool,targets,precise=False)
            if draft is not None:
                replacements = dict(zip(indices,draft))
                filled = {(p.part_id,p.instance) for p in missing}
                pending[:] = [(p,n) for p,n in pending if (p.id,n) not in filled]
                accept([replacements.get(i,p) for i,p in enumerate(plates)])
        return plates,Counter(p[0].id for p in plates)

    failed = set()
    while len(plates)>1:
        changed = False
        order = sorted(range(len(plates)),key=lambda i:(net(plates[i][2])/area(plates[i]),len(plates[i][2])))
        for source_index in order:
            checkpoint()
            if source_index in failed: continue
            source = plates[source_index]
            indices = [i for i,p in enumerate(plates) if i!=source_index
                       and any(compatible(row,p[0]) for row in source[2])]
            targets = [plates[i] for i in indices]
            pool = source[2]+[p for _,_,rows in targets for p in rows]
            # An admissible area rejection; holes remain subtracted, not filled.
            if not targets or net(pool)>sum(area(p) for p in targets)+1e-6:
                failed.add(source_index); continue
            rooms = [capacity(p) for p in targets]
            half_largest = max(rooms)/2+1e-6
            if (net(pool)>sum(rooms)+len(pool)*1e-6
                    or sum(metric(p)[1]>half_largest for p in pool)>len(targets)):
                failed.add(source_index); continue
            moving = sorted(source[2],key=metric,reverse=True)
            draft = insert(moving,targets,False)
            if draft is None: draft = exchange(moving,targets)
            if draft is None: draft = rebuild(pool,targets)
            if draft is None:
                failed.add(source_index); continue
            replacements = dict(zip(indices,draft))
            accept([replacements.get(i,p) for i,p in enumerate(plates) if i!=source_index])
            failed.clear(); changed = True
            break
        if not changed: break

    groups = {}
    for index,(sheet,_,_) in enumerate(plates):
        groups.setdefault(sheet.material,[]).append(index)
    matching_deadline = time.monotonic()+allowance
    for material,indices in groups.items():
        if len(indices)<2:
            continue
        checkpoint()
        available = sorted((s for s in project.sheets if s.stock and s.material==material),key=lambda s:s.area)
        matched = match_stock([plates[i] for i in indices],available,matching_deadline)
        if matched is not None:
            replacements = dict(zip(indices,matched))
            accept([replacements.get(i,plate) for i,plate in enumerate(plates)])

    trimming_deadline = time.monotonic()+allowance
    for index in range(len(plates)):
        checkpoint(); source = plates[index]
        used = Counter(p[0].id for p in plates)
        choices = sorted((s for s in project.sheets if used[s.id]<s.stock
                          and s.area<area(source)-1e-6
                          and net(source[2])<=s.area+1e-6
                          and all(compatible(p,s) for p in source[2])),key=lambda s:s.area)
        alternatives = None
        for sheet in choices:
            checkpoint()
            if sheet.geometry is None and alternatives is None:
                alternatives = tuple(rigid_options(source[2],checkpoint))
            shifted = rigid_placement(alternatives or (),sheet)
            if shifted is None and sheet.geometry is None:
                trimmed = trim_stock(index,sheet,alternatives or (),trimming_deadline)
                if trimmed is not None:
                    accept(trimmed)
                    break
            draft = [(sheet,1,shifted)] if shifted else rebuild(source[2],[(sheet,1,[])])
            if draft is not None:
                accept(plates[:index]+draft+plates[index+1:])
                break
    return plates,Counter(p[0].id for p in plates)
