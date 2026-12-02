"""Native tessellation validation and crease edges; no DXF-to-3D inference."""

import numpy as np

from modules.cad_converter.models import checkpoint
from .models import Mesh

MAX_TRIANGLES = 120000


def make_mesh(coordinates, stop=None, colours=None):
    """``colours``: optional RGB (0-255) per input triangle, kept for the triangles that survive."""
    checkpoint(stop)
    points = np.asarray(coordinates, dtype=np.float64)
    if points.size == 0 or points.size % 9 or points.size > MAX_TRIANGLES * 9:
        raise ValueError('3D üçgen verisi boş/geçersiz veya 120.000 üçgen sınırını aşıyor.')
    if not np.isfinite(points).all():
        raise ValueError('SolidWorks üçgen verisi sonlu olmayan koordinat içeriyor.')
    points = points.reshape((-1, 3, 3)) * 1000  # API metres -> display mm
    normals = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    valid = lengths > 1e-12
    points, normals, lengths = points[valid], normals[valid], lengths[valid]
    if colours is not None:
        colours = np.asarray(colours, dtype=np.uint8).reshape((-1, 3))
        if len(colours) != len(valid):
            raise ValueError('Üçgen renk sayısı üçgen sayısıyla eşleşmiyor.')
        colours = colours[valid]
    if not len(points):
        raise ValueError('Görüntülenebilir yüzey üçgeni bulunamadı.')
    normals /= lengths[:, None]
    vertices = points.reshape((-1, 3))
    low, high = vertices.min(axis=0), vertices.max(axis=0)
    if np.max(high - low) <= 0 or np.max(np.abs(vertices)) > 1e12:
        raise ValueError('3D parça sınırları geçersiz.')
    # Avoid float32 collapse for a small part far from the model origin.
    origin = (low + high) / 2
    points = points - origin
    vertices = points.reshape((-1, 3))
    low, high = low - origin, high - origin
    # Do not display every triangle diagonal as a CAD edge. Retain boundaries
    # and >=30 degree creases. Quantisation is visual only, never for machining.
    quantum = max(float(np.max(high - low)) * 1e-8, 1e-7)
    checkpoint(stop)
    lines = feature_edges(points, normals, quantum)
    checkpoint(stop)
    smooth = smooth_normals(vertices, normals, lengths, quantum, stop)
    return Mesh(vertices.astype('<f4').tobytes(), smooth.astype('<f4').tobytes(),
                lines.astype('<f4').tobytes(), tuple(low) + tuple(high), len(points), tuple(origin),
                colours.tobytes() if colours is not None else b'')


_EDGE_START, _EDGE_END = np.array((0, 1, 2)), np.array((1, 2, 0))


def feature_edges(points, normals, quantum):
    """Boundary and >=30 degree crease edges as a (2k, 3) point array, vectorised.

    Same result and order as walking the triangles' edges (0-1, 1-2, 2-0) in
    turn: an edge is keyed by its two quantised end points, kept when one
    triangle uses it or a later triangle's normal turns >=30 degrees from the
    first one's, and drawn as the first triangle saw it, in first-seen order.
    ~100k triangles take ~0,1 s instead of ~2,6 s in a Python loop."""
    snapped = np.rint(points / quantum).astype(np.int64)
    start = snapped[:, _EDGE_START].reshape(-1, 3)
    end = snapped[:, _EDGE_END].reshape(-1, 3)
    difference = end - start                       # order the two ends lexicographically
    first = np.argmax(difference != 0, axis=1)
    swap = difference[np.arange(len(difference)), first] < 0
    keys = np.concatenate((np.where(swap[:, None], end, start), np.where(swap[:, None], start, end)), axis=1)
    _, first_seen, group, counts = np.unique(keys, axis=0, return_index=True, return_inverse=True,
                                             return_counts=True)
    group = group.ravel()
    owner = first_seen[group] // 3                 # triangle that first used each edge occurrence
    turned = np.einsum('ij,ij->i', normals[owner], np.repeat(normals, 3, axis=0)) < .8660254
    crease = np.bincount(group, weights=turned, minlength=len(counts)) > 0
    kept = np.nonzero((counts == 1) | crease)[0]
    kept = kept[np.argsort(first_seen[kept], kind='stable')]
    occurrence = first_seen[kept]
    triangle, side = occurrence // 3, occurrence % 3
    return np.stack((points[triangle, _EDGE_START[side]], points[triangle, _EDGE_END[side]]), axis=1).reshape(-1, 3)


CREASE = .8660254   # cos 30 deg: same limit as the drawn crease edges


def smooth_normals(vertices, normals, weights, quantum, stop=None):
    """Per-corner normals averaged over the faces meeting at a vertex within 30 degrees.

    Curved faces (cones, cylinders, bends) shade smoothly instead of in facets,
    while sheet edges and other creases stay sharp. Display only; area weighted.
    """
    corners = np.repeat(normals, 3, axis=0)
    weighted = np.repeat(normals * weights[:, None], 3, axis=0)
    _, group = np.unique(np.rint(vertices / quantum).astype(np.int64), axis=0, return_inverse=True)
    group = group.ravel()
    order = np.argsort(group, kind='stable')
    counts = np.bincount(group); starts = np.cumsum(counts) - counts
    sizes, first = counts[group[order]], starts[group[order]]
    unit, area = corners[order], weighted[order]
    by_size = np.argsort(-sizes, kind='stable'); ranked = sizes[by_size]
    total = np.zeros_like(unit)
    for k in range(int(ranked[0]) if len(ranked) else 0):
        checkpoint(stop)
        active = by_size[:int(np.count_nonzero(ranked > k))]   # corners whose vertex has more than k faces
        other = first[active] + k
        near = np.einsum('ij,ij->i', unit[active], unit[other]) >= CREASE
        total[active[near]] += area[other[near]]
    length = np.linalg.norm(total, axis=1)
    result = np.empty_like(corners)
    result[order] = np.where(length[:, None] > 0, total / np.maximum(length, 1e-30)[:, None], unit)
    return result
