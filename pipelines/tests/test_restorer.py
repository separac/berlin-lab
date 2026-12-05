import math

import numpy as np

from berlin_lab_pipeline.detail_bake import Camera
from berlin_lab_pipeline.restorer import (
    backproject,
    camera_yaw_pitch,
    edge_agreement,
    fit_size,
    fov_from_exif,
    solve_pnp,
)


def test_camera_yaw_pitch_looks_east():
    cam = camera_yaw_pitch(np.zeros(3), 90.0, 0.0, 60.0, 64, 48)
    assert np.allclose(cam.rot[2], [1, 0, 0], atol=1e-9)
    assert np.allclose(cam.rot[1], [0, 0, -1], atol=1e-9)  # image down = world down


def test_pnp_recovers_a_known_camera():
    rng = np.random.default_rng(0)
    true = camera_yaw_pitch(np.array([3.0, -2.0, 1.7]), 30.0, 8.0, 55.0, 640, 480)
    pts = rng.uniform([-20, 10, 0], [30, 40, 25], (300, 3))
    x, y, z = true.project(pts)
    ok = (z > 0) & (x > 0) & (x < 640) & (y > 0) & (y < 480)
    cam, n, err = solve_pnp(pts[ok], np.column_stack([x, y])[ok], 640, 480, 55.0)
    assert cam is not None and n > 100 and err < 0.5
    assert np.linalg.norm(cam.pos - true.pos) < 0.05


def test_backproject_inverts_project():
    cam = camera_yaw_pitch(np.array([0, 0, 2.0]), 0.0, 0.0, 60.0, 32, 32)
    depth = np.full((32, 32), 10.0, np.float32)
    px = np.array([[16.0, 16.0], [4.5, 20.5]])
    pts, ok = backproject(cam, depth, px)
    x, y, z = cam.project(pts)
    assert ok.all() and np.allclose(z, 10.0) and np.allclose(np.column_stack([x, y]),
                                                             np.floor(px) + 0, atol=1.0)


def test_helpers():
    assert fit_size(4000, 3000, 1024) == (1024, 768)
    assert math.isclose(fov_from_exif({"focal35": 36 / 2 / math.tan(math.radians(30))}), 60.0)
    a = np.random.default_rng(1).random((40, 40, 3)).astype(np.float32)
    assert edge_agreement(a, a) > 0.9 > edge_agreement(a, a[::-1, ::-1])
    assert isinstance(Camera, type)
