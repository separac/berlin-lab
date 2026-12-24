"""Trees for whole areas in two detail levels (B-065, D-038).

The tree models of B-058/B-059 look good but cost about 10 MB per block. For the
batch over many 384 m tiles this step builds every tree twice:

* far level: a closed crown body (8 sectors, 4 rings, sector radii from the
  orthophoto crown, crown base and height from the laser scan) plus a three-sided
  trunk, vertex-coloured with the sunlit crown colour; a cheap shadow caster;
* near level: a coarse branch skeleton grown towards the leaf-off laser echoes
  (space colonisation as in ``bl-tree-models``) with a few large leaf cards. The
  detail per tile steps down until the tile fits its byte budget.

Trees are found without the photomesh: canopy = summer orthophoto (NDVI from the
colour-infrared TrueDOP 2025) and canopy height from the laser scan 2025 (highest
echo minus ground), outside LoD2 roofs; register trees (WFS Baumbestand) and height
maxima seed a watershed (``hybrid.segment_crowns``). Each tree belongs to the tile
that holds its trunk, so tiles never share a tree.

Output: one 3D Tiles tileset. The root has no content; per tile a node with the far
level (refine REPLACE) and as its child the near level, which loads only when the
camera is within about ``--near-m`` of the tile (geometric error for a 1000 px high
view and maximumScreenSpaceError 16). Plus ``trees.json`` (one row per tree) and a
build manifest.

Usage:
  bl-tree-lod --bbox 390800 5819600 392684 5820384 --lod2 lod2/*.xml \\
      --data-dir ~/berlin-lab-data --out trees --meshopt
"""

from __future__ import annotations

import argparse
import json
import math
import time
import uuid
import zlib
from datetime import UTC, datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np

TILE_M = 384.0  # MovingDrone / batch tile edge
MARGIN_M = 15.0  # crowns reaching over the tile edge are still found whole
RES_M = 0.4  # canopy raster
NEAR_M = 150.0  # near level appears within this distance
SSE = 16.0  # Cesium default maximumScreenSpaceError
SCREEN_PX = 1000.0  # reference drawing buffer height
FOV = math.radians(60.0)  # Cesium default vertical field of view
NDVI_TREE = 0.22
CANOPY_MIN_M = 2.0
MAX_TREE_M = 40.0  # taller "crowns" are towers, cranes or spires next to the tree
# near level: (min branch radius in m, leaf cards for a crown of 4 m radius), tried in
# order until the tile fits its budget; the leaves matter more than thin branches
NEAR_LEVELS = ((0.1, 260), (0.1, 180), (0.1, 120), (0.1, 64), (0.14, 44), (0.2, 30))
TRUNK_RGB = (0.06, 0.05, 0.04)


# ---------------------------------------------------------------- layout


def tile_grid(bbox: tuple[float, float, float, float], size: float = TILE_M) -> list[dict]:
    """Tiles of ``size`` from the lower left corner of ``bbox``; the last row and column
    are cut at the bbox. Ids are the lower left corner in metres."""
    e0, n0, e1, n1 = bbox
    out = []
    n = n0
    while n < n1 - 1e-6:
        e = e0
        while e < e1 - 1e-6:
            out.append({"id": f"{int(round(e))}_{int(round(n))}",
                        "bbox": [e, n, min(e + size, e1), min(n + size, n1)]})
            e += size
        n += size
    return out


def km_tiles(bbox: tuple[float, float, float, float], margin: float = MARGIN_M) -> list[str]:
    """1 km laser and LoD2 tiles ("E_N" in km) that touch the bbox plus margin."""
    e0, n0, e1, n1 = bbox
    es = range(int(math.floor((e0 - margin) / 1000)), int(math.floor((e1 + margin) / 1000)) + 1)
    ns = range(int(math.floor((n0 - margin) / 1000)), int(math.floor((n1 + margin) / 1000)) + 1)
    return [f"{e}_{n}" for n in ns for e in es]


def near_error(near_m: float = NEAR_M) -> float:
    """Geometric error at which a tile refines once the camera is ``near_m`` away."""
    return near_m * SSE * 2 * math.tan(FOV / 2) / SCREEN_PX


def roof_rings(gmls: list[Path], bbox: tuple[float, float, float, float]) -> list[np.ndarray]:
    """Outer rings (UTM, 2D) of all LoD2 roof surfaces near the bbox, parsed once."""
    from berlin_lab_pipeline.convert_citygml import parse_citygml

    e0, n0, e1, n1 = bbox
    m = MARGIN_M + 20
    out = []
    for g in gmls:
        for b in parse_citygml(g):
            for kind, rings in b.surfaces:
                if kind != "RoofSurface" or not rings:
                    continue
                r = rings[0][:, :2]
                if r[:, 0].max() < e0 - m or r[:, 0].min() > e1 + m or \
                        r[:, 1].max() < n0 - m or r[:, 1].min() > n1 + m:
                    continue
                out.append(r)
    return out


# ---------------------------------------------------------------- detection


def crown_colour(rgb: np.ndarray, crowns: np.ndarray, label: int, box) -> np.ndarray:
    """Linear sunlit crown colour (brightest 40 % of the crown pixels)."""
    from berlin_lab_pipeline.tree_models import srgb_to_linear

    sel = crowns[box] == label
    if sel.sum() < 6:
        return np.array([0.08, 0.11, 0.05])
    px = rgb[box][sel].astype(np.float64) / 255.0
    lum = px.mean(axis=1)
    return srgb_to_linear(px[lum >= np.percentile(lum, 60)].mean(axis=0))


def plausible_colours(cols: np.ndarray) -> np.ndarray:
    """Crowns in building shadow come out dark and blue: those take the median."""
    if not len(cols):
        return cols
    lum = cols.mean(axis=1)
    med = np.median(cols, axis=0)
    bad = (lum < 0.6 * np.median(lum)) | (cols[:, 2] > cols[:, 1])
    out = cols.copy()
    out[bad] = med
    return out


def plausible_height(row: dict, tp: np.ndarray | None, reg_h: float = 0.0) -> float | None:
    """Tree height without echoes of towers, cranes or spires next to it: echoes above
    ``MAX_TREE_M`` are dropped; a register tree stays within 1.6 x (or +8 m of) its
    register height. None: no tree (a structure with a green halo)."""
    h, g = float(row["height"]), float(row["ground"])
    if h <= MAX_TREE_M:
        return h
    if not row.get("from_register"):
        return None
    z = tp[:, 2] - g if tp is not None and len(tp) else np.zeros(0)
    z = z[z <= MAX_TREE_M]
    h = float(np.percentile(z, 99.5)) if len(z) >= 10 else (reg_h or 0.0)
    if reg_h:
        h = min(max(h, reg_h), max(1.6 * reg_h, reg_h + 8))
    return h if h >= 2 else None


def register_extras(wfs: list[dict], used: set[str], tile: dict, centre: np.ndarray, grid,
                    pts: dict, ground: np.ndarray, bmask: np.ndarray, rgb: np.ndarray
                    ) -> tuple[list[dict], dict, list[np.ndarray]]:
    """Register trees that no crown claimed (young street trees, crowns under taller
    ones or with a weak NDVI): a tree from the register size, checked and refined with
    the laser echoes around the trunk. A tree without echoes above 2 m that the
    register gives as taller than 6 m is likely gone and left out."""
    from scipy.spatial import cKDTree

    from berlin_lab_pipeline import als as als_mod
    from berlin_lab_pipeline.tree_models import srgb_to_linear

    e0, n0, e1, n1 = tile["bbox"]
    m5 = pts["cls"] == als_mod.CLASS_ABOVE
    veg = np.column_stack([pts["x"][m5], pts["y"][m5], pts["z"][m5]]).astype(np.float64)
    kd = cKDTree(veg[:, :2]) if len(veg) else None
    rows, points, cols = [], {}, []
    for f in wfs:
        p = f.get("properties") or {}
        gid = str(p.get("gisid") or f.get("id"))
        if gid in used or f.get("geometry", {}).get("type") != "Point":
            continue
        e, n = f["geometry"]["coordinates"][:2]
        if not (e0 <= e < e1 and n0 <= n < n1):
            continue
        xy = np.array([[e - centre[0], n - centre[1]]])
        c, r, inside = grid.index(xy)
        if not inside[0] or bmask[r[0], c[0]]:
            continue
        g = float(ground[r[0], c[0]])
        reg_h = float(p.get("baumhoehe") or 0)
        radius = max(float(p.get("kronedurch") or 0.3 * max(reg_h, 4.0)) / 2, 0.8)
        tp = np.zeros((0, 3))
        if kd is not None:
            idx = kd.query_ball_point(xy[0], radius + 0.5)
            tp = veg[idx]
            tp = tp[tp[:, 2] > g + 0.8]
        tall = int((tp[:, 2] > g + 2.0).sum())
        if tall < 10 and reg_h > 6:
            continue
        height = max(reg_h, float(np.percentile(tp[:, 2], 99.5)) - g if tall >= 10 else 0)
        height = plausible_height({"height": height, "ground": g, "from_register": True},
                                  tp, reg_h)
        if height is None:
            continue
        tp = tp[tp[:, 2] <= g + height + 1.0]
        base = max(1.8, 0.35 * height)
        if len(tp) >= 40:
            base = als_mod.trunk_and_base(tp, g, xy[0], height, radius)["crown_base"]
        # sunlit colour in the crown disc
        cc, rr = np.meshgrid(np.arange(-3, 4), np.arange(-3, 4))
        k = max(1, int(radius / grid.res / 3))
        ci, ri = np.clip(c[0] + cc * k, 0, grid.w - 1), np.clip(r[0] + rr * k, 0, grid.h - 1)
        px = rgb[ri, ci].reshape(-1, 3).astype(np.float64) / 255.0
        lum = px.mean(axis=1)
        cols.append(srgb_to_linear(px[lum >= np.percentile(lum, 60)].mean(axis=0)))
        row = {"id": gid, "x": round(float(e), 2), "y": round(float(n), 2),
               "ground": round(g, 3), "height": round(height, 2),
               "crown_radius": round(radius, 2), "sectors": [round(radius, 2)] * 8,
               "genus": p.get("gattung_deutsch"), "genus_bot": p.get("gattung"),
               "species": p.get("art_dtsch"), "conifer": p.get("art_gruppe") == "Nadelbäume",
               "from_register": True, "register_only": True,
               "crown_base": round(base, 2), "als_points": int(len(tp))}
        if len(tp):
            points[gid] = tp + np.array([centre[0], centre[1], 0.0])
        rows.append(row)
    return rows, points, cols


def detect(tile: dict, roofs: list[np.ndarray], las: list[Path], wfs: list[dict],
           res: float = RES_M, peak_window: float = 4.0, min_height: float = 4.0,
           min_area: float = 6.0) -> tuple[list[dict], dict]:
    """Trees with their trunk inside the tile: rows in UTM plus laser points per tree."""
    from scipy import ndimage

    from berlin_lab_pipeline import als as als_mod
    from berlin_lab_pipeline.hybrid import (
        WMS_LAYERS,
        Grid,
        fetch_ortho,
        raster_polygons,
        segment_crowns,
    )

    t0 = time.time()
    e0, n0, e1, n1 = tile["bbox"]
    centre = np.array([(e0 + e1) / 2, (n0 + n1) / 2, 0.0])
    hx, hy = (e1 - e0) / 2 + MARGIN_M, (n1 - n0) / 2 + MARGIN_M
    grid = Grid(-hx, -hy, hx, hy, res)
    bbox_utm = (centre[0] - hx, centre[1] - hy, centre[0] + hx, centre[1] + hy)
    pts = als_mod.load_points(las, centre, (-hx, -hy, hx, hy))
    cir = fetch_ortho(WMS_LAYERS["cir"], bbox_utm, grid.w, grid.h).astype(np.float32)
    rgb = fetch_ortho(WMS_LAYERS["rgb"], bbox_utm, grid.w, grid.h)
    nir, red = cir[..., 0], cir[..., 1]
    ndvi = (nir - red) / np.maximum(nir + red, 1e-3)

    ground = als_mod.ground_model(pts, grid)
    dsm = als_mod.surface_model(pts, grid)
    # leaf-off: not every cell of a crown has an echo, take the highest of 3 x 3 cells
    dsm = ndimage.maximum_filter(np.nan_to_num(dsm, nan=-1e4), size=3)
    chm = np.where(dsm > -1e3, dsm - ground, 0.0)
    bmask = raster_polygons(grid, [r - centre[:2] for r in roofs])

    canopy = (ndvi > NDVI_TREE) & (chm > CANOPY_MIN_M) & ~bmask
    canopy = ndimage.binary_opening(canopy, iterations=1)
    canopy = ndimage.binary_closing(canopy, iterations=2)
    lab, n = ndimage.label(canopy)
    sizes = ndimage.sum(canopy, lab, range(1, n + 1)) * res ** 2
    canopy = np.isin(lab, np.nonzero(sizes >= min_area)[0] + 1)

    rows, crowns = segment_crowns(grid, chm, ground, canopy, wfs, centre, peak_window,
                                  min_height, pts, 0.0, bmask, keep_points=True)
    boxes = ndimage.find_objects(crowns)
    reg_heights = {str((f.get("properties") or {}).get("gisid")):
                   (f.get("properties") or {}).get("baumhoehe") or 0 for f in wfs}
    keep, points, cols = [], {}, []
    for r in rows:
        x, y = r["x"] + centre[0], r["y"] + centre[1]
        if not (e0 <= x < e1 and n0 <= y < n1):
            continue
        if not r["from_register"] and r["crown_radius"] < 1.5 and \
                r["height"] > 8 * r["crown_radius"]:
            continue  # masts and lamp posts with a green halo in the orthophoto
        tp = r.pop("_points", None)
        h = plausible_height(r, tp, float(reg_heights.get(str(r["id"]), 0)))
        if h is None:
            continue
        r["height"] = round(h, 2)
        r["crown_base"] = min(r.get("crown_base", 0.3 * h), round(0.65 * h, 2))
        if tp is not None:
            tp = tp[tp[:, 2] <= r["ground"] + h + 1.0]
        box = boxes[r["label"] - 1]
        cols.append(crown_colour(rgb, crowns, r["label"], box))
        r["id"] = str(r["id"])
        r["x"], r["y"] = round(x, 2), round(y, 2)
        r.pop("label")
        if tp is not None:
            points[r["id"]] = (tp + np.array([centre[0], centre[1], 0.0])).astype(np.float64)
        keep.append(r)
    extra_rows, extra_pts, extra_cols = register_extras(
        wfs, {str(r["id"]) for r in rows}, tile, centre, grid, pts, ground, bmask, rgb)
    keep += extra_rows
    points.update(extra_pts)
    cols += extra_cols
    cols = plausible_colours(np.array(cols).reshape(-1, 3))
    for r, c in zip(keep, cols, strict=True):
        r["colour"] = [round(float(v), 4) for v in c]
    stats = {"seconds": round(time.time() - t0, 1), "points": int(len(pts["x"])),
             "canopy_m2": round(float(canopy.sum()) * res ** 2), "trees": len(keep),
             "from_register": sum(r["from_register"] for r in keep),
             "register_only": len(extra_rows),
             "with_laser": sum(r["id"] in points for r in keep)}
    return keep, {"points": points, "stats": stats}


# ---------------------------------------------------------------- far level


def crown_body(t: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Closed crown body plus three-sided trunk (UTM); vertices, faces, linear colours."""
    h, g = float(t["height"]), float(t["ground"])
    base = float(t.get("crown_base") or max(2.0, 0.3 * h))
    base = min(base, 0.8 * h)
    sectors = np.clip(np.array(t.get("sectors") or [t["crown_radius"]] * 8, float), 0.8, None)
    ang = -np.pi + (np.arange(8) + 0.5) * np.pi / 4
    if t.get("conifer"):
        levels, scale = (0.0, 0.25, 0.55, 0.85), (1.0, 0.8, 0.5, 0.2)
    else:
        levels, scale = (0.0, 0.2, 0.6, 0.9), (0.6, 0.94, 1.0, 0.68)  # round, not a cone
    vs = []
    for lv, sc in zip(levels, scale, strict=True):
        z = g + base + (h - base) * lv
        vs.append(np.column_stack([t["x"] + np.cos(ang) * sectors * sc,
                                   t["y"] + np.sin(ang) * sectors * sc, np.full(8, z)]))
    vs.append([[t["x"], t["y"], g + h]])  # top
    vs.append([[t["x"], t["y"], g + base - 0.15 * (h - base)]])  # bottom
    v = np.vstack(vs)
    top, bot = 32, 33
    f = []
    for ring in range(3):
        for k in range(8):
            a, b = ring * 8 + k, ring * 8 + (k + 1) % 8
            f += [[a, b, b + 8], [a, b + 8, a + 8]]
    for k in range(8):
        f.append([24 + k, 24 + (k + 1) % 8, top])
        f.append([(k + 1) % 8, k, bot])
    trunk_r = float(np.clip(0.012 * h + 0.08, 0.12, 0.5))
    ta = np.array([0, 2 * np.pi / 3, 4 * np.pi / 3])
    tv = np.vstack([np.column_stack([t["x"] + np.cos(ta) * trunk_r, t["y"] + np.sin(ta) * trunk_r,
                                     np.full(3, z0)]) for z0 in (g - 0.3, g + base + 0.5)])
    tf = [[34 + i, 34 + (i + 1) % 3, 37 + (i + 1) % 3] for i in range(3)] + \
        [[34 + i, 37 + (i + 1) % 3, 37 + i] for i in range(3)]
    col = np.vstack([np.tile(t["colour"], (34, 1)), np.tile(TRUNK_RGB, (6, 1))])
    return np.vstack([v, tv]), np.array(f + tf), col


# ---------------------------------------------------------------- near level


def grow_tree(args: tuple) -> dict:
    """Branch skeleton of one tree (worker): nodes and radii relative to the trunk foot."""
    from berlin_lab_pipeline.tree_models import grow, laser_attractors, pipe_radii

    t, pts = args
    rng = np.random.default_rng(zlib.crc32(t["id"].encode()))
    h = float(t["height"])
    base = min(float(t.get("crown_base") or max(2.0, 0.3 * h)), 0.8 * h)
    sectors = np.clip(np.array(t.get("sectors") or [t["crown_radius"]] * 8, float), 1.0, None)
    foot = np.array([t["x"], t["y"], t["ground"] - 0.3])
    laser = laser_attractors(rng, pts - foot, base, voxel=0.7, max_n=500) \
        if pts is not None and len(pts) else None
    nodes, parents = grow(rng, h, base, sectors, bool(t.get("conifer")), laser,
                          step_scale=2.0, max_attr=500)
    if (nodes[:, 2] > base).sum() < 12:  # echoes too sparse or off: grow into the envelope
        nodes, parents = grow(rng, h, base, sectors, bool(t.get("conifer")), None,
                              step_scale=2.0, max_attr=500)
    trunk_r = float(np.clip(0.012 * h + 0.08, 0.12, 0.5))
    return {"nodes": nodes, "parents": parents, "radii": pipe_radii(parents, trunk_r, 0.03),
            "base": base, "attractors": 0 if laser is None else int(len(laser))}


def near_meshes(trees: list[dict], skel: list[dict], min_r: float, cards: int,
                cover: float = 1.0, shell: float = 0.0):
    """Bark (one mesh) and leaves (one mesh, colour per vertex) of all trees, UTM."""
    from berlin_lab_pipeline.tree_models import leaf_cards, tubes

    bv, bf, bn, lv, lf, luv, ln, lc = [], [], [], [], [], [], [], []
    bo = lo = 0
    for t, s in zip(trees, skel, strict=True):
        rng = np.random.default_rng(zlib.crc32(t["id"].encode()) + 1)
        foot = np.array([t["x"], t["y"], t["ground"] - 0.3])
        # the trunk always shows, also on young trees with thin pipe-model radii
        radii = np.where(s["nodes"][:, 2] < s["base"], np.maximum(s["radii"], min_r * 1.05),
                         s["radii"])
        v, f, n = tubes(s["nodes"], s["parents"], radii, min_r=min_r)
        bv.append(v + foot)
        bf.append(f + bo)
        bn.append(n)
        bo += len(v)
        h = float(t["height"])
        centre = np.array([0, 0, s["base"] + (h - s["base"]) * 0.45])
        sectors = np.array(t.get("sectors") or [t["crown_radius"]] * 8, float)
        r = float(np.mean(sectors))
        n_cards = int(np.clip(cards * (r / 4.0) ** 2, cards / 3, cards * 2))
        extent = (r, (h - s["base"]) / 2)
        n_shell = int(n_cards * shell)
        v, f, uv, n = leaf_cards(rng, s["nodes"], s["radii"], h, centre, extent, max_r=0.08,
                                 extra=0.0, inner_from=0.5, cards=n_cards - n_shell, cover=cover)
        if n_shell:
            on = shell_points(rng, t, n_shell) - foot
            v2, f2, uv2, n2 = leaf_cards(rng, on, np.zeros(len(on)), h, centre, extent,
                                         extra=0.0, inner_from=0.6, cover=cover)
            v, f, uv, n = (np.vstack([v, v2]), np.vstack([f, f2 + len(v)]), np.vstack([uv, uv2]),
                           np.vstack([n, n2]))
        lv.append(v + foot)
        lf.append(f + lo)
        luv.append(uv)
        ln.append(n)
        # the atlas is drawn bright: colour factor = crown colour / atlas mean, at most 1
        lc.append(np.tile(t["_tint"], (len(v), 1)))
        lo += len(v)
    return [np.vstack(a) if a else np.zeros((0, 3)) for a in (bv, bf, bn)], \
        [np.vstack(a) if a else np.zeros((0, k)) for a, k in
         ((lv, 3), (lf, 3), (luv, 2), (ln, 3), (lc, 3))]


NEAR_COVER = 1.25
NEAR_SHELL = 0.5  # share of the leaf cards that cover the crown body instead of a twig
CORE_SCALE = 0.74
CORE_SHADE = 0.62


def shell_points(rng, t: dict, n: int) -> np.ndarray:
    """Points just outside the inner body (``crown_cores``), spread evenly over its surface."""
    v, f, _ = crown_body(t)
    v, f = v[:34], f[(f < 34).all(axis=1)]
    mid = np.array([t["x"], t["y"], (v[:, 2].min() + v[:, 2].max()) / 2])
    a, b, c = (v[f[:, k]] for k in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    # stratified along the summed area: no bald patches with few cards
    pick = np.searchsorted(np.cumsum(area) / area.sum(), (np.arange(n) + rng.random(n)) / n)
    pick = np.minimum(pick, len(f) - 1)
    u, w = rng.random((2, n, 1))
    flip = u + w > 1
    u, w = np.where(flip, 1 - u, u), np.where(flip, 1 - w, w)
    p = a[pick] + (b[pick] - a[pick]) * u + (c[pick] - a[pick]) * w
    return mid + (p - mid) * rng.uniform(CORE_SCALE + 0.04, 0.95, (n, 1))


def crown_cores(trees: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Dark closed bodies inside the near crowns: leaf cards alone let the ground show
    through, a real summer crown does not. Vertices, faces, linear colours."""
    vs, fs, cs = [], [], []
    for i, t in enumerate(trees):
        v, f, c = crown_body(t)
        v, f = v[:34], f[(f < 34).all(axis=1)]
        mid = np.array([t["x"], t["y"], (v[:, 2].min() + v[:, 2].max()) / 2])
        vs.append(mid + (v - mid) * CORE_SCALE)
        fs.append(f + i * 34)
        cs.append(c[:34] * CORE_SHADE)
    return np.vstack(vs), np.vstack(fs), np.vstack(cs)


def leaf_tint(colour: np.ndarray, atlas_mean: np.ndarray) -> np.ndarray:
    from berlin_lab_pipeline.tree_models import srgb_to_linear

    tint = np.asarray(colour) / np.maximum(srgb_to_linear(atlas_mean), 1e-3)
    if tint.max() > 1:
        tint = tint / tint.max()
    return np.clip(tint, 0.05, 1.0)


# ---------------------------------------------------------------- tiles


def _colour_attr(rgb: np.ndarray) -> np.ndarray:
    a = np.clip(np.round(np.asarray(rgb) * 255), 0, 255).astype(np.uint8)
    return np.column_stack([a, np.full(len(a), 255, np.uint8)])


def write_far(trees: list[dict], out: Path, chain, meshopt: bool) -> dict:
    import trimesh
    from trimesh.visual import ColorVisuals

    from berlin_lab_pipeline.convert_obj import write_tile

    vs, fs, cs = [], [], []
    off = 0
    for t in trees:
        v, f, c = crown_body(t)
        vs.append(v)
        fs.append(f + off)
        cs.append(c)
        off += len(v)
    mesh = trimesh.Trimesh(np.vstack(vs), np.vstack(fs), process=False)
    _ = mesh.vertex_normals  # smooth normals per body (bodies share no vertices)
    mesh.visual = ColorVisuals(mesh, vertex_colors=_colour_attr(np.vstack(cs)))
    scene = trimesh.Scene()
    scene.add_geometry(mesh, geom_name="crowns")
    return write_tile(scene, out, chain, meshopt=meshopt, generator="tree_lod far",
                      normals=True)


def write_near(trees: list[dict], skel: list[dict], out: Path, chain, atlas, meshopt: bool,
               budget: int) -> tuple[dict, dict]:
    """Near level, stepping down the detail until the content fits ``budget`` bytes."""
    import trimesh
    from trimesh.visual import ColorVisuals, TextureVisuals
    from trimesh.visual.material import PBRMaterial

    from berlin_lab_pipeline.convert_obj import write_tile
    from berlin_lab_pipeline.tree_models import BARK

    cv, cf, cc = crown_cores(trees)
    core = trimesh.Trimesh(cv, cf, process=False)
    _ = core.vertex_normals  # smooth normals per body
    core.visual = ColorVisuals(core, vertex_colors=_colour_attr(cc))
    tile = level = None
    for min_r, cards in NEAR_LEVELS:
        (bv, bf, bn), (lv, lf, luv, ln, lc) = near_meshes(trees, skel, min_r, cards, NEAR_COVER,
                                                           NEAR_SHELL)
        scene = trimesh.Scene()
        bark = trimesh.Trimesh(bv, bf, vertex_normals=bn, process=False)
        bark.visual = TextureVisuals(
            uv=np.zeros((len(bv), 2)),
            material=PBRMaterial(name="bark", baseColorFactor=[int(c * 255) for c in BARK]
                                 + [255], metallicFactor=0.0, roughnessFactor=0.95))
        scene.add_geometry(bark, geom_name="bark")
        mat = PBRMaterial(name="leaves", baseColorTexture=atlas, alphaMode="MASK",
                          alphaCutoff=0.45, doubleSided=True, metallicFactor=0.0,
                          roughnessFactor=0.85)
        leaves = trimesh.Trimesh(lv, lf, vertex_normals=ln, process=False,
                                 visual=TextureVisuals(uv=luv, material=mat))
        leaves.visual.vertex_attributes["color"] = _colour_attr(lc)
        scene.add_geometry(leaves, geom_name="leaves")
        # write_tile moves the vertices into the tile's frame, so every attempt needs its own copy.
        scene.add_geometry(core.copy(), geom_name="cores")
        tile = write_tile(scene, out, chain, meshopt=meshopt, generator="tree_lod near",
                          normals=True)
        level = {"min_branch_radius_m": min_r, "leaf_cards_per_tree": cards,
                 "bark_triangles": int(len(bf)), "leaf_triangles": int(len(lf))}
        if tile["output"]["content_bytes"] <= budget:
            break
    return tile, level


def _matrix(t: list[float]) -> np.ndarray:
    return np.array(t, dtype=np.float64).reshape(4, 4, order="F")


def compose(nodes: list[dict], out: Path, near_m: float, bbox, z_range) -> dict:
    """Root tileset: per tile far level (REPLACE) with the near level as child."""
    from pyproj import Transformer

    children = []
    for nd in nodes:
        far = json.loads((out / nd["far"] / "tileset.json").read_text())["root"]
        near = json.loads((out / nd["near"] / "tileset.json").read_text())["root"]
        rel = np.linalg.inv(_matrix(far["transform"])) @ _matrix(near["transform"])
        children.append({
            "transform": far["transform"],
            "boundingVolume": far["boundingVolume"],
            "geometricError": round(near_error(near_m), 3),
            "refine": "REPLACE",
            "content": {"uri": f"{nd['far']}/content.glb"},
            "children": [{
                "transform": [float(x) for x in rel.flatten(order="F")],
                "boundingVolume": near["boundingVolume"],
                "geometricError": 0.0,
                "content": {"uri": f"{nd['near']}/content.glb"},
            }],
        })
    tr = Transformer.from_crs("EPSG:25833", "EPSG:4326", always_xy=True)
    e0, n0, e1, n1 = bbox
    lon, lat = tr.transform([e0 - 50, e1 + 50, e0 - 50, e1 + 50], [n0 - 50, n0 - 50, n1 + 50,
                                                                   n1 + 50])
    region = [math.radians(min(lon)), math.radians(min(lat)), math.radians(max(lon)),
              math.radians(max(lat)), float(z_range[0]), float(z_range[1])]
    ts = {
        "asset": {"version": "1.1", "generator": "berlin-lab-pipeline tree_lod"},
        "geometricError": 2000.0,
        "root": {"boundingVolume": {"region": region}, "geometricError": 2000.0,
                 "refine": "ADD", "children": children},
    }
    (out / "tileset.json").write_text(json.dumps(ts, indent=1) + "\n")
    return ts


# ---------------------------------------------------------------- main


def run(args: argparse.Namespace) -> dict:
    from PIL import Image

    from berlin_lab_pipeline import als as als_mod
    from berlin_lab_pipeline.georef import build_chain
    from berlin_lab_pipeline.tree_models import leaf_atlas
    from berlin_lab_pipeline.trees import fetch_wfs

    t0 = time.time()
    bbox = tuple(args.bbox)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    tiles = tile_grid(bbox, args.tile_size)
    if args.only:
        tiles = [t for t in tiles if t["id"] in set(args.only)]
    las = als_mod.fetch(km_tiles(bbox), args.data_dir) if args.data_dir else list(args.las)
    roofs = roof_rings(list(args.lod2), bbox)
    m = MARGIN_M + 5
    wfs = json.loads(args.wfs.read_text()) if args.wfs else \
        fetch_wfs((bbox[0] - m, bbox[1] - m, bbox[2] + m, bbox[3] + m))
    print(f"{len(tiles)} tiles, {len(las)} laser tiles, {len(roofs)} roofs, {len(wfs)} "
          f"register trees, {time.time() - t0:.0f}s", flush=True)
    chain = build_chain(allow_ballpark=args.allow_ballpark)
    atlas_full, atlas_mean = leaf_atlas()
    atlas = atlas_full.resize((args.atlas, args.atlas), Image.LANCZOS)

    nodes, all_trees, per_tile = [], [], []
    zmin, zmax = 1e9, -1e9
    with Pool(args.workers) as pool:
        for tile in tiles:
            ts = time.time()
            trees, extra = detect(tile, roofs, las, wfs)
            st = extra["stats"]
            if not trees:
                per_tile.append({"id": tile["id"], **st})
                continue
            for t in trees:
                t["_tint"] = leaf_tint(t["colour"], atlas_mean)
                zmin = min(zmin, t["ground"] - 1)
                zmax = max(zmax, t["ground"] + t["height"] + 1)
            far_dir, near_dir = f"tiles/{tile['id']}/far", f"tiles/{tile['id']}/near"
            far = write_far(trees, out / far_dir, chain, args.meshopt)
            tg = time.time()
            skel = pool.map(grow_tree, [(t, extra["points"].get(t["id"])) for t in trees],
                            chunksize=8)
            grow_s = time.time() - tg
            near, level = write_near(trees, skel, out / near_dir, chain, atlas, args.meshopt,
                                     args.near_budget)
            for t, s in zip(trees, skel, strict=True):
                t["laser_attractors"] = s["attractors"]
                t["tile"] = tile["id"]
                t.pop("_tint")
            all_trees += trees
            nodes.append({"id": tile["id"], "far": far_dir, "near": near_dir})
            per_tile.append({"id": tile["id"], **st, "grow_seconds": round(grow_s, 1),
                             "far_bytes": far["output"]["content_bytes"],
                             "far_triangles": far["output"]["triangles"],
                             "near_bytes": near["output"]["content_bytes"],
                             "near_triangles": near["output"]["triangles"], "near_level": level,
                             "seconds": round(time.time() - ts, 1)})
            print(json.dumps(per_tile[-1]), flush=True)
    # z range as ellipsoidal heights (DHHN2016 + GCG2016 geoid, about 39 m in Berlin)
    compose(nodes, out, args.near_m, bbox, (zmin + 30, zmax + 50))
    (out / "trees.json").write_text(json.dumps(
        {"schema": "berlin-lab/trees-lod@1", "crs": "EPSG:25833+7837", "bbox": list(bbox),
         "trees": all_trees}, ensure_ascii=False) + "\n")
    far_total = sum(p.get("far_bytes", 0) for p in per_tile)
    manifest = {
        "schema": "berlin-lab/build-manifest@1",
        "id": str(uuid.uuid4()),
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "task": "B-065",
        "tool": "bl-tree-lod",
        "input": {"bbox": list(bbox), "lod2": [str(p) for p in args.lod2],
                  "las": [str(p) for p in las],
                  "ortho": "TrueDOP 2025 Sommer (CIR, RGB) via WMS, dl-de/zero-2-0",
                  "register": "https://gdi.berlin.de/services/wfs/baumbestand"},
        "parameters": {"tile_m": args.tile_size, "margin_m": MARGIN_M, "res_m": RES_M,
                       "ndvi": NDVI_TREE, "canopy_min_m": CANOPY_MIN_M, "near_m": args.near_m,
                       "near_geometric_error": round(near_error(args.near_m), 3),
                       "near_budget_bytes": args.near_budget, "near_levels": NEAR_LEVELS,
                       "atlas_px": args.atlas, "meshopt": args.meshopt},
        "result": {"tiles": len(nodes), "trees": len(all_trees),
                   "from_register": sum(t["from_register"] for t in all_trees),
                   "far_bytes_total": far_total,
                   "near_bytes_max": max((p.get("near_bytes", 0) for p in per_tile), default=0),
                   "seconds": round(time.time() - t0, 1)},
        "tiles": per_tile,
        "ai_modified": False,
        "note": "Modelled trees: position (register or crown), height, crown outline and "
                "crown base measured (laser scan 2025 leaf-off, orthophoto 2025); branches "
                "of the near level follow the laser echoes, twigs and leaves are generated.",
    }
    (out / "build-manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bbox", type=float, nargs=4, required=True,
                   metavar=("E0", "N0", "E1", "N1"), help="area in EPSG:25833")
    p.add_argument("--lod2", type=Path, nargs="+", required=True, help="LoD2 CityGML files")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--data-dir", type=Path, help="fetch missing laser tiles into raw/als/")
    src.add_argument("--las", type=Path, nargs="+", help="laser tiles already on disk")
    p.add_argument("--wfs", type=Path, help="register trees as GeoJSON features (else WFS)")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--tile-size", type=float, default=TILE_M)
    p.add_argument("--only", nargs="*", help="tile ids to build (default: all)")
    p.add_argument("--near-m", type=float, default=NEAR_M)
    p.add_argument("--near-budget", type=int, default=2_000_000, help="bytes per near tile")
    p.add_argument("--atlas", type=int, default=512, help="leaf atlas edge in pixels")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--meshopt", action="store_true")
    p.add_argument("--allow-ballpark", action="store_true")
    m = run(p.parse_args(argv))
    print(json.dumps(m["result"]))


if __name__ == "__main__":
    main()
