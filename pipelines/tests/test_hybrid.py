import numpy as np
import pytest

pytest.importorskip("scipy")

from berlin_lab_pipeline.hybrid import Grid, small_pieces, surface_distance  # noqa: E402
from berlin_lab_pipeline.tree_models import (  # noqa: E402
    crown_radius_at,
    grow,
    leaf_atlas,
    pipe_radii,
    tubes,
)


def test_surface_distance_to_square():
    v = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], dtype=float)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    pts = np.array([[5, 5, 2.0], [5, 5, 0.3], [3, 7, -1.0]])
    d = surface_distance(v, f, pts, spacing=0.2)
    assert np.allclose(d, [2.0, 0.3, 1.0], atol=0.15)


def test_small_pieces_drops_loose_triangles():
    # a fan of 6 triangles plus one loose triangle; corners are not shared (like the OBJ)
    fan = []
    for k in range(6):
        a0, a1 = k * np.pi / 3, (k + 1) * np.pi / 3
        fan += [[0, 0, 0], [np.cos(a0), np.sin(a0), 0], [np.cos(a1), np.sin(a1), 0]]
    loose = [[5, 5, 0], [6, 5, 0], [5, 6, 0]]
    v = np.array(fan + loose, dtype=float)
    f = np.arange(len(v)).reshape(-1, 3)
    keep = np.ones(len(f), dtype=bool)
    out = small_pieces(v, f, keep, min_faces=3)
    assert out.tolist() == [False] * 6 + [True]


def test_grid_index_and_sample():
    g = Grid(0, 0, 10, 5, 0.5)
    assert (g.w, g.h) == (20, 10)
    c, r, ok = g.index(np.array([[0.1, 4.9], [9.9, 0.1], [11, 1]]))
    assert c.tolist()[:2] == [0, 19] and r.tolist()[:2] == [0, 9]
    assert ok.tolist() == [True, True, False]
    img = np.tile(np.arange(20, dtype=float), (10, 1))  # value = column
    assert g.sample(img, np.array([[2.25, 2.0]]))[0] == pytest.approx(4.0, abs=1e-6)


def test_crown_radius_interpolates_sectors():
    s = np.array([1, 2, 3, 4, 5, 6, 7, 8], dtype=float)
    centre0 = -np.pi + np.pi / 8  # middle of sector 0
    assert crown_radius_at(s, np.array([centre0]))[0] == pytest.approx(1.0)
    assert crown_radius_at(s, np.array([centre0 + np.pi / 8]))[0] == pytest.approx(1.5)


def test_tree_growth_stays_in_crown_and_tapers():
    rng = np.random.default_rng(3)
    sectors = np.full(8, 4.0)
    nodes, parents = grow(rng, 12.0, 4.0, sectors)
    assert len(nodes) > 50
    assert nodes[:, 2].max() <= 12.5
    assert np.hypot(nodes[:, 0], nodes[:, 1]).max() <= 4.0 * 1.2
    r = pipe_radii(parents, trunk_r=0.25)
    assert r[0] == pytest.approx(0.25, rel=0.3)
    # a child is never thicker than its parent
    assert np.all(r[1:] <= r[parents[1:]] + 1e-9)
    v, f, n = tubes(nodes, parents, r)
    assert len(f) and f.max() < len(v)
    assert np.allclose(np.linalg.norm(n, axis=1), 1, atol=1e-6)


def test_leaf_atlas_has_cutout():
    img, mean = leaf_atlas(size=256)
    a = np.asarray(img)[..., 3]
    assert 0.15 < (a > 0).mean() < 0.9
    assert mean[1] > mean[0] and mean[1] > mean[2]  # green
