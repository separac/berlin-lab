import json

import numpy as np
import pytest

from berlin_lab_pipeline.align_lod2 import robust_shift
from berlin_lab_pipeline.convert_citygml import (
    build_meshes,
    convert,
    in_bbox,
    newell_normal,
    parse_citygml,
    triangulate,
)

pytest.importorskip("mapbox_earcut")


def _area(v, f):
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1).sum()


def test_parse_merges_building_parts(lod2_box):
    (b,) = parse_citygml(lod2_box)
    assert b.id == "TEST_BOX"
    kinds = sorted(k for k, _ in b.surfaces)
    assert kinds.count("WallSurface") == 4
    assert {"RoofSurface", "GroundSurface", "ClosureSurface"} <= set(kinds)
    holes = [rings for k, rings in b.surfaces if len(rings) > 1]
    assert len(holes) == 1  # the window ring


def test_triangulate_keeps_holes_and_outward_normal(lod2_box):
    (b,) = parse_citygml(lod2_box)
    wall = next(rings for k, rings in b.surfaces if len(rings) > 1)
    v, f = triangulate(wall)
    assert _area(v, f) == pytest.approx(10 * 6 - 2 * 2)
    n = newell_normal(wall[0])
    a, bb, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    assert np.all(np.einsum("ij,j->i", np.cross(bb - a, c - a), n) > 0)
    assert n == pytest.approx([0, -1, 0])  # south wall faces south


def test_meshes_leave_out_closure_surfaces(lod2_box):
    buildings = parse_citygml(lod2_box)
    meshes = build_meshes(buildings)
    assert set(meshes) == {"RoofSurface", "WallSurface", "GroundSurface"}
    assert "ClosureSurface" in build_meshes(buildings, closure=True)
    v, f, n = meshes["RoofSurface"]
    assert _area(v, f) == pytest.approx(80)
    assert np.allclose(n, [0, 0, 1])


def test_bbox_filter(lod2_box):
    (b,) = parse_citygml(lod2_box)
    assert in_bbox(b, (391400, 5820200, 391410, 5820210), 0)
    assert not in_bbox(b, (391000, 5820000, 391100, 5820100), 0)
    assert in_bbox(b, (391000, 5820000, 391100, 5820100), 400)


def test_convert_box_to_tileset(lod2_box, tmp_path):
    trimesh = pytest.importorskip("trimesh")
    build = convert([lod2_box], tmp_path, allow_ballpark=True)
    ts = json.loads((tmp_path / "tileset.json").read_text())
    box = ts["root"]["boundingVolume"]["box"]
    assert box[11] == pytest.approx(3, abs=0.05)  # 6 m tall
    assert build["buildings"] == {"in_file": 1, "converted": 1}
    assert build["triangles_by_kind"]["RoofSurface"] == 2
    loaded = trimesh.load(tmp_path / "content.glb", force="scene")
    assert len(loaded.geometry) == 3
    gltf = (tmp_path / "content.glb").read_bytes()
    assert b"NORMAL" in gltf[:4000]


def test_robust_shift_recovers_offset_despite_outliers():
    rng = np.random.default_rng(0)
    ang = rng.uniform(0, 2 * np.pi, 2000)
    n = np.column_stack([np.cos(ang), np.sin(ang)])
    d = n @ np.array([0.3, -0.2]) + 0.1 + rng.normal(0, 0.05, len(ang))
    d[:200] += rng.uniform(1, 3, 200)  # balconies, trees
    fit = robust_shift(n, d)
    assert fit["dx_east_m"] == pytest.approx(0.3, abs=0.05)
    assert fit["dy_north_m"] == pytest.approx(-0.2, abs=0.05)
    assert fit["outward_bias_m"] == pytest.approx(0.1, abs=0.1)
