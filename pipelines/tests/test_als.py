import numpy as np
import pytest

pytest.importorskip("scipy")
pytest.importorskip("cv2")

from berlin_lab_pipeline.als import (  # noqa: E402
    box_mesh,
    ground_model,
    roof_superstructures,
    surface_model,
    tile_name,
    trunk_and_base,
)
from berlin_lab_pipeline.hybrid import Grid  # noqa: E402
from berlin_lab_pipeline.tree_models import grow, laser_attractors  # noqa: E402


def test_tile_name():
    assert tile_name("391_5820") == "3dm_33_391_5820_1_be.las"


def _points(xyz, cls):
    xyz = np.asarray(xyz, dtype=np.float32)
    n = len(xyz)
    return {"x": xyz[:, 0], "y": xyz[:, 1], "z": xyz[:, 2], "cls": np.asarray(cls, np.uint8),
            "ret": np.ones(n, np.uint8), "nret": np.ones(n, np.uint8)}


def test_ground_and_surface_models():
    rng = np.random.default_rng(1)
    xy = rng.uniform(0, 10, (4000, 2))
    ground = np.column_stack([xy, 30 + 0.1 * xy[:, 0]])
    roof = np.column_stack([rng.uniform(2, 4, (300, 2)), np.full(300, 40.0)])
    pts = _points(np.vstack([ground, roof]), [2] * 4000 + [5] * 300)
    g = Grid(0, 0, 10, 10, 1.0)
    dtm = ground_model(pts, g, smooth_m=0)
    # cell (row 5, col 5) has centre x 5.5: 30.55 on average
    assert abs(dtm[5, 5] - 30.55) < 0.1
    dsm = surface_model(pts, g)
    assert dsm[7, 2] == pytest.approx(40.0)  # x 2.5, y 2.5
    assert np.isnan(dsm[0, 0])


def test_roof_superstructure_box():
    h, w = 40, 40
    roof = np.full((h, w), 50.0)
    dsm = roof + 0.05
    dsm[10:14, 20:26] = 52.5  # a 2 m x 3 m dormer at 0.5 m cells
    mask = np.ones((h, w), dtype=bool)
    boxes = roof_superstructures(dsm, roof, mask, np.zeros((h, w), bool), 0.5)
    assert len(boxes) == 1
    b = boxes[0]
    assert 4.5 <= b["area_m2"] <= 6.0  # opening trims the corner cells
    assert b["top"] == pytest.approx(52.5)
    g = Grid(0, 0, 20, 20, 0.5)
    v, f = box_mesh(b, g)
    assert v.shape == (8, 3) and f.shape == (10, 3)
    assert v[:, 2].max() == pytest.approx(52.5)
    # top faces point up
    n = np.cross(v[f[0, 1]] - v[f[0, 0]], v[f[0, 2]] - v[f[0, 0]])
    assert n[2] > 0


def test_trees_are_not_superstructures():
    roof = np.full((20, 20), 50.0)
    dsm = roof.copy()
    dsm[5:12, 5:12] = 56.0
    veg = np.zeros((20, 20), bool)
    veg[4:13, 4:13] = True
    assert roof_superstructures(dsm, roof, np.ones((20, 20), bool), veg, 0.5) == []


def _fake_tree(rng, trunk=(0.0, 0.0), ground=30.0, base=5.0, top=18.0, r=5.0):
    trunk_pts = np.column_stack([rng.normal(trunk[0], 0.15, 40), rng.normal(trunk[1], 0.15, 40),
                                 ground + rng.uniform(1.0, 2.8, 40)])
    q = rng.normal(0, 1, (3000, 3))
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    q *= rng.uniform(0.3, 1, (3000, 1))
    crown = np.column_stack([trunk[0] + q[:, 0] * r, trunk[1] + q[:, 1] * r,
                             ground + base + (q[:, 2] + 1) / 2 * (top - base)])
    return np.vstack([trunk_pts, crown])


def test_trunk_and_crown_base():
    rng = np.random.default_rng(3)
    xyz = _fake_tree(rng, trunk=(1.0, -0.5))
    tb = trunk_and_base(xyz, 30.0, np.array([0.0, 0.0]), 18.0, 5.0)
    assert np.allclose(tb["trunk"], [1.0, -0.5], atol=0.2)
    assert 4.0 < tb["crown_base"] < 7.0
    assert tb["trunk_points"] >= 30


def test_growth_follows_laser_points():
    rng = np.random.default_rng(5)
    # all measured branches lean east: the model should too
    xyz = _fake_tree(rng, ground=0.0)
    xyz[:, 0] += np.clip(xyz[:, 2] - 5, 0, None) * 0.4
    laser = laser_attractors(rng, xyz, base=5.0)
    assert 100 < len(laser) <= 2600
    nodes, parents = grow(rng, 18.0, 5.0, np.full(8, 5.0), laser=laser)
    crown = nodes[nodes[:, 2] > 8]
    assert crown[:, 0].mean() > 1.0  # a symmetric envelope alone gives about 0
