"""Sun hours as a tile pyramid, for areas no single image can hold (B-044).

Same rays as ``bl-sunhours``, but cut into squares of 384 cells on a fixed EPSG:25833
raster (column = floor(E / 384 m)), so runs over neighbouring areas fit together and a
stopped run continues where it was. Coarser levels average 2 x 2 cells; the viewer keeps
a window of a few tiles around the camera's target and picks the level by distance.

Output:
  L<k>/<col>_<row>.png  RGB, 4 blocks of rows on top of each other; block b holds the months
                        3b+1 .. 3b+3. Value = hours * 15, 255 = no data. No alpha channel:
                        browsers multiply it into the colours when they decode.
  index.json            tiles per level with their affine ECEF -> map fits, days, manifest.

Usage:
  bl-sunhours-tiles --lod2 LoD2_33_39*_58*.xml --trees trees.json \\
      --bbox 390858 5819630 392778 5820398 --out ~/berlin-lab-data/tiles/sunhours
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.sunhours import (
    SCALE,
    _sha256,
    _version,
    ecef_affine,
    load_buildings,
    trace,
)

SIZE = 384  # cells per tile edge
NO_DATA = 255
BLOCKS, CHANNELS = 4, 3


def tiles_in(bbox, tile_m: float) -> list[tuple[int, int]]:
    """Columns and rows of every tile that touches the box."""
    e0, n0, e1, n1 = bbox
    cols = range(int(np.floor(e0 / tile_m)), int(np.ceil(e1 / tile_m)))
    rows = range(int(np.floor(n0 / tile_m)), int(np.ceil(n1 / tile_m)))
    return [(c, r) for r in rows for c in cols]


def pack(img: np.ndarray) -> np.ndarray:
    """(12, h, w) bytes with row 0 = south -> image rows, north up, 4 blocks of 3 months."""
    return np.vstack([np.stack([img[CHANNELS * b + c][::-1] for c in range(CHANNELS)], axis=-1)
                      for b in range(BLOCKS)])


def unpack(image: np.ndarray) -> np.ndarray:
    h = image.shape[0] // BLOCKS
    return np.stack([image[b * h:(b + 1) * h, :, c][::-1]
                     for b in range(BLOCKS) for c in range(CHANNELS)])


def to_bytes(hours: np.ndarray) -> np.ndarray:
    return np.clip(np.round(hours * SCALE), 0, NO_DATA - 1).astype(np.uint8)


def halve(img: np.ndarray) -> np.ndarray:
    """Mean of 2 x 2 cells; cells without data do not count, four of them stay empty."""
    h, w = img.shape[-2:]
    q = img.reshape(*img.shape[:-2], h // 2, 2, w // 2, 2).astype(np.float32)
    ok = q != NO_DATA
    n = ok.sum(axis=(-3, -1))
    mean = np.where(ok, q, 0).sum(axis=(-3, -1)) / np.maximum(n, 1)
    return np.where(n > 0, np.round(mean), NO_DATA).astype(np.uint8)


def parent(children: dict[tuple[int, int], np.ndarray]) -> np.ndarray:
    """One coarser tile from up to four (column offset, row offset) -> bytes."""
    full = np.full((12, 2 * SIZE, 2 * SIZE), NO_DATA, np.uint8)
    for (dc, dr), img in children.items():
        full[:, dr * SIZE:(dr + 1) * SIZE, dc * SIZE:(dc + 1) * SIZE] = img
    return halve(full)


def _save(path: Path, img: np.ndarray) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    Image.fromarray(pack(img), "RGB").save(part, format="PNG")
    part.replace(path)  # a stopped run leaves no half tile


def _load(path: Path) -> np.ndarray:
    from PIL import Image

    return unpack(np.asarray(Image.open(path).convert("RGB")))


_job: dict = {}  # shared with forked workers


def _one(key: tuple[int, int]) -> dict:
    from berlin_lab_pipeline.georef import build_chain

    a, (c, r) = _job["args"], key
    m = SIZE * a.cell
    chain = build_chain(allow_ballpark=a.allow_ballpark)
    res = trace((c * m, r * m, (c + 1) * m, (r + 1) * m), _job["buildings"], _job["trees"], a,
                chain, log=lambda *_, **__: None)
    _save(a.out / f"L0/{c}_{r}.png", to_bytes(res["hours"]))
    return {"tile": f"{c}_{r}", "seconds": res["seconds"], "rays": res["rays"],
            "buildings": res["buildings"], "trees": res["trees"], "days": res["days"],
            "june_h": round(float(res["hours"][5].mean()), 2)}


def pyramid(out: Path, levels: int) -> None:
    for k in range(1, levels):
        groups: dict[tuple[int, int], dict] = {}
        for p in (out / f"L{k - 1}").glob("*.png"):
            c, r = map(int, p.stem.split("_"))
            groups.setdefault((c >> 1, r >> 1), {})[(c & 1, r & 1)] = p
        for (c, r), ps in groups.items():
            _save(out / f"L{k}/{c}_{r}.png", parent({d: _load(p) for d, p in ps.items()}))


def write_index(a, chain, height: float, manifest: dict, days: list) -> dict:
    levels = []
    for k in range(a.levels):
        cell, tiles = a.cell * 2**k, {}
        for p in sorted((a.out / f"L{k}").glob("*.png")):
            c, r = map(int, p.stem.split("_"))
            m = SIZE * cell
            fit, _ = ecef_affine(chain, c * m, r * m, m, m, height)
            tiles[p.stem] = [round(v, 9) for row in fit for v in row]
        levels.append({"cell": cell, "tiles": tiles})
    doc = {"schema": "berlin-lab/sunhours-tiles@1", "crs": "EPSG:25833+7837", "size": SIZE,
           "scale": SCALE, "no_data": NO_DATA, "url": "L{level}/{col}_{row}.png",
           "layout": "4 row blocks (north up), block b = months 3b+1..3b+3 in RGB",
           "levels": levels, "days": days, "manifest": manifest}
    (a.out / "index.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    return doc


def b_centre(building) -> list[float]:
    """Middle of a building's bounding box (E, N)."""
    pts = building.points()[:, :2]
    return list((pts.min(axis=0) + pts.max(axis=0)) / 2)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--lod2", type=Path, nargs="+", required=True, help="LoD2 CityGML files")
    p.add_argument("--trees", type=Path, required=True, help="trees.json from bl-tree-lod")
    p.add_argument("--bbox", type=float, nargs=4, required=True, metavar=("E0", "N0", "E1", "N1"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cell", type=float, default=1.0, help="finest grid cell in metres")
    p.add_argument("--levels", type=int, default=4, help="levels, each twice as coarse")
    p.add_argument("--step", type=float, default=10.0, help="time step in minutes")
    p.add_argument("--margin", type=float, default=150.0, help="occluders outside a tile")
    p.add_argument("--lift", type=float, default=0.3)
    p.add_argument("--workers", type=int, default=min(mp.cpu_count(), 8))
    p.add_argument("--force", action="store_true", help="recompute finished tiles")
    p.add_argument("--allow-ballpark", action="store_true")
    a = p.parse_args(argv)
    a.limit = 0
    t0 = time.time()
    from berlin_lab_pipeline.georef import build_chain

    m = SIZE * a.cell
    want = tiles_in(a.bbox, m)
    todo = [t for t in want if a.force or not (a.out / f"L0/{t[0]}_{t[1]}.png").exists()]
    box = (min(c for c, _ in want) * m, min(r for _, r in want) * m,
           (max(c for c, _ in want) + 1) * m, (max(r for _, r in want) + 1) * m)
    buildings = load_buildings(a.lod2, box, a.margin) if todo else []
    trees = json.loads(a.trees.read_text())["trees"]
    # A tile without any building or tree has no ground height: outside the data, leave it out.
    centres = np.array([b_centre(b) for b in buildings] + [[t["x"], t["y"]] for t in trees])
    todo = [(c, r) for c, r in todo
            if ((centres // m) == (c, r)).all(axis=1).any()]
    print(f"{len(want)} tiles, {len(todo)} to do, {len(buildings)} buildings, {len(trees)} trees",
          flush=True)
    _job.update(args=a, buildings=buildings, trees=trees)
    stats = []
    with mp.get_context("fork").Pool(min(a.workers, max(len(todo), 1))) as pool:
        for s in pool.imap_unordered(_one, todo):
            stats.append(s)
            print(json.dumps({k: v for k, v in s.items() if k != "days"}), flush=True)
    log = a.out / "tiles.jsonl"  # collects all runs into this folder
    with log.open("a") as f:
        f.writelines(json.dumps(s) + "\n" for s in stats)
    pyramid(a.out, a.levels)
    runs = [json.loads(x) for x in log.read_text().splitlines()]
    manifest = {
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "inputs": {q.name: _sha256(q) for q in [*a.lod2, a.trees]},
        "parameters": {"cell": a.cell, "step_min": a.step, "margin_m": a.margin,
                       "lift_m": a.lift, "levels": a.levels},
        "tools": {"trimesh": _version("trimesh"), "pvlib": _version("pvlib")},
        "rays": sum(s["rays"] for s in runs), "cpu_seconds": round(sum(s["seconds"] for s in runs)),
        "ground": "LoD2 ground surfaces and tree register heights",
    }
    heights = [t["ground"] for t in trees]
    doc = write_index(a, build_chain(allow_ballpark=a.allow_ballpark),
                      float(np.median(heights)) if heights else 40.0, manifest,
                      runs[-1]["days"] if runs else [])
    size = sum(q.stat().st_size for q in a.out.glob("L*/*.png"))
    print(json.dumps({"tiles": [len(lv["tiles"]) for lv in doc["levels"]],
                      "mb": round(size / 1e6, 1),
                      "index_kb": round((a.out / "index.json").stat().st_size / 1e3),
                      "seconds": round(time.time() - t0, 1)}))


if __name__ == "__main__":
    main()
