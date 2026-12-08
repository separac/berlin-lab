import numpy as np

from berlin_lab_pipeline.splat_views import colmap_pose, quat_mul, quat_to_rotmat, rotmat_to_quat


def _rot(axis, deg):
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    i, j = [k for k in range(3) if k != axis]
    R = np.eye(3)
    R[i, i], R[i, j], R[j, i], R[j, j] = c, -s, s, c
    return R


def test_quat_roundtrip():
    R = _rot(0, 30) @ _rot(2, -110) @ _rot(1, 75)
    q = rotmat_to_quat(R)
    assert np.allclose(quat_to_rotmat(q[None])[0], R, atol=1e-9)


def test_quat_mul_composes_rotations():
    A, B = _rot(2, 40), _rot(0, -65)
    q = quat_mul(rotmat_to_quat(A), rotmat_to_quat(B))
    assert np.allclose(quat_to_rotmat(q[None])[0], A @ B, atol=1e-9)


def test_colmap_pose_projects_centre_point():
    # Camera 20 m east of the origin looking west (forward = -x), down = -z.
    rot = np.array([[0.0, -1, 0], [0, 0, -1], [-1, 0, 0]])
    pos = np.array([20.0, 0, 0])
    q, t = colmap_pose(rot, pos)
    R = quat_to_rotmat(q[None])[0]
    pc = R @ np.zeros(3) + t
    assert np.allclose(pc, [0, 0, 20])


def test_bake_sh_without_rest_matches_dc():
    from berlin_lab_pipeline.splat_views import SH_C0, bake_sh

    pos = np.zeros((2, 3))
    dc = np.array([[0.5, -0.5, 0.0], [1.0, 0.0, -1.0]])
    rest = np.zeros((2, 3, 15))
    cams = np.array([[0.0, 0, 10], [10, 0, 0]])
    assert np.allclose(bake_sh(pos, dc, rest, cams), np.clip(dc * SH_C0 + 0.5, 0, 1))


def test_bake_sh_degree1_follows_view_direction():
    from berlin_lab_pipeline.splat_views import bake_sh

    rest = np.zeros((1, 3, 3))
    rest[0, :, 1] = 1.0  # coefficient of +z
    up = bake_sh(np.zeros((1, 3)), np.zeros((1, 3)), rest, np.array([[0.0, 0, -5]]))
    down = bake_sh(np.zeros((1, 3)), np.zeros((1, 3)), rest, np.array([[0.0, 0, 5]]))
    assert up[0, 0] > 0.5 > down[0, 0]


def test_composite_recovers_alpha():
    from berlin_lab_pipeline.splat_views import composite

    colour, a = np.array([200.0, 100, 50]), 0.25
    black = np.full((2, 2, 3), colour * a).astype(np.uint8)
    white = np.full((2, 2, 3), colour * a + 255 * (1 - a)).astype(np.uint8)
    under = np.full((2, 2, 3), 80, np.uint8)
    out = composite(black, white, under)
    assert np.allclose(out[0, 0], colour * a + 80 * (1 - a), atol=2)
