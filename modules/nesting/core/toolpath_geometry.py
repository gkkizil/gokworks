"""Millimetre-space curves for CAM, with analytic circular moves."""

from dataclasses import dataclass
from math import asin, atan2, ceil, cos, hypot, pi, sin, sqrt

from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import substring


EPS = 1e-7
CHORD_ERROR = .0005
# Both the analytic curve and the material boundary can be sampled for checks.
CHECK_ERROR = 2 * CHORD_ERROR + EPS


def arc_step(radius):
    return min(pi/8, 4*asin(sqrt(min(.5, CHORD_ERROR/(2*radius)))))


@dataclass(frozen=True)
class Arc:
    center: tuple[float, float]
    radius: float
    angle: float
    sweep: float

    def point(self, fraction):
        angle = self.angle+self.sweep*fraction
        return (self.center[0]+self.radius*cos(angle), self.center[1]+self.radius*sin(angle))

    @property
    def line(self):
        steps = ceil(abs(self.sweep)/arc_step(self.radius))
        coords = [self.point(i/steps) for i in range(steps+1)]
        if abs(abs(self.sweep)-2*pi) <= EPS:
            coords[-1] = coords[0]
        return LineString(coords)


@dataclass(frozen=True)
class Curve:
    line: LineString
    arc: Arc | None = None

    @classmethod
    def circular(cls, arc):
        return cls(arc.line,arc)

    @property
    def length(self):
        return self.arc.radius*abs(self.arc.sweep) if self.arc else self.line.length

    @property
    def start(self):
        return self.line.coords[0]

    @property
    def end(self):
        return self.line.coords[-1]


@dataclass(frozen=True)
class Track:
    owner: int
    inner: bool
    nominal: Polygon
    offset: Curve

    @property
    def length(self):
        return self.offset.length

    def point(self, distance):
        distance %= self.length
        if self.offset.arc:
            return self.offset.arc.point(distance/self.length)
        return self.offset.line.interpolate(distance).coords[0]

    def span(self, start, end):
        length = end-start
        start %= self.length
        if self.offset.arc:
            arc = self.offset.arc
            return Curve.circular(Arc(arc.center,arc.radius,start/arc.radius,length/arc.radius))
        end = start+length
        first = list(substring(self.offset.line,start,min(end,self.length)).coords)
        if end > self.length+EPS:
            first.extend(list(substring(self.offset.line,0,end-self.length).coords)[1:])
        return Curve(LineString(first))


def offset_track(owner, inner, coords, radius, circle=None):
    """A ring is CCW even for a hole, so its waste side is explicit."""
    nominal = orient(Polygon(coords),sign=1)
    if circle is not None:
        center, size = circle
        nominal = Polygon(Arc(center,size,0.,2*pi).line)
        size += -radius if inner else radius
        if size <= EPS:
            raise ValueError('Kerf telafisi dairesel deliği kapatıyor.')
        return Track(owner,inner,nominal,Curve.circular(Arc(center,size,0.,2*pi)))
    shifted = nominal.buffer(-radius if inner else radius,quad_segs=ceil((pi/2)/arc_step(radius)))
    if shifted.is_empty or shifted.geom_type!='Polygon' or shifted.interiors:
        raise ValueError('Kerf telafisi konturu kapatıyor veya bölüyor.')
    path = LineString(orient(shifted,sign=1).exterior.coords)
    # Corner rounding is normal for a round cut width. A deep lost recess
    # indicates that the cutter cannot reach part of the nominal edge.
    if nominal.boundary.difference(path.buffer(2*radius+CHECK_ERROR)).length>CHECK_ERROR:
        raise ValueError('Kesim genişliği dar girintide nominal kenara ulaşamıyor.')
    return Track(owner,inner,nominal,Curve(path))


def lead(track, distance, style, size, entering):
    """Generate a perpendicular line or a tangent quarter-circle in the waste."""
    at = track.point(distance)
    step = min(.001,track.length/1000)
    before, after = track.point(distance-step),track.point(distance+step)
    x,y = after[0]-before[0],after[1]-before[1]
    span = hypot(x,y)
    if span<=EPS:
        raise ValueError('Giriş veya çıkış için belirgin teğet yok.')
    return lead_at(at,(x/span,y/span),1 if track.inner else -1,style,size,entering)


def lead_at(at, tangent, side, style, size, entering):
    x,y = tangent
    nx,ny = -y*side,x*side
    center = (at[0]+nx*size,at[1]+ny*size)
    if style == 'line':
        return Curve(LineString((center,at) if entering else (at,center)))
    angle = atan2(-ny,-nx)
    sweep = side*pi/2
    return Curve.circular(Arc(center,size,angle-sweep if entering else angle,sweep))
