"""Common-line intervals on already compensated outer paths."""

from collections import defaultdict
from dataclasses import dataclass
from math import dist

from shapely.geometry import LineString
from shapely.strtree import STRtree

from .toolpath_geometry import EPS, Curve


@dataclass(frozen=True)
class SharedCut:
    tracks: tuple[int, int]
    path: Curve


def _overlap(first, second, shift):
    """Find opposing parallel spans, allowing a measured shift into their waste gap."""
    a,b = first.coords
    c,d = second.coords
    length = first.length
    ux,uy = (b[0]-a[0])/length,(b[1]-a[1])/length
    if (d[0]-c[0])*ux+(d[1]-c[1])*uy >= 0:
        return None
    offsets = [(p[0]-a[0])*uy-(p[1]-a[1])*ux for p in (c,d)]
    if abs(offsets[0]-offsets[1])>EPS or min(offsets)<-EPS or max(offsets)>2*shift+EPS:
        return None
    lo = max(0.,(d[0]-a[0])*ux+(d[1]-a[1])*uy)
    hi = min(length,(c[0]-a[0])*ux+(c[1]-a[1])*uy)
    return (lo,hi) if hi-lo>EPS else None


def shared_cuts(tracks, shift, checkpoint):
    spans = []
    for index, track in enumerate(tracks):
        checkpoint()
        if track.inner or track.offset.arc is not None:
            continue
        distance = 0.
        for a,b in zip(track.offset.line.coords,track.offset.line.coords[1:]):
            length = dist(a,b)
            if length>EPS:
                spans.append((index,distance,LineString((a,b))))
            distance += length
    tree = STRtree([line for _,_,line in spans])
    shared, omit, junctions = [], defaultdict(list), defaultdict(list)
    for index,(first,start,axis) in enumerate(spans):
        checkpoint()
        neighbors = (i for i in tree.query(axis,predicate='dwithin',distance=2*shift+EPS) if i>index)
        for other in sorted(neighbors,key=lambda i:(axis.distance(spans[i][2]),i)):
            second, following, neighbor = spans[other]
            if tracks[first].owner == tracks[second].owner:
                continue
            match = _overlap(axis,neighbor,shift)
            if match is None:
                continue
            low,high = match
            a,b = axis.interpolate(low),axis.interpolate(high)
            neighbor_low,neighbor_high = neighbor.project(b),neighbor.project(a)
            c,d = neighbor.interpolate(neighbor_high),neighbor.interpolate(neighbor_low)
            midpoint_a = (a.x+c.x)/2,(a.y+c.y)/2
            midpoint_b = (b.x+d.x)/2,(b.y+d.y)/2
            ends = ((first,start+low,start+high,midpoint_a,midpoint_b),
                    (second,following+neighbor_low,following+neighbor_high,midpoint_b,midpoint_a))
            # A compensated span can belong to only one shared operation.
            if any(lo<b-EPS and hi>a+EPS for track,lo,hi,_,_ in ends for a,b in omit[track]):
                continue
            if any(abs(at-pos)<=EPS and dist(point,xy)>EPS for track,lo,hi,p,q in ends
                   for at,point in ((lo,p),(hi,q)) for pos,xy in junctions[track]):
                continue
            for track,lo,hi,p,q in ends:
                omit[track].append((lo,hi))
                junctions[track].extend(((lo,p),(hi,q)))
            shared.append(SharedCut((first,second),Curve(LineString((midpoint_a,midpoint_b)))))
    return shared, omit, junctions


def split_interval(start, end, length):
    span = end-start
    start %= length
    end = start+span
    if end <= length:
        return [(start,end)]
    return [(start,length),(0.,end-length)]


def retained_spans(length, skipped):
    """Complement of the skipped intervals, joined across the ring seam."""
    if not skipped:
        return [(0.,length)]
    merged = []
    for start,end in sorted(skipped):
        if merged and start <= merged[-1][1]+EPS:
            merged[-1] = (merged[-1][0],max(end,merged[-1][1]))
        else:
            merged.append((start,end))
    following = [row[0] for row in merged[1:]] + [merged[0][0]+length]
    return [(end,start) for (_,end),start in zip(merged,following) if start-end>EPS]
