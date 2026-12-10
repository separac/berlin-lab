import json

import pytest

from berlin_lab_pipeline.fetch_tum import fetch, textures_from_mtl

MTL = """newmtl a
map_Kd Mesh_1234_56789_-002-0.jpg
newmtl b
map_Kd Mesh_1234_56789_-002-1.jpg
newmtl c
map_Kd Mesh_1234_56789_-002-0.jpg
"""


def test_textures_from_mtl_keeps_order_without_duplicates():
    assert textures_from_mtl(MTL) == ["Mesh_1234_56789_-002-0.jpg", "Mesh_1234_56789_-002-1.jpg"]


def test_fetch_downloads_all_files_and_records_manifest(tmp_path):
    tile = "1234_56789_-002"
    remote = tmp_path / "remote" / tile
    remote.mkdir(parents=True)
    (remote / f"Mesh_{tile}.mtl").write_text(MTL)
    (remote / f"Mesh_{tile}.obj").write_text("v 0 0 0\n")
    for i in (0, 1):
        (remote / f"Mesh_{tile}-{i}.jpg").write_bytes(b"\xff\xd8jpg")
    data = tmp_path / "data"
    man = tmp_path / "manifest.json"

    paths = fetch(tile, data, base_url=(tmp_path / "remote").as_uri() + "/", manifest_path=man)

    assert [p.name for p in paths] == [f"Mesh_{tile}.mtl", f"Mesh_{tile}.obj",
                                       f"Mesh_{tile}-0.jpg", f"Mesh_{tile}-1.jpg"]
    assert all(p.parent == data / "raw" / "mesh" / "tum" / tile for p in paths)
    entries = json.loads(man.read_text())["files"]
    assert len(entries) == 4
    assert all(e["sha256"] and e["source"] == "mesh" for e in entries.values())


def test_fetch_rejects_bad_tile_id(tmp_path):
    with pytest.raises(SystemExit):
        fetch("../etc", tmp_path, manifest_path=tmp_path / "m.json")


def test_listing_grid_and_areas():
    from berlin_lab_pipeline.fetch_tum import areas, coverage, in_bbox, parse_listing, tile_bounds

    html = "".join(f'<a href="{t}/">{t}/</a>' for t in
                   ["3912_58200_-002", "3916_58200_-002", "3912_58203_-002", "3998_58023_-002"])
    tiles = parse_listing(html + '<a href="../">x</a>')
    assert len(tiles) == 4
    assert tile_bounds("3912_58200_-002") == (391242.4, 5820013.6, 391626.4, 5820397.6)
    groups = areas(tiles)
    assert [len(g) for g in groups] == [3, 1]
    cov = coverage(tiles)
    assert cov["tiles"] == 4
    assert cov["areas"][0]["bbox"] == [391242.4, 5820013.6, 392010.4, 5820781.6]
    assert in_bbox(tiles, [391300, 5820100, 391400, 5820200]) == ["3912_58200_-002"]
