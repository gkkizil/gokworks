"""Sparrow strip packing adapted to finite sheet stock, verified in millimetres.

The pinned spyrrow 0.10.0 source bundles Sparrow 0.3.0 / jagua-rs 1.0.0.
Only complete contours inside each physical sheet are accepted from the strip.
Holes remain in the source/output geometry; their space is conservatively reserved.
"""

from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from functools import partial
from importlib import metadata
import json
import math
from pathlib import Path
import subprocess
import sys
import time

from shapely import affinity
from shapely.geometry import box, Polygon
from shapely.geometry.polygon import orient

from modules.nesting.models import Placement, Result
from modules.nesting.validation import validate_result
from modules.nesting.sparrow_files import filesystem_call, workspace
from modules.nesting.rotations import allowed_angles, minimum_span
from modules.nesting.layout_score import plate_strip_area, priority_counts
from modules.nesting.core.orientation import orient_geometry

VERSION = 'Sparrow 0.3.0 / spyrrow 0.10.0 / jagua-rs 1.0.0'
WORKER_STARTUP_SECONDS = 2.2


def _available():
    try:
        version = metadata.version('spyrrow')
    except metadata.PackageNotFoundError:
        raise ValueError('Sparrow yerleşim bileşeni bulunamadı. GOKWORKS kurulumunu güncelleyin.') from None
    if version != '0.10.0':
        raise ValueError(f'Sparrow bağlantısı spyrrow 0.10.0 gerektiriyor; kurulu sürüm: {version}.')


def _run(request, deadline, stop, *, on_snapshot=None):
    """Kill/reap only our child on cancel/timeout; retain its last feasible snapshot."""
    with workspace() as directory:
        path = Path(directory)/'request.json'
        output = path.with_name('result.json')
        first_snapshot_deadline = request.get('first_snapshot_deadline', deadline)

        def read():
            if output.stat().st_size > 10*1024*1024:
                raise ValueError('Sparrow sonucu boyut sınırını aştı.')
            return output.read_text(encoding='utf-8')

        path.write_text(json.dumps(request, allow_nan=False), encoding='utf-8')
        command = [sys.executable]
        if not getattr(sys, 'frozen', False):
            command.append(str(Path(__file__).resolve().parents[2]/'main.py'))
        command += ['--sparrow-worker', str(path)]
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=flags)
        interrupted = False
        next_snapshot = 0.
        last_snapshot = None
        try:
            while child.poll() is None:
                now = time.monotonic()
                expired = now >= deadline and (now >= first_snapshot_deadline or output.exists())
                if (stop is not None and stop.is_set()) or expired:
                    interrupted = True
                    child.kill()
                    break
                if on_snapshot and now >= next_snapshot:
                    next_snapshot = now+.35
                    try:
                        stamp = output.stat().st_mtime_ns
                        response = json.loads(filesystem_call(read)) if stamp!=last_snapshot else None
                    except (OSError, ValueError):
                        response = None  # The writer can replace the file while we read it.
                    if isinstance(response,dict) and response.get('ok') is True:
                        rows = response.get('placements')
                        if isinstance(rows,list):
                            last_snapshot = stamp
                            on_snapshot(rows)
                try: child.wait(timeout=.05)
                except subprocess.TimeoutExpired: pass
        finally:
            if child.poll() is None: child.kill()
            child.wait()
        try:
            response = json.loads(filesystem_call(read))
            if response['ok'] is not True:
                raise ValueError('Sparrow: '+str(response.get('error','Hesaplama başarısız.')))
            if child.returncode and not interrupted:
                raise ValueError('Sparrow yardımcı süreci başarısız oldu.')
            rows = response['placements']
            if not isinstance(rows,list): raise TypeError()
            return rows
        except FileNotFoundError:
            if interrupted: return None
            raise ValueError(f'Sparrow yardımcı süreci sonuç üretemedi (çıkış {child.returncode}).') from None
        except PermissionError:
            # A child killed at the deadline may leave its snapshot locked.
            if interrupted: return None
            raise ValueError('Sparrow sonuç dosyası okunamadı (dosya kilitli).') from None
        except (KeyError, TypeError, json.JSONDecodeError) as error:
            raise ValueError('Sparrow sonuç biçimi geçersiz.') from error


def _angles(part, geometry, options, width, height, ended, sheet=None, *, mirrored=False):
    angles = allowed_angles(part, options, sheet, mirrored=mirrored)
    if angles is None:
        return [] if minimum_span(geometry) > min(width, height) else None
    selected = []
    for angle in dict.fromkeys(a % 360 for a in angles):
        if ended(): break
        x0,y0,x1,y1 = affinity.rotate(geometry, angle, origin=(0,0)).bounds
        if x1-x0 <= width and y1-y0 <= height: selected.append(angle)
    return selected


def _poses(rows, specs, scale, pad, base_clearance, sheet, sheet_number, counts, axis=0, *, copies=1):
    """Cut validated poses from a strip into a bounded number of identical sheets."""
    if Counter(r.get('id') for r in rows if isinstance(r,dict)) != Counter({k:s['demand'] for k,s in specs.items()}):
        raise ValueError('Sparrow parça kimlikleri veya adetleri istekle eşleşmiyor.')
    prepared = []
    boundaries = {}; orientations = {}
    for row in rows:
        try:
            spec = specs[row['id']]; part = spec['part']
            x,y,angle = (row[k] for k in ('x','y','angle'))
            if any(isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) for v in (x,y,angle)):
                raise ValueError('Sonlu olmayan yerleşim.')
            if row.get('reflected', False) is not False:
                raise ValueError('Aynalanmış native yerleşim kabul edilmedi.')
            angle = (angle+axis)%360
            allowed = angle if spec['angles'] is None else min(spec['angles'], key=lambda a:abs((angle-a+180)%360-180))
            if abs((angle-allowed+180)%360-180) > 1e-4:
                raise ValueError('İzin verilmeyen dönüş açısı.')
            # Native input uses a local origin, uniform scale, then rotate+translate.
            ox,oy = spec['origin']; radians = math.radians(allowed)
            base_x,base_y = ((x/scale+pad-base_clearance,y/scale+pad-base_clearance) if axis==0
                             else (sheet.width-pad+base_clearance-y/scale,x/scale+pad-base_clearance))
            tx = base_x-ox*math.cos(radians)+oy*math.sin(radians)
            ty = base_y-ox*math.sin(radians)-oy*math.cos(radians)
            mirrored = spec.get('mirrored', False)
            pose = Placement(part.id,0,sheet.id,sheet_number,tx,ty,allowed,mirrored)
            if part.id not in boundaries:
                edge = pad + part.geometry_error - 1e-7
                boundaries[part.id] = box(edge,edge,sheet.width-edge,sheet.height-edge)
            key = (part.id, allowed, mirrored)
            if key not in orientations:
                geometry = spec['geometry'] if 'geometry' in spec else part.polygon
                orientations[key] = affinity.rotate(geometry,allowed,origin=(0,0))
            shape = affinity.translate(orientations[key],tx,ty)
            prepared.append((pose,shape,part.geometry_error))
        except (KeyError, TypeError, OverflowError) as error:
            raise ValueError('Sparrow yerleşim kaydı geçersiz.') from error

    accepted = []
    local_counts = counts.copy()
    direction = 0 if axis == 0 else 1
    number = sheet_number
    for index in range(copies):
        if not prepared:
            break
        shift = (min(shape.bounds[direction] - pad - error for _,shape,error in prepared) if index else 0.)
        dx,dy = (-shift,0.) if direction == 0 else (0.,-shift)
        tail = []
        before = len(accepted)
        for pose,shape,error in prepared:
            positioned = affinity.translate(shape,dx,dy) if shift else shape
            if not boundaries[pose.part_id].covers(positioned):
                tail.append((pose,shape,error))
                continue
            local_counts[pose.part_id] += 1
            accepted.append(replace(pose, instance=local_counts[pose.part_id], sheet_number=number,
                                    x=pose.x+dx, y=pose.y+dy))
        if len(tail) == len(prepared) and index:
            break
        if len(accepted) > before:
            number += 1
        prepared = tail
    return accepted


def nest(project, *, stop=None, progress=None, deadline=None, allow_disconnected=False, on_candidate=None):
    project.validate()
    rectangular_stock = sorted((s for s in project.sheets if s.geometry is None and s.stock>0),
                               key=lambda s:s.area)
    if rectangular_stock:
        _available()
    contours = {}

    def contour(part):
        if part.id not in contours:
            contours[part.id] = part.polygon
        return contours[part.id]

    if not allow_disconnected and any(contour(p).geom_type != 'Polygon' for p in project.parts):
        raise ValueError('Sparrow çekirdeği her parça için tek bağlı dış kontur gerektirir.')
    started = time.monotonic(); options = project.options
    seconds = options.seconds if options.seconds is not None else {'Hızlı':5.,'Dengeli':15.,'Yüksek':45.}[options.quality]
    deadline = min(started+seconds,deadline) if deadline is not None else started+seconds
    counts = Counter(); stock = Counter(); placements = []; iterations = 0
    dimension = max(max(s.width,s.height) for s in project.sheets)
    guard = max(.0001,dimension*2e-6)
    pad = options.margin+options.kerf/2+guard
    clearance = max(options.gap,options.kerf)/2+guard
    scale = 1./max(1.,dimension)
    digest = project.fingerprint()
    base_specs = {}; stock_specs = {}; bounds_cache = {}
    parts = {p.id: p for p in project.parts}
    priorities = {p.id: p.priority for p in project.parts if p.priority}
    part_order = sorted(project.parts, key=lambda part: part.priority, reverse=True)
    total = sum(p.quantity for p in project.parts)

    def ended(): return (stop is not None and stop.is_set()) or time.monotonic() >= deadline

    def compatible(item, sheet):
        return item.material == sheet.material and abs(item.thickness - sheet.thickness) <= 1e-7

    def specification(part, sheet, width, height, *, mirrored=False):
        key = (part.id, sheet.grain_angle, width, height, mirrored)
        if key in stock_specs:
            return stock_specs[key]
        geometry = contour(part)
        if geometry.geom_type != 'Polygon':
            return None
        if mirrored:
            geometry = orient_geometry(geometry, 0., True)
        error = part.geometry_error
        angles = _angles(part, geometry, options, width-2*error, height-2*error, ended, sheet, mirrored=mirrored)
        if angles == [] or ended():
            if not ended(): stock_specs[key] = None
            return None
        shape_key = (part.id, mirrored)
        if shape_key not in base_specs:
            # Individual conservative offsets add on contact: base gap plus
            # the two involved contour errors. The common strip origin only
            # credits the base clearance, so each error also stays reserved at edges.
            footprint = Polygon(geometry.exterior).buffer(clearance+error,join_style=2)
            if footprint.geom_type != 'Polygon' or footprint.is_empty or not footprint.is_valid:
                raise ValueError(part.code+': kesim aralığı konturu oluşturulamadı.')
            vertices = len(footprint.exterior.coords)
            if vertices > 128:
                # A lighter native outline must still contain the entire original
                # padded contour. Nominal geometry remains the verifier's input.
                tolerance = min(.05, 4 * guard)
                simplified = footprint.simplify(tolerance, preserve_topology=True)
                outer = simplified.buffer(tolerance * 1.1, join_style=2)
                if (outer.geom_type == 'Polygon' and outer.is_valid
                        and len(outer.exterior.coords) < vertices * .75
                        and outer.covers(footprint)):
                    footprint = outer
            ox,oy,_,_ = geometry.bounds
            shape = [((x-ox)*scale,(y-oy)*scale) for x,y in list(orient(footprint,sign=1.).exterior.coords)[:-1]]
            base_specs[shape_key] = (footprint, dict(part=part, geometry=geometry, origin=(ox,oy),
                                                   area=footprint.area, shape=shape, mirrored=mirrored))
        footprint, base = base_specs[shape_key]
        if angles is None:
            if minimum_span(footprint) > min(width,height)+2*clearance:
                stock_specs[key] = None
                return None
            fitting = None
        else:
            fitting = []
            for angle in angles:
                if ended(): return None
                a,b,c,d = affinity.rotate(footprint,angle,origin=(0,0)).bounds
                if c-a <= width+2*clearance and d-b <= height+2*clearance:
                    fitting.append(angle)
        # An acute mitre may require more space than the nominal curve.
        # Those exact-fit cases are still available to contour refinement.
        stock_specs[key] = dict(base,angles=fitting) if fitting != [] else None
        return stock_specs[key]

    def bounds(part_id, angle, mirrored=False):
        key = (part_id, angle, mirrored)
        if key not in bounds_cache:
            bounds_cache[key] = orient_geometry(contour(parts[part_id]), angle, mirrored).bounds
        return bounds_cache[key]

    def result():
        return Result(digest,placements[:],[p.id for p in project.parts for _ in range(p.quantity-counts[p.id])],
                      'Sparrow',VERSION,time.monotonic()-started,iterations,datetime.now(timezone.utc).isoformat(),
                      stopped=stop is not None and stop.is_set(),timed_out=time.monotonic()>=deadline)

    def checked_plan(candidate):
        trial = result()
        trial.placements.extend(candidate)
        trial_counts = Counter(p.part_id for p in trial.placements)
        trial.unplaced = [p.id for p in project.parts for _ in range(p.quantity-trial_counts[p.id])]
        validate_result(project,trial,complete=False)
        return trial

    def preview_snapshot(rows, project_poses):
        try:
            candidate = project_poses(rows)
            plan = checked_plan(candidate) if candidate else None
        except ValueError:
            return
        if plan is not None:
            on_candidate(plan)

    while sum(counts.values()) < total:
        if ended(): break
        best = None; seen = set(); active_sheet = None
        for sheet in rectangular_stock:
            if stock[sheet.id] >= sheet.stock: continue
            if active_sheet is not None and not compatible(sheet,active_sheet):
                continue
            key = (sheet.width,sheet.height,sheet.material,sheet.thickness,sheet.grain_angle)
            if key in seen: continue
            seen.add(key)
            width,height = sheet.width-2*pad,sheet.height-2*pad
            if min(width,height) <= 0: continue
            specs = {}; mirror_choice = None
            for part in part_order:
                if ended(): break
                demand = part.quantity-counts[part.id]
                if not demand or not compatible(part,sheet):
                    continue
                spec = specification(part,sheet,width,height)
                if part.allow_mirror:
                    reflected = specification(part,sheet,width,height,mirrored=True)
                    if spec is None:
                        spec = reflected
                    elif reflected is not None and mirror_choice is None:
                        # Sparrow 0.3.0 does not sample reflections. Submit the
                        # mirrored outline to the same Sparrow algorithm instead.
                        mirror_choice = (part.id, dict(reflected,demand=demand))
                if spec is not None:
                    specs[part.id] = dict(spec,demand=demand)
            if not specs: continue
            if ended(): break
            # Do not spend a multi-sheet job's entire seed budget compressing
            # its first strip. Reserve time for the remaining physical sheets.
            area = sum(s['area']*s['demand'] for s in specs.values())
            expected_sheets = max(1,math.ceil(area/((width+2*clearance)*(height+2*clearance)*.8)))
            # Unfulfillable demand must not reserve time for plates we cannot open.
            available_sheets = sum(s.stock-stock[s.id] for s in rectangular_stock if compatible(s,sheet))
            expected_sheets = min(expected_sheets,available_sheets)
            reusable_copies = (min(4,sheet.stock-stock[sheet.id]) if not any(
                s.id != sheet.id and stock[s.id] < s.stock and compatible(s,sheet)
                for s in rectangular_stock) else 1)
            # Other material/thickness groups need their own physical stock.
            # Keep at least one seed slice for every still-packable group.
            other_groups = set()
            for part in project.parts:
                if ended(): break
                group = (part.material,part.thickness)
                if compatible(part,sheet) or group in other_groups or counts[part.id]>=part.quantity:
                    continue
                if any(stock[s.id]<s.stock and compatible(part,s)
                       and min(s.width,s.height)>2*pad
                       and (specification(part,s,s.width-2*pad,s.height-2*pad) is not None
                            or (part.allow_mirror and specification(part,s,s.width-2*pad,s.height-2*pad,mirrored=True) is not None))
                       for s in rectangular_stock):
                    other_groups.add(group)
            expected_sheets += len(other_groups)
            now = time.monotonic()
            min_attempt_seconds = 1.+WORKER_STARTUP_SECONDS
            sheet_slice = (deadline-now)/expected_sheets
            if not other_groups:
                # Identical stock can reuse the strip. Independent stock
                # groups each need time to launch and receive their own result.
                sheet_slice = max(sheet_slice,min_attempt_seconds+.75)
            sheet_deadline = min(deadline, now+sheet_slice)
            axes = [0,90] if height<=width else [90,0]
            if abs(width-height)<1e-7:
                axes = axes[:1]
            if sheet_deadline-now < 2*min_attempt_seconds:
                axes = axes[:1]
            variants = [(axis, specs) for axis in axes]
            if mirror_choice:
                part_id, reflected = mirror_choice
                variants.insert(1, (axes[0], dict(specs, **{part_id: reflected})))
            if priorities:
                high = max(s['part'].priority for s in specs.values())
                priority_specs = {key: s for key, s in specs.items() if s['part'].priority == high}
                if high and len(priority_specs) < len(specs):
                    variants.insert(0, (axes[0], priority_specs))
            slots = max(1, int((sheet_deadline-now) / min_attempt_seconds))
            variants = variants[:slots]
            received_snapshot = False
            for index,(axis,attempt_specs) in enumerate((*variants, variants[0])):
                now = time.monotonic()
                if ended() or now>=sheet_deadline: break
                remaining = sheet_deadline-now
                if index==len(variants):
                    # A worker can spend its whole short slice starting up.
                    # Retry once from the unused allowance for this plate.
                    if received_snapshot or best is not None or remaining<min_attempt_seconds:
                        break
                    compute_seconds = min(3.,remaining-WORKER_STARTUP_SECONDS)
                    seed = options.seed
                else:
                    if index and remaining<min_attempt_seconds:
                        break
                    compute_seconds = min(remaining/(len(variants)-index)-WORKER_STARTUP_SECONDS,
                                          {'Hızlı':1.,'Dengeli':4.,'Yüksek':10.}[options.quality])
                    seed = options.seed+index
                request = dict(items=[dict(id=k,shape=s['shape'],demand=s['demand'],
                               angles=None if s['angles'] is None else [(a-axis)%360 for a in s['angles']]) for k,s in attempt_specs.items()],
                               height=((height if axis==0 else width)+2*clearance)*scale, separation=None,
                               seconds=max(1,math.ceil(compute_seconds)),seed=seed)
                # With one candidate there is nothing else to reserve time for
                # on this sheet. Its feasible snapshot may arrive after startup.
                attempt_deadline = (sheet_deadline if len(variants)==1 else
                                    min(sheet_deadline,now+max(1.,compute_seconds)+WORKER_STARTUP_SECONDS))
                if not other_groups and not placements and best is None and not received_snapshot:
                    # Starting another process costs more than allowing the
                    # existing worker to publish its first feasible snapshot.
                    request['first_snapshot_deadline'] = deadline
                project_poses = partial(_poses,specs=attempt_specs,scale=scale,pad=pad,base_clearance=clearance,
                                        sheet=sheet,sheet_number=stock[sheet.id]+1,counts=counts,axis=axis,
                                        copies=reusable_copies)
                if on_candidate:
                    rows = _run(request,attempt_deadline,stop,on_snapshot=partial(preview_snapshot,project_poses=project_poses))
                else:
                    rows = _run(request,attempt_deadline,stop)
                iterations += 1
                if rows is None: continue
                received_snapshot = True
                candidate = project_poses(rows)
                if not candidate: continue
                # Both strip orientations are measured in the original mm
                # coordinate system and independently checked before selection.
                try: trial = checked_plan(candidate)
                except ValueError as failure:
                    raise ValueError(f'Sparrow sonucu geometrik doğrulamayı geçemedi: {failure}') from failure
                if on_candidate:
                    on_candidate(trial)
                active_sheet = sheet
                high_counts = priority_counts((row.part_id for row in candidate), priorities) if priorities else ()
                used = {}
                for row in candidate:
                    used.setdefault(row.sheet_number,[]).append(row)
                score = (tuple(-value for value in high_counts), -len(candidate), sheet.area*len(used),
                         sum(plate_strip_area(sheet,rows,bounds) for rows in used.values()))
                if best is None or score < best[0]: best = (score,candidate,sheet)
            compatible_demand = sum(p.quantity-counts[p.id] for p in project.parts
                if compatible(p,sheet) and contour(p).geom_type=='Polygon')
            if best is not None and len(best[1]) == compatible_demand: break
        if best is None: break
        _,candidate,sheet = best
        placements.extend(candidate); counts.update(p.part_id for p in candidate)
        stock[sheet.id] += len({p.sheet_number for p in candidate})
        if progress: progress(100*len(placements)/total,f'Sparrow · {len(placements)} parça yerleşti')
    final = result()
    validate_result(project,final,complete=False)
    return final
