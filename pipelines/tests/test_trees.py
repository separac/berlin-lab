import json

import numpy as np
import pytest

from berlin_lab_pipeline.trees import (
    Tree,
    build,
    ground_height,
    ground_points,
    in_bbox,
    parse_trees,
    tree_meshes,
)

pytest.importorskip("mapbox_earcut")


def _feature(e, n, h, k=6.0, group="Laubbäume", gid="a"):
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [e, n]},
        "properties": {"gisid": gid, "baumhoehe": h, "kronedurch": k, "stammumfg": 120,
                       "art_gruppe": group, "gattung_deutsch": "Linde"},
    }


def test_parse_trees_skips_unusable_heights():
    trees, skipped = parse_trees([
        _feature(391405, 5820190, 15),
        _feature(391405, 5820190, 0, gid="b"),
        _feature(391405, 5820190, 12, group="Nadelbäume", gid="c"),
    ])
    assert skipped == 1
    assert [t.conifer for t in trees] == [False, True]
    assert trees[0].crown_radius == 3.0
    assert trees[0].crown_base == pytest.approx(5.25)  # 0.35 x 15 m


def test_crown_base_has_a_floor_and_stays_below_the_top():
    small = Tree("s", 0, 0, 4.0, 2.0, None, False, None)
    assert small.crown_base == 2.0
    tiny = Tree("t", 0, 0, 2.5, 2.0, None, False, None)
    assert tiny.crown_base == 1.5


def test_ground_height_from_lod2(lod2_box):
    pts = ground_points([lod2_box])
    z = ground_height(pts, np.array([391405.0, 391420.0]), np.array([5820190.0, 5820204.0]))
    assert z == pytest.approx([34.0, 34.0])


def test_tree_meshes_span_crown_and_trunk():
    t = Tree("a", 100.0, 200.0, 15.0, 6.0, 120, False, None)
    m = tree_meshes([t], np.array([34.0]))
    v, _ = m["deciduous"]
    assert v[:, 2].max() == pytest.approx(34 + 15, abs=0.01)
    assert v[:, 2].min() == pytest.approx(34 + 5.25, abs=0.01)
    assert v[:, 0].max() - v[:, 0].min() == pytest.approx(6, abs=0.1)
    tv, _ = m["trunk"]
    assert tv[:, 2].min() == pytest.approx(34, abs=0.01)
    assert in_bbox([t], (90, 190, 95, 195), 10) == [t]
    assert in_bbox([t], (90, 190, 95, 195), 1) == []


def test_build_writes_tilesets_and_analysis_rows(lod2_box, tmp_path):
    from berlin_lab_pipeline.convert_citygml import convert

    convert([lod2_box], tmp_path / "target", allow_ballpark=True)
    trees, _ = parse_trees([
        _feature(391405, 5820190, 15),
        _feature(391420, 5820204, 10, group="Nadelbäume", gid="c"),
    ])
    out = tmp_path / "trees"
    build(trees, [lod2_box], tmp_path / "target" / "tileset.json", out, allow_ballpark=True)
    doc = json.loads((out / "trees.json").read_text())
    assert doc["schema"] == "berlin-lab/trees@1"
    assert doc["tilesets"] == {"deciduous": "deciduous/tileset.json",
                               "evergreen": "evergreen/tileset.json"}
    rows = {r[6]: dict(zip(doc["columns"], r, strict=True)) for r in doc["trees"]}
    leafy = rows[1]
    assert leafy["top"] - leafy["ground"] == pytest.approx(15, abs=0.05)
    assert leafy["crown_base"] - leafy["ground"] == pytest.approx(5.25, abs=0.05)
    assert leafy["crown_radius"] == 3.0
    assert leafy["from_mesh"] == 0
    # Same chain as the target tileset: 14 m grid-south of the box centre; local ENU
    # points to true north, about 1.3 degrees off grid north here (0.3 m over 14 m).
    assert leafy["east"] == pytest.approx(0.32, abs=0.1)
    assert leafy["north"] == pytest.approx(-14.0, abs=0.1)
    for name in ("deciduous", "evergreen"):
        assert (out / name / "tileset.json").exists()
        assert (out / name / "content.glb").stat().st_size > 0
