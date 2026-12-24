"""Data for "when is there sun here?" from the area-wide products (B-084).

The viewer answers a tap from two small files in one local frame: crowns as ellipsoids
(``trees.json``, schema trees@1) and LoD2 roof heights (``heights.json``). Until now only
``bl-trees`` wrote them, for one photomesh tile. This step derives both for any area from the
trees of ``bl-tree-lod`` and the LoD2 tileset, so tap, shadows and sun-hours map share crowns
and roofs.

  bl-sun-scene --trees tiles/mitte-trees/trees.json --lod2 tiles/mitte-lod2/tileset.json \\
      --out tiles/mitte-sun

Viewer: ``&trees=/tiles/mitte-sun/trees.json&analysis=/tiles/mitte-sun/heights.json``
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.lod2_heightmap import height_document
from berlin_lab_pipeline.trees import LEAF_SEASON, to_local

COLUMNS = ["east", "north", "ground", "crown_base", "top", "crown_radius", "deciduous"]


def enu_frame(chain, e: float, n: float, h: float) -> np.ndarray:
    """Local-to-ECEF matrix with east, north, up at a point in EPSG:25833 + DHHN2016."""
    p = np.array(chain.to_ecef.transform(e, n, h))
    lon = np.arctan2(p[1], p[0])
    # Geodetic latitude from two points on the plumb line; no ellipsoid constants needed.
    up = np.array(chain.to_ecef.transform(e, n, h + 100.0)) - p
    up /= np.linalg.norm(up)
    east = np.array([-np.sin(lon), np.cos(lon), 0.0])
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = east, np.cross(up, east), up, p
    return m


def tree_document(trees: list[dict], chain, frame: np.ndarray, source: dict) -> dict:
    """Crowns of ``bl-tree-lod`` as the ellipsoids that the sun-hours map uses too."""
    e, n, ground, height = (np.array([t[k] for t in trees], float)
                            for k in ("x", "y", "ground", "height"))
    base = np.array([t.get("crown_base", t["height"] * 0.35) for t in trees], float)
    foot, low, top = (to_local(chain, frame, e, n, ground + d) for d in (0.0, base, height))
    rows = [[round(float(x), 2) for x in (f[0], f[1], f[2], b[2], t[2], q["crown_radius"])]
            + [0 if q["conifer"] else 1]
            for q, f, b, t in zip(trees, foot, low, top, strict=True)]
    return {
        "schema": "berlin-lab/trees@1", "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "sun_scene (B-084)", "source": source,
        "frame": "local ENU (east, north, up) at the middle of the area, metres",
        "transform": [float(x) for x in frame.T.flatten()],  # column-major, like 3D Tiles
        "columns": COLUMNS,
        "leaf_season": {"from": list(LEAF_SEASON[0]), "to": list(LEAF_SEASON[1])},
        "tilesets": {},  # drawn as models, see bl-tree-lod
        "trees": rows,
    }


def build(trees: Path, lod2: Path, out: Path, bbox=None, cell: float = 1.0) -> dict:
    from berlin_lab_pipeline.georef import build_chain

    raw = trees.read_bytes()
    doc = json.loads(raw)
    e0, n0, e1, n1 = bbox or doc["bbox"]
    chain = build_chain()
    ground = float(np.median([t["ground"] for t in doc["trees"]])) if doc["trees"] else 35.0
    frame = enu_frame(chain, (e0 + e1) / 2, (n0 + n1) / 2, ground)
    # Trees and roofs a little outside still shade the area.
    near = [t for t in doc["trees"] if e0 - 60 < t["x"] < e1 + 60 and n0 - 60 < t["y"] < n1 + 60]
    source = {"file": trees.name, "sha256": hashlib.sha256(raw).hexdigest()}
    corners = to_local(chain, frame, [e0, e1, e1, e0], [n0, n0, n1, n1], [ground] * 4)[:, :2]
    window = [*np.floor(corners.min(0) - 100), *np.ceil(corners.max(0) + 100)]
    heights = height_document(lod2, frame, [float(x) for x in window], cell)
    out.mkdir(parents=True, exist_ok=True)
    for name, d in (("trees.json", tree_document(near, chain, frame, source)),
                    ("heights.json", heights)):
        (out / name).write_text(json.dumps(d, separators=(",", ":")) + "\n", encoding="utf-8")
    return {"trees": len(near), "grid": [heights["width"], heights["height"]],
            "covered_cells": heights["covered_cells"],
            "bytes": sum((out / f).stat().st_size for f in ("trees.json", "heights.json"))}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--trees", type=Path, required=True, help="trees.json of bl-tree-lod")
    p.add_argument("--lod2", type=Path, required=True, help="tileset.json of bl-convert-lod2")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--bbox", type=float, nargs=4, help="EPSG:25833; default: area of the trees")
    p.add_argument("--cell", type=float, default=1.0)
    a = p.parse_args(argv)
    print(json.dumps(build(a.trees, a.lod2, a.out, a.bbox, a.cell)))


if __name__ == "__main__":
    main()
