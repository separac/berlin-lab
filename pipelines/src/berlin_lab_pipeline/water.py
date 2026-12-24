"""Rivers and canals at their real height with quay walls (B-085).

Photogrammetry finds no matches on water. The Berlin photomesh spans it with a sheet between
the quays, in Mitte up to 4 m above the river. Two steps repair that without AI:

``area``  water outlines (Gewässerkarte Berlin, WFS, dl-de/zero), the water level and the top of
          the quays from the 2025 laser scan, and which parts of the outline a bridge covers.
``tile``  takes the sheet out of a tile OBJ, puts a flat surface at the measured level and
          stands quay walls between the two. Runs last, on the plain and on the facade OBJ.

  bl-water area --bbox 390858.4 5819629.6 392778.4 5820397.6 --data-dir ~/bl-data --out water/
  bl-water tile clean/X/Mesh_X.obj --water water/ --out water-tiles/X

Measured: outline, level, quay height. Modelled: the look of the walls and the ripples (viewer).
Boats of the survey day go with the sheet; they cannot be told from it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

WFS_URL = "https://gdi.berlin.de/services/wfs/gewaesserkarte"
LAYER = "gewaesserkarte:e_gew_gewaesser_fl"
CELL_M = 0.5
MARGIN_M = 40.0
SHORE_STEP_M = 2.0
DECK_M = 2.2  # solid things at least this far above the water are bridges, not the sheet
COPING_M = 0.6
WALL_OUT_M = 0.35  # the wall stands this far in the water, in front of the ragged mesh edge
MAX_QUAY_M = 6.0


def fetch(bbox) -> list[dict]:
    q = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": LAYER,
         "OUTPUTFORMAT": "application/json", "SRSNAME": "EPSG:25833",
         "BBOX": ",".join(f"{x:.1f}" for x in bbox) + ",EPSG:25833"}
    with urllib.request.urlopen(f"{WFS_URL}?{urllib.parse.urlencode(q)}", timeout=120) as r:
        return json.load(r)["features"]


def clip_ring(ring: np.ndarray, bbox) -> np.ndarray:
    """Part of a ring inside a box (Sutherland-Hodgman); may run along the box edge."""
    for axis, limit, sign in ((0, bbox[0], 1), (1, bbox[1], 1), (0, bbox[2], -1), (1, bbox[3], -1)):
        out = []
        for a, b in zip(ring, np.roll(ring, -1, axis=0), strict=True):
            da, db = sign * (a[axis] - limit), sign * (b[axis] - limit)
            if da >= 0:
                out.append(a)
            if (da >= 0) != (db >= 0):
                out.append(a + (b - a) * da / (da - db))
        ring = np.array(out).reshape(-1, 2)
        if len(ring) < 3:
            return np.zeros((0, 2))
    return ring


def signed_area(ring: np.ndarray) -> float:
    x, y = ring.T
    return float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum() / 2)


def clip_polygons(features: list[dict], bbox) -> list[dict]:
    """Polygons inside the box: outer ring counter-clockwise, islands clockwise."""
    out = []
    for f in features:
        g = f["geometry"]
        for poly in g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]:
            rings = []
            for k, r in enumerate(poly):
                r = clip_ring(np.asarray(r, float)[:-1, :2], bbox)
                if len(r) < 3 or abs(signed_area(r)) < 2:
                    if k == 0:
                        break
                    continue
                rings.append(r if (signed_area(r) > 0) == (k == 0) else r[::-1])
            if rings:
                out.append({"name": f["properties"].get("gewname") or "", "rings": rings})
    return out


class Raster:
    """Cells over a box, row 0 in the south."""

    def __init__(self, bbox, cell: float = CELL_M):
        self.lo, self.cell = np.asarray(bbox[:2], float), cell
        self.w, self.h = (int(np.ceil((bbox[k + 2] - bbox[k]) / cell)) for k in (0, 1))

    def index(self, xy):
        c = np.floor((np.asarray(xy)[..., :2] - self.lo) / self.cell).astype(int)
        return np.clip(c[..., 1], 0, self.h - 1), np.clip(c[..., 0], 0, self.w - 1)

    def polygon(self, rings) -> np.ndarray:
        from PIL import Image, ImageDraw

        im = Image.new("L", (self.w, self.h))
        d = ImageDraw.Draw(im)
        for k, r in enumerate(rings):
            d.polygon([tuple(p) for p in (r - self.lo) / self.cell], fill=0 if k else 255)
        return np.asarray(im) > 0


def shoreline(ring: np.ndarray, bbox, step: float = SHORE_STEP_M) -> np.ndarray:
    """Ring with extra points so that no piece is longer than ``step``; keeps the corners."""
    out = []
    for a, b in zip(ring, np.roll(ring, -1, axis=0), strict=True):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / step)))
        out.append(a + (b - a) * (np.arange(n) / n)[:, None])
    return np.vstack(out)


def outward(points: np.ndarray) -> np.ndarray:
    """Unit normals pointing away from the water (outer rings turn left, islands right)."""
    d = np.roll(points, -1, axis=0) - np.roll(points, 1, axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    return np.column_stack([d[:, 1], -d[:, 0]])


def quay_heights(points: np.ndarray, normals: np.ndarray, ground: np.ndarray, level: float):
    """Ground next to the water per shoreline point; gaps (buildings, bridges) interpolated."""
    from scipy.ndimage import median_filter
    from scipy.spatial import cKDTree

    top = np.full(len(points), np.nan)
    if len(ground):
        tree = cKDTree(ground[:, :2])
        for i, near in enumerate(tree.query_ball_point(points + normals * 2.0, 1.5)):
            if len(near) >= 3:
                top[i] = np.median(ground[near, 2])
    known = np.isfinite(top)
    if not known.any():
        return np.full(len(points), level + 1.0), known
    idx = np.arange(len(points))
    top = np.interp(idx, idx[known], top[known], period=len(points))
    top = median_filter(top, size=min(7, len(points)), mode="wrap")
    return np.clip(top, level + 0.15, level + MAX_QUAY_M), known


def survey(polygons: list[dict], pts: dict, centre: np.ndarray, bbox) -> tuple[list[dict], dict]:
    """Level per polygon, quay tops per ring and the height of whatever spans the water."""
    from scipy.ndimage import binary_erosion, maximum_filter

    xyz = np.column_stack([pts["x"], pts["y"], pts["z"]]).astype(float) + centre
    low = xyz[pts["cls"] == 2]
    grid = Raster(bbox)
    water = np.zeros((grid.h, grid.w), bool)
    masks = [grid.polygon(p["rings"]) for p in polygons]
    for m in masks:
        water |= m
    out, floor = [], np.full(water.shape, np.nan)
    shore = low[~water[grid.index(low)]]
    for p, m in zip(polygons, masks, strict=True):
        core = binary_erosion(m, iterations=int(3 / grid.cell))
        z = low[core[grid.index(low)], 2]
        if len(z) < 50:
            continue
        level = float(np.median(z))
        floor[m] = level
        rings = []
        for r in p["rings"]:
            q = shoreline(r, bbox)
            top, known = quay_heights(q, outward(q), shore, level)
            rings.append({"points": q, "top": top, "measured": float(known.mean())})
        out.append({**p, "level": level, "echoes": len(z), "shore": rings,
                    "level_p5_p95": [float(x) for x in np.percentile(z, [5, 95])]})
    decks = np.full(water.shape, -np.inf)
    r, c = grid.index(xyz)
    on = water[r, c] & (xyz[:, 2] > np.nan_to_num(floor[r, c], nan=1e9) + DECK_M)
    np.maximum.at(decks, (r[on], c[on]), xyz[on, 2])
    decks = maximum_filter(decks, size=3)
    decks[~water] = -np.inf
    return out, {"grid": grid, "decks": decks}


def build_area(bbox, data_dir: Path, out: Path) -> dict:
    from berlin_lab_pipeline.als import load_points
    from berlin_lab_pipeline.tree_lod import km_tiles

    t0 = time.time()
    wide = [bbox[0] - MARGIN_M, bbox[1] - MARGIN_M, bbox[2] + MARGIN_M, bbox[3] + MARGIN_M]
    features = fetch(wide)
    polygons = clip_polygons(features, wide)
    las = [p for k in km_tiles(tuple(bbox)) for p in [data_dir / "raw/als" / f"3dm_33_{k}_1_be.las"]
           if p.exists()]
    centre = np.array([*np.round([(wide[0] + wide[2]) / 2, (wide[1] + wide[3]) / 2]), 0.0])
    # Only echoes near the water matter; loading them all would need gigabytes.
    near = Raster(wide, 4.0)
    mask = np.zeros((near.h, near.w), bool)
    for p in polygons:
        mask |= near.polygon(p["rings"])
    from scipy.ndimage import binary_dilation

    mask = binary_dilation(mask, iterations=2)
    parts = []
    for p in las:
        q = load_points([p], centre, (wide[0] - centre[0], wide[1] - centre[1],
                                      wide[2] - centre[0], wide[3] - centre[1]))
        keep = mask[near.index(np.column_stack([q["x"], q["y"]]) + centre[:2])]
        parts.append({k: v[keep] for k, v in q.items()})
    pts = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    polys, extra = survey(polygons, pts, centre, wide)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "decks.npz", lo=extra["grid"].lo, cell=extra["grid"].cell,
                        z=extra["decks"].astype(np.float32))
    doc = {
        "schema": "berlin-lab/water@1", "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "water area (B-085)", "crs": "EPSG:25833+7837", "bbox": list(bbox), "clip": wide,
        "source": f"Gewässerkarte Berlin, {LAYER}, {WFS_URL} (dl-de/zero-2-0)",
        "laser": [p.name for p in las],
        "polygons": [{**{k: p[k] for k in ("name", "level", "level_p5_p95", "echoes")},
                      "rings": [r.round(3).tolist() for r in p["rings"]],
                      "shore": [{"points": s["points"].round(3).tolist(),
                                 "top": s["top"].round(2).tolist(),
                                 "measured": round(s["measured"], 3)} for s in p["shore"]]}
                     for p in polys],
        "seconds": round(time.time() - t0, 1),
    }
    (out / "water.json").write_text(json.dumps(doc) + "\n", encoding="utf-8")
    return {"polygons": [{k: p[k] for k in ("name", "level", "level_p5_p95", "echoes")}
                         | {"quay_measured": [round(s["measured"], 2) for s in p["shore"][:3]]}
                         for p in polys], "seconds": doc["seconds"]}


# ---------------------------------------------------------------- tiles


def meet_mesh(area: dict, tri: np.ndarray) -> None:
    """Raise quay tops to where the remaining mesh begins, or one looks underneath it."""
    from scipy.ndimage import median_filter
    from scipy.spatial import cKDTree

    points = tri.reshape(-1, 3)
    tree = cKDTree(points[:, :2]) if len(points) else None
    for p in area["polygons"]:
        for s in p["shore"]:
            top, q = np.asarray(s["top"], float), np.asarray(s["points"])
            if tree is not None:
                begin = np.full(len(q), -np.inf)
                for i, near in enumerate(tree.query_ball_point(q + outward(q) * 0.4, 0.9)):
                    if near:
                        begin[i] = np.percentile(points[near, 2], 10)
                begin = median_filter(begin, size=min(3, len(q)), mode="wrap")
                top = np.maximum(top, np.minimum(begin, p["level"] + MAX_QUAY_M))
            s["top"] = top


def refine_soup(tri, uv, needs, size: float = CELL_M, rounds: int = 14):
    """Halve the longest edge of triangles that ``needs`` marks until they are small."""
    for _ in range(rounds):
        edge = np.linalg.norm(tri - np.roll(tri, -1, axis=1), axis=2)
        cut = (edge.max(axis=1) > size) & needs(tri)
        if not cut.any():
            break
        t, q = tri[cut], uv[cut]
        k = edge[cut].argmax(axis=1)
        o = (k[:, None] + np.arange(3)) % 3
        row = np.arange(len(t))[:, None]
        t, q = t[row, o], q[row, o]
        mt, mq = (t[:, 0] + t[:, 1]) / 2, (q[:, 0] + q[:, 1]) / 2
        tri = np.concatenate([tri[~cut], np.stack([t[:, 0], mt, t[:, 2]], 1),
                              np.stack([mt, t[:, 1], t[:, 2]], 1)])
        uv = np.concatenate([uv[~cut], np.stack([q[:, 0], mq, q[:, 2]], 1),
                             np.stack([mq, q[:, 1], q[:, 2]], 1)])
    return tri, uv


def _picture(seed: int = 5) -> np.ndarray:
    """Left half: water. Right half: limestone blocks, darker and greener towards the water."""
    rng = np.random.default_rng(seed)
    im = np.zeros((128, 256, 3))
    im[:, :128] = (30, 42, 43)
    stone = np.full((128, 128, 3), (142.0, 136.0, 125.0))
    for row in range(8):
        shift = rng.integers(0, 32)
        for col in range(-1, 5):
            x0 = max(col * 32 + shift, 0)
            x1 = min(col * 32 + shift + 32, 128)
            if x1 > x0:
                stone[row * 16: row * 16 + 16, x0:x1] *= rng.uniform(0.86, 1.1)
                stone[row * 16: row * 16 + 16, x0: x0 + 1] *= 0.72
        stone[row * 16] *= 0.72
    stone += rng.normal(0, 5, (128, 128, 1))
    wet = np.clip((np.arange(128) - 92) / 36, 0, 1)[:, None, None]
    im[:, 128:] = stone * (1 - wet) + stone * (0.42, 0.47, 0.4) * wet
    return np.clip(im, 0, 255).astype(np.uint8)


def surfaces(area: dict, cell_box) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Water triangles, quay triangles and their UVs inside one tile."""
    from berlin_lab_pipeline.convert_citygml import triangulate
    from berlin_lab_pipeline.facades import split

    x0, y0, x1, y1 = cell_box
    wt, qt, qu = [], [], []
    clip = area["clip"]
    for p in area["polygons"]:
        rings = [np.column_stack([np.asarray(r), np.full(len(r), p["level"])]) for r in p["rings"]]
        v, f = triangulate(rings)
        t = v[f]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2]
        t[n < 0] = t[n < 0][:, ::-1]
        dummy = np.zeros((*t.shape[:2], 2))
        for axis, limit, sign in ((0, x0, 1), (1, y0, 1), (0, x1, -1), (1, y1, -1)):
            t, dummy, d = split(t, dummy, sign * (t[..., axis] - limit))
            keep = d.mean(axis=1) > 0
            t, dummy = t[keep], dummy[keep]
        wt.append(t[np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2] > 1e-4])
        for s in p["shore"]:
            a = np.asarray(s["points"])
            top = np.asarray(s["top"])
            n = outward(a)
            b, tb, nb = np.roll(a, -1, axis=0), np.roll(top, -1), np.roll(n, -1, axis=0)
            mid = (a + b) / 2
            use = (mid[:, 0] >= x0) & (mid[:, 0] < x1) & (mid[:, 1] >= y0) & (mid[:, 1] < y1)
            # The outline ends at the box of the area, not at a quay.
            for axis, limit in ((0, clip[0]), (1, clip[1]), (0, clip[2]), (1, clip[3])):
                use &= ~((np.abs(a[:, axis] - limit) < 0.01) & (np.abs(b[:, axis] - limit) < 0.01))
            for i in np.flatnonzero(use):
                foot = p["level"] - 0.4
                qa, qb = a[i] + n[i] * COPING_M, b[i] + nb[i] * COPING_M
                pa, pb = a[i] - n[i] * WALL_OUT_M, b[i] - nb[i] * WALL_OUT_M
                wall = np.array([[*pa, foot], [*pb, foot], [*pb, tb[i]], [*pa, top[i]]])
                cap = np.array([[*pa, top[i]], [*pb, tb[i]], [*qb, tb[i]], [*qa, top[i]]])
                u = 0.52 + 0.33 * ((i * 0.37) % 1.0)
                w = 0.13 * min(1.0, np.linalg.norm(pb - pa) / 2.0)
                h = min(0.95, 0.24 + (top[i] - foot) / 8)
                wall_uv = np.array([[u, 0.02], [u + w, 0.02], [u + w, h], [u, h]])
                cap_uv = np.array([[u, 0.93], [u + w, 0.93], [u + w, 0.99], [u, 0.99]])
                for quad, q in ((wall, wall_uv), (cap, cap_uv)):
                    # Front towards the water and up.
                    qt += [quad[[0, 2, 1]], quad[[0, 3, 2]]]
                    qu += [q[[0, 2, 1]], q[[0, 3, 2]]]
    water = np.concatenate(wt) if wt else np.zeros((0, 3, 3))
    return (water, np.array(qt).reshape(-1, 3, 3), np.array(qu).reshape(-1, 3, 2))


def take_out(tri, uv, area: dict, decks, grid: Raster, mask: np.ndarray, level: np.ndarray):
    """Triangles without the sheet: inside the outline only what a bridge explains stays."""
    from scipy.ndimage import maximum_filter

    span = maximum_filter(decks, size=5)

    def at_edge(t):
        inside = mask[grid.index(np.concatenate([t, t.mean(axis=1, keepdims=True),
                                                 (t + np.roll(t, -1, axis=1)) / 2], axis=1))]
        return inside.any(axis=1) & ~inside.all(axis=1)

    lo, hi = tri.min(axis=1), tri.max(axis=1)
    r0, c0 = grid.index(lo)
    r1, c1 = grid.index(hi)
    total = np.pad(mask.astype(np.int64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    near = (total[r1 + 1, c1 + 1] - total[r0, c1 + 1] - total[r1 + 1, c0] + total[r0, c0]) > 0
    t, q = refine_soup(tri[near], uv[near], at_edge)
    mid = t.mean(axis=1)
    cell = grid.index(mid)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    steep = np.abs(n[:, 2]) < 0.5 * np.linalg.norm(n, axis=1)
    above = mid[:, 2] - np.nan_to_num(level[cell], nan=0.0)
    deck = np.abs(mid[:, 2] - decks[cell]) < 0.8
    side = steep & (above > DECK_M - 0.7) & (mid[:, 2] < span[cell] + 1.5)
    gone = mask[cell] & ~deck & ~side
    return (np.concatenate([tri[~near], t[~gone]]), np.concatenate([uv[~near], q[~gone]]),
            float(np.linalg.norm(n[gone], axis=1).sum() / 2))


def tile_box(xy: np.ndarray) -> tuple[float, float, float, float]:
    """The 384 m cell of the mirror's grid that a tile belongs to (its edges are ragged)."""
    from berlin_lab_pipeline.fetch_tum import ORIGIN, STEP

    mid = (np.percentile(xy, 0.5, axis=0) + np.percentile(xy, 99.5, axis=0)) / 2
    k = np.floor((mid - ORIGIN) / STEP)
    lo = np.asarray(ORIGIN) + k * STEP
    return (*lo, *(lo + STEP))


def build_tile(obj: Path, water: Path, out: Path) -> dict:
    from PIL import Image

    from berlin_lab_pipeline.facades import load_mesh, tile_textures, write_obj

    t0 = time.time()
    area = json.loads((water / "water.json").read_text())
    z = np.load(water / "decks.npz")
    tile = load_mesh(obj, np.zeros(3))
    box = tile_box(tile.vertices[:, :2])
    grid = Raster(area["clip"], float(z["cell"]))
    mask, level = np.zeros((grid.h, grid.w), bool), np.full((grid.h, grid.w), np.nan)
    for p in area["polygons"]:
        m = grid.polygon([np.asarray(r) for r in p["rings"]])
        mask |= m
        level[m] = p["level"]
    out.mkdir(parents=True, exist_ok=True)
    parts, removed = [], 0.0
    for i, (name, tex) in enumerate(zip(tile.texture_names, tile_textures(obj, tile), strict=True)):
        f = tile.faces[tile.material == i]
        tri, uv, gone = take_out(tile.vertices[f], tile.uv[f], area, z["z"], grid, mask, level)
        removed += gone
        # Always: after a new bl-facades run an old atlas would not match the new coordinates.
        shutil.copyfile(obj.parent / tex, out / Path(tex).name)
        parts.append((name, tri, uv, Path(tex).name))
    meet_mesh(area, np.concatenate([p[1] for p in parts]))
    surface, quay, quay_uv = surfaces(area, box)
    if len(surface):
        Image.fromarray(_picture()).save(out / "water.jpg", quality=95, subsampling=0)
        parts.append(("water", surface, np.full((*surface.shape[:2], 2), 0.25), "water.jpg"))
    if len(quay):
        parts.append(("quay", quay, quay_uv, "water.jpg"))
    write_obj(out / obj.name, [p for p in parts if len(p[1])])
    n = np.cross(surface[:, 1] - surface[:, 0], surface[:, 2] - surface[:, 0])
    report = {
        "schema": "berlin-lab/build-manifest@1", "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"), "step": "water tile (B-085)",
        "input": [{"file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                  for p in (obj, water / "water.json", water / "decks.npz")],
        "water_m2": round(float(np.linalg.norm(n, axis=1).sum() / 2)) if len(surface) else 0,
        "sheet_removed_m2": round(removed), "quay_triangles": len(quay),
        "modelled_not_measured": "look of the quay walls, ripples; boats removed",
        "seconds": round(time.time() - t0, 1),
    }
    (out / "water-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="step", required=True)
    a = sub.add_parser("area")
    a.add_argument("--bbox", type=float, nargs=4, required=True, metavar=("E0", "N0", "E1", "N1"))
    a.add_argument("--data-dir", type=Path, required=True, help="folder with raw/als")
    a.add_argument("--out", type=Path, required=True)
    t = sub.add_parser("tile")
    t.add_argument("obj", type=Path)
    t.add_argument("--water", type=Path, required=True, help="output folder of the area step")
    t.add_argument("--out", type=Path, required=True)
    q = p.parse_args(argv)
    r = build_area(q.bbox, q.data_dir, q.out) if q.step == "area" else \
        build_tile(q.obj, q.water, q.out)
    print(json.dumps(r, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
