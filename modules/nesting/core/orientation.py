"""Allowed part orientations in physical sheet coordinates."""
from math import atan2, degrees, hypot, isfinite

from shapely import affinity


ROTATIONS = {'project': 'Proje ayarı', 'free': 'Serbest', '90': '90° adımlı',
             '180': '180° adımlı', 'fixed': 'Dönüş kapalı'}
STEPS = {'90': [0., 90., 180., 270.], '180': [0., 180.], 'fixed': [0.]}


def orient_geometry(geometry, angle, mirrored=False):
    if mirrored:
        geometry = affinity.scale(geometry, 1, -1, origin=(0, 0))
    return affinity.rotate(geometry, angle, origin=(0, 0))


def minimum_span(geometry):
    """Minimum caliper width, used only to reject impossible strip inputs.

    A convex hull supplies the support directions; cutting geometry is untouched.
    """
    points = list(geometry.convex_hull.exterior.coords)[:-1]
    count = len(points); opposite = 1
    best = float('inf')
    # The antipodal support vertex advances monotonically around the hull.
    # Rotating calipers avoids projecting every vertex for every edge (O(n²)).
    for index, a in enumerate(points):
        b = points[(index+1) % count]
        dx, dy = b[0]-a[0], b[1]-a[1]
        length = hypot(dx, dy)
        if not length:
            continue
        def area(vertex, *, a=a, dx=dx, dy=dy):
            x,y = points[vertex]
            return abs(dx*(y-a[1])-dy*(x-a[0]))
        support = area(opposite)
        for _ in range(count):
            following = (opposite+1) % count
            next_support = area(following)
            if next_support <= support:
                break
            opposite, support = following, next_support
        best = min(best, support/length)
    return best


def allowed_angles(part, options, sheet=None, *, mirrored=False):
    """Return None for free rotation, or angles allowed by both part and sheet."""
    if mirrored and not part.allow_mirror:
        return []
    mode = part.rotation_mode
    if not options.rotation:
        angles = [0.]
    elif mode == 'project':
        angles = options.angles
    else:
        angles = STEPS.get(mode)
    if not (options.grain_locked or part.grain_locked or part.grain_angle is not None):
        return angles
    part_axis = part.grain_angle or 0.
    stock_axis = (sheet.grain_angle or 0.) if sheet is not None else 0.
    alignment = (stock_axis + part_axis if mirrored else stock_axis - part_axis) % 180
    if angles is None:
        return [alignment, alignment + 180.]
    return [angle for angle in angles if abs((angle - alignment + 90.) % 180. - 90.) < 1e-6]


def angle_allowed(part, options, angle, sheet=None, *, mirrored=False):
    if not isfinite(angle):
        return False
    allowed = allowed_angles(part, options, sheet, mirrored=mirrored)
    return allowed is None or any(abs((angle-a+180) % 360-180) < 1e-6 for a in allowed)


def search_angles(part, options, sheet=None, *, mirrored=False):
    """Finite NFP proposals for continuous mode; native Sparrow searches freely.

    Align major contour edges and the minimum rectangle before the regular
    angular spread. Recorded discrete angles are never expanded.
    """
    allowed = allowed_angles(part, options, sheet, mirrored=mirrored)
    if allowed is not None:
        return list(dict.fromkeys(a % 360 for a in allowed))
    polygon = orient_geometry(part.polygon, 0., True) if mirrored else part.polygon
    regions = [polygon] if polygon.geom_type == 'Polygon' else list(polygon.geoms)
    edges = []
    for region in regions:
        points = list(region.exterior.coords)
        edges.extend((hypot(b[0]-a[0], b[1]-a[1]), degrees(atan2(b[1]-a[1], b[0]-a[0])))
                     for a, b in zip(points, points[1:]))
    rectangle = list(polygon.minimum_rotated_rectangle.exterior.coords)
    major = degrees(atan2(rectangle[1][1]-rectangle[0][1], rectangle[1][0]-rectangle[0][0]))
    proposals = [0., 90., 180., 270.]
    for direction in [major, *(angle for _, angle in sorted(edges, reverse=True)[:8])]:
        proposals.extend((quarter-direction) % 360 for quarter in (0, 90, 180, 270))
    proposals.extend(range(0, 360, 15))
    return list(dict.fromkeys(round(a % 360, 8) for a in proposals))
