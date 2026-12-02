import json
import zipfile

from berlin_lab_pipeline.inspect_tile import guess_crs, inspect_path, main


def test_inspect_obj_counts_and_area(cube_dir):
    r = inspect_path(cube_dir / "tile_cube.obj")
    o = r["objs"][0]
    assert o["vertices"] == 12
    assert o["faces"] == 6
    assert o["triangles"] == 12
    assert o["objects"] == 2
    assert o["materials_used"] == 2
    # ground 60x60 + five cube faces 20x20 = 3600 + 2000
    assert abs(o["surface_area_m2"] - 5600.0) < 1e-6
    assert o["texture_pixels"] == 64 * 64 + 32 * 32
    assert "EPSG:25833" in o["crs_guess"]
    assert o["bbox_min"][2] == 35.0 and o["bbox_max"][2] == 55.0
    assert not o["warnings"]


def test_inspect_zip_reports_unpacked_size(cube_dir, tmp_path):
    z = tmp_path / "tile.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for f in cube_dir.iterdir():
            zf.write(f, f"tile/{f.name}")
    r = inspect_path(z)
    assert r["zip_entries"] == 5
    assert r["unpacked_bytes"] > 0
    assert r["totals"]["triangles"] == 12
    assert r["source"] == "tile.zip"  # no absolute paths in committed benchmarks


def test_crs_guess():
    assert "local" in guess_crs([-10, -10, 0], [500, 500, 50])
    assert "geographic" in guess_crs([13.3, 52.5, 0], [13.4, 52.6, 1])


def test_cli_writes_json(cube_dir, tmp_path):
    out = tmp_path / "baseline.json"
    main([str(cube_dir / "tile_cube.obj"), "--out", str(out)])
    data = json.loads(out.read_text())
    assert data["schema"] == "berlin-lab/baseline@1"
