"""LoD2 roof height map for shadows on Gaussian splats (B-053, D-029).

Splats have no shadow map in CesiumJS. LoD2 roofs form a height field (no
overhangs), so the viewer can derive the shadow from a grid of roof heights:
for each sun direction it sweeps the grid once and stores, per cell, the height
below which a point lies in shadow. This step writes that roof grid.

The grid is laid out in the local ENU frame of a target tileset (the splats or
the mesh), so the viewer can look it up with the same coordinates.

Usage:
  bl-lod2-heightmap tiles/lod2-3912_58200/tileset.json \
      --target tiles/splats-3912_58200/tileset-splats.json \
      --window -343 -341 157 159 --cell 0.5 --out tiles/splats-3912_58200/lod2-heights.json
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.mesh_to_splats import decode_content, read_tileset

SCALE_M = 0.01  # one unit is one centimetre


def roof_triangles(lod2_tileset: Path, target: Path | np.ndarray) -> np.ndarray:
    """RoofSurface triangles (T, 3, 3) as (east, north, up) in a local frame.

    ``target`` is a tileset whose frame counts, or the 4x4 local-to-ECEF matrix itself.
    """
    import trimesh

    t_lod2, content = read_tileset(lod2_tileset)
    t_target = target if isinstance(target, np.ndarray) else read_tileset(target)[0]
    scene = trimesh.load(decode_content(content), force="scene")
    tris = []
    for g in scene.dump():
        name = getattr(getattr(g.visual, "material", None), "name", "")
        if name != "RoofSurface":
            continue
        v = np.asarray(g.vertices, dtype=np.float64)
        zup = np.column_stack([v[:, 0], -v[:, 2], v[:, 1], np.ones(len(v))])
        local = (np.linalg.inv(t_target) @ (t_lod2 @ zup.T)).T[:, :3]
        tris.append(local[np.asarray(g.faces)])
    if not tris:
        raise SystemExit("no RoofSurface mesh in the LoD2 tileset")
    return np.concatenate(tris)


def rasterize_max(
    tris: np.ndarray, origin: tuple[float, float], cell: float, width: int, height: int
) -> np.ndarray:
    """Highest triangle point per cell centre; NaN where no roof covers the cell."""
    grid = np.full((height, width), np.nan)
    e0, n0 = origin
    for t in tris:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = t
        det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(det) < 1e-9:
            continue  # vertical or degenerate
        i0 = max(int(np.floor((min(x0, x1, x2) - e0) / cell)), 0)
        i1 = min(int(np.ceil((max(x0, x1, x2) - e0) / cell)), width - 1)
        j0 = max(int(np.floor((min(y0, y1, y2) - n0) / cell)), 0)
        j1 = min(int(np.ceil((max(y0, y1, y2) - n0) / cell)), height - 1)
        if i1 < i0 or j1 < j0:
            continue
        xs = e0 + (np.arange(i0, i1 + 1) + 0.5) * cell
        ys = n0 + (np.arange(j0, j1 + 1) + 0.5) * cell
        px, py = np.meshgrid(xs, ys)
        l0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / det
        l1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / det
        l2 = 1 - l0 - l1
        eps = -1e-6
        inside = (l0 >= eps) & (l1 >= eps) & (l2 >= eps)
        if not inside.any():
            continue
        z = l0 * z0 + l1 * z1 + l2 * z2
        sub = grid[j0 : j1 + 1, i0 : i1 + 1]
        upd = inside & ~(sub >= z)  # NaN or lower
        sub[upd] = z[upd]
    return grid


def encode(grid: np.ndarray) -> tuple[str, float]:
    """uint16 centimetres above an offset, 0 = no roof; returns (base64, offset)."""
    valid = ~np.isnan(grid)
    offset = float(np.floor(np.nanmin(grid))) - 1.0 if valid.any() else 0.0
    q = np.zeros(grid.shape, dtype="<u2")
    q[valid] = np.clip(np.round((grid[valid] - offset) / SCALE_M), 1, 65535)
    return base64.b64encode(q.tobytes()).decode(), offset


def decode(doc: dict) -> np.ndarray:
    q = np.frombuffer(base64.b64decode(doc["data"]), dtype="<u2").reshape(
        doc["height"], doc["width"]
    )
    g = q.astype(np.float64) * doc["scale"] + doc["offset"]
    g[q == 0] = np.nan
    return g


def height_document(lod2: Path, target: Path | np.ndarray, window, cell: float) -> dict:
    """Roof heights over ``window`` (E0, N0, E1, N1 in the local frame) as the viewer reads them."""
    t0 = time.time()
    tris = roof_triangles(lod2, target)
    e0, n0, e1, n1 = window
    width = int(np.ceil((e1 - e0) / cell))
    height = int(np.ceil((n1 - n0) / cell))
    grid = rasterize_max(tris, (e0, n0), cell, width, height)
    data, offset = encode(grid)
    return {
        "schema": "berlin-lab/heightmap@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "lod2_heightmap (B-053)",
        "frame": "local ENU (east, north, up) of the target tileset, metres",
        "target": target.name if isinstance(target, Path) else "own frame",
        "lod2_sha256": hashlib.sha256(read_tileset(lod2)[1].read_bytes()).hexdigest(),
        "origin": [e0, n0],
        "cell": cell,
        "width": width,
        "height": height,
        "rows": "row 0 is the southern edge, column 0 the western edge",
        "encoding": "uint16 little-endian, value * scale + offset metres, 0 = no roof",
        "scale": SCALE_M,
        "offset": offset,
        "roof_triangles": int(len(tris)),
        "covered_cells": int((~np.isnan(grid)).sum()),
        "seconds": round(time.time() - t0, 1),
        "data": data,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("lod2", type=Path, help="LoD2 tileset.json from bl-convert-lod2")
    ap.add_argument(
        "--target", type=Path, required=True, help="tileset whose local frame the grid uses"
    )
    ap.add_argument(
        "--window",
        type=float,
        nargs=4,
        metavar=("E0", "N0", "E1", "N1"),
        required=True,
        help="grid extent in the target's local ENU frame, metres",
    )
    ap.add_argument("--cell", type=float, default=0.5)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    doc = height_document(args.lod2, args.target, args.window, args.cell)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in doc.items() if k != "data"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
