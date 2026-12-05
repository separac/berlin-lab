import json

import numpy as np
import pytest

from berlin_lab_pipeline.detail_bake import Camera, look_at, main, sample_bilinear


def test_camera_projects_its_own_rays_back_to_pixel_centres():
    cam = look_at(np.array([10.0, -30, 20]), np.array([0.0, 0, 0]), 50, 16)
    o, d = cam.rays()
    pts = o + d * 25
    px, py, z = cam.project(pts)
    xs, ys = np.meshgrid(np.arange(16) + 0.5, np.arange(16) + 0.5)
    np.testing.assert_allclose(px, xs.ravel(), atol=1e-6)
    np.testing.assert_allclose(py, ys.ravel(), atol=1e-6)
    assert np.all(z > 0)
    roundtrip = Camera.from_json(json.loads(json.dumps(cam.to_json())))
    np.testing.assert_allclose(roundtrip.rot, cam.rot, atol=1e-6)


def test_sample_bilinear_hits_pixel_centres_exactly():
    img = np.arange(12, dtype=np.float32).reshape(3, 4, 1)
    out = sample_bilinear(img, np.array([0.5, 2.5, 1.0]), np.array([0.5, 1.5, 0.5]))
    np.testing.assert_allclose(out[:, 0], [0, 6, 0.5], atol=1e-5)


def _write_ground_tile(tmp_path):
    from PIL import Image

    size = 128
    yy, xx = np.mgrid[0:size, 0:size]
    tex = np.stack([xx / size, yy / size, 0.5 + 0.4 * ((xx // 16 + yy // 16) % 2)], -1)
    Image.fromarray((tex * 255).astype(np.uint8)).save(tmp_path / "g.png")
    (tmp_path / "g.mtl").write_text("newmtl ground\nKd 1 1 1\nmap_Kd g.png\n")
    e0, n0 = 391000.0, 5820000.0
    obj = ["mtllib g.mtl", "o ground", "usemtl ground"]
    obj += [f"v {e0 + x} {n0 + y} 35" for x, y in [(0, 0), (200, 0), (200, 200), (0, 200)]]
    obj += ["vt 0 0", "vt 1 0", "vt 1 1", "vt 0 1", "f 1/1 2/2 3/3", "f 1/1 3/3 4/4"]
    # a few triangles inside the block so the crop has more than the two big ones
    k = 5
    for i in range(3):
        x = 80 + 15 * i
        obj += [f"v {e0 + x} {n0 + 90} 35.01", f"v {e0 + x + 10} {n0 + 90} 35.01",
                f"v {e0 + x} {n0 + 100} 35.01",
                f"vt {x / 200} 0.45", f"vt {(x + 10) / 200} 0.45", f"vt {x / 200} 0.5",
                f"f {k}/{k} {k + 1}/{k + 1} {k + 2}/{k + 2}"]
        k += 3
    p = tmp_path / "g.obj"
    p.write_text("\n".join(obj) + "\n")
    return p, (e0 + 70, n0 + 70, e0 + 130, n0 + 130)


def test_identity_bake_reproduces_the_original_texture(tmp_path):
    pytest.importorskip("embreex")
    pytest.importorskip("xatlas")
    from PIL import Image

    obj, crop = _write_ground_tile(tmp_path)
    views = tmp_path / "views"
    main(["views", str(obj), "--crop", *map(str, crop), "--out", str(views), "--size", "96",
          "--close", "6"])
    doc = json.loads((views / "views.json").read_text())
    assert len(doc["views"]) >= 15
    base, ident = tmp_path / "base", tmp_path / "ident"
    main(["bake", str(obj), "--views", str(views), "--out", str(base), "--texel", "0.5"])
    main(["bake", str(obj), "--views", str(views), "--enhanced", str(views / "views"),
          "--out", str(ident), "--texel", "0.5"])
    m = json.loads((ident / "build-manifest-detail.json").read_text())
    assert m["result"]["coverage"] > 0.9
    a = np.asarray(Image.open(base / "g-detail.jpg"), dtype=float)
    b = np.asarray(Image.open(ident / "g-detail.jpg"), dtype=float)
    assert np.median(np.abs(a - b)) < 12  # views only resample the same texture
    text = (ident / "g.obj").read_text()
    assert "usemtl detail" in text and "usemtl ground" in text


def test_patch_only_writes_just_the_block_and_its_outline(tmp_path):
    pytest.importorskip("embreex")
    pytest.importorskip("xatlas")
    from berlin_lab_pipeline.detail_bake import add_clip_extras

    obj, crop = _write_ground_tile(tmp_path)
    views = tmp_path / "views"
    main(["views", str(obj), "--crop", *map(str, crop), "--out", str(views), "--size", "64",
          "--close", "3"])
    out = tmp_path / "patch"
    main(["bake", str(obj), "--views", str(views), "--out", str(out), "--texel", "0.5",
          "--patch-only"])
    text = (out / "g.obj").read_text()
    assert "usemtl detail" in text and "usemtl ground" not in text
    ts = tmp_path / "tileset.json"
    ts.write_text(json.dumps({"asset": {"version": "1.1"}, "root": {}}))
    add_clip_extras(ts, views)
    ring = json.loads(ts.read_text())["extras"]["clipPolygon"]
    assert len(ring) == 4
    assert all(13.3 < lon < 13.5 and 52.4 < lat < 52.6 for lon, lat in ring)
