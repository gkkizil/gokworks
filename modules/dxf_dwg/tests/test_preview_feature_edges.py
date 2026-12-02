"""The vectorised crease edges equal the triangle-by-triangle walk they replace."""
import numpy as np
import pytest

from modules.dxf_dwg.preview.geometry import feature_edges, make_mesh


def walked_edges(points, normals, quantum):
    edges = {}
    for i, triangle in enumerate(points):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            key = tuple(sorted((tuple(np.rint(triangle[a] / quantum).astype(np.int64)),
                                tuple(np.rint(triangle[b] / quantum).astype(np.int64)))))
            if key not in edges:
                edges[key] = [triangle[a], triangle[b], normals[i], 1, False]
            else:
                entry = edges[key]
                entry[3] += 1
                entry[4] |= float(np.dot(entry[2], normals[i])) < .8660254
    return np.asarray([p for a, b, _, count, crease in edges.values() if count == 1 or crease for p in (a, b)],
                      dtype=np.float64).reshape(-1, 3)


def folded_grid(n):
    xs = np.linspace(0, 50, n + 1)
    triangles = []
    for i in range(n):
        for j in range(n):
            a, b = (xs[i], xs[j], 0), (xs[i + 1], xs[j], 0)
            c, d = (xs[i + 1], xs[j + 1], 3. * ((i + j) % 3)), (xs[i], xs[j + 1], 0)
            triangles += [a, b, c, a, c, d]
    return np.asarray(triangles, dtype=np.float64).reshape(-1, 3, 3)


@pytest.mark.parametrize('points', [folded_grid(12), np.random.default_rng(3).random((500, 3, 3)) * 40,
                                    np.asarray([[[0, 0, 0], [1, 0, 0], [1, 1, 0]], [[0, 0, 0], [1, 1, 0], [0, 1, 0]],
                                                [[0, 0, 0], [0, 0, 1], [1, 0, 1]]], dtype=np.float64)])
def test_vectorised_edges_match_the_triangle_walk_in_value_and_order(points):
    normals = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    quantum = 1e-6
    assert np.array_equal(feature_edges(points, normals, quantum), walked_edges(points, normals, quantum))


def test_flat_sheet_keeps_only_its_outline():
    square = [0, 0, 0, .01, 0, 0, .01, .01, 0, 0, 0, 0, .01, .01, 0, 0, .01, 0]
    mesh = make_mesh(square)
    assert len(mesh.edges) == 4 * 2 * 3 * 4       # four boundary edges, no diagonal
