"""Quick OBJ -> 3D Tiles conversion (B-028).

One OBJ (with MTL and textures) becomes one glTF/GLB tile plus tileset.json
(3D Tiles 1.1). Coordinates go through the georeferencing chain (D-023):
EPSG:25833 + DHHN2016 -> ECEF, stored relative to a local East-North-Up frame at
the tile centre with the root transform pointing to ECEF.

This is deliberately *not* a LOD hierarchy (that is B-011); it is the walking
skeleton that gets real data into the viewer.

Usage:
  bl-convert ~/berlin-lab-data/raw/mesh/tile/tile.obj --out ~/berlin-lab-data/tiles/mesh
  bl-convert tile.obj --out out/ --offset 390000 5819000 0   # OBJ in local coordinates
  bl-convert tile.obj --out out/mobile --max-texture 2048 --meshopt   # phone variant

Textures: an 8192 x 8192 texture needs about 256 MB of GPU memory uncompressed,
more than a phone browser grants a page. ``--max-texture`` scales every texture
down (Lanczos) so its longer side is at most that many pixels; KTX2 is B-013.

Geometry: ``--meshopt`` compresses the GLB with EXT_meshopt_compression via
glTF Transform (repo devDependency, ``npm ci`` first). CesiumJS decodes it natively.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.georef import build_chain


def enu_frame(ecef_center: np.ndarray) -> np.ndarray:
    """3x3 matrix whose columns are East, North, Up unit vectors at an ECEF point (WGS84)."""
    x, y, z = ecef_center
    lon = np.arctan2(y, x)
    # Geodetic latitude from ECEF (Bowring, one iteration is plenty at the surface).
    a, f = 6378137.0, 1 / 298.257223563
    b = a * (1 - f)
    e2 = f * (2 - f)
    ep2 = (a * a - b * b) / (b * b)
    p = np.hypot(x, y)
    th = np.arctan2(z * a, p * b)
    lat = np.arctan2(z + ep2 * b * np.sin(th) ** 3, p - e2 * a * np.cos(th) ** 3)
    east = np.array([-np.sin(lon), np.cos(lon), 0.0])
    north = np.array([-np.sin(lat) * np.cos(lon), -np.sin(lat) * np.sin(lon), np.cos(lat)])
    up = np.array([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])
    return np.column_stack([east, north, up])


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _material_images(material) -> list[tuple[object, str]]:
    """(owner, attribute) pairs that hold a PIL texture image on a trimesh material."""
    found = []
    for attr in ("image", "baseColorTexture"):
        if getattr(material, attr, None) is not None and hasattr(getattr(material, attr), "size"):
            found.append((material, attr))
    return found


def downscale_textures(geoms, max_size: int, quality: int = 90) -> list[dict]:
    """Scale textures in place so the longer side is <= max_size; return a size report.

    Re-encoded as JPEG so the GLB exporter keeps JPEG instead of switching to PNG.
    Materials shared between geometries are processed once.
    """
    import io

    from PIL import Image

    report, seen = [], set()
    for g in geoms:
        material = getattr(getattr(g, "visual", None), "material", None)
        if material is None:
            continue
        for owner, attr in _material_images(material):
            img = getattr(owner, attr)
            if id(img) in seen:
                continue
            w, h = img.size
            entry = {"material": getattr(material, "name", None), "before": [w, h]}
            if max(w, h) > max_size:
                f = max_size / max(w, h)
                small = img.convert("RGB").resize((max(1, round(w * f)), max(1, round(h * f))),
                                                  Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                small.save(buf, format="JPEG", quality=quality)
                buf.seek(0)
                img = Image.open(buf)
                img.load()
                setattr(owner, attr, img)
            seen.add(id(img))
            entry["after"] = list(img.size)
            report.append(entry)
    return report


def meshopt_compress(glb: Path, simplify: float = 0.0) -> str:
    """Compress a GLB in place with glTF Transform; returns the tool version.

    ``simplify`` first drops triangles as long as the surface moves by less than this fraction
    of the longest side. Outer borders stay, so neighbouring tiles still meet.
    """
    from berlin_lab_pipeline import REPO_ROOT

    npx = shutil.which("npx")
    if npx is None:
        raise SystemExit("--meshopt needs Node (npx) and `npm ci` in the repo")
    cmd = [npx, "--no-install", "gltf-transform"]
    version = subprocess.run([*cmd, "--version"], cwd=REPO_ROOT, check=True,
                             capture_output=True, text=True).stdout.strip()
    tmp = glb.with_name(glb.stem + ".meshopt.glb")
    if simplify > 0:
        subprocess.run([*cmd, "simplify", str(glb), str(tmp), "--ratio", "0", "--error",
                        f"{simplify:.8f}", "--lock-border", "true"], cwd=REPO_ROOT, check=True,
                       capture_output=True, text=True)
        tmp.replace(glb)
    subprocess.run([*cmd, "meshopt", str(glb), str(tmp)], cwd=REPO_ROOT, check=True,
                   capture_output=True, text=True)
    tmp.replace(glb)
    return version


def georeference_geoms(geoms, chain, offset=(0.0, 0.0, 0.0), normals: bool = False):
    """Replace vertices (EPSG:25833+7837) in place by local ENU coordinates, glTF Y-up.

    All geometries share one centre (middle of their source bounding box).
    Returns (centre_ecef, R_enu_to_ecef, source_lo, source_hi, triangles).
    """
    src = [np.asarray(g.vertices, dtype=np.float64) + np.asarray(offset) for g in geoms]
    allv = np.vstack(src)
    lo, hi = allv.min(axis=0), allv.max(axis=0)
    centre_src = (lo + hi) / 2
    cx, cy, cz = chain.to_ecef.transform(*centre_src)
    centre = np.array([cx, cy, cz])
    R = enu_frame(centre)  # ENU -> ECEF rotation

    triangles = 0
    for g, v in zip(geoms, src, strict=True):
        n_src = np.asarray(g.vertex_normals, dtype=np.float64) if normals else None
        ex, ey, ez = chain.to_ecef.transform(v[:, 0], v[:, 1], v[:, 2])
        enu = (np.column_stack([ex, ey, ez]) - centre) @ R  # ECEF -> local ENU
        # glTF is Y-up; 3D Tiles rotates Y-up glTF to Z-up, so store (E, U, -N).
        g.vertices = np.column_stack([enu[:, 0], enu[:, 2], -enu[:, 1]])
        if n_src is not None:
            # Grid north and true north differ by under 2 degrees here; vertical stays vertical.
            g.vertex_normals = np.column_stack([n_src[:, 0], n_src[:, 2], -n_src[:, 1]])
        triangles += len(g.faces)
    return centre, R, lo, hi, triangles


def enu_box(vertex_arrays) -> tuple[list[float], float]:
    """3D Tiles box (local Z-up ENU) around glTF Y-up vertex arrays, plus its diagonal."""
    enu_all = np.vstack([np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])
                         for v in vertex_arrays])
    bmin, bmax = enu_all.min(axis=0), enu_all.max(axis=0)
    c = (bmin + bmax) / 2
    half = (bmax - bmin) / 2
    box = [*c, half[0], 0, 0, 0, half[1], 0, 0, 0, max(half[2], 0.01)]
    return [float(x) for x in box], float(np.linalg.norm(bmax - bmin))


def tile_transform(R: np.ndarray, centre: np.ndarray) -> list[float]:
    """Column-major 4x4 root transform from local ENU to ECEF."""
    transform = np.eye(4)
    transform[:3, :3] = R
    transform[:3, 3] = centre
    return [float(x) for x in transform.T.flatten()]


def write_tile(scene, out: Path, chain, offset=(0.0, 0.0, 0.0), meshopt: bool = False,
               max_texture: int | None = None, generator: str = "convert_obj",
               normals: bool = False) -> dict:
    """Georeference a trimesh scene in EPSG:25833+7837 and write content.glb plus tileset.json.

    Shared by the OBJ and CityGML converters. Vertices are replaced in place by
    local ENU coordinates (glTF Y-up). ``normals`` writes the meshes' vertex
    normals (rotated along); the photomesh has none and is shaded in the viewer.
    Returns the parts of the build manifest that describe the output.
    """
    out.mkdir(parents=True, exist_ok=True)
    geoms = list(scene.geometry.values())
    centre, R, lo, hi, triangles = georeference_geoms(geoms, chain, offset, normals)

    textures = downscale_textures(geoms, max_texture) if max_texture else []

    glb = out / "content.glb"
    glb.write_bytes(scene.export(file_type="glb", include_normals=normals))
    uncompressed_bytes = glb.stat().st_size
    gltf_transform = meshopt_compress(glb) if meshopt else None

    box, diag = enu_box([g.vertices for g in geoms])
    transform = tile_transform(R, centre)

    tileset = {
        "asset": {"version": "1.1", "generator": f"berlin-lab-pipeline {generator}"},
        "geometricError": diag,
        "root": {
            "transform": transform,
            "boundingVolume": {"box": box},
            "geometricError": 0.0,
            "refine": "REPLACE",
            "content": {"uri": "content.glb"},
        },
    }
    (out / "tileset.json").write_text(json.dumps(tileset, indent=2) + "\n", encoding="utf-8")
    return {
        "textures": textures,
        "gltf_transform": gltf_transform,
        "output": {"tileset": "tileset.json", "content": "content.glb",
                   "uncompressed_bytes": uncompressed_bytes,
                   "content_bytes": glb.stat().st_size, "content_sha256": _sha256(glb),
                   "triangles": triangles, "geometries": len(geoms)},
        "centre_ecef": [float(x) for x in centre],
        "source_bounds": [[float(x) for x in lo], [float(x) for x in hi]],
    }


def convert(obj: Path, out: Path, offset=(0.0, 0.0, 0.0), allow_ballpark: bool = False,
            max_texture: int | None = None, meshopt: bool = False) -> dict:
    import pyproj
    import trimesh

    chain = build_chain(allow_ballpark=allow_ballpark)
    scene = trimesh.load(obj, force="scene", process=False)
    tile = write_tile(scene, out, chain, offset, meshopt, max_texture)

    build = {
        "schema": "berlin-lab/build-manifest@1",
        "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "convert_obj (B-028)",
        "input": {"file": obj.name, "sha256": _sha256(obj)},
        "offset": list(offset),
        "max_texture": max_texture,
        "textures": tile["textures"],
        "crs": {"source": "EPSG:25833+7837", "target": "EPSG:4978 via local ENU"},
        "transformation": chain.description,
        "ballpark": chain.ballpark,
        "tools": {"trimesh": trimesh.__version__, "pyproj": pyproj.__version__,
                  "pillow": _pillow_version(), "gltf-transform": tile["gltf_transform"],
                  "proj": pyproj.proj_version_str, "numpy": np.__version__},
        "meshopt": meshopt,
        "output": tile["output"],
        "centre_ecef": tile["centre_ecef"],
    }
    (out / "build-manifest.json").write_text(json.dumps(build, indent=2) + "\n", encoding="utf-8")
    return build


def _pillow_version() -> str:
    import PIL

    return PIL.__version__


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("obj", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--offset", type=float, nargs=3, default=(0.0, 0.0, 0.0),
                   metavar=("E", "N", "H"), help="add to OBJ coordinates (local -> EPSG:25833)")
    p.add_argument("--max-texture", type=int, default=None, metavar="PX",
                   help="scale textures down so the longer side is at most PX (e.g. 2048)")
    p.add_argument("--meshopt", action="store_true",
                   help="compress geometry with EXT_meshopt_compression (needs npm ci)")
    p.add_argument("--allow-ballpark", action="store_true",
                   help="tests only: accept the transformation without geoid grid")
    a = p.parse_args(argv)
    result = convert(a.obj, a.out, tuple(a.offset), a.allow_ballpark, a.max_texture,
                     a.meshopt)
    print(json.dumps(result["output"], indent=2))
    if result["ballpark"]:
        print("WARNING: converted WITHOUT geoid grid; heights are off by about 40 m.")


if __name__ == "__main__":
    main()
