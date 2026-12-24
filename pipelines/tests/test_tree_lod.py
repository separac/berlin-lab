import json
import math

import numpy as np
import pytest

from berlin_lab_pipeline import tree_lod


def test_tile_grid_cuts_last_row_and_column():
    tiles = tree_lod.tile_grid((390800, 5819600, 392684, 5820384))
    assert len(tiles) == 5 * 3
    assert tiles[0] == {"id": "390800_5819600", "bbox": [390800, 5819600, 391184, 5819984]}
    last = tiles[-1]["bbox"]
    assert last[2] == 392684 and last[3] == 5820384
    assert tiles[-1]["id"] == "392336_5820368"


def test_km_tiles_include_margin():
    assert tree_lod.km_tiles((390990, 5819995, 391500, 5820500), margin=15) == [
        "390_5819", "391_5819", "390_5820", "391_5820"]
    assert tree_lod.km_tiles((391100, 5820100, 391500, 5820500), margin=15) == ["391_5820"]


def test_near_error_matches_cesium_sse():
    ge = tree_lod.near_error(150)
    # Cesium: sse = ge * height / (distance * 2 tan(fov / 2)); refines when sse > 16
    sse = ge * tree_lod.SCREEN_PX / (150 * 2 * math.tan(tree_lod.FOV / 2))
    assert sse == pytest.approx(tree_lod.SSE)


def _tree(**kw):
    t = {"id": "t1", "x": 10.0, "y": 20.0, "ground": 35.0, "height": 15.0, "crown_radius": 4.0,
         "sectors": [4.0, 4.5, 5.0, 4.0, 3.5, 3.0, 3.5, 4.0], "crown_base": 4.0,
         "colour": [0.05, 0.09, 0.03]}
    t.update(kw)
    return t


@pytest.mark.parametrize("conifer", [False, True])
def test_crown_body_is_closed_and_in_place(conifer):
    trimesh = pytest.importorskip("trimesh")
    v, f, c = tree_lod.crown_body(_tree(conifer=conifer))
    assert len(v) == len(c) == 40
    crown = trimesh.Trimesh(v[:34], f[f.max(axis=1) < 34], process=False)
    assert crown.is_watertight
    assert crown.volume > 0  # outward winding
    assert v[:, 2].max() == pytest.approx(50.0)  # ground + height
    assert v[34:, 2].min() == pytest.approx(34.7)  # trunk foot below ground
    assert np.allclose(c[0], [0.05, 0.09, 0.03])


def test_plausible_colours_replace_dark_and_blue():
    cols = np.array([[0.05, 0.08, 0.03], [0.06, 0.09, 0.04], [0.05, 0.08, 0.03],
                     [0.01, 0.01, 0.01], [0.03, 0.04, 0.06]])
    out = tree_lod.plausible_colours(cols)
    med = np.median(cols, axis=0)
    assert np.allclose(out[3], med) and np.allclose(out[4], med)
    assert np.allclose(out[:3], cols[:3])


def test_compose_nests_near_in_far_frame(tmp_path):
    def tileset(path, transform):
        path.mkdir(parents=True)
        (path / "tileset.json").write_text(json.dumps({"root": {
            "transform": transform, "boundingVolume": {"box": [0] * 3 + [1, 0, 0, 0, 1, 0,
                                                                         0, 0, 1]}}}))

    far = np.eye(4)
    far[:3, 3] = [3783000.0, 901000.0, 5038000.0]
    near = far.copy()
    near[:3, 3] += [1.0, -2.0, 0.5]
    tileset(tmp_path / "tiles/a/far", [float(x) for x in far.flatten(order="F")])
    tileset(tmp_path / "tiles/a/near", [float(x) for x in near.flatten(order="F")])
    ts = tree_lod.compose([{"id": "a", "far": "tiles/a/far", "near": "tiles/a/near"}],
                          tmp_path, 150, (390800, 5819600, 391184, 5819984), (60, 120))
    node = ts["root"]["children"][0]
    assert node["refine"] == "REPLACE"
    assert node["geometricError"] == pytest.approx(tree_lod.near_error(150), abs=1e-3)
    child = node["children"][0]
    rel = np.array(child["transform"]).reshape(4, 4, order="F")
    assert np.allclose(far @ rel, near)
    region = ts["root"]["boundingVolume"]["region"]
    assert region[0] < region[2] and region[1] < region[3]
    assert math.degrees(region[0]) == pytest.approx(13.38, abs=0.05)


def test_plausible_height_drops_towers_and_caps_register_trees():
    tp = np.column_stack([np.zeros(200), np.zeros(200),
                          35 + np.r_[np.linspace(2, 18, 150), np.linspace(60, 140, 50)]])
    row = {"height": 140.0, "ground": 35.0}
    assert tree_lod.plausible_height({**row, "from_register": False}, tp) is None
    h = tree_lod.plausible_height({**row, "from_register": True}, tp, reg_h=16)
    assert 16 <= h <= 25.6
    assert tree_lod.plausible_height({"height": 18.0, "ground": 35.0}, None) == 18.0


def test_near_level_stays_in_place_when_it_steps_down(tmp_path):
    """Every step to a smaller level starts from fresh vertices, also for the crown cores."""
    trimesh = pytest.importorskip("trimesh")
    from PIL import Image

    from berlin_lab_pipeline.georef import build_chain

    try:
        chain = build_chain()
    except Exception as e:  # geoid grid not available offline
        pytest.skip(str(e))
    t = {"id": "a", "x": 391500.0, "y": 5820000.0, "ground": 35.0, "height": 12.0,
         "crown_radius": 4.0, "sectors": [4.0] * 8, "crown_base": 3.0, "conifer": False,
         "colour": [0.1, 0.15, 0.08], "_tint": np.array([0.5, 0.6, 0.4])}
    skel = [tree_lod.grow_tree((t, None))]
    _, level = tree_lod.write_near([t], skel, tmp_path, chain, Image.new("RGBA", (8, 8)), False, 1)
    assert level["leaf_cards_per_tree"] == tree_lod.NEAR_LEVELS[-1][1]
    scene = trimesh.load(tmp_path / "content.glb", force="scene")
    for g in scene.geometry.values():
        assert np.isfinite(g.vertices).all() and np.ptp(g.vertices, axis=0).max() < 20
