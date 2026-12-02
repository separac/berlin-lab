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
"""

from __future__ import annotations

import argparse
import hashlib
import json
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


def convert(obj: Path, out: Path, offset=(0.0, 0.0, 0.0), allow_ballpark: bool = False) -> dict:
    import pyproj
    import trimesh

    out.mkdir(parents=True, exist_ok=True)
    chain = build_chain(allow_ballpark=allow_ballpark)
    scene = trimesh.load(obj, force="scene", process=False)

    # Source coordinates of all geometries, then one shared centre.
    geoms = list(scene.geometry.values())
    src = [np.asarray(g.vertices, dtype=np.float64) + np.asarray(offset) for g in geoms]
    allv = np.vstack(src)
    lo, hi = allv.min(axis=0), allv.max(axis=0)
    centre_src = (lo + hi) / 2
    cx, cy, cz = chain.to_ecef.transform(*centre_src)
    centre = np.array([cx, cy, cz])
    R = enu_frame(centre)  # ENU -> ECEF rotation

    triangles = 0
    for g, v in zip(geoms, src, strict=True):
        ex, ey, ez = chain.to_ecef.transform(v[:, 0], v[:, 1], v[:, 2])
        enu = (np.column_stack([ex, ey, ez]) - centre) @ R  # ECEF -> local ENU
        # glTF is Y-up; 3D Tiles rotates Y-up glTF to Z-up, so store (E, U, -N).
        g.vertices = np.column_stack([enu[:, 0], enu[:, 2], -enu[:, 1]])
        triangles += len(g.faces)

    glb = out / "content.glb"
    glb.write_bytes(scene.export(file_type="glb"))

    # Bounding box in the tile's local Z-up ENU frame.
    enu_all = np.vstack([np.column_stack([g.vertices[:, 0], -g.vertices[:, 2], g.vertices[:, 1]])
                         for g in geoms])
    bmin, bmax = enu_all.min(axis=0), enu_all.max(axis=0)
    c = (bmin + bmax) / 2
    half = (bmax - bmin) / 2
    box = [*c, half[0], 0, 0, 0, half[1], 0, 0, 0, max(half[2], 0.01)]
    transform = np.eye(4)
    transform[:3, :3] = R
    transform[:3, 3] = centre
    diag = float(np.linalg.norm(bmax - bmin))

    tileset = {
        "asset": {"version": "1.1", "generator": "berlin-lab-pipeline convert_obj"},
        "geometricError": diag,
        "root": {
            "transform": [float(x) for x in transform.T.flatten()],  # column-major
            "boundingVolume": {"box": [float(x) for x in box]},
            "geometricError": 0.0,
            "refine": "REPLACE",
            "content": {"uri": "content.glb"},
        },
    }
    (out / "tileset.json").write_text(json.dumps(tileset, indent=2) + "\n", encoding="utf-8")

    build = {
        "schema": "berlin-lab/build-manifest@1",
        "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "convert_obj (B-028)",
        "input": {"file": obj.name, "sha256": _sha256(obj)},
        "offset": list(offset),
        "crs": {"source": "EPSG:25833+7837", "target": "EPSG:4978 via local ENU"},
        "transformation": chain.description,
        "ballpark": chain.ballpark,
        "tools": {"trimesh": trimesh.__version__, "pyproj": pyproj.__version__,
                  "proj": pyproj.proj_version_str, "numpy": np.__version__},
        "output": {"tileset": "tileset.json", "content": "content.glb",
                   "content_bytes": glb.stat().st_size, "content_sha256": _sha256(glb),
                   "triangles": triangles, "geometries": len(geoms)},
        "centre_ecef": [float(x) for x in centre],
    }
    (out / "build-manifest.json").write_text(json.dumps(build, indent=2) + "\n", encoding="utf-8")
    return build


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("obj", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--offset", type=float, nargs=3, default=(0.0, 0.0, 0.0),
                   metavar=("E", "N", "H"), help="add to OBJ coordinates (local -> EPSG:25833)")
    p.add_argument("--allow-ballpark", action="store_true",
                   help="tests only: accept the transformation without geoid grid")
    a = p.parse_args(argv)
    result = convert(a.obj, a.out, tuple(a.offset), a.allow_ballpark)
    print(json.dumps(result["output"], indent=2))
    if result["ballpark"]:
        print("WARNING: converted WITHOUT geoid grid; heights are off by about 40 m.")


if __name__ == "__main__":
    main()
