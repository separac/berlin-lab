import json

import numpy as np
import pytest

from berlin_lab_pipeline.convert_obj import convert, enu_frame


def test_enu_frame_is_orthonormal_and_up_points_outward():
    c = np.array([3783000.0, 901000.0, 5038000.0])  # roughly Berlin
    R = enu_frame(c)
    assert np.allclose(R.T @ R, np.eye(3), atol=1e-12)
    assert np.dot(R[:, 2], c / np.linalg.norm(c)) > 0.99


def test_convert_cube_to_tileset(cube_dir, tmp_path):
    trimesh = pytest.importorskip("trimesh")
    build = convert(cube_dir / "tile_cube.obj", tmp_path, allow_ballpark=True)
    ts = json.loads((tmp_path / "tileset.json").read_text())
    assert ts["asset"]["version"] == "1.1"
    assert ts["root"]["content"]["uri"] == "content.glb"
    box = ts["root"]["boundingVolume"]["box"]
    # 60 x 60 m footprint, 20 m tall: half axes 30, 30, 10 (within metres; ENU vs grid north)
    assert box[3] == pytest.approx(30, abs=1) and box[7] == pytest.approx(30, abs=1)
    assert box[11] == pytest.approx(10, abs=0.1)
    assert build["output"]["triangles"] == 12
    assert build["ballpark"] is True
    # Transform translation is the ECEF tile centre, about 6.36e6 m from the earth's centre.
    t = ts["root"]["transform"]
    assert 6.35e6 < np.linalg.norm(t[12:15]) < 6.40e6
    loaded = trimesh.load(tmp_path / "content.glb", force="scene")
    assert sum(len(g.faces) for g in loaded.geometry.values()) == 12
