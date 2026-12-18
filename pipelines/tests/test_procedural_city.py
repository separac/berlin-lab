import json

import numpy as np
import pytest

from berlin_lab_pipeline.procedural_city import (
    Mesh,
    ccw,
    facade,
    generate,
    inside,
    offset_polygon,
)

pytest.importorskip("mapbox_earcut")


def test_polygon_offset():
    # Coordinates are deliberately large, just like the actual official LoD2 data.
    square = np.array(
        [[392800, 5821950], [392810, 5821950], [392810, 5821960], [392800, 5821960]], dtype=float
    )
    outer = offset_polygon(square[::-1], 3)
    assert np.allclose(outer.min(axis=0), square.min(axis=0) - 3)
    assert np.allclose(outer.max(axis=0), square.max(axis=0) + 3)
    assert inside(square.mean(axis=0), ccw(square))
    assert not inside(square.mean(axis=0) + 20, ccw(square))


def test_recessed_windows_are_real_geometry():
    wall = np.array(
        [
            [392800, 5821950, 52],
            [392812, 5821950, 52],
            [392812, 5821950, 66],
            [392800, 5821950, 66],
        ],
        dtype=float,
    )
    near, far, shared = Mesh(), Mesh(), Mesh()
    n = facade(near, [wall], "plaster0", 52, np.random.default_rng(42), True, True, True)
    f = facade(far, [wall], "plaster0", 52, np.random.default_rng(42), True, True, False)
    assert n == f > 0
    assert "reveal" in near.parts and "reveal" not in far.parts
    assert "frame" in near.parts and "stone" in near.parts
    assert facade(shared, [wall], "plaster0", 52, np.random.default_rng(42), False, True, True) == 0
    # Openings remove actual area from the wall instead of overlapping its plane.
    v, faces, _, _ = near.parts["plaster0"][0]
    a, b, c = v[faces[:, 0]], v[faces[:, 1]], v[faces[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2
    assert 0 < area < 12 * 14


def test_block_tileset_lods_and_provenance(lod2_box, tmp_path):
    p = np.array([[391395, 5820195], [391415, 5820195], [391415, 5820215], [391395, 5820215]])
    manifest = generate([lod2_box], p, [], tmp_path, allow_ballpark=True)
    root = json.loads((tmp_path / "tileset.json").read_text())
    assert manifest["buildings"] == 1
    assert root["extras"]["renderMaterial"] == "pbr"
    assert len(root["extras"]["clipPolygon"]) == 4
    assert root["root"]["refine"] == "REPLACE"
    assert root["root"]["geometricError"] > root["root"]["children"][0]["geometricError"]
    for level in ("coarse", "far", "near"):
        assert (tmp_path / level / "content.glb").stat().st_size > 0
    parent = np.array(root["root"]["transform"]).reshape(4, 4).T
    child = np.array(root["root"]["children"][0]["transform"]).reshape(4, 4).T
    far = json.loads((tmp_path / "far/tileset.json").read_text())
    assert np.allclose(parent @ child, np.array(far["root"]["transform"]).reshape(4, 4).T)
    child2 = np.array(root["root"]["children"][0]["children"][0]["transform"]).reshape(4, 4).T
    near = json.loads((tmp_path / "near/tileset.json").read_text())
    assert np.allclose(parent @ child @ child2, np.array(near["root"]["transform"]).reshape(4, 4).T)


def test_observed_roof_uses_matching_source_and_rejects_wrong_height(tmp_path):
    pytest.importorskip("embreex")
    from PIL import Image

    from berlin_lab_pipeline.convert_citygml import Building
    from berlin_lab_pipeline.procedural_city import observed_roofs

    # A tiny textured photo roof with a known source colour.
    Image.new("RGB", (4, 4), (177, 80, 52)).save(tmp_path / "roof.png")
    (tmp_path / "roof.mtl").write_text("newmtl roof\nmap_Kd roof.png\n")
    obj = tmp_path / "roof.obj"
    obj.write_text(
        "mtllib roof.mtl\nv 0 0 50\nv 4 0 50\nv 4 4 50\nv 0 4 50\n"
        "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nusemtl roof\n"
        "f 1/1 2/2 3/3\nf 1/1 3/3 4/4\n"
    )
    surface = np.array([[0, 0, 50], [4, 0, 50], [4, 4, 50], [0, 4, 50]], dtype=float)
    b = Building("test", [("RoofSurface", [surface])])
    data, stats = observed_roofs([b], obj, (0, 0, 4, 4), texel=0.25)
    assert stats["coverage"] > 0.95
    assert np.allclose(np.array(data[0])[8, 8], [177, 80, 52], atol=1)
    b.surfaces[0][1][0][:, 2] += 5
    data, stats = observed_roofs([b], obj, (0, 0, 4, 4), texel=0.25)
    assert data is None and stats["coverage"] == 0
