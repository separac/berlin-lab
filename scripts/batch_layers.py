"""Analysis layers for a photomesh area: LoD2 shadow casters and trees (B-064, B-065).

The mesh run (batch_tiles.py) covers the photo layer. This script adds, for the same
TUM tiles:

1. LoD2: one 1 km CityGML tile per km square (gdi.berlin.de ATOM), converted with
   ``bl-convert-lod2 --bbox <km square>`` so every building lands in exactly one tile.
   A root tileset references the km tilesets.
2. Trees: ``bl-tree-lod`` row by row (one 384 m row of TUM tiles per call). Laser tiles
   (720 MB per km) are deleted once no later row needs them, so the disk holds about
   two km rows at a time. A root tileset references the row tilesets.

Every step is skipped when its output exists, so the run can be resumed. Times and sizes
go to <out>/layers.json.

  python scripts/batch_layers.py --area 1 --data-dir ~/berlin-lab-data \
      --out ~/berlin-lab-data/tiles --name innenstadt
"""

import argparse
import importlib.util
import json
import math
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines" / "src"))

from berlin_lab_pipeline.fetch_tum import tile_bounds
from berlin_lab_pipeline.tree_lod import MARGIN_M, km_tiles, tile_grid

LOD2_URL = "https://gdi.berlin.de/data/a_lod2/atom/LoD2_{e}_{n}.zip"
TILE_M = 384.0


def run(cmd: list[str], log: Path) -> float:
    t = time.time()
    with log.open("a") as fh:
        fh.write("$ " + " ".join(cmd) + "\n")
        fh.flush()
        subprocess.run(cmd, check=True, stdout=fh, stderr=subprocess.STDOUT)
    return round(time.time() - t, 1)


def dir_bytes(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def area_ids(area: int) -> list[str]:
    cov = json.loads((ROOT / "benchmarks" / "tum-coverage.json").read_text())
    return list(cov["areas"][area]["ids"])


def km_of(bounds: list[tuple[float, float, float, float]], margin: float = 0.0) -> list[str]:
    out: set[str] = set()
    for b in bounds:
        out.update(km_tiles(b, margin))
    return sorted(out)


def lod2_gml(km: str, data_dir: Path) -> Path | None:
    """CityGML of one km square, downloaded once into raw/lod2/. None if the city has none."""
    e, n = km.split("_")
    d = data_dir / "raw" / "lod2"
    d.mkdir(parents=True, exist_ok=True)
    gml = d / f"LoD2_33_{e}_{n}_1_BE.xml"
    if gml.exists():
        return gml
    z = d / f"LoD2_{e}_{n}.zip"
    try:
        urllib.request.urlretrieve(LOD2_URL.format(e=e, n=n), z)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise
    with zipfile.ZipFile(z) as zf:
        zf.extract(gml.name, d)
    z.unlink()
    return gml


def sphere_of(doc: dict) -> dict:
    """Bounding volume of an external tileset's root, as the parent sees it."""
    root = doc["root"]
    bv = root["boundingVolume"]
    if "box" in bv and "transform" in root:
        import numpy as np

        box = np.array(bv["box"], dtype=float)
        m = np.array(root["transform"], dtype=float).reshape(4, 4).T
        c = m @ np.append(box[:3], 1.0)
        half = box[3:].reshape(3, 3)
        r = float(np.sqrt((np.linalg.norm(m[:3, :3] @ half.T, axis=0) ** 2).sum()))
        return {"sphere": [*c[:3].tolist(), r]}
    return bv


def write_root(out: Path, children: list[tuple[str, dict]], error: float, generator: str) -> None:
    """Root tileset with external tilesets as children (refine ADD)."""
    kids = []
    regions = []
    for uri, doc in children:
        bv = sphere_of(doc)
        if "region" in bv:
            regions.append(bv["region"])
        kids.append({"boundingVolume": bv, "geometricError": error, "content": {"uri": uri}})
    if regions and len(regions) == len(kids):
        rv = {"region": [min(r[0] for r in regions), min(r[1] for r in regions),
                         max(r[2] for r in regions), max(r[3] for r in regions),
                         min(r[4] for r in regions), max(r[5] for r in regions)]}
    else:
        # spheres: centre = mean, radius covers every child
        import numpy as np

        s = np.array([k["boundingVolume"]["sphere"] for k in kids])
        c = s[:, :3].mean(axis=0)
        r = float((np.linalg.norm(s[:, :3] - c, axis=1) + s[:, 3]).max())
        rv = {"sphere": [*c.tolist(), r]}
    doc = {"asset": {"version": "1.1", "generator": generator}, "geometricError": error * 4,
           "root": {"boundingVolume": rv, "geometricError": error * 4, "refine": "ADD",
                    "children": kids}}
    (out / "tileset.json").write_text(json.dumps(doc, indent=1) + "\n")


def build_lod2(ids: list[str], data_dir: Path, out: Path, log: Path, stats: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    bounds = [tile_bounds(i) for i in ids]
    squares = km_of(bounds)
    children = []
    for km in squares:
        e, n = (int(x) for x in km.split("_"))
        dest = out / km
        if not (dest / "tileset.json").exists():
            gml = lod2_gml(km, data_dir)
            if gml is None:
                stats["lod2"].append({"km": km, "missing": True})
                continue
            sec = run(["bl-convert-lod2", str(gml), "--out", str(dest), "--meshopt",
                       "--bbox", str(e * 1000), str(n * 1000), str(e * 1000 + 1000),
                       str(n * 1000 + 1000)], log)
            stats["lod2"].append({"km": km, "seconds": sec, "bytes": dir_bytes(dest)})
            print(f"lod2 {km}: {sec}s", flush=True)
        if (dest / "tileset.json").exists():
            children.append((f"{km}/tileset.json", json.loads((dest / "tileset.json").read_text())))
    write_root(out, children, 200.0, "berlin-lab batch_layers lod2")


def build_trees(ids: list[str], data_dir: Path, out: Path, log: Path, stats: dict,
                workers: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rows: dict[float, list[tuple[float, float, float, float]]] = {}
    for i in ids:
        b = tile_bounds(i)
        rows.setdefault(round(b[1], 1), []).append(b)
    order = sorted(rows)
    gml_dir = data_dir / "raw" / "lod2"
    children = []
    for k, n0 in enumerate(order):
        row = rows[n0]
        e0, e1 = min(b[0] for b in row), max(b[2] for b in row)
        bbox = (e0, n0, e1, n0 + TILE_M)
        want = {f"{round(b[0])}_{round(b[1])}" for b in row}
        only = [t["id"] for t in tile_grid(bbox, TILE_M) if t["id"] in want]
        dest = out / f"row_{round(n0)}"
        if not (dest / "tileset.json").exists():
            gmls = [gml_dir / f"LoD2_33_{km}_1_BE.xml" for km in km_tiles(bbox, MARGIN_M)]
            gmls = [str(g) for g in gmls if g.exists()]
            sec = run(["bl-tree-lod", "--bbox", *(str(x) for x in bbox), "--lod2", *gmls,
                       "--data-dir", str(data_dir), "--out", str(dest), "--meshopt",
                       "--workers", str(workers), "--only", *only], log)
            man = json.loads((dest / "build-manifest.json").read_text())["result"]
            stats["trees"].append({"row": round(n0), "tiles": len(only), "seconds": sec,
                                   "trees": man["trees"], "bytes": dir_bytes(dest)})
            print(f"trees row {k + 1}/{len(order)}: {sec}s, {man['trees']} trees", flush=True)
        # free laser tiles that no later row needs
        later = set()
        for n1 in order[k + 1:]:
            r = rows[n1]
            later.update(km_tiles((min(b[0] for b in r), n1, max(b[2] for b in r), n1 + TILE_M)))
        for las in (data_dir / "raw" / "als").glob("*.las"):
            parts = las.stem.split("_")  # 3dm_33_391_5820_1_be
            if len(parts) >= 4 and f"{parts[2]}_{parts[3]}" not in later:
                las.unlink()
        if (dest / "tileset.json").exists():
            children.append((f"{dest.name}/tileset.json",
                             json.loads((dest / "tileset.json").read_text())))
    write_root(out, children, 500.0, "berlin-lab batch_layers trees")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--area", type=int, required=True, help="index in benchmarks/tum-coverage.json")
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True, help="parent of <name>-lod2, <name>-trees")
    p.add_argument("--name", required=True)
    p.add_argument("--only", choices=["lod2", "trees"], help="run one layer")
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()

    if a.only in (None, "trees"):
        # fail before hours of work, not at the first tree row (2026-12-12: laspy missing)
        missing = [m for m in ("laspy", "cv2", "scipy", "mapbox_earcut", "skimage")
                   if importlib.util.find_spec(m) is None]
        if missing:
            raise SystemExit(f"missing modules {missing}: pip install -e 'pipelines[trees,lod2]'")
    ids = area_ids(a.area)
    a.out.mkdir(parents=True, exist_ok=True)
    log = a.out / f"{a.name}-layers.log"
    stats_path = a.out / f"{a.name}-layers.json"
    stats = json.loads(stats_path.read_text()) if stats_path.exists() else {}
    stats.setdefault("lod2", [])
    stats.setdefault("trees", [])
    stats.update({"area": a.area, "tiles": len(ids)})
    t0 = time.time()
    try:
        if a.only in (None, "lod2"):
            build_lod2(ids, a.data_dir, a.out / f"{a.name}-lod2", log, stats)
        if a.only in (None, "trees"):
            # trees need the LoD2 roofs of every km square touching a row plus margin
            for km in km_of([tile_bounds(i) for i in ids], MARGIN_M):
                lod2_gml(km, a.data_dir)
            build_trees(ids, a.data_dir, a.out / f"{a.name}-trees", log, stats, a.workers)
    finally:
        stats["seconds_this_run"] = round(time.time() - t0, 1)
        stats_path.write_text(json.dumps(stats, indent=1) + "\n")
    print(f"done in {math.ceil(time.time() - t0)}s", flush=True)


if __name__ == "__main__":
    main()
