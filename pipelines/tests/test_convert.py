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
    assert isinstance(build["ballpark"], bool)  # True in CI (no geoid grid), False on the Mac
    # Transform translation is the ECEF tile centre, about 6.36e6 m from the earth's centre.
    t = ts["root"]["transform"]
    assert 6.35e6 < np.linalg.norm(t[12:15]) < 6.40e6
    loaded = trimesh.load(tmp_path / "content.glb", force="scene")
    assert sum(len(g.faces) for g in loaded.geometry.values()) == 12


def test_convert_downscales_textures(cube_dir, tmp_path):
    trimesh = pytest.importorskip("trimesh")
    build = convert(cube_dir / "tile_cube.obj", tmp_path, allow_ballpark=True, max_texture=16)
    assert build["max_texture"] == 16
    assert build["textures"], "fixture has textures"
    for t in build["textures"]:
        assert max(t["after"]) <= 16
        assert max(t["before"]) >= max(t["after"])
    loaded = trimesh.load(tmp_path / "content.glb", force="scene")
    for g in loaded.geometry.values():
        img = g.visual.material.baseColorTexture
        assert max(img.size) <= 16
        assert img.format == "JPEG"


def test_convert_meshopt(cube_dir, tmp_path):
    import shutil

    from berlin_lab_pipeline import REPO_ROOT

    if shutil.which("npx") is None or not (REPO_ROOT / "node_modules/.bin/gltf-transform").exists():
        pytest.skip("glTF Transform not installed (npm ci)")
    build = convert(cube_dir / "tile_cube.obj", tmp_path, allow_ballpark=True, meshopt=True)
    assert build["meshopt"] is True
    assert build["tools"]["gltf-transform"]
    gltf_json = (tmp_path / "content.glb").read_bytes()[20:4000]
    assert b"EXT_meshopt_compression" in gltf_json
