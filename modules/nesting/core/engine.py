"""True-contour NFP search: Minkowski obstacles + feasible translations + multistart.

Own Python implementation. No JavaScript/Node, C++ ABI or external executable.
It returns the best verified heuristic solution; mathematical optimality is not asserted.
"""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import random
import time

from numpy import asarray, flatnonzero
from shapely import affinity, prepare, set_precision, union_all
from shapely.geometry import box, Point, Polygon

from modules.nesting import ENGINE, ENGINE_VERSION
from modules.nesting.geometry import footprint, minkowski, convex_parts, polygons
from modules.nesting.geometry import violates_clearance as _violates_clearance
from modules.nesting.models import Placement, Result
from modules.nesting.validation import validate_result
from modules.nesting.search_budget import for_project, meaningful_improvement, uniform_stock_floor
from modules.nesting.layout_score import layout_rank, plate_strip_area
from modules.nesting.rotations import search_angles
from modules.nesting.core import annealing
from modules.nesting.core.orientation import orient_geometry
from modules.nesting.stock_refinement import refine_stock

NFP_GRID = 1e-9      # mm; see nfp(): removes round-off micro-edges before the mitre offset


def _vertices(g):
    if g.is_empty:
        return []
    if hasattr(g, 'exterior'):
        return list(g.exterior.coords) + [xy for ring in g.interiors for xy in ring.coords]
    if g.geom_type in ('LineString', 'LinearRing', 'Point'):
        return list(g.coords)
    return [v for piece in g.geoms for v in _vertices(piece)]


def _baseline_angles(angles, limit=16):
    """Use a small spread of allowed angles first; never invent a rotation."""
    if len(angles) <= limit:
        return angles
    chosen = {min(angles,key=lambda a:abs((a-360*i/limit+180)%360-180)) for i in range(limit)}
    return [a for a in angles if a in chosen]


def _bounds_separate(a, b, distance):
    # A separating axis with enough clearance proves this pair cannot collide.
    return a[0] >= b[2]+distance or b[0] >= a[2]+distance or a[1] >= b[3]+distance or b[1] >= a[3]+distance


def _rectangular_gap_origins(moving, domain, fixed, guard):
    """Yield contact origins of free rectangles in translation space."""
    x0,y0,x1,y1 = moving
    left,bottom,right,top = domain
    obstacles = sorted(
        (b-y1-gap,d-y0+gap,a-x1-gap,c-x0+gap)
        for _,_,gap,(a,b,c,d),_ in fixed
    )
    # The horizontal and vertical contacts can come from different parts.
    # Sweep the vertical sides of all blocking envelopes, treating contact as
    # allowed. These points still go through the exact contour checks.
    xs = {left,right}
    xs.update(x for _,_,lo,hi in obstacles for x in (lo,hi) if left<=x<=right)
    for x in xs:
        guard()
        free_start = bottom
        for low,high,lo,hi in obstacles:
            if low > top:
                break
            if x<=lo or x>=hi or high<=free_start:
                continue
            if low>=free_start:
                yield x,free_start
                yield x,low
            free_start = high
            if free_start>top:
                break
        if free_start<=top:
            yield x,free_start
            yield x,top


class SearchEnded(Exception):
    pass


class RefinementYield(Exception):
    """An expensive refinement yields so the rest of the plan can proceed."""


class IncumbentUpdated(Exception):
    """Restart refinement with a better verified layout."""


def nest(project, *, stop=None, progress=None, initial=None, budget=None, native_update=None, on_best=None):
    project.validate()
    started = time.monotonic(); budget = budget if budget is not None else for_project(project,started)
    o = project.options; rng = random.Random(o.seed)
    cache = {}; rotated_cache = {}; convex_cache = {}; fixed_cache = {}; deferred = set(); best = None; iterations = 0
    remnants = {s.id:s.polygon for s in project.sheets if s.geometry is not None}
    stock_edges = {key:outline.boundary for key,outline in remnants.items()}
    stock_voids = {key:outline.envelope.difference(outline) for key,outline in remnants.items()}
    stock_vertices = {}; stock_obstacles = {}
    parts = {p.id:p for p in project.parts}
    source_shapes = {p.id:p.polygon for p in project.parts}
    part_angles = {}
    outer_areas = {key:footprint(shape).area for key,shape in source_shapes.items()}
    net_areas = {key:shape.area for key,shape in source_shapes.items()}
    extents = {key:max(shape.bounds[2:]) for key,shape in source_shapes.items()}
    budget_exhausted = False
    instances = [(p, i) for p in project.parts for i in range(1, p.quantity+1)]
    base_order = sorted(instances,key=lambda item:(item[0].priority,outer_areas[item[0].id],net_areas[item[0].id]),reverse=True)
    digest = project.fingerprint()
    stock_floor = uniform_stock_floor(project) if budget.automatic else None
    next_update = started
    updated_seed = None

    def checkpoint():
        nonlocal best, next_update, updated_seed
        now = time.monotonic()
        if (stop is not None and stop.is_set()) or not budget.allow_work(now):
            raise SearchEnded()
        if native_update is not None and best is not None and now>=next_update:
            next_update = now+.2
            proposal = native_update(best[1])
            if proposal is not best[1]:
                rank = layout_rank(project,proposal,bounds)
                if rank<best[0]:
                    validate_result(project,proposal,complete=False)
                    restart = rank[:4]<best[0][:4]
                    save_best(rank,proposal)
                    if restart:
                        updated_seed = proposal
                        raise IncumbentUpdated()

    def geometry(part, angle, mirrored=False):
        key = (part.id, angle, mirrored)
        if key not in rotated_cache:
            rotated_cache[key] = orient_geometry(source_shapes[part.id],angle,mirrored)
        return rotated_cache[key]

    def bounds(part_id, angle, mirrored=False): return geometry(parts[part_id],angle,mirrored).bounds

    def save_best(rank, plan):
        nonlocal best
        best = (rank,plan)
        budget.note_polish_score(rank[1:],time.monotonic())
        if on_best and plan.placements:
            on_best(plan)

    if initial is not None:
        validate_result(project,initial,complete=False)
        best = (layout_rank(project,initial,bounds),deepcopy(initial))

    def nfp(fixed_part, fixed_pose, moving_part, moving_pose, guard):
        key = (fixed_part.id, fixed_pose, moving_part.id, moving_pose)
        if key not in cache:
            fixed = geometry(fixed_part, *fixed_pose)
            reflected = affinity.scale(geometry(moving_part, *moving_pose), -1, -1, origin=(0, 0))
            fixed_key = (fixed_part.id, fixed_pose, False)
            reflected_key = (moving_part.id, moving_pose, True)
            if fixed_key not in convex_cache:
                convex_cache[fixed_key] = convex_parts(fixed, guard)
            if reflected_key not in convex_cache:
                convex_cache[reflected_key] = convex_parts(reflected, guard)
            obstacle = minkowski(fixed, reflected, guard, parts_a=convex_cache[fixed_key], parts_b=convex_cache[reflected_key])
            distance = max(o.gap, o.kerf)+fixed_part.geometry_error+moving_part.geometry_error
            # Mitre expansion conservatively contains the round Euclidean offset.
            # The convex-sum union keeps rotation round-off as edges of 1e-14..1e-30 mm;
            # GEOS's mitre join divides by such a zero-length edge direction ("invalid
            # value encountered in buffer"). Snapping to a 1e-9 mm grid removes them and
            # moves no vertex more than 7.1e-10 mm, far inside the 2e-6 mm extra offset,
            # so the obstacle still contains the exact one.
            cache[key] = (set_precision(obstacle, NFP_GRID).buffer(distance+2e-6, join_style=2)
                          if distance else obstacle)
        return cache[key]

    def orientations(part, sheet):
        angle_key = (part.id, sheet.grain_angle)
        if angle_key not in part_angles:
            part_angles[angle_key] = {mirrored: search_angles(part, o, sheet, mirrored=mirrored)
                                      for mirrored in ((False, True) if part.allow_mirror else (False,))}
        return part_angles[angle_key]

    def neighbour_angles(part):
        stock = [sheet for sheet in project.sheets if sheet.stock and sheet.material == part.material
                 and abs(sheet.thickness-part.thickness) <= 1e-7]
        if not stock:
            return []
        angles = list(dict.fromkeys(a for values in orientations(part,rng.choice(stock)).values() for a in values))
        return angles if len(angles)>1 else []

    def candidate(part, sheet, previous, *, detailed, angle_limit=None, detail_slice=None,
                  gaps=False, guard=checkpoint, preferred_angle=None):
        guard()
        angles = orientations(part,sheet)
        outline = remnants.get(sheet.id)
        margin = o.margin+part.geometry_error+o.kerf/2+sheet.geometry_error
        anchors = ()
        if outline is not None:
            key = (sheet.id,margin)
            if key not in stock_vertices:
                vertices = _vertices(outline.buffer(-margin,join_style=2))
                stride = max(1,(len(vertices)+47)//48)
                stock_vertices[key] = vertices[::stride]
            anchors = stock_vertices[key]
        fixed = []
        for old in previous:
            guard()
            key = (old.part_id,old.angle,old.mirrored,old.x,old.y)
            if key not in fixed_cache:
                shape = affinity.translate(geometry(parts[old.part_id],old.angle,old.mirrored),old.x,old.y)
                prepare(shape)
                fixed_cache[key] = (shape,shape.bounds,
                    [Polygon(ring) for polygon in polygons(shape) for ring in polygon.interiors])
            shape,bounds,inner = fixed_cache[key]
            fixed.append((old,shape,max(o.gap,o.kerf)+part.geometry_error+parts[old.part_id].geometry_error,bounds,inner))
        holes = [] if gaps else [(hole,distance) for _,_,distance,_,inner in fixed for hole in inner]
        # Broad phase only: every nearby pair still uses the original material
        # intersection and Euclidean clearance, including holes and error bounds.
        limits = asarray([(b[0]-d-1e-6,b[1]-d-1e-6,b[2]+d+1e-6,b[3]+d+1e-6)
                          for _,_,d,b,_ in fixed]).T if len(fixed)>=64 else None
        used_right = max((bounds[2] for _,_,_,bounds,_ in fixed), default=0.)
        used_top = max((bounds[3] for _,_,_,bounds,_ in fixed), default=0.)
        used_left = min((bounds[0] for _,_,_,bounds,_ in fixed), default=o.margin)
        used_bottom = min((bounds[1] for _,_,_,bounds,_ in fixed), default=o.margin)
        # Test simple edge/corner placements for every rotation before paying
        # for an NFP. Bounds generate candidates; exact contours approve them.
        # The first complete pass never waits on convex decomposition, so one
        # detailed contour cannot consume the budget before the other parts.
        winner = None
        detail_deadline = None
        def refinement_checkpoint():
            guard()
            if detail_deadline is not None and time.monotonic() >= detail_deadline:
                raise RefinementYield()
        coarse = [(a, mirror) for mirror, values in angles.items()
                  for a in (_baseline_angles(values,angle_limit or 16) if not detailed or angle_limit else values)]
        if preferred_angle is not None:
            coarse.extend((preferred_angle,mirror) for mirror,values in angles.items()
                          if preferred_angle in values and (preferred_angle,mirror) not in coarse)
        phases = [(False,coarse,False)]
        if detailed and (previous or outline is not None): phases.append((True,coarse,False))
        remaining_angles = [(a, mirror) for mirror, values in angles.items() for a in values if (a, mirror) not in coarse]
        if remaining_angles:
            phases.append((False,remaining_angles,True))
            if detailed and (previous or outline is not None): phases.append((True,remaining_angles,True))
        for precise,phase_angles,fallback in phases:
            if fallback and winner is not None: break
            for angle, mirrored in phase_angles:
                guard()
                pose = (angle, mirrored)
                g = geometry(part, *pose); x0, y0, x1, y1 = g.bounds
                left, bottom = margin-x0, margin-y0
                right, top = sheet.width-margin-x1, sheet.height-margin-y1
                if right < left-1e-7 or top < bottom-1e-7:
                    continue
                if gaps:
                    points = set(_rectangular_gap_origins((x0,y0,x1,y1),
                                 (left,bottom,right,top),fixed,guard))
                else:
                    points = {(left,bottom),(right,bottom),(left,top),(right,top)}
                if anchors:
                    points.update((x-a,y-b) for x,y in anchors for a in (x0,x1) for b in (y0,y1))
                    edge_x = {x-a for x,_ in anchors for a in (x0,x1)}
                    edge_y = {y-b for _,y in anchors for b in (y0,y1)}
                usable_holes = []
                for hole,distance in holes:
                    guard()
                    a,b,c,d = hole.bounds
                    clearance = distance+2e-6 if distance else 0
                    low_x,high_x = a+clearance-x0,c-clearance-x1
                    low_y,high_y = b+clearance-y0,d-clearance-y1
                    if high_x < low_x-1e-7 or high_y < low_y-1e-7:
                        continue
                    usable_holes.append(hole)
                    fractions = (0,.5,1) if hole.equals(hole.envelope) else tuple(i/6 for i in range(7))
                    xs = tuple(low_x+(high_x-low_x)*f for f in fractions)
                    ys = tuple(low_y+(high_y-low_y)*f for f in fractions)
                    points.update((x,y) for x in xs for y in ys)
                    # Retain fast placements for several parts within one hole.
                    # These are only proposals: the curved/concave material and
                    # every other part are still checked below at full precision.
                    for _,neighbor,gap,neighbor_bounds,_ in fixed:
                        guard()
                        u,v,w,z = neighbor_bounds
                        if w<a or u>c or z<b or v>d:
                            continue
                        pad = gap+2e-6 if gap else 0
                        points.update((x,y) for x in (*xs,u-x0,w-x1)
                                      for y in (z+pad-y0,v-pad-y1))
                        points.update((x,y) for x in (w+pad-x0,u-pad-x1)
                                      for y in (*ys,v-y0,z-y1))
                if precise:
                    # Exact-fit translation domains can be lines or points.
                    if abs(right-left)<1e-7 and abs(top-bottom)<1e-7:
                        feasible = Point(left,bottom)
                    elif abs(right-left)<1e-7 or abs(top-bottom)<1e-7:
                        from shapely.geometry import LineString
                        feasible = LineString([(left,bottom),(right,top)])
                    else:
                        feasible = box(left,bottom,right,top)
                    obstacles = []
                    if detail_slice is not None and detail_deadline is None:
                        detail_deadline = time.monotonic()+detail_slice
                    try:
                        if outline is not None and not stock_voids[sheet.id].is_empty:
                            pair = ('stock',sheet.id,part.id,pose)
                            if pair in deferred:
                                raise RefinementYield()
                            if pair not in stock_obstacles:
                                refinement_checkpoint()
                                reflected = affinity.scale(g,-1,-1,origin=(0,0))
                                obstacle = minkowski(stock_voids[sheet.id],reflected,refinement_checkpoint)
                                stock_obstacles[pair] = set_precision(obstacle,NFP_GRID).buffer(margin+2e-6,join_style=2)
                            obstacles.append(stock_obstacles[pair])
                        for old,_,_,_,_ in fixed:
                            fixed_pose = (old.angle, old.mirrored)
                            pair = (old.part_id,fixed_pose,part.id,pose)
                            if detail_deadline is not None and pair in deferred:
                                raise RefinementYield()
                            refinement_checkpoint()
                            obstacles.append(affinity.translate(nfp(parts[old.part_id],fixed_pose,part,pose,refinement_checkpoint),old.x,old.y))
                    except RefinementYield:
                        deferred.add(pair)
                        # A missing candidate leaves the part pending for another
                        # plate/pass. The completed baseline remains the incumbent.
                        return winner
                    forbidden = union_all(obstacles)
                    points.update(_vertices(forbidden.intersection(feasible)))
                    points.update(_vertices(feasible.difference(forbidden)))
                elif not gaps:
                    for _,shape,distance,bounds,_ in fixed:
                        a,b,c,d = bounds
                        clearance = distance+2e-6 if distance else 0
                        above,below = d+clearance-y0,b-clearance-y1
                        after,before = c+clearance-x0,a-clearance-x1
                        points.update((x,y) for x in (left,right,a-x0,c-x1) for y in (above,below))
                        points.update((x,y) for x in (after,before) for y in (bottom,top,b-y0,d-y1))
                        if anchors:
                            points.update((x,y) for x in edge_x for y in (above,below))
                            points.update((x,y) for x in (after,before) for y in edge_y)
                def compact_key(xy, *, x0=x0, x1=x1, y0=y0, y1=y1):
                    x,y = xy
                    right_extent,top_extent = max(used_right,x+x1),max(used_top,y+y1)
                    return (min(sheet.height*right_extent,sheet.width*top_extent),
                            (right_extent-min(used_left,x+x0))*(top_extent-min(used_bottom,y+y0)),
                            top_extent,right_extent)
                # Resolve equal strips by bottom-left contact in contour
                # refinement and inside holes, leaving room for the next copy.
                key = (lambda xy:(compact_key(xy),xy[1],xy[0])) if detailed or usable_holes else compact_key
                ordered = sorted(points,key=key)
                for want_hole in ((True,False) if usable_holes else (False,)):
                    found = False
                    for x,y in ordered:
                        guard()
                        if not (left-1e-7<=x<=right+1e-7 and bottom-1e-7<=y<=top+1e-7):
                            continue
                        translated = affinity.translate(g,x,y)
                        if outline is not None and (not outline.covers(translated)
                                or translated.distance(stock_edges[sheet.id])+1e-7<margin):
                            continue
                        inside = any(hole.covers(translated) for hole in usable_holes)
                        if inside != want_hole:
                            continue
                        translated_bounds = (x+x0,y+y0,x+x1,y+y1)
                        nearby = fixed if limits is None else (fixed[i] for i in flatnonzero(
                            (limits[0]<=translated_bounds[2]) & (limits[2]>=translated_bounds[0])
                            & (limits[1]<=translated_bounds[3]) & (limits[3]>=translated_bounds[1])))
                        if any(not _bounds_separate(translated_bounds,old_bounds,distance)
                               and _violates_clearance(shape,translated,distance)
                               for _,shape,distance,old_bounds,_ in nearby):
                            continue
                        score = (0 if inside else 1, preferred_angle is not None and angle!=preferred_angle,
                                 *compact_key((x,y)),mirrored,angle)
                        if winner is None or score<winner[0]:
                            winner = (score,x,y,angle,mirrored)
                        found = True
                        break
                    if found:
                        break
            if not detailed and winner is not None:
                break  # If coarse angles cannot fit, the remaining allowed angles are still tried.
        return winner

    def remember(plates, pending):
        draft = Result(digest,[p for _,_,rows in plates for p in rows],[p.id for p,_ in pending],
                       ENGINE,ENGINE_VERSION,0.,0,datetime.now(timezone.utc).isoformat())
        score = layout_rank(project,draft,bounds)
        if best is None or score<best[0]:
            validate_result(project,draft,complete=False)
            save_best(score,deepcopy(draft))
            if progress:
                progress(budget.percent(time.monotonic()),
                         f'Stok iyileştirildi · {len(plates)} plaka · {len(draft.placements)} parça')

    def place(part,sheet,rows,precise,guard):
        point = candidate(part,sheet,rows,detailed=False,guard=guard)
        if point is None and precise and rows:
            point = candidate(part,sheet,rows,detailed=True,angle_limit=16,guard=guard,
                              detail_slice={'Hızlı':.05,'Dengeli':.2,'Yüksek':.6}[o.quality])
        return point[1:] if point is not None else None

    def improve_seed(seed, pending):
        """Compact, fill holes, and evacuate whole plates without discarding the seed."""
        groups = {}
        for p in deepcopy(seed.placements):
            groups.setdefault((p.sheet_id,p.sheet_number),[]).append(p)
        sheets = [(project.sheet(key[0]),key[1],rows) for key,rows in groups.items()]

        def fill_existing_stock():
            # Existing contours and their original holes are already known.
            for sheet,number,rows in sheets:
                blocked = set(); index = 0
                while index < len(pending):
                    checkpoint(); part,instance = pending[index]
                    if part.id in blocked or part.material!=sheet.material or abs(part.thickness-sheet.thickness)>1e-7:
                        index += 1; continue
                    point = candidate(part,sheet,rows,detailed=False)
                    if point is None and sheet.id not in remnants and len(rows)>=2:
                        point = candidate(part,sheet,rows,detailed=False,gaps=True)
                    if point:
                        _,x,y,angle,mirrored = point
                        rows.append(Placement(part.id,instance,sheet.id,number,x,y,angle,mirrored)); pending.pop(index)
                    else:
                        blocked.add(part.id); index += 1

        before = len(pending)
        if pending:
            fill_existing_stock()
            if len(pending)<before:
                remember(sheets,pending)
        occupied = {(sheet.material,sheet.thickness) for sheet,_,_ in sheets}
        missing = {(part.material,part.thickness) for part,_ in pending}
        needs_new_group = any(not any(m==material and abs(t-thickness)<=1e-7 for m,t in occupied)
                              for material,thickness in missing)
        # Compact an existing group to open holes. An unserved stock group
        # needs its own plates first, regardless of the occupied strips.
        if not needs_new_group:
            for sheet,_,rows in sheets:
                for old in sorted(rows,key=lambda p:(p.y,p.x),reverse=True):
                    checkpoint()
                    previous = [p for p in rows if p is not old]
                    point = candidate(parts[old.part_id],sheet,previous,detailed=False)
                    if point:
                        _,x,y,angle,mirrored = point
                        proposal = replace(old,x=x,y=y,angle=angle,mirrored=mirrored)
                        changed = [proposal if p is old else p for p in rows]
                        if plate_strip_area(sheet,changed,bounds)+1e-6 < plate_strip_area(sheet,rows,bounds):
                            rows[rows.index(old)] = proposal
            if pending:
                fill_existing_stock()
        # Retain each complete improvement before starting another repair. A
        # timeout/cancel during the next draft cannot lose an already saved win.
        remember(sheets,pending)
        if pending:
            # Completing demand outranks stock/strip improvements. Do not spend
            # the remaining budget rebuilding plates while copies need stock.
            counts = Counter(); normalized = []
            for sheet,_,rows in sheets:
                counts[sheet.id] += 1; number = counts[sheet.id]
                normalized.append((sheet,number,[replace(p,sheet_number=number) for p in rows]))
            return normalized,counts
        return refine_stock(project,sheets,place,bounds,checkpoint,lambda plates: remember(plates,pending))

    anneal_order, anneal_angles, anneal_rank = base_order, {}, None
    order, angle_preferences = list(base_order), {}
    retry_refinement = False
    for trial in range(budget.max_attempts):
        trial_started = time.monotonic()
        # Give a deferred contour pass one retry at the expanded detail slice
        # before a new neighbour switches the order or angles around it.
        retry_refinement = bool(deferred) and not retry_refinement and trial>1
        fixed_cache.clear();deferred.clear()
        # Finish useful complete plans at coarse orientations before spending
        # the entire budget on hundreds of angles for one difficult contour.
        angle_limit = min(360,16*4**max(0,trial-1)) if budget.automatic and trial else None
        detail_slice = ({'Hızlı':.05,'Dengeli':.2,'Yüksek':.6}[o.quality]*min(4,trial)
                        if budget.automatic and trial else None)
        placements = []; remaining = []; sheets = []; counts = Counter()
        # Perforated/thin frames must precede small solid inserts: net material
        # area alone can otherwise put the intended insert on the sheet first.
        if trial == 1:
            order.sort(key=lambda item:extents[item[0].id],reverse=True)
        elif trial > 1 and anneal_rank is not None and not retry_refinement:
            order, angle_preferences = annealing.neighbour(anneal_order,anneal_angles,rng,neighbour_angles)
        order.sort(key=lambda item:item[0].priority,reverse=True)
        interrupted = False
        try:
            pending = list(order)
            seed = initial if trial==0 else updated_seed
            updated_seed = None
            if seed is not None:
                used = {(p.part_id,p.instance) for p in seed.placements}
                pending = [(p,i) for p,i in order if (p.id,i) not in used]
                # If refinement is cancelled mid-stage, the verified seed remains
                # the incumbent; only a completed draft enters the search state.
                sheets,counts = improve_seed(seed,pending)
                placements = [p for _,_,rows in sheets for p in rows]
            while pending:
                checkpoint()
                part, instance = pending.pop(0)
                choices = [s for s in project.sheets if s.material == part.material
                           and abs(s.thickness-part.thickness) <= 1e-7 and counts[s.id] < s.stock]
                if trial % 3 == 2:
                    rng.shuffle(choices)
                else:
                    choices.sort(key=lambda s:s.area, reverse=trial % 3 == 0)
                opening = None
                for sheet in choices:
                    point = candidate(part, sheet, [], detailed=trial>0,angle_limit=angle_limit,detail_slice=detail_slice,
                                      preferred_angle=angle_preferences.get((part.id,instance)))
                    if point:
                        opening = (sheet, point); break
                if opening is None:
                    remaining.append(part.id)
                    continue
                sheet, point = opening
                counts[sheet.id] += 1; number = counts[sheet.id]
                _, x, y, angle, mirrored = point
                first = Placement(part.id, instance, sheet.id, number, x, y, angle, mirrored)
                previous = [first]; placements.append(first); sheets.append((sheet, number, previous))
                blocked = set(); index = 0
                # Fill this physical plate before opening another one. A large
                # part that cannot fit does not prevent smaller remaining parts
                # from filling its gaps. An already rejected shape cannot become
                # placeable by adding more obstacles, so cache that rejection.
                while index < len(pending):
                    checkpoint()
                    part, instance = pending[index]
                    if (part.id in blocked or sheet.material != part.material
                            or abs(sheet.thickness-part.thickness) > 1e-7):
                        index += 1; continue
                    point = candidate(part, sheet, previous, detailed=trial>0,angle_limit=angle_limit,detail_slice=detail_slice,
                                      preferred_angle=angle_preferences.get((part.id,instance)))
                    if point:
                        _, x, y, angle, mirrored = point
                        p = Placement(part.id, instance, sheet.id, number, x, y, angle, mirrored)
                        placements.append(p); previous.append(p); pending.pop(index)
                        if progress:
                            progress(budget.percent(time.monotonic()),
                                     f'{trial+1}. yerleşim denemesi · {len(sheets)}. plaka · {len(placements)}/{len(order)} parça')
                    else:
                        blocked.add(part.id); index += 1
                if progress:
                    progress(budget.percent(time.monotonic()),
                             f'{len(sheets)}. plaka tamamlandı · {len(previous)} parça · {len(pending)} bekliyor')
            if remaining and len(sheets)>=2 and trial==0:
                # Revisit assignments when all compatible stock has already
                # been opened, before spending budget on new whole-job orders.
                used = {(p.part_id,p.instance) for p in placements}
                missing = [(p,i) for p,i in order if (p.id,i) not in used]
                sheets,counts = refine_stock(project,sheets,place,bounds,checkpoint,
                                             lambda plates, *, missing=missing: remember(plates,missing),pending=missing)
                placements = [p for _,_,rows in sheets for p in rows]
                remaining = [p.id for p,_ in missing]
        except IncumbentUpdated:
            iterations += 1
            continue
        except SearchEnded:
            interrupted = True
            budget_exhausted = budget.exhausted(time.monotonic())
            used = {(p.part_id, p.instance) for p in placements}
            remaining = [p.id for p, i in instances if (p.id, i) not in used]
        iterations += 1
        result = Result(digest, placements, remaining, ENGINE, ENGINE_VERSION, time.monotonic()-started,
                        iterations, datetime.now(timezone.utc).isoformat(), interrupted)
        validate_result(project, result, complete=False)
        score = layout_rank(project,result,bounds)
        improved = (best is None or score[0] < best[0][0]
                    or (score[0] == best[0][0] and meaningful_improvement(score[1:],best[0][1:])))
        if best is None or score < best[0]:
            save_best(score,result)
        if interrupted:
            break
        if trial==1 or (trial>1 and (anneal_rank is None or annealing.accept(anneal_rank,score,trial-2,rng))):
            anneal_order, anneal_angles, anneal_rank = order, angle_preferences, score
        if (initial is None and trial>0 and stock_floor is not None and best[0][1]==0
                and best[0][2]==stock_floor[0] and abs(best[0][3]-stock_floor[1])<1e-6):
            break  # No fewer/smaller stocks can improve material waste in this case.
        now = time.monotonic()
        refining = (angle_limit is not None and o.rotation
                    and max((len(angles) for variants in part_angles.values() for angles in variants.values()),default=0)>angle_limit
                    and any(not (o.grain_locked or p.grain_locked) for p in project.parts))
        if not budget.continue_after_trial(now,now-trial_started,improved or refining):
            budget_exhausted = budget.exhausted(now)
            break
    result = best[1]
    result.elapsed = time.monotonic()-started; result.iterations = iterations
    result.stopped = stop is not None and stop.is_set()
    result.timed_out = budget_exhausted and not result.stopped
    validate_result(project, result, complete=False)
    if progress:
        progress(100, f'Kontrol tamamlandı · {len(result.placements)} yerleşti · {len(result.unplaced)} yerleşmedi')
    return result
