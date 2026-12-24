import json

import numpy as np
import pytest
import trimesh

from berlin_lab_pipeline import REPO_ROOT
from berlin_lab_pipeline.texture_lod import build, glb_triangles, shelf_pack, uv_islands


def test_shelf_pack_has_no_overlaps():
    rng = np.random.default_rng(1)
    sizes = [tuple(int(x) for x in rng.integers(3, 60, 2)) for _ in range(200)]
    w, h, offs = shelf_pack(sizes)
    assert w & (w - 1) == 0 and h % 4 == 0
    occ = np.zeros((h, w), dtype=int)
    for (sw, sh), (x, y) in zip(sizes, offs, strict=True):
        assert x + sw <= w and y + sh <= h
        occ[y:y + sh, x:x + sw] += 1
    assert occ.max() == 1


def test_uv_islands_join_faces_through_shared_uvs():
    uv = np.array([[0, 0], [1, 0], [0, 1], [1, 0], [0, 1], [1, 1], [5, 5], [6, 5], [5, 6]],
                  dtype=float) / 10
    faces = np.arange(9).reshape(3, 3)  # every face has its own vertices, like the OBJ loader
    labels = uv_islands(uv, faces)
    assert labels[0] == labels[1] != labels[2]


def test_texture_lod_builds_quadtree(cube_dir, tmp_path):
    trimesh = pytest.importorskip("trimesh")
    pytest.importorskip("scipy")
    m = build(cube_dir / "tile_cube.obj", tmp_path, levels=2, allow_ballpark=True)
    ts = json.loads((tmp_path / "tileset.json").read_text())
    root = ts["root"]
    assert "transform" in root and root["content"]["uri"] == "tileset/L0/0_0.glb"
    assert root["geometricError"] > 0
    kids = root.get("children", [])
    assert 1 <= len(kids) <= 4
    assert all(k["geometricError"] == 0 for k in kids)
    # Every level carries the whole mesh; the leaves keep the full texture scale.
    for level in m["levels"]:
        faces = 0
        for p in (tmp_path / "tileset" / f"L{level['level']}").glob("*.glb"):
            g = trimesh.load(p, force="scene")
            faces += sum(len(x.faces) for x in g.geometry.values())
        assert faces == m["triangles"] == 12
    assert m["levels"][-1]["texture_scale"] == 1.0
    assert m["levels"][0]["geometric_error"] == pytest.approx(
        m["texel_cm_full_resolution"] / 100 * 2 * 16, rel=0.01)


def test_artifact_tiles_inline_the_binary(cube_dir, tmp_path):
    trimesh = pytest.importorskip("trimesh")
    pytest.importorskip("scipy")
    from berlin_lab_pipeline.artifact_tiles import convert_tileset

    build(cube_dir / "tile_cube.obj", tmp_path / "lod", levels=2, allow_ballpark=True)
    r = convert_tileset(tmp_path / "lod" / "tileset.json", tmp_path / "art")
    ts = json.loads((tmp_path / "art" / "tileset.json").read_text())
    uri = ts["root"]["content"]["uri"]
    assert uri.endswith(".json") and r["files"] >= 2
    doc = json.loads((tmp_path / "art" / uri).read_text())
    assert doc["buffers"][0]["uri"].startswith("data:application/octet-stream;base64,")
    scene = trimesh.load(tmp_path / "art" / uri, file_type="gltf", force="scene")
    assert sum(len(g.faces) for g in scene.geometry.values()) == 12


def test_weld_shares_corners_and_keeps_every_triangle():
    from berlin_lab_pipeline.texture_lod import weld

    quad = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 0, 0], [1, 1, 0], [0, 1, 0]], float)
    uvs = quad[:, :2].copy()
    v, uv, mark, faces = weld(quad, uvs, np.zeros(6, np.uint8))
    assert len(v) == 4 and len(mark) == 4
    assert np.allclose(v[faces.ravel()], quad) and np.allclose(uv[faces.ravel()], uvs)
    # a texture seam or another surface keeps its own corner
    uvs[3:] += 0.25
    assert len(weld(quad, uvs)[0]) == 6
    assert len(weld(quad, quad[:, :2], np.array([0, 0, 0, 128, 128, 128]))[0]) == 6


@pytest.mark.skipif(not (REPO_ROOT / "node_modules/.bin/gltf-transform").exists(),
                    reason="needs npm ci")
def test_simplify_drops_flat_triangles_and_keeps_the_outline(tmp_path):
    from berlin_lab_pipeline.convert_obj import meshopt_compress

    x, y = np.meshgrid(np.arange(21.0), np.arange(21.0))
    v = np.column_stack([x.ravel(), np.zeros(441), y.ravel()])
    a = (np.arange(20)[:, None] * 21 + np.arange(20)).ravel()
    f = np.concatenate([np.column_stack([a, a + 1, a + 22]), np.column_stack([a, a + 22, a + 21])])
    glb = tmp_path / "flat.glb"
    glb.write_bytes(trimesh.Trimesh(v, f, process=False).export(file_type="glb"))
    assert glb_triangles(glb) == 800
    meshopt_compress(glb, simplify=0.001)
    # The 80 border points stay so that neighbours still meet; the inside goes.
    assert 78 <= glb_triangles(glb) < 200
