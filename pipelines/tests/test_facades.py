import json

import numpy as np
import pytest

pytest.importorskip("scipy")

from berlin_lab_pipeline import facades as fc
from berlin_lab_pipeline import tree_clean as tc


def painted_wall(width=16.0, height=14.0, rows=(2.0, 5.5, 9.0), cols=(2.0, 5.0, 8.0, 11.0, 14.0),
                 half=0.55):
    """Plaster wall with dark windows (1.1 x 1.7 m by default) whose centres are known."""
    ring = np.array([[0, 0], [width, 0], [width, height], [0, height]], float)
    w = fc.Wall("b", 0, np.zeros(3), np.array([1.0, 0, 0]), np.array([0, -1.0, 0]), [ring])
    h, n = round(height / fc.RES), round(width / fc.RES)
    rgb = np.full((h, n, 3), 190.0) + np.random.default_rng(0).normal(0, 4, (h, n, 1))
    for z in rows:
        for s in cols:
            r0, r1 = (int((height - z - k * 0.85) / fc.RES) for k in (1, -1))
            c0, c1 = (int((s + k * half) / fc.RES) for k in (-1, 1))
            rgb[r0:r1, c0:c1] = 60
    w.rgb = rgb.clip(0, 255).astype(np.uint8)
    w.relief = np.full((h, n), 0.3, np.float32)
    return w


def test_finds_every_painted_window_and_nothing_else():
    w = painted_wall()
    fc.settle(w)
    d = fc.analyse(w, ground=-1.0)
    got = [q for q in d["windows"] if q["status"] == "measured"]
    assert len(got) == 15
    for q in got:
        assert min(abs(q["s"] - s) for s in (2, 5, 8, 11, 14)) < 0.2
        assert min(abs(q["z"] - z) for z in (2.0, 5.5, 9.0)) < 0.25
        assert 0.8 < q["w"] < 1.5 and 1.3 < q["h"] < 2.2
    assert fc.trustworthy(d)
    assert not d["bays"] and not d["balconies"]


def test_wide_windows_get_their_real_size_and_place():
    # Wider than any box of the first search (1.8 m).
    w = painted_wall(width=20.0, cols=(2.5, 7.5, 12.5, 17.5), half=1.2)
    fc.settle(w)
    first = fc.detect_windows(w)
    assert max(q["w"] for q in first) <= 1.8
    got = fc.refine(w, first)
    assert len(got) == 12
    for q in got:
        assert min(abs(q["s"] - s) for s in (2.5, 7.5, 12.5, 17.5)) < 0.15
        assert q["w"] == pytest.approx(2.4, abs=0.25) and q["h"] == pytest.approx(1.7, abs=0.25)


def test_blank_wall_is_left_alone():
    w = painted_wall(rows=())
    assert not fc.trustworthy(fc.analyse(w, ground=-1.0))


def test_settle_moves_the_wall_to_the_photomesh():
    w = painted_wall()
    fc.settle(w)
    assert w.offset == pytest.approx(0.3, abs=1e-5)
    assert w.origin == pytest.approx([0, -0.3, 0], abs=1e-5)
    assert np.abs(w.relief).max() < 1e-5


def grid_plane(step=0.7, size=20.0, y=0.0):
    a = np.arange(0, size, step)
    s, z = (x.ravel() for x in np.meshgrid(a, a))
    p = np.stack([s, np.full_like(s, y), z], 1)
    ds, dz = np.array([step, 0, 0]), np.array([0, 0, step])
    c = p + ds + dz
    tri = np.concatenate([np.stack([p, p + ds, c], 1), np.stack([p, c, p + dz], 1)])
    return tri, tri[..., [0, 2]] / size


def area(t):
    return np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2


def test_split_keeps_area_and_uv():
    tri, uv = grid_plane()
    t, q, v = fc.split(tri, uv, tri[..., 0] - 7.3)
    assert area(t) == pytest.approx(area(tri))
    assert np.allclose(q * 20.0, t[..., [0, 2]])
    assert not ((v > 1e-9).any(axis=1) & (v < -1e-9).any(axis=1)).any()


def test_carve_cuts_exactly_at_the_wall_edges():
    tri, uv = grid_plane()
    w = painted_wall(width=10.0, height=12.0)
    w.origin = np.array([4.0, 0, 0])
    w.detected = {"top": 12.0, "bays": [], "balconies": []}
    t, _, n = fc.carve(tri, uv, [(w, 0.5)])  # ground so that the hole starts at z = 0
    assert n > 0
    assert area(tri) - area(t) == pytest.approx(10.0 * 12.0, rel=1e-6)


def test_drop_loose_keeps_what_is_attached():
    w = painted_wall(width=10.0, height=12.0)
    w.detected = {"top": 12.0}
    plane, uv = grid_plane(y=5.0)
    shred = np.array([[[3, -1.5, 5], [4, -1.5, 5], [3, -1.5, 6.0]]])
    parts, n = fc.drop_loose([("photo", np.concatenate([plane, shred]),
                               np.concatenate([uv, np.zeros((1, 3, 2))]), "x.jpg")], [(w, 0.0)])
    assert n == 1 and len(parts[0][1]) == len(plane)


def test_obj_round_trip_keeps_materials(tmp_path):
    from PIL import Image

    tri, uv = grid_plane(step=5.0)
    for name, value in (("a.png", 10), ("b.png", 200)):
        Image.fromarray(np.full((8, 8, 3), value, np.uint8)).save(tmp_path / name)
    fc.write_obj(tmp_path / "t.obj", [("photo0", tri, uv, "a.png"),
                                      ("facades-glass", tri + 1, uv, "b.png")])
    tile = fc.load_mesh(tmp_path / "t.obj", np.zeros(3))
    files = fc.tile_textures(tmp_path / "t.obj", tile)
    assert {f: int(t[0, 0, 0]) for f, t in zip(files, tile.textures, strict=True)} == {
        "a.png": 10, "b.png": 200}


def test_glass_and_reveals_are_marked_for_the_shader(tmp_path):
    trimesh = pytest.importorskip("trimesh")
    from PIL import Image

    from berlin_lab_pipeline.texture_lod import build

    tri, uv = grid_plane(step=5.0)
    tri = tri + [391000, 5820000, 40]
    Image.fromarray(np.full((64, 64, 3), 90, np.uint8)).save(tmp_path / "a.png")
    fc.write_obj(tmp_path / "far.obj", [("photo0", tri, uv, "a.png")])
    fc.write_obj(tmp_path / "near.obj", [("photo0", tri, uv, "a.png"),
                                         ("facades-glass", tri[:4], uv[:4], "a.png")])
    m = build(tmp_path / "far.obj", tmp_path / "out", levels=2, allow_ballpark=True,
              near_obj=tmp_path / "near.obj", trees_url="../trees/tileset.json")
    assert m["levels"][0]["geometric_error"] >= 4
    ts = json.loads((tmp_path / "out" / "tileset.json").read_text())
    assert ts["extras"]["companions"] == [{"url": "../trees/tileset.json", "role": "trees"}]
    alpha = []
    for p in (tmp_path / "out" / "tileset" / "L1").glob("*.glb"):
        for g in trimesh.load(p, force="scene").geometry.values():
            c = g.visual.vertex_attributes.get("color")
            per_vertex = np.full(len(g.vertices), 255) if c is None else np.asarray(c)[:, 3]
            alpha += per_vertex[g.faces.ravel()].tolist()  # corners share vertices
    assert alpha.count(0) == 12
    assert set(alpha) == {0, 255}


def test_portico_stays_photomesh():
    windows = [{"status": "measured"}] * 10
    flat = {"windows": windows, "readable": 0.8, "fit": {"back": 0.01, "front": 0.1, "panes": 0.16}}
    assert fc.trustworthy(flat)
    # colonnade: wall far behind the columns; palace: most windows missed
    assert not fc.trustworthy({**flat, "fit": {"back": 0.26, "front": 0.2, "panes": 0.1}})
    assert not fc.trustworthy({**flat, "fit": {"back": 0.0, "front": 0.1, "panes": 0.04}})


def test_crown_mask_follows_the_sectors():
    tree = {"x": 0, "y": 0, "ground": 50, "height": 10, "crown_radius": 3,
            "sectors": [1, 1, 1, 1, 4, 4, 4, 4]}  # wide to the north, narrow to the south
    p = np.array([[0.5, 3.5, 56], [0.5, -3.5, 56], [0.5, 3.5, 50.5], [0.5, 3.5, 65]], float)
    assert tc.crown_mask(p, [tree]).tolist() == [True, False, False, False]


def test_ground_patch_fills_with_the_height_around_it():
    known = np.ones((20, 20), bool)
    known[8:12, 8:12] = False
    grid = tc.Grid(np.zeros(2), np.full(2, 10.0))
    tri, uv, image = tc.ground_patch(np.where(known, 42.0, 0.0), np.full((20, 20, 3), 120.0),
                                     known, ~known, grid)
    assert len(tri) == 32
    assert np.allclose(tri[..., 2], 42.0 - 0.03)
    assert tri[..., :2].min() == 4.0 and tri[..., :2].max() == 6.0
    assert abs(image.mean() - 120) < 2
    assert np.allclose(uv * 10, tri[..., :2])


def test_tall_windows_are_one_row_and_storeys_stay_two():
    def row(floor, z, h):
        return [{"s": s, "z": z, "w": 1.4, "h": h, "floor": floor, "score": 0.2}
                for s in (2.0, 5.0, 8.0, 11.0)]

    tall = fc.join_tall(row(0, 12.0, 1.4) + row(1, 8.0, 1.6) + row(2, 6.3, 1.6) + row(3, 2.0, 1.2))
    assert sorted({q["z"] for q in tall}) == [2.0, 7.15, 12.0]
    assert {q["h"] for q in tall if q["z"] == 7.15} == {3.3}
    storeys = row(0, 9.0, 1.8) + row(1, 6.0, 1.8)
    assert fc.join_tall(storeys) == storeys
    assert fc.tangled(tall) == 0
    assert fc.tangled(row(0, 8.0, 1.6) + row(1, 7.0, 1.6)) == 1
