"""Turn a converted photomesh tile into Gaussian splats (B-053, technical splat test).

There is no photo collection of Berlin to train splats on; the only Berlin splat
set (Splataverse) is itself derived from the TUM mesh. So this step does the
same analytically: every triangle is cut into k x k sub-triangles and each one
becomes a flat Gaussian on the surface, coloured from the texture at its centre.
Using the de-shadowed texture (B-052) gives splats without baked shadows, so the
viewer can lay the LoD2 shadows on top (D-029).

Input is a tileset written by ``bl-convert`` (local ENU frame, glTF Y-up). The
splats keep that frame and the tileset transform, so they line up with the mesh
and the LoD2 caster. Output is a 3D Tiles 1.1 tileset whose content is glTF with
``KHR_gaussian_splatting`` + ``KHR_gaussian_splatting_compression_spz_2`` (the
only splat format CesiumJS 1.148 loads).

Usage:
  bl-mesh-to-splats tiles/tum-3912_58200/desktop/tileset-delit.json \
      --crop -193 -191 7 9 --spacing 0.15 --out tiles/splats-3912_58200
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline import spz


def decode_content(path: Path) -> Path:
    """Plain GLB copy of a (meshopt) glTF/GLB via scripts/gltf-decode.mjs."""
    from berlin_lab_pipeline import REPO_ROOT

    node = shutil.which("node")
    if node is None:
        raise SystemExit("decoding meshopt content needs Node and `npm ci` in the repo")
    out = Path(tempfile.mkdtemp(prefix="bl-decode-")) / (path.stem + ".plain.glb")
    subprocess.run(
        [node, str(REPO_ROOT / "scripts" / "gltf-decode.mjs"), str(path), str(out)],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return out


def read_tileset(path: Path) -> tuple[np.ndarray, Path | None]:
    """Root transform (4x4, row-major) and root content path (None if the root has none)."""
    ts = json.loads(path.read_text(encoding="utf-8"))
    root = ts["root"]
    transform = (
        np.array(root.get("transform", np.eye(4).T.flatten()), dtype=np.float64).reshape(4, 4).T
    )
    content = root.get("content")
    return transform, (path.parent / content["uri"]) if content else None


def load_mesh(content: Path):
    import trimesh

    plain = decode_content(content)
    scene = trimesh.load(plain, force="scene")
    return scene.dump()  # node transforms applied, one Trimesh per material


def lattice_points(
    a: np.ndarray, b: np.ndarray, c: np.ndarray, spacing: float
) -> tuple[np.ndarray, np.ndarray]:
    """Square lattice with ``spacing`` in each triangle's own plane.

    Returns barycentric (u, v) weights of b and c and the triangle index of
    every point. Triangles that catch no lattice point get one at the centroid,
    so thin slivers are not lost. The lattice is aligned with the longest edge
    so neighbouring triangles of one facade roughly share it.
    """
    edges = np.stack([b - a, c - b, a - c], axis=1)  # (T, 3, 3)
    lens = np.linalg.norm(edges, axis=2)
    start = lens.argmax(axis=1)
    pts = np.stack([a, b, c], axis=1)
    t = np.arange(len(a))
    p0 = pts[t, start]
    p1 = pts[t, (start + 1) % 3]
    p2 = pts[t, (start + 2) % 3]
    e1 = p1 - p0
    length = np.linalg.norm(e1, axis=1)
    e1 /= length[:, None]
    d2 = p2 - p0
    x2 = (d2 * e1).sum(axis=1)
    y2 = np.linalg.norm(d2 - x2[:, None] * e1, axis=1)
    # In 2D: p0 = (0, 0), p1 = (length, 0), p2 = (x2, y2) with y2 > 0.
    xmin = np.minimum(0.0, x2)
    xmax = np.maximum(length, x2)
    nx = np.floor((xmax - xmin) / spacing).astype(np.int64) + 1
    ny = np.floor(y2 / spacing).astype(np.int64) + 1
    cnt = nx * ny
    tri = np.repeat(t, cnt)
    offs = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
    i = offs % nx[tri]
    j = offs // nx[tri]
    x = xmin[tri] + (i + 0.5) * spacing
    y = (j + 0.5) * spacing
    # Barycentric weights of p1 (s1) and p2 (s2) in the 2D triangle.
    s2 = y / y2[tri]
    s1 = (x - s2 * x2[tri]) / length[tri]
    inside = (s1 >= 0) & (s2 >= 0) & (s1 + s2 <= 1)
    tri, s1, s2 = tri[inside], s1[inside], s2[inside]
    empty = np.setdiff1d(t, tri)
    tri = np.concatenate([tri, empty])
    s1 = np.concatenate([s1, np.full(len(empty), 1 / 3)])
    s2 = np.concatenate([s2, np.full(len(empty), 1 / 3)])
    # Back to weights of the original b and c: point = p0 + s1 (p1 - p0) + s2 (p2 - p0).
    w = np.zeros((len(tri), 3))
    st = start[tri]
    rows = np.arange(len(tri))
    w[rows, st] = 1 - s1 - s2
    w[rows, (st + 1) % 3] = s1
    w[rows, (st + 2) % 3] = s2
    return w[:, 1:], tri


def oct_encode(n: np.ndarray) -> np.ndarray:
    """Unit normals (N, 3) -> uint16 octahedral code, low byte x, high byte y."""
    n = n / np.abs(n).sum(axis=1, keepdims=True)
    x, y, z = n[:, 0], n[:, 1], n[:, 2]
    fx = np.where(z < 0, (1 - np.abs(y)) * np.where(x >= 0, 1, -1), x)
    fy = np.where(z < 0, (1 - np.abs(x)) * np.where(y >= 0, 1, -1), y)
    qx = np.clip(np.round((fx * 0.5 + 0.5) * 255), 0, 255).astype(np.uint16)
    qy = np.clip(np.round((fy * 0.5 + 0.5) * 255), 0, 255).astype(np.uint16)
    return qx | (qy << 8)


def oct_decode(code: np.ndarray) -> np.ndarray:
    """Inverse of :func:`oct_encode` (for tests)."""
    fx = (code & 255) / 255 * 2 - 1
    fy = (code >> 8) / 255 * 2 - 1
    z = 1 - np.abs(fx) - np.abs(fy)
    t = np.maximum(-z, 0)
    x = fx + np.where(fx >= 0, -t, t)
    y = fy + np.where(fy >= 0, -t, t)
    v = np.column_stack([x, y, z])
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def _bilinear(img: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """Sample an (H, W, 3) image at OpenGL-style uv (origin bottom left), clamped to the edge.

    Atlas UVs stay inside 0..1; wrapping would turn a point exactly on u = 1
    into the opposite border of the atlas.
    """
    h, w = img.shape[:2]
    x = np.clip(uv[:, 0], 0.0, 1.0) * w - 0.5
    y = (1.0 - np.clip(uv[:, 1], 0.0, 1.0)) * h - 0.5
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    fx = (x - x0)[:, None]
    fy = (y - y0)[:, None]
    x0c, x1c = np.clip(x0, 0, w - 1), np.clip(x0 + 1, 0, w - 1)
    y0c, y1c = np.clip(y0, 0, h - 1), np.clip(y0 + 1, 0, h - 1)
    top = img[y0c, x0c] * (1 - fx) + img[y0c, x1c] * fx
    bot = img[y1c, x0c] * (1 - fx) + img[y1c, x1c] * fx
    return top * (1 - fy) + bot * fy


def _quat_z_to(n: np.ndarray) -> np.ndarray:
    """Unit quaternions (x, y, z, w) that rotate +Z onto the unit normals n."""
    q = np.column_stack([-n[:, 1], n[:, 0], np.zeros(len(n)), 1.0 + n[:, 2]])
    flip = q[:, 3] < 1e-6
    q[flip] = [1.0, 0.0, 0.0, 0.0]
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def sample_splats(
    meshes,
    crop: tuple[float, float, float, float] | None,
    spacing: float,
    scale_factor: float = 1.0,
    thickness: float = 0.02,
) -> dict[str, np.ndarray]:
    """Flat Gaussians on the mesh surface, about one per ``spacing`` metres.

    ``crop`` is (east_min, north_min, east_max, north_max) in the tile's local
    ENU frame; splats outside it are dropped. Vertices are
    glTF Y-up: x = east, y = up, z = -north.
    """
    out = {k: [] for k in ("positions", "colors", "scales", "rotations", "normals")}
    for g in meshes:
        v = np.asarray(g.vertices, dtype=np.float64)
        f = np.asarray(g.faces)
        uv = getattr(g.visual, "uv", None)
        mat = getattr(g.visual, "material", None)
        tex = getattr(mat, "baseColorTexture", None) if mat is not None else None
        if uv is None or tex is None:
            continue
        img = np.asarray(tex.convert("RGB"), dtype=np.float32) / 255.0
        uv = np.asarray(uv, dtype=np.float64)

        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        if crop is not None:
            # Keep every triangle that touches the window; points are cut exactly below,
            # so large ground or water triangles across the edge leave no gap.
            east = np.stack([a[:, 0], b[:, 0], c[:, 0]], axis=1)
            north = -np.stack([a[:, 2], b[:, 2], c[:, 2]], axis=1)
            keep = (
                (east.max(axis=1) >= crop[0])
                & (east.min(axis=1) <= crop[2])
                & (north.max(axis=1) >= crop[1])
                & (north.min(axis=1) <= crop[3])
            )
            f, a, b, c = f[keep], a[keep], b[keep], c[keep]
        if len(f) == 0:
            continue
        cross = np.cross(b - a, c - a)
        area2 = np.linalg.norm(cross, axis=1)
        ok = area2 > 1e-10
        f, a, b, c, cross, area2 = f[ok], a[ok], b[ok], c[ok], cross[ok], area2[ok]
        bary, tri = lattice_points(a, b, c, spacing)
        normal = cross / area2[:, None]
        counts = np.bincount(tri, minlength=len(f))
        # Each splat covers its triangle's area / count; sigma ~ sqrt of that.
        sigma = scale_factor * np.sqrt(area2[tri] / 2 / counts[tri])
        u, w = bary[:, :1], bary[:, 1:]
        pa, pb, pc = a[tri], b[tri], c[tri]
        ta, tb, tc = uv[f[tri, 0]], uv[f[tri, 1]], uv[f[tri, 2]]
        out["positions"].append(pa + u * (pb - pa) + w * (pc - pa))
        out["colors"].append(_bilinear(img, ta + u * (tb - ta) + w * (tc - ta)))
        out["scales"].append(np.column_stack([sigma, sigma, np.full_like(sigma, thickness)]))
        out["rotations"].append(_quat_z_to(normal)[tri])
        out["normals"].append(normal[tri])
    if not out["positions"]:
        raise SystemExit("no textured triangles inside the crop")
    res = {k: np.concatenate(vs) for k, vs in out.items()}
    if crop is not None:
        e, n = res["positions"][:, 0], -res["positions"][:, 2]
        inside = (e >= crop[0]) & (e <= crop[2]) & (n >= crop[1]) & (n <= crop[3])
        res = {k: v[inside] for k, v in res.items()}
    res["alphas"] = np.ones(len(res["positions"]))
    return res


def splat_gltf(
    data: bytes, normal_codes: np.ndarray, pmin: np.ndarray, pmax: np.ndarray, embed: bool
) -> tuple[dict, bytes]:
    """glTF JSON and binary buffer for one SPZ-compressed splat primitive.

    CesiumJS splat shaders have no normal, so the surface normal travels as
    feature ID set 0 (EXT_mesh_features): a uint16 octahedral code in the local
    Z-up ENU frame that the viewer's custom shader decodes for N·L shading.
    """
    n = len(normal_codes)
    pad = b"\0" * (-len(data) % 4)
    fid = normal_codes.astype("<u2").tobytes()
    binary = data + pad + fid
    ext = ["KHR_gaussian_splatting", "KHR_gaussian_splatting_compression_spz_2"]
    buffer = {"byteLength": len(binary)}
    if embed:
        buffer["uri"] = "data:application/octet-stream;base64," + base64.b64encode(binary).decode()
    gltf = {
        "asset": {"version": "2.0", "generator": "berlin-lab-pipeline mesh_to_splats"},
        "extensionsUsed": [*ext, "EXT_mesh_features"],
        "extensionsRequired": ext,
        "buffers": [buffer],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(data)},
            {"buffer": 0, "byteOffset": len(data) + len(pad), "byteLength": len(fid)},
        ],
        "accessors": [
            {
                "componentType": 5126,
                "count": n,
                "type": "VEC3",
                "min": [float(x) for x in pmin],
                "max": [float(x) for x in pmax],
            },
            {"componentType": 5121, "normalized": True, "count": n, "type": "VEC4"},
            {"componentType": 5126, "count": n, "type": "VEC3"},
            {"componentType": 5126, "count": n, "type": "VEC4"},
            {"bufferView": 1, "componentType": 5123, "count": n, "type": "SCALAR"},
        ],
        "meshes": [
            {
                "primitives": [
                    {
                        "mode": 0,
                        "attributes": {
                            "POSITION": 0,
                            "COLOR_0": 1,
                            "KHR_gaussian_splatting:SCALE": 2,
                            "KHR_gaussian_splatting:ROTATION": 3,
                            "_FEATURE_ID_0": 4,
                        },
                        "extensions": {
                            "KHR_gaussian_splatting": {
                                "kernel": "ellipse",
                                "colorSpace": "srgb_rec709_display",
                                "extensions": {
                                    "KHR_gaussian_splatting_compression_spz_2": {"bufferView": 0}
                                },
                            },
                            "EXT_mesh_features": {
                                "featureIds": [
                                    {"featureCount": 65536, "attribute": 0, "label": "normal_oct16"}
                                ]
                            },
                        },
                    }
                ]
            }
        ],
        "nodes": [{"mesh": 0}],
        "scenes": [{"nodes": [0]}],
        "scene": 0,
    }
    return gltf, binary


def _glb(gltf: dict, data: bytes) -> bytes:
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    bin_ = data + b"\0" * (-len(data) % 4)
    total = 12 + 8 + len(js) + 8 + len(bin_)
    return b"".join(
        [
            np.array([0x46546C67, 2, total], "<u4").tobytes(),
            np.array([len(js), 0x4E4F534A], "<u4").tobytes(),
            js,
            np.array([len(bin_), 0x004E4942], "<u4").tobytes(),
            bin_,
        ]
    )


def _zup_box(pmin: np.ndarray, pmax: np.ndarray) -> list[float]:
    """3D Tiles box in the local Z-up frame for glTF Y-up bounds."""
    zmin = np.array([pmin[0], -pmax[2], pmin[1]])
    zmax = np.array([pmax[0], -pmin[2], pmax[1]])
    c, half = (zmin + zmax) / 2, (zmax - zmin) / 2
    return [
        *map(float, c),
        float(half[0]),
        0,
        0,
        0,
        float(half[1]),
        0,
        0,
        0,
        float(max(half[2], 0.01)),
    ]


def _write_content(path: Path, splats: dict[str, np.ndarray], embed: bool) -> dict:
    pos = splats["positions"]
    data = spz.encode(
        pos, splats["colors"], splats["alphas"], splats["scales"], splats["rotations"]
    )
    nrm = splats["normals"]  # glTF Y-up -> local Z-up ENU
    codes = oct_encode(np.column_stack([nrm[:, 0], -nrm[:, 2], nrm[:, 1]]))
    pmin, pmax = pos.min(axis=0), pos.max(axis=0)
    gltf, binary = splat_gltf(data, codes, pmin, pmax, embed)
    if embed:
        path.write_text(json.dumps(gltf, separators=(",", ":")), encoding="utf-8")
    else:
        path.write_bytes(_glb(gltf, binary))
    return {
        "uri": path.name,
        "splats": len(pos),
        "spz_bytes": len(data),
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "box": _zup_box(pmin, pmax),
    }


def write_tileset(
    out: Path,
    splats: dict[str, np.ndarray],
    transform: np.ndarray,
    name: str = "splats",
    embed: bool = False,
    tiles: int = 1,
) -> dict:
    """Write the splat content plus tileset-<name>.json.

    ``tiles`` > 1 cuts the splats into a tiles x tiles grid (east/north), one
    content file each, so no file exceeds host limits and Cesium can cull them.
    CesiumJS merges and sorts the splats of all loaded tiles together.
    """
    out.mkdir(parents=True, exist_ok=True)
    pos = splats["positions"]
    ext = ["KHR_gaussian_splatting", "KHR_gaussian_splatting_compression_spz_2"]
    # Inline glTF is named .json: artifact hosts serve only common web types.
    suffix = ".json" if embed else ".glb"
    if tiles <= 1:
        parts = [(out / f"{name}{suffix}", np.ones(len(pos), bool))]
    else:
        e, n = pos[:, 0], -pos[:, 2]
        ie = np.minimum(((e - e.min()) / (np.ptp(e) + 1e-9) * tiles).astype(int), tiles - 1)
        jn = np.minimum(((n - n.min()) / (np.ptp(n) + 1e-9) * tiles).astype(int), tiles - 1)
        parts = [
            (out / f"{name}_{i}_{j}{suffix}", (ie == i) & (jn == j))
            for j in range(tiles)
            for i in range(tiles)
        ]
    contents = []
    for path, mask in parts:
        if mask.any():
            contents.append(_write_content(path, {k: v[mask] for k, v in splats.items()}, embed))

    root_box = _zup_box(pos.min(axis=0), pos.max(axis=0))
    diag = 2 * float(np.linalg.norm(root_box[3:12:4]))
    root: dict = {
        "transform": [float(x) for x in transform.T.flatten()],
        "boundingVolume": {"box": root_box},
        "geometricError": 0.0 if len(contents) == 1 else diag / tiles,
        "refine": "ADD",
    }
    if len(contents) == 1:
        root["content"] = {"uri": contents[0]["uri"]}
    else:
        root["children"] = [
            {
                "boundingVolume": {"box": c["box"]},
                "geometricError": 0.0,
                "content": {"uri": c["uri"]},
            }
            for c in contents
        ]
    tileset = {
        "asset": {"version": "1.1", "generator": "berlin-lab-pipeline mesh_to_splats"},
        "extensionsUsed": ["3DTILES_content_gltf"],
        "extensions": {
            "3DTILES_content_gltf": {
                "extensionsUsed": [*ext, "EXT_mesh_features"],
                "extensionsRequired": ext,
            }
        },
        "geometricError": diag,
        "root": root,
    }
    ts_path = out / f"tileset-{name}.json"
    ts_path.write_text(json.dumps(tileset, indent=2) + "\n", encoding="utf-8")
    return {
        "tileset": ts_path.name,
        "splats": int(len(pos)),
        "spz_bytes": sum(c["spz_bytes"] for c in contents),
        "content_bytes": sum(c["bytes"] for c in contents),
        "contents": [{k: c[k] for k in ("uri", "splats", "bytes", "sha256")} for c in contents],
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "tileset", type=Path, help="tileset.json written by bl-convert (e.g. tileset-delit.json)"
    )
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--crop",
        type=float,
        nargs=4,
        metavar=("E0", "N0", "E1", "N1"),
        help="local ENU window in metres around the tile centre",
    )
    ap.add_argument("--spacing", type=float, default=0.15, help="target splat spacing in metres")
    ap.add_argument(
        "--scale", type=float, default=1.0, help="splat size relative to its share of the triangle"
    )
    ap.add_argument("--name", default="splats")
    ap.add_argument(
        "--embed",
        action="store_true",
        help="write glTF JSON (.json) with the buffer inline (artifact hosts)",
    )
    ap.add_argument(
        "--tiles", type=int, default=1, help="split into a tiles x tiles grid of content files"
    )
    args = ap.parse_args(argv)

    t0 = time.time()
    transform, content = read_tileset(args.tileset)
    if content is None:
        raise SystemExit("the input tileset has no root content")
    meshes = load_mesh(content)
    crop = tuple(args.crop) if args.crop else None
    splats = sample_splats(meshes, crop, args.spacing, args.scale)
    result = write_tileset(args.out, splats, transform, args.name, args.embed, args.tiles)

    import trimesh

    manifest = {
        "schema": "berlin-lab/build-manifest@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "mesh_to_splats (B-053)",
        "input": {
            "tileset": args.tileset.name,
            "content": content.name,
            "sha256": _sha256(content),
        },
        "parameters": {
            "crop_enu_m": list(crop) if crop else None,
            "spacing_m": args.spacing,
            "scale": args.scale,
            "thickness_m": 0.02,
            "tiles": args.tiles,
        },
        "tools": {
            "numpy": np.__version__,
            "trimesh": trimesh.__version__,
            "python": sys.version.split()[0],
        },
        "seconds": round(time.time() - t0, 1),
        "output": result,
    }
    (args.out / f"build-manifest-{args.name}.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
