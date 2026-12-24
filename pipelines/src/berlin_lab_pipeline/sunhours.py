"""Sun hours map: hours of direct sun per day, for one day in every month (B-044, D-014).

For every cell of a regular grid (EPSG:25833, default 1 m) the top surface is
found (LoD2 roof where a building is, otherwise the ground), and rays towards
the sun are traced every few minutes of a day against LoD2 and the tree crowns.
Buildings block fully. A crown lets part of the light through: little with
leaves, more in winter for deciduous trees. Days are the 21st of each month.

Output, for the viewer's sun hours overlay:
  sunhours.png   RGBA, 3 blocks of rows on top of each other; block k holds the
                 months 4k+1 .. 4k+4 in R, G, B, A. Value = hours * 15 (4 min steps).
  sunhours.json  grid origin, cell size, an affine ECEF -> map fit for the shader,
                 the days, statistics and the manifest (inputs, parameters, versions).

Ground height comes from the LoD2 ground surfaces and the tree register's ground
heights (Berlin's centre is flat, about 33 to 40 m), so no laser scan is needed.

Usage:
  bl-sunhours --lod2 LoD2_33_39*_58*.xml --trees trees.json \\
      --bbox 390858.4 5819629.6 392778.4 5820397.6 --out ~/berlin-lab-data/tiles/mitte-sunhours
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

YEAR = 2026
MAX_HOURS = 17.0  # Berlin, June: about 16.8 h between sunrise and sunset
SCALE = 15.0  # byte = hours * SCALE


def leaf_transmission(month: int, conifer: bool) -> float:
    """Share of direct light that passes a crown (rough values for urban street trees)."""
    if conifer:
        return 0.15
    if month in (12, 1, 2, 3):
        return 0.7  # bare branches
    if month in (4, 11):
        return 0.45  # budding or falling leaves
    return 0.2


def crown_mesh(trees: list[dict], segments: int = 10, rings: int = 6):
    """One closed, slightly squashed ellipsoid per tree; also returns the tree index per face."""
    verts, faces, owner = [], [], []
    off = 0
    th = np.linspace(0, np.pi, rings + 1)
    ph = np.linspace(0, 2 * np.pi, segments, endpoint=False)
    for i, t in enumerate(trees):
        base = t["ground"] + t.get("crown_base", t["height"] * 0.35)
        top = t["ground"] + t["height"]
        if top - base < 0.5 or t["crown_radius"] <= 0:
            continue
        cz, rz, r = (top + base) / 2, (top - base) / 2, t["crown_radius"]
        st, ct = np.sin(th)[:, None], np.cos(th)[:, None]
        x = t["x"] + r * st * np.cos(ph)[None]
        y = t["y"] + r * st * np.sin(ph)[None]
        z = cz + rz * ct * np.ones_like(ph)[None]
        v = np.column_stack([x.ravel(), y.ravel(), z.ravel()])
        f = []
        for a in range(rings):
            for b in range(segments):
                p0 = a * segments + b
                p1 = a * segments + (b + 1) % segments
                p2, p3 = p0 + segments, p1 + segments
                f += [[p0, p2, p1], [p1, p2, p3]]
        f = np.asarray(f) + off
        verts.append(v)
        faces.append(f)
        owner.append(np.full(len(f), i))
        off += len(v)
    if not verts:
        return np.zeros((0, 3)), np.zeros((0, 3), int), np.zeros(0, int)
    return np.vstack(verts), np.vstack(faces), np.concatenate(owner)


def load_buildings(gmls: list[Path], bbox, margin: float) -> list:
    from berlin_lab_pipeline.convert_citygml import in_bbox, parse_citygml

    return [b for g in gmls for b in parse_citygml(g) if in_bbox(b, bbox, margin)]


def lod2_mesh(all_buildings: list, bbox, margin: float):
    from berlin_lab_pipeline.convert_citygml import build_meshes, in_bbox

    buildings = [b for b in all_buildings if in_bbox(b, bbox, margin)]
    if not buildings:
        return np.zeros((0, 3)), np.zeros((0, 3), int), np.zeros((0, 3)), 0
    meshes = build_meshes(buildings, closure=True)
    vs, fs, off = [], [], 0
    for v, f, _ in meshes.values():
        vs.append(v)
        fs.append(f + off)
        off += len(v)
    ground = meshes.get("GroundSurface")
    ground_pts = ground[0] if ground else np.zeros((0, 3))
    return np.vstack(vs), np.vstack(fs), ground_pts, len(buildings)


def ground_model(points: np.ndarray, gx: np.ndarray, gy: np.ndarray) -> np.ndarray:
    """Ground height on the grid from scattered points: linear inside, nearest outside."""
    from scipy.interpolate import griddata

    # Thin the points to a 5 m grid (median), so dense ground polygons do not dominate.
    key = np.round(points[:, :2] / 5).astype(np.int64)
    order = np.lexsort((key[:, 1], key[:, 0]))
    key, pts = key[order], points[order]
    cut = np.flatnonzero(np.any(np.diff(key, axis=0) != 0, axis=1)) + 1
    groups = np.split(pts, cut)
    p = np.array([[*g[:, :2].mean(axis=0), np.median(g[:, 2])] for g in groups])
    if len(p) < 4:  # too few for a triangulation
        return np.full(gx.shape, float(np.median(p[:, 2])))
    lin = griddata(p[:, :2], p[:, 2], (gx, gy), method="linear")
    near = griddata(p[:, :2], p[:, 2], (gx, gy), method="nearest")
    return np.where(np.isnan(lin), near, lin)


def sun_directions(day: datetime, step_min: float, lat: float, lon: float):
    """Unit vectors (E, N, U) towards the sun for the daylight steps of a day, step in hours."""
    import pandas as pd
    import pvlib

    times = pd.date_range(
        day, day + pd.Timedelta(days=1), freq=f"{step_min}min", tz="UTC", inclusive="left"
    )
    pos = pvlib.solarposition.get_solarposition(times, lat, lon)
    el = np.radians(pos["apparent_elevation"].to_numpy())
    az = np.radians(pos["azimuth"].to_numpy())
    keep = el > np.radians(0.5)
    el, az = el[keep], az[keep]
    d = np.column_stack([np.cos(el) * np.sin(az), np.cos(el) * np.cos(az), np.sin(el)])
    return d, step_min / 60.0


def ecef_affine(
    chain, e0: float, n0: float, width: float, height: float, h0: float
) -> list[list[float]]:
    """Least-squares affine map ECEF -> (E - e0, N - n0, H) over the grid, rows of a 3x4 matrix."""
    es, ns = np.meshgrid(np.linspace(0, width, 9), np.linspace(0, height, 9))
    hs = np.full(es.shape, h0)
    pts = []
    for dh in (0.0, 60.0):
        x, y, z = chain.to_ecef.transform((es + e0).ravel(), (ns + n0).ravel(), (hs + dh).ravel())
        pts.append(
            (
                np.column_stack([x, y, z]),
                np.column_stack([es.ravel(), ns.ravel(), (hs + dh).ravel()]),
            )
        )
    ecef = np.vstack([p[0] for p in pts])
    mapc = np.vstack([p[1] for p in pts])
    c = ecef.mean(axis=0)
    a = np.column_stack([ecef - c, np.ones(len(ecef))])
    sol, *_ = np.linalg.lstsq(a, mapc, rcond=None)
    resid = np.abs(a @ sol - mapc).max()
    lin = sol[:3].T  # 3x3
    t = sol[3] - lin @ c
    return [[*map(float, lin[i]), float(t[i])] for i in range(3)], float(resid)


def trace(bbox, buildings: list, all_trees: list[dict], args, chain, log=print) -> dict:
    """Hours of sun per month on one grid: ``hours`` (12, h, w), row 0 = south."""
    import trimesh

    t0 = time.time()
    e0, n0, e1, n1 = bbox
    cell = args.cell
    w = int(round((e1 - e0) / cell))
    h = int(round((n1 - n0) / cell))
    xs = e0 + (np.arange(w) + 0.5) * cell
    ys = n0 + (np.arange(h) + 0.5) * cell
    gx, gy = np.meshgrid(xs, ys)  # row 0 = south

    bv, bf, ground_pts, n_buildings = lod2_mesh(buildings, bbox, args.margin)
    trees = [
        t
        for t in all_trees
        if e0 - args.margin <= t["x"] <= e1 + args.margin
        and n0 - args.margin <= t["y"] <= n1 + args.margin
    ]
    tv, tf, owner = crown_mesh(trees)
    conifer = np.array([bool(t.get("conifer")) for t in trees])
    tree_ground = np.array([[t["x"], t["y"], t["ground"]] for t in trees]).reshape(-1, 3)
    log(
        f"{n_buildings} buildings, {len(bf)} triangles; {len(trees)} trees, {len(tf)} crown tris",
        flush=True,
    )

    # Work in a local frame around the grid origin, so float32 inside Embree keeps cm precision.
    origin = np.array([e0, n0, 0.0])
    b_mesh = trimesh.Trimesh(bv - origin, bf, process=False)
    t_mesh = trimesh.Trimesh(tv - origin, tf, process=False)
    b_rt, t_rt = b_mesh.ray, t_mesh.ray

    ground = ground_model(np.vstack([ground_pts, tree_ground]), gx, gy)
    # Top surface: highest LoD2 hit straight down, else ground.
    start = np.column_stack([gx.ravel() - e0, gy.ravel() - n0, np.full(gx.size, 400.0)])
    down = np.tile([0.0, 0.0, -1.0], (gx.size, 1))
    loc, idx_ray = np.zeros((0, 3)), np.zeros(0, int)
    if len(bf):
        loc, idx_ray, _ = b_rt.intersects_location(start, down, multiple_hits=False)
    top = ground.ravel().copy()
    roof = np.zeros(gx.size, bool)
    top[idx_ray] = np.maximum(top[idx_ray], loc[:, 2])
    roof[idx_ray] = loc[:, 2] > ground.ravel()[idx_ray] + 1.0
    log(f"surface: {roof.mean() * 100:.0f} % roof, {time.time() - t0:.0f}s", flush=True)

    centre = ((e0 + e1) / 2, (n0 + n1) / 2)
    lon, lat, _ = chain.to_geo3d.transform(centre[0], centre[1], float(np.median(top)))
    if args.limit:  # speed test on a random sample of cells, no output
        pick = np.random.default_rng(0).choice(gx.size, args.limit, replace=False)
        gx, gy, top, roof = gx.ravel()[pick], gy.ravel()[pick], top[pick], roof[pick]
    # Small lift against self-hits; rays start above the surface they sample.
    origins = np.column_stack([gx.ravel() - e0, gy.ravel() - n0, top + args.lift])

    hours = np.zeros((12, gx.size), np.float32)
    n_rays = 0
    trans = np.array([[leaf_transmission(m, c) for c in conifer] for m in range(1, 13)], np.float32)
    days = []
    for m in range(1, 13):
        day = datetime(YEAR, m, 21, tzinfo=UTC)
        dirs, dt = sun_directions(day, args.step, lat, lon)
        # UTM grid north differs from true north by the meridian convergence; rotate into the grid.
        dirs = rotate_to_grid(dirs, chain, centre)
        days.append({"date": day.date().isoformat(), "steps": len(dirs)})
        for d in dirs:
            light = np.zeros(len(origins), np.float32)
            free = np.ones(len(origins), bool)
            if len(bf):
                free = ~b_rt.intersects_any(origins, np.broadcast_to(d, origins.shape))
            n_rays += len(origins)
            if free.any() and len(tf):
                o = origins[free]
                tri, ray = t_rt.intersects_id(o, np.broadcast_to(d, o.shape), multiple_hits=False)
                n_rays += len(o)
                part = np.ones(len(o), np.float32)
                part[ray] = trans[m - 1][owner[tri]]
                light[free] = part
            else:
                light[free] = 1.0
            hours[m - 1] += light * dt
        log(
            f"month {m}: {len(dirs)} steps, {hours[m - 1].mean():.2f} h, {time.time() - t0:.0f}s",
            flush=True,
        )

    return {"hours": hours if args.limit else hours.reshape(12, h, w), "roof": roof, "top": top,
            "rays": n_rays, "days": days, "buildings": n_buildings, "trees": len(trees),
            "seconds": round(time.time() - t0, 1)}


def compute(args) -> dict:
    import trimesh
    from PIL import Image

    from berlin_lab_pipeline.georef import build_chain

    e0, n0, e1, n1 = args.bbox
    cell = args.cell
    chain = build_chain(allow_ballpark=args.allow_ballpark)
    buildings = load_buildings(args.lod2, args.bbox, args.margin)
    r = trace(args.bbox, buildings, json.loads(args.trees.read_text())["trees"], args, chain)
    hours, roof, top, n_rays, days = (r[k] for k in ("hours", "roof", "top", "rays", "days"))

    if args.limit:
        return {
            "stats": {
                "cells": args.limit,
                "rays": n_rays,
                "seconds": r["seconds"],
                "mean_hours": [round(float(x), 2) for x in hours.mean(axis=1)],
            }
        }
    grid = hours
    h, w = grid.shape[1:]
    img = np.clip(np.round(grid * SCALE), 0, 255).astype(np.uint8)
    # 3 row blocks of 4 months (RGBA); flip so that image row 0 is north.
    blocks = [np.stack([img[4 * k + c][::-1] for c in range(4)], axis=-1) for k in range(3)]
    args.out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.vstack(blocks), "RGBA").save(args.out / "sunhours.png", optimize=True)
    affine, resid = ecef_affine(chain, e0, n0, e1 - e0, n1 - n0, float(np.median(top)))
    meta = {
        "schema": "berlin-lab/sunhours@1",
        "crs": "EPSG:25833+7837",
        "origin": [e0, n0],
        "cell": cell,
        "size": [w, h],
        "image": "sunhours.png",
        "layout": "3 row blocks (north up), block k = months 4k+1..4k+4 in RGBA",
        "scale": SCALE,
        "ecef_to_map": affine,
        "ecef_to_map_max_residual_m": resid,
        "days": days,
        "step_min": args.step,
        "lift_m": args.lift,
        "stats": {
            "mean_hours": [round(float(x), 2) for x in grid.reshape(12, -1).mean(axis=1)],
            "roof_share": float(roof.mean()),
            "rays": n_rays,
            "seconds": r["seconds"],
        },
        "manifest": {
            "created": datetime.now(UTC).isoformat(timespec="seconds"),
            "inputs": {str(p): _sha256(p) for p in [*args.lod2, args.trees]},
            "buildings": r["buildings"],
            "trees": r["trees"],
            "leaf_transmission": {
                "deciduous_summer": 0.2,
                "deciduous_spring_autumn": 0.45,
                "deciduous_winter": 0.7,
                "conifer": 0.15,
            },
            "ground": "LoD2 ground surfaces + tree register ground heights, 5 m median, linear",
            "tools": {"trimesh": trimesh.__version__, "pvlib": _version("pvlib")},
            "parameters": {
                "bbox": list(args.bbox),
                "cell": cell,
                "step": args.step,
                "margin": args.margin,
            },
        },
    }
    (args.out / "sunhours.json").write_text(json.dumps(meta, indent=1))
    return meta


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _version(name: str) -> str:
    from importlib.metadata import version

    return version(name)


def rotate_to_grid(dirs: np.ndarray, chain, centre) -> np.ndarray:
    """Turn (E, N, U) true-north vectors into UTM grid axes (meridian convergence)."""
    e, n = centre
    lon0, lat0, _ = chain.to_geo3d.transform(e, n, 0.0)
    lon1, lat1, _ = chain.to_geo3d.transform(e, n + 100.0, 0.0)
    # Bearing of grid north, measured from true north towards east.
    gamma = np.arctan2((lon1 - lon0) * np.cos(np.radians(lat0)), lat1 - lat0)
    c, s = np.cos(gamma), np.sin(gamma)
    # A vector with true bearing b has grid bearing b - gamma.
    x = dirs[:, 0] * c - dirs[:, 1] * s
    y = dirs[:, 0] * s + dirs[:, 1] * c
    return np.column_stack([x, y, dirs[:, 2]])


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--lod2", type=Path, nargs="+", required=True, help="LoD2 CityGML files")
    p.add_argument("--trees", type=Path, required=True, help="trees.json from bl-tree-lod")
    p.add_argument("--bbox", type=float, nargs=4, required=True, metavar=("E0", "N0", "E1", "N1"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cell", type=float, default=1.0, help="grid cell in metres")
    p.add_argument("--step", type=float, default=10.0, help="time step in minutes")
    p.add_argument(
        "--margin", type=float, default=150.0, help="occluders this far outside the grid"
    )
    p.add_argument("--lift", type=float, default=0.3, help="ray start above the surface in metres")
    p.add_argument("--limit", type=int, default=0, help="only the first N cells (speed test)")
    p.add_argument("--allow-ballpark", action="store_true")
    args = p.parse_args(argv)
    meta = compute(args)
    print(json.dumps(meta["stats"], indent=1))


if __name__ == "__main__":
    main()
