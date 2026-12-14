"""Independently verified finite-stock contender from a pinned native release."""

from collections import Counter, defaultdict, deque
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from functools import lru_cache
from hashlib import file_digest, sha256
from itertools import repeat
import json
import logging
import math
import mmap
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time

from shapely import affinity
from shapely.errors import GEOSException
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from .geometry import polygons
from .layout_score import layout_rank
from .core.orientation import orient_geometry
from .models import Placement, Project, Result
from .rotations import allowed_angles
from .sparrow_files import filesystem_call
from .stock_selection import minimum_stock_plan, single_sheet_area_shortage
from .validation import validate_result


REVISION = '51ea17c173b9fe9e4ba810ede538c7cc885d05f2'
EXECUTABLE = 'packingsolver_irregular.exe'
EXECUTABLE_SHA256 = 'a2b3813e4a86f2ece95760a6be680c0233ec1e8486e7941421fda4a6b7239d22'
CERTIFICATE_LIMIT = 64 * 1024 * 1024
CERTIFICATE_RAW_LIMIT = 512 * 1024 * 1024
STOCK_PROBE_EXIT_GRACE = .9
PARTITION_EXIT_GRACE = 2.
PARTITION_START_SECONDS = 8.
GROUP_EXIT_GRACE = 2.
REFLECTED_STOCK_DELAY = 1.5
CONTINUOUS_ROTATION = [dict(start=0,end=360)]
CARDINAL_ROTATIONS = [dict(start=angle,end=angle) for angle in (0,90,180,270)]
LOGGER = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def _verified(path, _file_identity):
    with path.open('rb') as stream:
        return file_digest(stream, sha256).hexdigest() == EXECUTABLE_SHA256


def executable_path():
    if sys.platform != 'win32':
        return None
    override = os.environ.get('GOKWORKS_PACKINGSOLVER') if not getattr(sys,'frozen',False) else None
    if override:
        path = Path(override).resolve()
    elif getattr(sys,'frozen',False):
        path = Path(sys._MEIPASS)/'tools'/'packingsolver'/EXECUTABLE
    else:
        path = Path(__file__).resolve().parents[2]/'packaging'/'vendor'/'packingsolver'/EXECUTABLE
    try:
        stat = path.stat()
        if _verified(path, (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)):
            return path
        LOGGER.warning('PackingSolver executable digest mismatch: %s', path)
    except FileNotFoundError:
        pass
    except OSError as error:
        LOGGER.warning('PackingSolver executable is unreadable: %s', error)
    return None


def _groups(project, checkpoint=lambda:None):
    """Rank independent material groups by load against available plate size."""
    groups = defaultdict(list)
    for part in project.parts:
        checkpoint()
        groups[part.material,part.thickness].append(part)
    stocks = defaultdict(list)
    for sheet in project.sheets:
        checkpoint()
        if sheet.stock <= 0:
            continue
        compatible = [key for key in groups if key[0]==sheet.material and abs(key[1]-sheet.thickness)<=1e-7]
        # Thickness groups sharing a stock row cannot be replaced independently.
        for key in compatible:
            stocks[key].append((sheet,len(compatible)==1))
    candidates = []
    for key,parts in groups.items():
        choices = stocks[key]
        if not choices or not all(exclusive for _,exclusive in choices):
            continue
        sheets = [sheet for sheet,_ in choices]
        load = 0.
        for part in parts:
            checkpoint()
            load += part.area*part.quantity
        candidates.append((load/max(sheet.area for sheet in sheets),parts,sheets))
    candidates.sort(key=lambda row:row[0],reverse=True)
    return [(parts,sheets) for _,parts,sheets in candidates]


def _stock_pair(parts,sheets):
    return (len(sheets)==2 and all(sheet.stock==1 and sheet.geometry is None for sheet in sheets)
            and len({(s.width,s.height,s.geometry_error) for s in sheets})==2
            and sum(part.area*part.quantity for part in parts)>max(s.area for s in sheets))


def _outline(polygon, origin):
    ring = orient(polygon,sign=1).exterior
    return dict(type='polygon', vertices=[dict(x=x-origin[0],y=y-origin[1]) for x,y in list(ring.coords)[:-1]])


def _request(project, parts, sheets, checkpoint=lambda:None, *, reflected_axis=None, allow_partial=False):
    options = project.options
    guard = max(.0001,2e-6*max(max(sheet.width,sheet.height) for sheet in sheets))
    edge = options.margin+options.kerf/2+guard
    by_shape = defaultdict(list)
    for sheet in sheets:
        checkpoint()
        outline = sheet.polygon.wkb if sheet.geometry is not None else None
        by_shape[sheet.width,sheet.height,outline,sheet.geometry_error,sheet.grain_angle].append(sheet)
    bins = []
    variable_stock = len(by_shape)>1 or any(sheet.geometry is not None for sheet in sheets)
    demand = sum(part.quantity for part in parts)
    largest = max(sheet.area for sheet in sheets)
    for stock in by_shape.values():
        checkpoint()
        sheet = stock[0]
        spacing = edge+sheet.geometry_error
        if sheet.geometry is None:
            spec = dict(type='rectangle',width=sheet.width,height=sheet.height)
        else:
            geometry = sheet.polygon
            spec = _outline(geometry,(0,0))
            if geometry.interiors:
                spec['defects'] = [dict(_outline(Polygon(hole),(0,0)),item_defect_minimum_spacing=spacing)
                                   for hole in geometry.interiors]
        spec.update(copies=min(demand,sum(sheet.stock for sheet in stock)),item_bin_minimum_spacing=spacing)
        if variable_stock:
            # A single extra sheet outweighs every possible area difference.
            spec['cost'] = demand+1+sheet.area/largest
        bins.append(spec)
    items = []; origins = []
    for part in parts:
        checkpoint()
        geometry = part.polygon
        if reflected_axis is not None:
            geometry = affinity.scale(geometry,-1 if reflected_axis=='x' else 1,
                                       -1 if reflected_axis=='y' else 1,origin=(0,0))
        origin = geometry.bounds[:2]
        if part.geometry_error:
            geometry = geometry.buffer(part.geometry_error,join_style=2)
        shapes = []
        for component in polygons(geometry):
            spec = _outline(component,origin)
            if component.interiors:
                spec['holes'] = [_outline(Polygon(hole),origin) for hole in component.interiors]
            shapes.append(spec)
        if not shapes:
            raise ValueError('Part tolerance could not be represented as a polygon.')
        angles = allowed_angles(part,options,sheets[0])
        for sheet in sheets[1:]:
            other = allowed_angles(part,options,sheet)
            if other is not None:
                angles = other if angles is None else [a for a in angles if any(abs((a-b+180)%360-180)<1e-6 for b in other)]
        if angles == []:
            raise ValueError('No rotation satisfies the grain lock.')
        if reflected_axis is not None and angles is not None:
            angles = [(-angle)%360 for angle in angles]
        allowed = (CONTINUOUS_ROTATION if angles is None else
                   [dict(start=angle,end=angle) for angle in dict.fromkeys(a%360 for a in angles)])
        shape = shapes[0] if len(shapes)==1 else dict(shapes=shapes)
        items.append(dict(shape,copies=part.quantity,allowed_rotations=allowed))
        origins.append(origin)
    # A strip refund only represents reusable area for equal rectangular stock.
    payload = dict(objective='variable-sized-bin-packing' if variable_stock else 'bin-packing-with-leftovers',
                   parameters=dict(item_item_minimum_spacing=max(options.gap,options.kerf)+2*guard),
                   bin_types=bins,item_types=items)
    if (allow_partial and len(sheets)==1 and sheets[0].stock==1
            and single_sheet_area_shortage(options,parts,sheets[0])):
        payload['objective'] = 'knapsack'
        bins[0].pop('cost',None)
        for part,item in zip(parts,items):
            item['profit'] = 1 + demand * part.priority
    return payload, list(by_shape.values()), origins


def _fixed_stock_request(project, demand, sheet, locked, checkpoint):
    if any(row.mirrored for row in locked):
        raise ValueError('Sabit aynalanmış kopya bu yardımcı aramaya aktarılamıyor.')
    request, stocks, origins = _request(project,demand,[sheet],checkpoint)
    references = {part.id:(index,origin)
                  for index,(part,origin) in enumerate(zip(demand,origins))}
    fixed = []
    for row in locked:
        checkpoint()
        index,(ox,oy) = references[row.part_id]
        angle = math.radians(row.angle)
        cosine,sine = math.cos(angle),math.sin(angle)
        fixed.append(dict(item_type_id=index,angle=row.angle,mirror=False,
                          bl_corner=dict(x=row.x+ox*cosine-oy*sine,y=row.y+ox*sine+oy*cosine)))
    request['bin_types'][0]['fixed_items'] = fixed
    request['objective'] = 'knapsack'
    for item in request['item_types']:
        item['profit'] = 1.
    return request,stocks,origins


def _shortest_occupied_strip(project,parts,rows,checkpoint):
    sheets = defaultdict(list)
    for row in rows:
        sheets[row.sheet_id,row.sheet_number].append(row)
    if len(sheets)<2:
        return None

    shapes = {part.id:part.polygon for part in parts}
    bounds = {}
    strips = []
    for (sheet_id,number),placements in sheets.items():
        sheet = project.sheet(sheet_id)
        right = top = 0.
        for row in placements:
            checkpoint()
            key = (row.part_id,row.angle,row.mirrored)
            if key not in bounds:
                bounds[key] = orient_geometry(shapes[row.part_id],row.angle,row.mirrored).bounds
            _,_,xmax,ymax = bounds[key]
            right = max(right,row.x+xmax)
            top = max(top,row.y+ymax)
        strips.append((right*sheet.height,sheet,number,'x',placements))
        strips.append((top*sheet.width,sheet,number,'y',placements))
    return min(strips,key=lambda strip:strip[0])[1:]


def _keep_fixed_copies(parts, retained, locked, proposals):
    def key(row):
        return row.part_id,round(row.x,6),round(row.y,6),round(row.angle,6),row.mirrored

    by_pose = {key(row):row for row in locked}
    if len(by_pose)!=len(locked):
        return None
    recovered = []
    free = []
    for row in proposals:
        old = by_pose.pop(key(row),None)
        if old is None:
            free.append(row)
        else:
            recovered.append(old)
    if by_pose:
        return None
    updated = retained+recovered
    used = defaultdict(set)
    for row in updated:
        used[row.part_id].add(row.instance)
    available = {part.id:iter(range(1,part.quantity+1)) for part in parts}
    for row in free:
        reserved = used[row.part_id]
        instance = next((i for i in available[row.part_id] if i not in reserved),None)
        if instance is None:
            return None
        updated.append(replace(row,instance=instance))
    return updated


def _stock_request(payload, stocks, copies_by_type):
    if copies_by_type == tuple(spec['copies'] for spec in payload['bin_types']):
        return None
    bins, selected = [], []
    for spec, group, copies in zip(payload['bin_types'], stocks, copies_by_type):
        if not copies:
            continue
        bins.append(dict(spec, copies=copies))
        rows = []
        remaining = copies
        for sheet in group:
            take = min(sheet.stock, remaining)
            rows.append(replace(sheet, stock=take))
            remaining -= take
            if not remaining:
                break
        selected.append(rows)
    if len(bins) == 1:
        bins[0].pop('cost', None)
        objective = 'bin-packing-with-leftovers'
    else:
        objective = payload['objective']
    return dict(payload, objective=objective, bin_types=bins), selected


def _cardinal_request(payload, parts, checkpoint):
    """Build a short second search for loaded, uniform stock with free angles."""
    bins = payload['bin_types']
    if len(bins)!=1 or bins[0]['type']!='rectangle' or bins[0]['copies']<2:
        return None
    plate, = bins
    edge = plate['item_bin_minimum_spacing']
    width, height = plate['width']-2*edge, plate['height']-2*edge
    if min(width,height)<=0 or sum(part.area*part.quantity for part in parts)<=width*height:
        return None

    items = []
    has_free_angles = False
    for item in payload['item_types']:
        checkpoint()
        if item['allowed_rotations']==CONTINUOUS_ROTATION:
            # Use the same tolerance-buffered shell that the solver sees.
            xs,ys = zip(*((vertex['x'],vertex['y']) for shape in item.get('shapes',(item,))
                         for vertex in shape['vertices']))
            dx,dy = max(xs)-min(xs),max(ys)-min(ys)
            if max(dx,dy)>max(width,height) or min(dx,dy)>min(width,height):
                return None
            item = dict(item,allowed_rotations=CARDINAL_ROTATIONS)
            has_free_angles = True
        items.append(item)
    return dict(payload,item_types=items) if has_free_angles else None


def _index(value, size):
    if type(value) is not int or not 0 <= value < size:
        raise ValueError('Invalid PackingSolver identifier.')
    return value


def _number(value):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('Invalid PackingSolver coordinate.')
    return value


def _sheet_slots(sheets):
    for sheet in sheets:
        yield from repeat(sheet,sheet.stock)


def _placements(certificate, parts, stocks, origins, *, reflected_axis=None):
    """Rebuild physical sheet and copy identities from the native certificate."""
    stock_counts = Counter()
    copied = Counter()
    slots = [_sheet_slots(group) for group in stocks]
    placements = []
    for row in certificate['bins']:
        bin_id = _index(row['id'],len(stocks))
        copies = row['copies']
        items = row['items']
        if type(copies) is not int or copies < 1 or not isinstance(items,list) or not items:
            raise ValueError('Invalid PackingSolver bin contents.')
        prepared = []
        for pose in items:
            index = _index(pose['id'],len(parts))
            if pose['mirror'] is not False:
                raise ValueError('Reflected PackingSolver placement.')
            angle = _number(pose['angle'])%360
            x,y = _number(pose['x']),_number(pose['y'])
            dx,dy = origins[index]
            cosine,sine = math.cos(math.radians(angle)),math.sin(math.radians(angle))
            prepared.append((parts[index], x-(dx*cosine-dy*sine), y-(dx*sine+dy*cosine), angle))
        quantities = Counter(part.id for part,_,_,_ in prepared)
        if any(copied[part.id]+copies*quantities[part.id] > part.quantity for part,_,_,_ in prepared):
            raise ValueError('PackingSolver quantity exceeds the requested stock.')
        for _ in range(copies):
            sheet = next(slots[bin_id],None)
            if sheet is None:
                raise ValueError('PackingSolver sheet stock exceeded.')
            stock_counts[sheet.id] += 1
            for part,x,y,angle in prepared:
                copied[part.id] += 1
                if reflected_axis=='x':
                    x,angle = sheet.width-x,(-angle)%360
                elif reflected_axis=='y':
                    y,angle = sheet.height-y,(-angle)%360
                placements.append(Placement(part.id,copied[part.id],sheet.id,stock_counts[sheet.id],x,y,angle))
    return placements, copied


def _read_certificate_bytes(stream):
    size = os.fstat(stream.fileno()).st_size
    if size<=CERTIFICATE_LIMIT:
        return stream.read(CERTIFICATE_LIMIT+1)
    if size>CERTIFICATE_RAW_LIMIT:
        raise ValueError('PackingSolver certificate exceeds the size limit.')

    # The pinned CLI writes an indented outline for every copy. Placement
    # validation reconstructs those outlines from our original model.
    with mmap.mmap(stream.fileno(),size,access=mmap.ACCESS_READ) as raw:
        newline = b'\r\n' if raw[:3]==b'{\r\n' else b'\n'
        opening = newline+b'                    "item_shapes": ['+newline
        closing = newline+b'                    ]'
        result = bytearray()
        start = 0
        while True:
            marker = raw.find(opening,start)
            keep = size if marker==-1 else marker+len(opening)
            if len(result)+keep-start>CERTIFICATE_LIMIT:
                raise ValueError('PackingSolver certificate exceeds the size limit.')
            result.extend(raw[start:keep])
            if marker==-1:
                return result
            start = raw.find(closing,keep)
            if start==-1:
                raise ValueError('PackingSolver certificate has an unfinished outline.')


def _reap(process):
    if process.poll() is None:
        process.kill()
    process.wait()


def _logical_cpus_available():
    count = getattr(os,'process_cpu_count',os.cpu_count)() or 1
    if count==1 or sys.platform!='win32':
        return count
    # Python on Windows can return the machine CPU count even for a process
    # restricted by affinity. Only use the mask on a single processor group.
    from ctypes import WinDLL, byref, c_size_t, POINTER
    from ctypes.wintypes import BOOL, HANDLE, WORD
    kernel = WinDLL('kernel32')
    kernel.GetActiveProcessorGroupCount.restype = WORD
    if kernel.GetActiveProcessorGroupCount()!=1:
        return count
    kernel.GetCurrentProcess.restype = HANDLE
    kernel.GetProcessAffinityMask.argtypes = (HANDLE, POINTER(c_size_t), POINTER(c_size_t))
    kernel.GetProcessAffinityMask.restype = BOOL
    process_mask, system_mask = c_size_t(), c_size_t()
    if kernel.GetProcessAffinityMask(kernel.GetCurrentProcess(),byref(process_mask),byref(system_mask)):
        return min(count,process_mask.value.bit_count() or count)
    return count


def _single_logical_cpu():
    return _logical_cpus_available()==1


@dataclass
class _NativeLayout:
    project: Project
    parts: list
    placements: list
    counts: Counter

    def contender(self, incumbent, stop):
        if not self.placements or (stop is not None and stop.is_set()):
            return None
        try:
            part_ids = {part.id for part in self.parts}
            previous = [p for p in incumbent.placements if p.part_id in part_ids]
            if len(self.placements)<len(previous) or self.placements==previous:
                return None
            unplaced = [key for key in incumbent.unplaced if key not in part_ids]
            unplaced.extend(part.id for part in self.parts for _ in range(part.quantity-self.counts[part.id]))
            combined = replace(incumbent,
                               placements=[p for p in incumbent.placements if p.part_id not in part_ids]+self.placements,
                               unplaced=unplaced)
            validate_result(self.project,combined,complete=False,stop=stop)
            return combined
        except InterruptedError:
            return None
        except (OSError,ValueError,KeyError,IndexError,TypeError,OverflowError,GEOSException) as error:
            LOGGER.warning('PackingSolver certificate rejected: %s', error)
            return None


@dataclass
class _Search:
    project: Project
    parts: list
    stocks: list
    origins: list
    certificate: Path
    process: subprocess.Popen
    stage_expired: bool = False
    reflected_axis: str | None = None

    def completed_workers(self):
        return () if self.process.poll() is None else (self,)

    def _certificate_result(self, *, stopping=False):
        try:
            def read():
                with self.certificate.open('rb') as stream:
                    return _read_certificate_bytes(stream)
            data = filesystem_call(read)
            if len(data)>CERTIFICATE_LIMIT:
                raise ValueError('PackingSolver certificate exceeds the size limit.')
            certificate = json.loads(data)
            if certificate is not None:
                return _placements(certificate,self.parts,self.stocks,self.origins,
                                   reflected_axis=self.reflected_axis)
        except FileNotFoundError:
            pass
        except (OSError,ValueError,KeyError,IndexError,TypeError,OverflowError,GEOSException) as error:
            log = LOGGER.debug if stopping else LOGGER.warning
            log('PackingSolver certificate could not be read: %s',error)
        return None

    def meets_group_area_bound(self):
        """Use certificate counts only to schedule a possible retry."""
        certificate = self._certificate_result() if self.process.returncode==0 else None
        if certificate is None:
            return False
        rows,counts = certificate
        if any(counts[part.id]!=part.quantity for part in self.parts):
            return False
        load = sum(part.area*part.quantity for part in self.parts)
        sheets = { (row.sheet_id,row.sheet_number) for row in rows }
        return len(sheets)<=math.ceil(load/self.stocks[0][0].area)

    def contender(self, incumbent, stop):
        if stop is not None and stop.is_set():
            return None
        # At the deadline the native solver may have published an earlier
        # certificate. Reap the writer before opening its last snapshot.
        stopping = self.process.poll() is None
        if stopping:
            _reap(self.process)
        elif self.process.returncode and not self.stage_expired:
            LOGGER.warning('PackingSolver exited with code %s', self.process.returncode)
            return None
        certificate = self._certificate_result(stopping=stopping or self.stage_expired)
        if certificate is None:
            return None
        return _NativeLayout(self.project,self.parts,*certificate).contender(incumbent,stop)


@dataclass
class _Portfolio:
    first: _Search
    followup: Future
    finished: Event

    def _finish(self):
        self.finished.set()
        return self.followup.result()

    def completed_workers(self):
        workers = self.first.completed_workers()
        if self.followup.done():
            second = self.followup.result()
            if second is not None:
                workers += second.completed_workers()
        return workers

    def contender(self, incumbent, stop):
        second = self._finish()
        candidate = self.first.contender(incumbent,stop)
        if second is None:
            return candidate
        other = second.contender(incumbent,stop)
        if candidate is None or (other is not None and
                layout_rank(self.first.project,other)<layout_rank(self.first.project,candidate)):
            return other
        return candidate

    def close(self):
        second = self._finish()
        if second is not None:
            _reap(second.process)


@dataclass
class _GroupPortfolio:
    future: Future | None
    finished: Event
    workers: list[_Search]
    probe_tasks: list[Future] = field(default_factory=list)
    layouts: list[_NativeLayout] = field(default_factory=list)

    def _finish(self):
        self.finished.set()
        if self.future is not None:
            self.future.result()
        for task in self.probe_tasks:
            task.result()

    def completed_workers(self):
        # Compare the reflected result after the primary plan finishes refining.
        return tuple(worker for worker in tuple(self.workers)
                     if worker.reflected_axis is None and worker.process.poll() is not None)+tuple(self.layouts)

    def contender(self, incumbent, stop):
        self._finish()
        candidates = (*self.workers,*self.layouts)
        if not candidates or (stop is not None and stop.is_set()):
            return None
        project = candidates[0].project
        winner, score = incumbent, layout_rank(project,incumbent)
        for worker in candidates:
            proposal = worker.contender(winner,stop)
            if proposal is None:
                continue
            rank = layout_rank(project,proposal)
            if rank<score:
                winner,score = proposal,rank
        return winner if winner is not incumbent else None

    def close(self):
        try:
            self._finish()
        finally:
            for worker in self.workers:
                _reap(worker.process)


def _cleanup(temporary):
    try:
        filesystem_call(temporary.cleanup,retry_not_empty=True)
    except OSError as error:
        LOGGER.warning('PackingSolver temporary files could not be removed: %s', error)


@contextmanager
def search(project, deadline, stop=None):
    """Run independent native searches within the absolute job deadline."""
    job = None

    def checkpoint(minimum=2.5):
        if deadline-time.monotonic()<minimum or (stop is not None and stop.is_set()):
            raise InterruptedError()

    def launch(payload, name, parts, stocks, origins, cap, *, minimum=2.5, deadline_fraction=.75,
               reflected_axis=None, low_priority=False, final_certificate_only=False):
        request = folder/f'{name}-input.json'
        certificate = folder/f'{name}-solution.json'
        request.write_text(json.dumps(payload,allow_nan=False),encoding='utf-8')
        checkpoint(minimum)
        seconds = min(cap,deadline_fraction*(deadline-time.monotonic()))
        creationflags = getattr(subprocess,'CREATE_NO_WINDOW',0)
        if reflected_axis is not None or low_priority:
            creationflags |= getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)
        command = [str(executable),'--input',request.name,
            '--certificate',certificate.name,'--time-limit',f'{seconds:.6f}',
            '--seed',str(project.options.seed),'--verbosity-level','0']
        if final_certificate_only:
            command.append('--only-write-at-the-end')
        process = subprocess.Popen(command,cwd=folder,stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=creationflags)
        return _Search(project,parts,stocks,origins,certificate,process,reflected_axis=reflected_axis)

    def await_exit(worker, finished, until=deadline):
        while worker.process.poll() is None:
            if finished.wait(.04) or time.monotonic()>=until or (stop is not None and stop.is_set()):
                return False
        return True

    def follow(first, finished, native_deadline, payload):
        if not await_exit(first,finished):
            return None
        # Keep both certificates and use the remainder for the full request.
        remaining = native_deadline-time.monotonic()
        if not finished.is_set() and remaining>=.8:
            try:
                checkpoint(1.)
                return launch(payload,'full',first.parts,first.stocks,first.origins,remaining,minimum=1.)
            except InterruptedError:
                pass
            except OSError as error:
                LOGGER.warning('PackingSolver full search could not start: %s', error)
        return None

    def launch_stock(name, parts, target, origins, seconds):
        restricted, selected = target
        try:
            return launch(name=name,payload=restricted,parts=parts,stocks=selected,origins=origins,
                          cap=seconds,minimum=.8,deadline_fraction=1.)
        except OSError as error:
            LOGGER.warning('PackingSolver limited stock search could not start: %s',error)
            return None

    def finish_stock_probe(worker, finished, limit):
        if await_exit(worker,finished,limit):
            return True
        if finished.is_set() or time.monotonic()>=deadline or (stop is not None and stop.is_set()):
            return False
        # PackingSolver can finish an internal operation beyond its search time
        # allowance. Reclaim this optional slot and retain any complete file.
        worker.stage_expired = True
        _reap(worker.process)
        return True

    def run_reflected_stock(job,parts,sheets,until):
        def check():
            checkpoint(.8)
            if job.finished.is_set() or until-time.monotonic()<.8:
                raise InterruptedError()

        try:
            # Let the primary worker begin building its own layout first.
            if job.finished.wait(REFLECTED_STOCK_DELAY):
                return
            sheet, = sheets
            axis = 'y' if sheet.width>=sheet.height else 'x'
            request,bins,offsets = _request(project,parts,sheets,check,reflected_axis=axis)
            check()
            duration = min(4.,until-time.monotonic())
            second = launch(request,'reflected',parts,bins,offsets,duration,
                            minimum=.8,deadline_fraction=1.,reflected_axis=axis)
            job.workers.append(second)
            finish_stock_probe(second,job.finished,min(until,time.monotonic()+duration+.5))
        except InterruptedError:
            pass
        except (OSError,ValueError,GEOSException) as error:
            LOGGER.debug('PackingSolver reflected stock search could not continue: %s',error)

    def run_partition(job, name, request, demand, stock, origins, allocated, until, *,
                      low_priority=False, exit_grace=PARTITION_EXIT_GRACE, final_certificate_only=False):
        checkpoint(.8)
        if job.finished.is_set() or time.monotonic()>=until-.8:
            raise InterruptedError()
        duration = min(allocated,until-time.monotonic())
        worker = launch(request,name,demand,stock,origins,duration,minimum=.8,deadline_fraction=1.,
                        low_priority=low_priority,final_certificate_only=final_certificate_only)
        try:
            limit = min(until,time.monotonic()+duration+exit_grace)
            if finish_stock_probe(worker,job.finished,limit) and (worker.process.returncode==0 or worker.stage_expired):
                return worker._certificate_result(stopping=worker.stage_expired)
        finally:
            _reap(worker.process)
        return None

    def run_opening_pairs(job,parts,sheets,until):
        from .opening_pairs import build_pairs, expand_pairs

        def check_job():
            checkpoint(.8)
            if job.finished.is_set():
                raise InterruptedError()

        def check_preparation():
            check_job()
            if until-time.monotonic()<.8:
                raise InterruptedError()

        try:
            if job.finished.wait(1.):
                return
            paired,templates = build_pairs(project.options,parts,check_preparation)
            if not templates:
                return
            request,stock,origins = _request(project,paired,sheets,check_preparation)
            # Reserve time for the final certificate of curved compound parts.
            # Writing intermediate certificates competes with the search.
            exit_grace = 5.
            allowance = min(16.,until-time.monotonic()-exit_grace)
            if allowance<4.:
                return
            candidate = run_partition(job,'part-in-part',request,paired,stock,origins,allowance,until,
                                      low_priority=True,exit_grace=exit_grace,final_certificate_only=True)
            if candidate is not None:
                rows,counts = expand_pairs(candidate[0],templates,check_job)
                job.layouts.append(_NativeLayout(project,parts,rows,counts))
                if all(candidate[1][part.id]==part.quantity for part in paired):
                    compact_opening_sheet(job,parts,paired,templates,candidate[0],check_job)
        except InterruptedError:
            pass
        except (OSError,ValueError,GEOSException) as error:
            LOGGER.debug('PackingSolver part-in-part search could not continue: %s',error)

    def compact_opening_sheet(job,parts,paired,templates,native_rows,check):
        from .opening_pairs import expand_pairs

        until = deadline-1.
        if until-time.monotonic()<4.:
            return
        strip = _shortest_occupied_strip(project,paired,native_rows,check)
        if strip is None:
            return
        sheet,number,axis,tail = strip
        counts = Counter(row.part_id for row in tail)
        demand = [replace(part,quantity=counts[part.id]) for part in paired if counts[part.id]]
        request,stock,origins = _request(project,demand,[sheet],check)
        request['bin_types'][0]['copies'] = 1
        request['objective'] = 'open-dimension-'+axis
        allowance = min(6.,until-time.monotonic()-1.5)
        if allowance<2.5:
            return
        candidate = run_partition(job,'part-in-part-strip',request,demand,stock,origins,allowance,until,
                                  low_priority=True)
        if candidate is None or candidate[1]!=counts:
            return
        replaced = [row for row in native_rows if (row.sheet_id,row.sheet_number)!=(sheet.id,number)]
        replaced.extend(replace(row,sheet_number=number) for row in candidate[0])
        rows,counts = expand_pairs(replaced,templates,check)
        job.layouts.append(_NativeLayout(project,parts,rows,counts))

    def split_stock(job, parts, sheets, allowance, prefix='partition', *, first_pass=False, previous=None):
        until = min(deadline,time.monotonic()+allowance)
        seconds = min(2.8,(allowance-.8)/2)
        layouts = []

        def check():
            checkpoint(.8)
            if job.finished.is_set() or time.monotonic()>=until-.8:
                raise InterruptedError()

        def pack(name, demand, sheet, profits, allocated):
            check()
            request,stock,origins = _request(project,demand,[sheet],check)
            request['objective'] = 'knapsack'
            for spec,profit in zip(request['item_types'],profits):
                spec['profit'] = profit
            return run_partition(job,name,request,demand,stock,origins,allocated,until)

        def make_layout(index, first, second, profits, area_value, first_seconds=seconds):
            label = f'{prefix}-{index}'
            packed = pack(label+'-first',parts,first,profits,first_seconds)
            if packed is None:
                return None
            rows,counts = packed
            needed = [replace(p,quantity=p.quantity-counts[p.id]) for p in parts if p.quantity>counts[p.id]]
            if needed:
                try:
                    rest = pack(label+'-second',needed,second,[p.area if area_value else 1. for p in needed],
                                seconds)
                except InterruptedError:
                    rest = None
                if rest is not None:
                    extra,more = rest
                    rows += [replace(row,instance=row.instance+counts[row.part_id]) for row in extra]
                    counts += more
            layout = _NativeLayout(project,parts,rows,counts)
            job.layouts.append(layout)
            layouts.append(layout)
            return layout

        def retry(index, first, second, layout, profits):
            boosted = [value*1.35 if layout.counts[p.id]<p.quantity else value
                       for value,p in zip(profits,parts)]
            return make_layout(2,first,second,boosted,index==1)

        def complete(layout):
            if layout is None or any(layout.counts[p.id]!=p.quantity for p in parts):
                return False
            missing = [p.id for p in project.parts for _ in range(p.quantity)]
            empty = Result(project.fingerprint(),[],missing,'PackingSolver','',0.,0,'')
            return layout.contender(empty,stop) is not None

        offered_repair = False
        try:
            # Preserve a complete incumbent while partitioning hard orders with
            # independent single-sheet knapsacks. The first values favor hard
            # spans. The second pass tests copy count and material area.
            profits = []
            for part in parts:
                check()
                left,bottom,right,top = part.polygon.bounds
                profits.append(math.sqrt(part.area)*max(right-left,top-bottom))
            small,large = sorted(sheets,key=lambda sheet:sheet.area)
            demand_area = sum(part.area*part.quantity for part in parts)
            # A dense order benefits from having the larger plate available
            # for the remainder and from rebalancing this split early.
            dense = demand_area >= .75*(small.area+large.area)
            profiles = ((1,small,large),(0,large,small)) if dense else ((0,large,small),(1,small,large))
            if previous is not None:
                index,first,second = profiles[0]
                layout = retry(index,first,second,previous,profits)
                if not complete(layout):
                    repair_partition(job,layouts,parts,until)
                return layout
            winner = None
            retried = False
            for index,first,second in profiles[:1] if first_pass else profiles:
                if winner is not None and until-time.monotonic()<2*seconds:
                    break
                first_seconds = (max(seconds,min(4.,.42*allowance))
                                 if not dense and index==0 else seconds)
                layout = make_layout(index,first,second,profits,index==1,first_seconds)
                if layout is None:
                    continue
                if complete(layout):
                    return layout
                if first_pass:
                    break
                if dense and index==1 and until-time.monotonic()>=4*seconds:
                    retried = True
                    if complete(retry(index,first,second,layout,profits)):
                        return
                if dense and index==1:
                    offered_repair = True
                    if repair_partition(job,layouts,parts,until):
                        return
                # A larger second plate gives the remaining copies more room.
                rank = len(layout.placements),second.area
                if winner is None or rank>winner[0]:
                    winner = rank,index,first,second,layout
            if not retried and winner is not None and until-time.monotonic()>=2*seconds:
                _,index,first,second,layout = winner
                # Correct the value of the items left out by the best split.
                # The original certificates remain available to the caller.
                retry(index,first,second,layout,profits)
        except InterruptedError:
            pass
        except (OSError,ValueError,GEOSException) as error:
            LOGGER.warning('PackingSolver two-sheet search could not continue: %s',error)
        if not offered_repair:
            repair_partition(job,layouts,parts,until)
        return max(layouts,key=lambda layout:len(layout.placements),default=None)

    def repack_plate(job,layout,sheets,prefix,until):
        def check():
            checkpoint(.8)
            if job.finished.is_set() or time.monotonic()>=until-.8:
                raise InterruptedError()

        grouped = defaultdict(list)
        for row in layout.placements:
            grouped[row.sheet_id].append(row)
        if len(grouped)!=2:
            return None
        sheet = min(sheets,key=lambda row:len(grouped[row.id]))
        existing = grouped[sheet.id]
        if len(existing)<12:
            return None
        counts = Counter(row.part_id for row in existing)
        demand = [replace(part,quantity=part.quantity-layout.counts[part.id]+counts[part.id])
                  for part in layout.parts if part.quantity>layout.counts[part.id]-counts[part.id]]
        centers = {part.id:tuple(part.polygon.centroid.coords[0]) for part in demand}

        def center_x(row):
            check()
            angle = math.radians(row.angle)
            x,y = centers[row.part_id]
            return row.x+x*math.cos(angle)-y*math.sin(angle)

        locked = sorted(existing,key=center_x)[:int(.72*len(existing))]
        request,stocks,origins = _fixed_stock_request(project,demand,sheet,locked,check)
        solved = run_partition(job,prefix+'-fixed',request,demand,stocks,origins,1.8,until)
        if solved is None or len(solved[0])<=len(existing):
            return None
        retained = [row for row in layout.placements if row.sheet_id!=sheet.id]
        placements = _keep_fixed_copies(layout.parts,retained,locked,solved[0])
        if placements is None:
            return None
        counts = Counter(row.part_id for row in placements)
        missing = [part.id for part in project.parts for _ in range(part.quantity-counts[part.id])]
        test = Result(project.fingerprint(),placements,missing,'PackingSolver','',0.,0,'')
        validate_result(project,test,complete=False,stop=stop)
        return _NativeLayout(project,layout.parts,placements,counts)

    def repair_partition(job,layouts,parts,until):
        now = time.monotonic()
        repair_limit = min(until,now+(4. if options.quality=='Yüksek' else 2.4))
        if layouts and repair_limit-now>=.5 and not job.finished.is_set():
            def check_repair():
                if time.monotonic()>=repair_limit or job.finished.is_set() or (stop is not None and stop.is_set()):
                    raise InterruptedError()

            try:
                from .local_repair import repair_unplaced
                demand = [p.id for p in project.parts for _ in range(p.quantity)]
                seed = Result(project.fingerprint(),[],demand,'PackingSolver','',0.,0,'')
                areas = {p.id:p.area for p in parts}

                def repair_rank(layout):
                    # Keep every original plan for the final comparison. At
                    # equal counts, repair the layout with an easier first gap.
                    smallest = min((areas[p.id] for p in parts if layout.counts[p.id]<p.quantity),
                                   default=0.)
                    return -len(layout.placements),smallest

                for layout in sorted(layouts,key=repair_rank):
                    check_repair()
                    proposal = layout.contender(seed,stop)
                    if proposal is not None:
                        seed = proposal
                        break
                if seed.placements and seed.unplaced:
                    for proposal in repair_unplaced(project,seed,check_repair,stop):
                        counts = Counter(p.part_id for p in proposal.placements)
                        improved = _NativeLayout(project,parts,proposal.placements,counts)
                        job.layouts.append(improved)
                        layouts.append(improved)
                        if all(counts[p.id]==p.quantity for p in parts):
                            return True
            except InterruptedError:
                pass
            except (OSError,ValueError,OverflowError,GEOSException) as error:
                LOGGER.warning('PackingSolver local repair could not continue: %s',error)
        return False

    def two_stock_portfolio(job, parts, sheets, payload, stocks, origins, allowance):
        until = min(deadline,time.monotonic()+allowance)
        # Two native irregular searches can exhaust the same CPU cores before
        # either writes a layout. Give the individual plates their own time
        # first, then use the remaining native time for the full request.
        split_stock(job,parts,sheets,allowance-1.8)
        remaining = until-time.monotonic()
        if remaining>=.8 and not job.finished.is_set():
            try:
                worker = launch(payload,'full',parts,stocks,origins,remaining,minimum=.8,deadline_fraction=1.)
                job.workers.append(worker)
            except InterruptedError:
                pass
            except OSError as error:
                LOGGER.warning('PackingSolver full search could not start: %s', error)

    def widen_stock(first, primary, target, name, finished, workers, cap, until, first_limit, bounded):
        def check(limit=until):
            checkpoint(.8)
            if finished.is_set() or limit-time.monotonic()<.8:
                raise InterruptedError()

        def complete(worker, max_sheets):
            if worker.process.poll()!=0 and not worker.stage_expired:
                return False
            candidate = worker.contender(empty,finished)
            return (candidate is not None and part_ids.isdisjoint(candidate.unplaced)
                    and len({(p.sheet_id,p.sheet_number) for p in candidate.placements})<=max_sheets)

        try:
            if not finish_stock_probe(first,finished,first_limit) or target is None:
                return
            check()
            # Confirm the cheaper plan before omitting the larger plates.
            missing = [p.id for p in project.parts for _ in range(p.quantity)]
            empty = Result(project.fingerprint(),[],missing,'PackingSolver','',0.,0,'')
            part_ids = {p.id for p in first.parts}
            restricted, selected = target
            max_sheets = sum(spec['copies'] for spec in restricted['bin_types'])
            if complete(first,max_sheets):
                return
            check()
            cardinal = _cardinal_request(restricted,first.parts,check) if free_angles else None
            seconds = min(3.25, cap * .4, until-time.monotonic())
            wider = None
            if seconds >= 1.:
                wider = launch_stock(name,first.parts,(cardinal or restricted,selected),first.origins,seconds)
                if wider is not None:
                    workers.append(wider)
                    limit = min(until,time.monotonic()+seconds+STOCK_PROBE_EXIT_GRACE) if bounded else deadline
                    if not finish_stock_probe(wider,finished,limit):
                        return

            # Saving a plate outranks improving the edge strip. The alternate
            # objective is safe for one stock format because order is immaterial.
            if options.quality!='Hızlı' or len(restricted['bin_types'])!=1:
                return
            retry_until = deadline if options.seconds is None and len(groups)==1 else until
            check(retry_until)
            if (wider is not None and complete(wider,max_sheets)) or complete(primary,max_sheets):
                return
            seconds = min(3.25,retry_until-time.monotonic())
            if seconds >= 1.:
                count_request = dict(cardinal or restricted,objective='bin-packing')
                worker = launch_stock(name+'-count',first.parts,(count_request,selected),first.origins,seconds)
                if worker is not None:
                    workers.append(worker)
                    limit = min(retry_until,time.monotonic()+seconds+STOCK_PROBE_EXIT_GRACE) if bounded else deadline
                    finish_stock_probe(worker,finished,limit)
        except InterruptedError:
            pass
        except (OSError,ValueError,GEOSException) as error:
            LOGGER.warning('PackingSolver larger stock search could not start: %s',error)

    def launch_stock_probe(name, parts, payload, stocks, origins, cap, check, job, primary, *, bounded=False):
        seconds = min(1.8, cap * .24)
        if seconds < .9:
            return None
        started = time.monotonic()
        plan = minimum_stock_plan(project.options,parts,stocks,check)
        if plan is None:
            return None
        target = _stock_request(payload,stocks,plan.copies)
        if target is None:
            return None
        probe = launch_stock(name,parts,target,origins,seconds)
        if probe is not None:
            job.workers.append(probe)
            wider = (_stock_request(payload,stocks,plan.largest_first)
                     if plan.largest_first!=plan.copies else None)
            if wider is not None or bounded:
                until = min(deadline,started+cap)
                first_limit = min(until,time.monotonic()+seconds+STOCK_PROBE_EXIT_GRACE) if bounded else deadline
                task = probe_executor.submit(widen_stock,probe,primary,wider,name+'-larger',
                                             job.finished,job.workers,cap,until,first_limit,bounded)
                job.probe_tasks.append(task)
        return probe

    def portfolio(groups, job, allowance, probe_budget, pairing):
        # Complete a first pass over independent stocks before spending
        # time on additional rotation searches for any one group.
        def probe_check():
            checkpoint(.8)
            if job.finished.is_set():
                raise InterruptedError()

        def check():
            probe_check()
            if allowance<.8:
                raise InterruptedError()

        fast_probes = options.quality=='Hızlı' and options.seconds is None
        serial_probes = fast_probes and _single_logical_cpu()
        active_probe = None
        queued_probes = deque()

        def probe_slot_free():
            return ((active_probe is None or active_probe.process.poll() is not None)
                    and (not job.probe_tasks or job.probe_tasks[-1].done()))

        def start_fast_probe(args):
            nonlocal active_probe
            name,parts,payload,stocks,origins,worker = args
            probe_check()
            seconds = min(probe_budget,deadline-time.monotonic())
            active_probe = launch_stock_probe(name,parts,payload,stocks,origins,seconds,probe_check,job,worker,
                                              bounded=True)

        def run(name,payload,parts,stocks,origins,seconds,*,probe_name=None):
            nonlocal active_probe
            check()
            started = time.monotonic()
            worker = launch(payload,name,parts,stocks,origins,seconds,minimum=.8,deadline_fraction=1.)
            job.workers.append(worker)
            if probe_name is not None and len(stocks)>1:
                if fast_probes:
                    queued_probes.append((probe_name,parts,payload,stocks,origins,worker))
                    if not serial_probes and probe_slot_free():
                        start_fast_probe(queued_probes.popleft())
                elif probe_slot_free():
                    active_probe = launch_stock_probe(probe_name,parts,payload,stocks,origins,seconds,check,job,worker)
            # A worker can overrun its own timer while finishing a geometric
            # operation. Retire it with its latest certificate before the
            # remaining material groups lose their share of the job.
            limit = min(deadline,started+seconds+GROUP_EXIT_GRACE)
            if not finish_stock_probe(worker,job.finished,limit):
                raise InterruptedError()
            return worker,min(seconds,time.monotonic()-started)

        retry = []
        rescue = []
        corrections = []
        served_pairs = []
        try:
            for index,(parts,sheets) in enumerate(groups):
                check()
                cap = min(allowance,max(.8,allowance/(len(groups)-index)))
                try:
                    payload,stocks,origins = _request(project,parts,sheets,check,allow_partial=True)
                    if cap>=PARTITION_START_SECONDS and index in pairing:
                        started = time.monotonic()
                        layout = split_stock(job,parts,sheets,cap,f'g{index}-partition',first_pass=True)
                        served_pairs.append((index,parts,sheets))
                        allowance -= min(cap,time.monotonic()-started)
                        if layout is not None:
                            missing = sum(p.quantity-layout.counts[p.id] for p in parts)
                            if missing:
                                corrections.append((missing,index,parts,sheets,layout))
                        retry.append((index,payload,parts,stocks,origins))
                        continue
                    cardinal = _cardinal_request(payload,parts,check) if free_angles else None
                    if cardinal is not None:
                        worker,spent = run(f'g{index}-cardinal',cardinal,parts,stocks,origins,min(2.25,cap))
                        if project.options.seconds is None and not worker.meets_group_area_bound():
                            rescue.append((index,cardinal,parts,stocks,origins))
                        retry.append((index,payload,parts,stocks,origins))
                    else:
                        _,spent = run(f'g{index}-full',payload,parts,stocks,origins,cap,probe_name=f'g{index}-stock')
                    allowance -= spent
                except InterruptedError:
                    raise
                except (OSError,ValueError,GEOSException) as error:
                    LOGGER.warning('PackingSolver group search could not start: %s',error)
            for group,payload,parts,stocks,origins in rescue:
                check()
                cap = min(4.5,allowance*.55)
                if cap<1.5:
                    break
                try:
                    _,spent = run(f'g{group}-cardinal-retry',payload,parts,stocks,origins,cap)
                    allowance -= spent
                except InterruptedError:
                    raise
                except OSError as error:
                    LOGGER.warning('PackingSolver group retry could not start: %s',error)
            # Give every group a first layout before refining larger shortfalls.
            corrections.sort(key=lambda item:item[0],reverse=True)
            for offset,(_,index,parts,sheets,layout) in enumerate(corrections):
                check()
                if allowance<6.:
                    break
                cap = max(6.,allowance/(len(corrections)-offset))
                started = time.monotonic()
                split_stock(job,parts,sheets,cap,f'g{index}-partition',previous=layout)
                allowance -= min(cap,time.monotonic()-started)
            for index,(group,payload,parts,stocks,origins) in enumerate(retry):
                check()
                cap = min(allowance,max(.8,allowance/(len(retry)-index)))
                try:
                    _,spent = run(f'g{group}-full',payload,parts,stocks,origins,cap)
                    allowance -= spent
                except InterruptedError:
                    raise
                except OSError as error:
                    LOGGER.warning('PackingSolver continuous group search could not start: %s',error)
        except InterruptedError:
            pass
        # Use the job time left after the main portfolio, keeping its best
        # layouts available even if a local reflow misses the deadline.
        choices = []
        for index,parts,sheets in served_pairs:
            best = max((layout for layout in reversed(job.layouts) if layout.parts is parts),
                       key=lambda layout:len(layout.placements),default=None)
            if best is not None:
                missing = sum(part.quantity-best.counts[part.id] for part in parts)
                if missing:
                    choices.append((missing,index,best,sheets))
        for _,index,best,sheets in sorted(choices,key=lambda item:item[0],reverse=True):
            now = time.monotonic()
            if deadline-now<2.8 or job.finished.is_set():
                break
            try:
                repaired = repack_plate(job,best,sheets,f'g{index}-partition',now+2.8)
                if repaired is not None:
                    job.layouts.append(repaired)
            except InterruptedError:
                break
            except (OSError,ValueError,GEOSException) as error:
                LOGGER.debug('PackingSolver fixed-item repair could not continue: %s',error)
        for args in queued_probes:
            try:
                while not probe_slot_free():
                    if job.finished.wait(.04):
                        return
                    probe_check()
                start_fast_probe(args)
            except InterruptedError:
                break
            except (OSError,ValueError,GEOSException) as error:
                LOGGER.warning('PackingSolver queued stock search could not start: %s',error)

    with ExitStack() as resources:
        try:
            if deadline-time.monotonic() >= 3 and (stop is None or not stop.is_set()):
                executable = executable_path()
                if executable is not None:
                    groups = _groups(project,checkpoint)
                    if groups:
                        checkpoint()
                        temporary = TemporaryDirectory(prefix='gokworks-packingsolver-')
                        resources.callback(_cleanup,temporary)
                        folder = Path(temporary.name)
                        cap = {'Hızlı':5.,'Dengeli':15.,'Yüksek':30.}[project.options.quality]
                        options = project.options
                        free_angles = options.rotation and options.angles is None and not options.grain_locked
                        probe_executor = resources.enter_context(ThreadPoolExecutor(max_workers=1))
                        if len(groups)>1:
                            executor = resources.enter_context(ThreadPoolExecutor(max_workers=1))
                            pairing = {i for i,(parts,sheets) in enumerate(groups)
                                       if options.quality!='Hızlı' and _stock_pair(parts,sheets)}
                            group_cap = cap
                            if pairing:
                                # Include time for every primary group and for
                                # the second sheet of each restricted pair.
                                group_cap = max(cap,min(45.,PARTITION_START_SECONDS*len(groups)+3.25*len(pairing)))
                            allowance = min(group_cap,.75*(deadline-time.monotonic()))
                            job = _GroupPortfolio(None,Event(),[])
                            job.future = executor.submit(portfolio,groups,job,allowance,cap,pairing)
                            resources.callback(job.close)
                        else:
                            (parts,sheets), = groups
                            payload,stocks,origins = _request(project,parts,sheets,checkpoint,allow_partial=True)
                            single_stock = len(project.sheets)==len(sheets)==1 and sheets[0].stock==1
                            now = time.monotonic()
                            allowance = min(cap,.75*(deadline-now))
                            native_deadline = now+allowance
                            probe_cap = min(2.25,.55*allowance)
                            paired = (options.quality!='Hızlı' and allowance>=PARTITION_START_SECONDS
                                      and _stock_pair(parts,sheets))
                            long_single = (single_stock and not free_angles and allowance>=6.
                                           and sheets[0].geometry is None
                                           and max(sheets[0].width,sheets[0].height)>=3*min(sheets[0].width,sheets[0].height)
                                           and sum(p.area*p.quantity for p in parts)<=.6*sheets[0].area
                                           and _logical_cpus_available()>=8)
                            cardinal = (_cardinal_request(payload,parts,checkpoint)
                                        if not paired and probe_cap>=1.5 and free_angles else None)
                            opening_search = (not paired and not long_single and not free_angles and allowance>=10.
                                              and len(stocks)==1 and payload['bin_types'][0]['type']=='rectangle'
                                              and _logical_cpus_available()>=8
                                              and any(shape.get('holes') for item in payload['item_types']
                                                      for shape in item.get('shapes',(item,))))
                            if paired:
                                job = _GroupPortfolio(None,Event(),[])
                                partition_allowance = min(max(cap,22.5),.75*(deadline-time.monotonic()))
                                job.future = probe_executor.submit(two_stock_portfolio,job,parts,sheets,
                                                                  payload,stocks,origins,partition_allowance)
                                resources.callback(job.close)
                            elif long_single:
                                primary = launch(payload,'full',parts,stocks,origins,cap)
                                job = _GroupPortfolio(None,Event(),[primary])
                                resources.callback(job.close)
                                job.future = probe_executor.submit(run_reflected_stock,job,parts,sheets,native_deadline)
                            elif cardinal is None:
                                job = launch(payload,'full',parts,stocks,origins,cap)
                                if len(stocks)>1:
                                    portfolio_job = _GroupPortfolio(None,Event(),[job])
                                    resources.callback(portfolio_job.close)
                                    if launch_stock_probe('stock',parts,payload,stocks,origins,
                                                          allowance,checkpoint,portfolio_job,job) is not None:
                                        job = portfolio_job
                                elif opening_search:
                                    job = _GroupPortfolio(None,Event(),[job])
                                    resources.callback(job.close)
                                    until = min(deadline-1.,time.monotonic()+26.)
                                    job.future = probe_executor.submit(run_opening_pairs,job,parts,sheets,until)
                                else:
                                    resources.callback(_reap,job.process)
                            else:
                                first = launch(cardinal,'cardinal',parts,stocks,origins,probe_cap)
                                resources.callback(_reap,first.process)
                                finished = Event()
                                executor = resources.enter_context(ThreadPoolExecutor(max_workers=1))
                                job = _Portfolio(first,executor.submit(follow,first,finished,native_deadline,payload),finished)
                                resources.callback(job.close)
        except InterruptedError:
            pass
        except (OSError, ValueError, GEOSException) as error:
            LOGGER.warning('PackingSolver could not start: %s', error)
        yield job
