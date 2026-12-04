"""Build ordered, kerf-compensated passes for an already nested sheet."""

from collections import defaultdict, deque
from dataclasses import dataclass
from math import asin, cos, dist, isfinite, pi, radians, sin

from shapely.geometry import LineString, MultiLineString, Polygon
from shapely.strtree import STRtree

from modules.nesting.cut_advice import MAX_TABS
from modules.nesting.geometry import placed, polygons
from modules.nesting.validation import validate_result

from .toolpath_geometry import CHECK_ERROR, EPS, Curve, lead, lead_at, offset_track
from .toolpath_shared import retained_spans, shared_cuts, split_interval


@dataclass(frozen=True)
class CutSettings:
    lead_in: str = 'off'
    lead_out: str = 'off'
    lead_size: float = 2.
    tabs: int = 0
    tab_width: float = 1.
    common_line: bool = False
    common_shift: float = .01
    heat_distance: float = 35.
    rapid_speed: float | None = None

    def __post_init__(self):
        if any(style not in ('off','line','arc') for style in (self.lead_in,self.lead_out)):
            raise ValueError('Giriş ve çıkış tipi kapalı, çizgi veya yay olmalı.')
        if type(self.tabs) is not int or not 0<=self.tabs<=MAX_TABS:
            raise ValueError(f'Mikro bağlantı sayısı 0–{MAX_TABS} arasında olmalı.')
        if type(self.common_line) is not bool:
            raise ValueError('Ortak kesim seçimi geçersiz.')
        if not isfinite(self.common_shift) or self.common_shift<0:
            raise ValueError('Ortak hat kayma toleransı negatif olamaz.')
        positive = [self.lead_size,self.tab_width]
        if self.rapid_speed is not None:
            positive.append(self.rapid_speed)
        if any(not isfinite(value) or value<=0 for value in positive):
            raise ValueError('Giriş/çıkış boyu, bağlantı genişliği ve girildiyse boş hareket hızı pozitif olmalı.')
        if not isfinite(self.heat_distance) or self.heat_distance<0:
            raise ValueError('Isı ayırma mesafesi negatif olamaz.')


@dataclass(frozen=True)
class Pass:
    kind: str
    owners: tuple[int, ...]
    strokes: tuple[tuple[str, Curve], ...]

    @property
    def start(self):
        return self.strokes[0][1].start

    @property
    def end(self):
        return self.strokes[-1][1].end

    @property
    def length(self):
        return sum(path.length for _,path in self.strokes)


@dataclass(frozen=True)
class SheetPlan:
    passes: tuple[Pass, ...]
    shared_mm: float
    tab_count: int

    @property
    def cut_mm(self):
        return sum(cut.length for cut in self.passes)

    @property
    def rapid_mm(self):
        origins = [(0.,0.),*(cut.end for cut in self.passes)]
        return sum(dist(origin,cut.start) for origin,cut in zip(origins,self.passes))


def _world_circles(part, placement, source):
    angle = radians(placement.angle)
    c,s = cos(angle),sin(angle)
    for (x,y),radius in source.get(part.id,()):
        y = -y if placement.mirrored else y
        yield ((placement.x+c*x-s*y,placement.y+s*x+c*y),radius)


def _match_circle(coords, candidates, tolerance):
    for center,radius in candidates:
        if (all(abs(dist(center,p)-radius)<=EPS*10 for p in coords)
                and abs(Polygon(coords).area-pi*radius**2)<=2*pi*radius*(tolerance+EPS)):
            return center,radius
    return None


def _tracks(project, result, indices, circles, radius, checkpoint):
    tracks, materials, errors = [], {}, {}
    for index in indices:
        checkpoint()
        placement = result.placements[index]
        part = project.part(placement.part_id)
        nominal, errors[index] = [],part.geometry_error
        candidates = tuple(_world_circles(part,placement,circles))
        for piece in polygons(placed(part,placement)):
            rings = []
            for ring_index,ring in enumerate((piece.exterior,*piece.interiors)):
                checkpoint()
                try:
                    exact = _match_circle(ring.coords,candidates,part.curve_tolerance)
                    track = offset_track(index,ring_index>0,ring.coords,radius,exact)
                except ValueError as error:
                    raise ValueError(f'{part.code} #{placement.instance} · {error}') from error
                tracks.append(track)
                rings.append(track.nominal.exterior.coords)
            nominal.append(Polygon(rings[0],rings[1:]))
        materials[index] = nominal
    return tracks,materials,errors


def _tab_gaps(track, skipped, settings, radius):
    """Reserve the requested intact bridge width plus both half-kerf ends."""
    reach = radius
    if track.offset.arc:
        curve_radius = track.offset.arc.radius
        reach = 2*curve_radius*asin(radius/(2*curve_radius))
    width = settings.tab_width+2*reach
    spacing = track.length/settings.tabs
    bridges = []
    if width>=spacing:
        return bridges
    for slot in range(settings.tabs):
        for fraction in (.5,.25,.75,.125,.875):
            center = (slot+fraction)*spacing
            start,end = center-width/2,center+width/2
            new = split_interval(start,end,track.length)
            if any(lo<b+EPS and hi>a-EPS for lo,hi in new for a,b in skipped):
                continue
            if dist(track.point(start),track.point(end))<.98*width:
                continue
            skipped.extend(new)
            bridges.append(track.span(start+reach,end-reach).line)
            break
    return bridges


def _path_check(sheet, materials, errors, bridges, radius):
    tolerance = min(CHECK_ERROR,radius/4)
    stock = sheet.polygon.buffer(-(radius+sheet.geometry_error-tolerance))
    material_indices = [(owner,shape) for owner,shapes in materials.items() for shape in shapes]
    tree = STRtree([shape for _,shape in material_indices])
    bridge_tree = STRtree(bridges)
    reach = radius+max(errors.values(),default=0.)

    def valid(curve, owners):
        line = curve.line
        if not stock.covers(line):
            return False
        for i in tree.query(line,predicate='dwithin',distance=reach):
            owner,shape = material_indices[i]
            clearance = radius+(0. if owner in owners else errors[owner])
            if line.distance(shape)+tolerance<clearance:
                return False
        return all(line.distance(bridges[i])+tolerance>=radius
                   for i in bridge_tree.query(line,predicate='dwithin',distance=radius))

    return valid


def _joined_span(track, start, end, junctions):
    """Join the independent remainder to the identical endpoints of a shared cut."""
    path = track.span(start,end)
    if not junctions:
        return path
    coords = list(path.line.coords)
    for value,point in junctions:
        if abs((start-value+track.length/2)%track.length-track.length/2)<=EPS and dist(point,coords[0])>EPS:
            coords.insert(0,point)
        if abs((end-value+track.length/2)%track.length-track.length/2)<=EPS and dist(point,coords[-1])>EPS:
            coords.append(point)
    return Curve(LineString(coords))


def _entry_points(track, spans):
    for index,(start,end) in sorted(enumerate(spans),key=lambda entry:entry[1][0]-entry[1][1]):
        for fraction in (.5,.25,.75,.125,.375,.625,.875):
            yield index,start+fraction*(end-start)
    if track.offset.arc:
        points = (track.length * i/24 for i in range(24))
    else:
        edges = [dist(a,b) for a,b in zip(track.offset.line.coords,track.offset.line.coords[1:])]
        start = 0.
        midpoints = []
        for length in edges:
            midpoints.append((length,start+length/2))
            start += length
        points = (at for _,at in sorted(midpoints,reverse=True))
    for point in points:
        for index,(start,end) in enumerate(spans):
            offset = (point-start)%track.length
            if EPS<offset<end-start-EPS:
                yield index,start+offset
                break


def _contour_passes(track, skipped, junctions, settings, valid, checkpoint):
    spans = retained_spans(track.length,skipped)
    if not spans:
        return ()
    owners = (track.owner,)
    enter = exit = None
    if settings.lead_in!='off' or settings.lead_out!='off':
        for index,anchor in _entry_points(track,spans):
            checkpoint()
            start,end = spans[index]
            try:
                enter = lead(track,anchor,settings.lead_in,settings.lead_size,True) if settings.lead_in!='off' else None
                exit = lead(track,anchor,settings.lead_out,settings.lead_size,False) if settings.lead_out!='off' else None
            except ValueError:
                continue
            if any(path is not None and not valid(path,owners) for path in (enter,exit)):
                continue
            spans = ([(anchor,end),*spans[index+1:],*spans[:index],(start,anchor)] if skipped
                     else [(anchor,anchor+track.length)])
            break
        else:
            raise ValueError('Seçilen giriş/çıkış için fire tarafında yeterli alan yok.')
    passes = []
    for i,(start,end) in enumerate(spans):
        path = _joined_span(track,start,end,junctions)
        if not valid(path,owners):
            raise ValueError('Telafili yol levha sınırına, parça malzemesine veya mikro bağlantıya taşıyor.')
        strokes = [('cut',path)]
        if i==0 and enter:
            strokes.insert(0,('lead_in',enter))
        if i==len(spans)-1 and exit:
            strokes.append(('lead_out',exit))
        passes.append(Pass('inner' if track.inner else 'outer',owners,tuple(strokes)))
    return tuple(passes)


def _shared_lead(path, style, size, entering, valid, owners):
    layer = 'lead_in' if entering else 'lead_out'
    if style=='off':
        return []
    x,y = path.end[0]-path.start[0],path.end[1]-path.start[1]
    tangent = x/path.length,y/path.length
    at = path.start if entering else path.end
    direction = -1 if entering else 1
    if style=='line':
        waste = at[0]+direction*size*tangent[0],at[1]+direction*size*tangent[1]
        choices = [Curve(LineString((waste,at) if entering else (at,waste)))]
    else:
        choices = [lead_at(at,tangent,side,style,size,entering) for side in (-1,1)]
    for choice in choices:
        if valid(choice,owners):
            return [(layer,choice)]
    raise ValueError('Ortak hattın seçilen giriş/çıkışı için levhada uygun alan yok.')


def _precedence(tracks, shared, checkpoint):
    tree = STRtree([track.nominal for track in tracks])
    parents = [set() for _ in tracks]
    for child,track in enumerate(tracks):
        checkpoint()
        for parent in tree.query(track.nominal,predicate='covered_by'):
            if tracks[parent].nominal.area>track.nominal.area+EPS:
                parents[parent].add(child)
    # A shared cut needs the children of both containing contours complete.
    # Its two owners then finish their remaining independent spans.
    children = [deps.copy() for deps in parents]
    for i,cut in enumerate(shared,len(tracks)):
        a,b = cut.tracks
        parents.append(children[a]|children[b])
        parents[a].add(i)
        parents[b].add(i)
    return parents


def _schedule(operations, dependencies, heat_distance, checkpoint):
    ready = {index for index,deps in enumerate(dependencies) if not deps}
    successors = defaultdict(list)
    for index,deps in enumerate(dependencies):
        for predecessor in deps:
            successors[predecessor].append(index)
    footprints = [MultiLineString([path.line for cut in operation for _,path in cut.strokes])
                  for operation in operations] if heat_distance else []
    tree = STRtree(footprints) if footprints else None
    recent = deque(maxlen=2)
    position = (0.,0.)
    ordered = []
    completed = 0
    while ready:
        checkpoint()
        hot = {int(i) for path in recent for i in tree.query(path,predicate='dwithin',distance=heat_distance)}

        def score(index, position=position, hot=hot):
            operation = operations[index]
            if not operation:
                return False,False,0.,index
            start = operation[0].start
            return operation[0].kind!='inner',index in hot,dist(position,start),index

        index = min(ready,key=score)
        ready.remove(index)
        completed += 1
        for item in operations[index]:
            ordered.append(item)
            position = item.end
        if footprints and not footprints[index].is_empty:
            recent.append(footprints[index])
        for successor in successors[index]:
            dependencies[successor].remove(index)
            if not dependencies[successor]:
                ready.add(successor)
    if completed!=len(operations):
        raise ValueError('İç kontur ve ortak hat kesim sırası çakışıyor.')
    return tuple(ordered)


def _plan_sheet(project, result, sheet, indices, settings, circles, checkpoint):
    radius = project.options.kerf/2
    if (settings.lead_in!='off' or settings.lead_out!='off') and settings.lead_size>dist((0.,0.),(sheet.width,sheet.height)):
        raise ValueError('Giriş/çıkış boyu veya yay yarıçapı levha ölçüsüne sığmıyor.')
    tracks,materials,errors = _tracks(project,result,indices,circles,radius,checkpoint)
    shared, omitted, junctions = (shared_cuts(tracks,settings.common_shift,checkpoint) if settings.common_line
                                  else ([],defaultdict(list),{}))
    bridges = []
    for index,track in enumerate(tracks):
        checkpoint()
        if not track.inner and settings.tabs:
            tabs = _tab_gaps(track,omitted[index],settings,radius)
            if len(tabs)!=settings.tabs:
                part = project.part(result.placements[track.owner].part_id)
                raise ValueError(f'{part.code} · İstenen adette mikro bağlantı için uygun kenar yok.')
            bridges.extend(tabs)
    valid = _path_check(sheet,materials,errors,bridges,radius)
    operations = []
    for index,track in enumerate(tracks):
        checkpoint()
        try:
            operations.append(_contour_passes(track,omitted[index],junctions.get(index,()),settings,valid,checkpoint))
        except ValueError as error:
            placement = result.placements[track.owner]
            part = project.part(placement.part_id)
            raise ValueError(f'{part.code} #{placement.instance} · {error}') from error
    for cut in shared:
        checkpoint()
        owners = tuple(tracks[index].owner for index in cut.tracks)
        if not valid(cut.path,owners):
            raise ValueError('Ortak kesim yolu sınır, parça veya mikro bağlantıyla çakışıyor.')
        enter = _shared_lead(cut.path,settings.lead_in,settings.lead_size,True,valid,owners)
        exit = _shared_lead(cut.path,settings.lead_out,settings.lead_size,False,valid,owners)
        operations.append((Pass('shared',owners,tuple([*enter,('cut',cut.path),*exit])),))
    passes = _schedule(operations,_precedence(tracks,shared,checkpoint),settings.heat_distance,checkpoint)
    return SheetPlan(passes,sum(cut.path.length for cut in shared),len(bridges))


def plan_cutting(project, result, settings, *, circles=None, stop=None):
    """Yield one checked plan per physical sheet in the normal export order."""
    from modules.nesting.dxf_import import check_cancel

    validate_result(project,result,stop=stop)
    if project.options.kerf<=2*EPS:
        raise ValueError('Telafili takım yolu için kesim genişliği (kerf) pozitif olmalı.')
    groups = defaultdict(list)
    for index,row in enumerate(result.placements):
        groups[row.sheet_id,row.sheet_number].append(index)
    for key,indices in groups.items():
        check_cancel(stop)
        sheet = project.sheet(key[0])
        yield key,_plan_sheet(project,result,sheet,indices,settings,circles or {},lambda:check_cancel(stop))
