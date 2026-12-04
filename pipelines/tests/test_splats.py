import json

import numpy as np
import pytest
import trimesh
from PIL import Image

from berlin_lab_pipeline import spz
from berlin_lab_pipeline.lod2_heightmap import decode, encode, rasterize_max
from berlin_lab_pipeline.mesh_to_splats import (
    lattice_points,
    oct_decode,
    oct_encode,
    sample_splats,
    write_tileset,
)


def _random_splats(n, rng):
    q = rng.normal(size=(n, 4))
    return {
        "positions": rng.uniform(-500, 500, size=(n, 3)),
        "colors": rng.uniform(0.05, 0.95, size=(n, 3)),
        "alphas": rng.uniform(0.1, 1.0, size=n),
        "scales": rng.uniform(0.01, 1.0, size=(n, 3)),
        "rotations": q / np.linalg.norm(q, axis=1, keepdims=True),
    }


def test_spz_roundtrip_within_quantisation():
    rng = np.random.default_rng(1)
    s = _random_splats(500, rng)
    d = spz.decode(spz.encode(**s))
    assert np.abs(d["positions"] - s["positions"]).max() < 1 / 4096
    assert np.abs(d["colors"] - s["colors"]).max() < 0.01
    assert np.abs(d["alphas"] - s["alphas"]).max() < 0.003
    assert np.abs(np.log(d["scales"]) - np.log(s["scales"])).max() < 0.04
    # q and -q are the same rotation; the decoder returns w >= 0.
    dots = np.abs((d["rotations"] * s["rotations"]).sum(axis=1))
    assert dots.min() > 0.99


def test_spz_rejects_positions_out_of_range():
    rng = np.random.default_rng(2)
    s = _random_splats(3, rng)
    s["positions"][0, 0] = 3000.0
    with pytest.raises(ValueError):
        spz.encode(**s)


def test_oct_normals_roundtrip():
    rng = np.random.default_rng(3)
    n = rng.normal(size=(1000, 3))
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    back = oct_decode(oct_encode(n))
    assert np.degrees(np.arccos(np.clip((back * n).sum(axis=1), -1, 1))).max() < 1.5


def test_lattice_density_and_slivers():
    # Right triangle 10 x 10 m: area 50 m^2, about 50 / 0.5^2 = 200 points at 0.5 m.
    a = np.array([[0.0, 0, 0], [0, 0, 0]])
    b = np.array([[10.0, 0, 0], [5.0, 0, 0]])
    c = np.array([[0.0, 10, 0], [5.0, 0.01, 0]])  # second one is a sliver
    bary, tri = lattice_points(a, b, c, 0.5)
    assert 180 <= (tri == 0).sum() <= 220
    assert (tri == 1).sum() >= 1  # the sliver keeps one splat
    assert (bary >= -1e-9).all() and (bary.sum(axis=1) <= 1 + 1e-9).all()


def _textured_quad(size=4.0):
    """Horizontal 4 x 4 m quad (glTF Y-up), left half red, right half blue."""
    v = np.array([[0, 0, 0], [size, 0, 0], [size, 0, -size], [0, 0, -size]], float)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    img = np.zeros((8, 8, 3), np.uint8)
    img[:, :4] = (255, 0, 0)
    img[:, 4:] = (0, 0, 255)
    mat = trimesh.visual.material.PBRMaterial(baseColorTexture=Image.fromarray(img))
    return trimesh.Trimesh(
        v, f, visual=trimesh.visual.TextureVisuals(uv=uv, material=mat), process=False
    )


def test_sample_splats_colour_normal_and_crop():
    s = sample_splats([_textured_quad()], crop=None, spacing=0.25)
    assert 220 <= len(s["positions"]) <= 300  # 16 m^2 / 0.0625
    east = s["positions"][:, 0]
    assert s["colors"][east < 1.5, 0].min() > 0.9  # red on the west half
    assert s["colors"][east > 2.5, 2].min() > 0.9  # blue on the east half
    # Thin axis along the face normal (+Y in glTF): rotate +Z by the quaternion.
    x, y, z, w = s["rotations"][0]
    nz = np.array([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)])
    assert abs(abs(nz[1]) - 1) < 1e-6
    cut = sample_splats([_textured_quad()], crop=(0, 0, 2, 4), spacing=0.25)
    assert cut["positions"][:, 0].max() <= 2
    assert len(cut["positions"]) == pytest.approx(len(s["positions"]) / 2, rel=0.15)


def test_write_tileset_tiles_and_gltf(tmp_path):
    s = sample_splats([_textured_quad()], crop=None, spacing=0.25)
    res = write_tileset(tmp_path, s, np.eye(4), name="t", embed=True, tiles=2)
    ts = json.loads((tmp_path / "tileset-t.json").read_text())
    assert len(ts["root"]["children"]) == 4
    assert sum(c["splats"] for c in res["contents"]) == len(s["positions"])
    req = ts["extensions"]["3DTILES_content_gltf"]["extensionsRequired"]
    assert req == ["KHR_gaussian_splatting", "KHR_gaussian_splatting_compression_spz_2"]
    g = json.loads((tmp_path / res["contents"][0]["uri"]).read_text())
    prim = g["meshes"][0]["primitives"][0]
    assert prim["attributes"]["_FEATURE_ID_0"] == 4
    assert g["accessors"][4]["bufferView"] == 1
    assert "bufferView" not in g["accessors"][0]  # positions come from SPZ


def test_heightmap_rasterises_roof_and_roundtrips():
    # Flat roof 10 m high over x 2..6, y 2..6 (two triangles), 1 m cells.
    tris = np.array(
        [
            [[2, 2, 10], [6, 2, 10], [6, 6, 10]],
            [[2, 2, 10], [6, 6, 10], [2, 6, 10]],
        ],
        float,
    )
    g = rasterize_max(tris, (0, 0), 1.0, 8, 8)
    assert np.isnan(g[0, 0])
    assert g[3, 3] == pytest.approx(10)
    assert (~np.isnan(g)).sum() == 16
    data, offset = encode(g)
    doc = {"data": data, "offset": offset, "scale": 0.01, "width": 8, "height": 8}
    back = decode(doc)
    assert np.allclose(np.nan_to_num(back, nan=-1), np.nan_to_num(g, nan=-1), atol=0.006)
