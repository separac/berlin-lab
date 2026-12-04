"""How well do LoD2 buildings and the photomesh overlap? (B-043, E-GEO, D-006)

Both datasets come in EPSG:25833 + DHHN2016 and go through the same chain to
the renderer, so their offset in the source CRS is their offset in the viewer.
Measured by ray casting from LoD2 surfaces into the photomesh (Embree via trimesh):

* Roofs: from points on LoD2 roofs straight down/up; dz = mesh minus LoD2.
  Roof superstructures and trees bias single values; the median is the measure.
* Ground: points 1.5 m outside each wall foot, ray down; mesh ground minus the
  height of the LoD2 wall foot. Berlin LoD2 sets the foot to a low terrain
  point of the footprint, so this shows how deep buildings reach below the
  visible ground, not a datum error. The vertical gate uses flat roofs.
* Walls: from 6 m outside along the wall normal inwards; d = how far the mesh
  facade lies outside (+) or inside (-) the LoD2 wall. A robust least-squares
  fit d = n . (dx, dy) + c separates a horizontal shift (dx, dy) from an
  even outward bias c (eaves, balconies, generalisation).

Usage:
  bl-align-lod2 Mesh_3912_58200_-002.obj LoD2_*.xml --out benchmarks/align-lod2-tum-3912_58200.json
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.convert_citygml import (
    Building,
    in_bbox,
    newell_normal,
    parse_citygml,
    triangulate,
)

# Embree works in float32; UTM northings (5.8e6 m) would lose about half a metre.
INSET_M = 10.0  # ignore the outer rim of the mesh tile (cut facades, skirts)


def _stats(x: np.ndarray) -> dict:
    if len(x) == 0:
        return {"n": 0}
    a = np.abs(x)
    return {
        "n": int(len(x)),
        "median_m": round(float(np.median(x)), 3),
        "mad_m": round(float(np.median(np.abs(x - np.median(x)))), 3),
        "p10_m": round(float(np.percentile(x, 10)), 3),
        "p90_m": round(float(np.percentile(x, 90)), 3),
        "abs_median_m": round(float(np.median(a)), 3),
        "share_within_0_5m": round(float(np.mean(a <= 0.5)), 3),
        "share_within_1m": round(float(np.mean(a <= 1.0)), 3),
    }


def sample_surfaces(buildings: list[Building], kind: str, spacing: float, rng) -> tuple:
    """Area-weighted random points on all surfaces of one kind, with their outward normals."""
    pts, nrm, owner, low = [], [], [], []
    for bi, b in enumerate(buildings):
        for k, rings in b.surfaces:
            if k != kind:
                continue
            v, f = triangulate(rings)
            if not len(f):
                continue
            n = newell_normal(rings[0])
            a, bb, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
            area = 0.5 * np.linalg.norm(np.cross(bb - a, c - a), axis=1)
            count = rng.poisson(area / spacing**2)
            for t in np.nonzero(count)[0]:
                r = rng.random((count[t], 2))
                flip = r.sum(axis=1) > 1
                r[flip] = 1 - r[flip]
                p = a[t] + r[:, :1] * (bb[t] - a[t]) + r[:, 1:] * (c[t] - a[t])
                pts.append(p)
                nrm.append(np.repeat(n[None], len(p), axis=0))
                owner.extend([bi] * len(p))
                low.extend([rings[0][:, 2].min()] * len(p))
    if not pts:
        return np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0, dtype=int), np.zeros(0)
    return np.vstack(pts), np.vstack(nrm), np.asarray(owner), np.asarray(low)


def first_hit(intersector, origins: np.ndarray, dirs: np.ndarray, max_t: float) -> np.ndarray:
    """Distance to the first mesh hit per ray, NaN if none within max_t."""
    locs, ray_idx, _ = intersector.intersects_location(origins, dirs, multiple_hits=False)
    t = np.full(len(origins), np.nan)
    if len(ray_idx):
        d = np.einsum("ij,ij->i", locs - origins[ray_idx], dirs[ray_idx])
        t[ray_idx] = d
    t[(t < 0) | (t > max_t)] = np.nan
    return t


def robust_shift(n_xy: np.ndarray, d: np.ndarray, iters: int = 10) -> dict:
    """Fit d = nx*dx + ny*dy + c with iteratively reweighted least squares (Huber, k = 0.5 m)."""
    A = np.column_stack([n_xy, np.ones(len(d))])
    w = np.ones(len(d))
    sol = np.zeros(3)
    for _ in range(iters):
        sw = np.sqrt(w)
        sol, *_ = np.linalg.lstsq(A * sw[:, None], d * sw, rcond=None)
        r = np.abs(d - A @ sol)
        w = np.where(r <= 0.5, 1.0, 0.5 / np.maximum(r, 1e-9))
    resid = d - A @ sol
    return {"dx_east_m": round(float(sol[0]), 3), "dy_north_m": round(float(sol[1]), 3),
            "outward_bias_m": round(float(sol[2]), 3),
            "residual_abs_median_m": round(float(np.median(np.abs(resid))), 3)}


def align(obj: Path, gmls: list[Path], spacing: float = 1.0, seed: int = 1) -> dict:
    import trimesh

    t0 = time.perf_counter()
    mesh = trimesh.load(obj, force="mesh", process=False)
    origin = np.floor(mesh.vertices.min(axis=0) / 100) * 100
    origin[2] = 0
    mesh.vertices = mesh.vertices - origin
    lo, hi = mesh.vertices.min(axis=0), mesh.vertices.max(axis=0)
    try:
        from trimesh.ray.ray_pyembree import RayMeshIntersector
        engine = "embree"
    except ImportError:  # pragma: no cover - CI without embreex
        from trimesh.ray.ray_triangle import RayMeshIntersector
        engine = "triangle"
    rays = RayMeshIntersector(mesh)

    bbox = (lo[0] + origin[0] + INSET_M, lo[1] + origin[1] + INSET_M,
            hi[0] + origin[0] - INSET_M, hi[1] + origin[1] - INSET_M)
    buildings = [b for g in gmls for b in parse_citygml(g) if in_bbox(b, bbox, 0)]
    for b in buildings:
        b.surfaces = [(k, [r - origin for r in rings]) for k, rings in b.surfaces]
    rng = np.random.default_rng(seed)

    def inside(p):
        return ((p[:, 0] > lo[0] + INSET_M) & (p[:, 0] < hi[0] - INSET_M)
                & (p[:, 1] > lo[1] + INSET_M) & (p[:, 1] < hi[1] - INSET_M))

    # Roofs: vertical ray from 15 m above, first hit downwards (catches mesh roofs above or below).
    rp, rn, _, _ = sample_surfaces(buildings, "RoofSurface", spacing, rng)
    keep = inside(rp) & (rn[:, 2] > 0.5)  # up to 60 degrees pitch
    rp, rn = rp[keep], rn[keep]
    down = np.tile([0.0, 0.0, -1.0], (len(rp), 1))
    t = first_hit(rays, rp + [0, 0, 15.0], down, 30.0)
    dz_roof = 15.0 - t
    flat = rn[:, 2] > 0.97
    dz_roof_flat = dz_roof[flat]
    dz_roof, dz_roof_flat = dz_roof[~np.isnan(dz_roof)], dz_roof_flat[~np.isnan(dz_roof_flat)]

    # Walls: from 6 m outside towards the wall.
    wp, wn, wo, _ = sample_surfaces(buildings, "WallSurface", spacing, rng)
    horiz = np.abs(wn[:, 2]) < 0.1
    wp, wn, wo = wp[horiz], wn[horiz], wo[horiz]
    wn[:, 2] = 0
    wn /= np.linalg.norm(wn, axis=1, keepdims=True)
    # Ground heights per building (lowest LoD2 point) to keep wall samples off the ground
    # (cars, hedges) and below the eaves.
    zmin = np.array([b.points()[:, 2].min() for b in buildings])
    zmax = np.array([b.points()[:, 2].max() for b in buildings])
    keep = inside(wp) & (wp[:, 2] > zmin[wo] + 3) & (wp[:, 2] < zmax[wo] - 2)
    wp, wn, wo = wp[keep], wn[keep], wo[keep]
    t = first_hit(rays, wp + 6.0 * wn, -wn, 12.0)
    d_wall = 6.0 - t
    ok = ~np.isnan(d_wall) & (np.abs(d_wall) < 4.0)
    shift = robust_shift(wn[ok, :2], d_wall[ok])

    # Ground: 1.5 m outside the wall foot, ray down from 10 m above the LoD2 ground.
    gp, gn, go, gz = sample_surfaces(buildings, "WallSurface", spacing * 3, rng)
    # Only walls that reach the ground (lowest wall point at the building's lowest point).
    horiz = (np.abs(gn[:, 2]) < 0.1) & (gz < zmin[go] + 0.5)
    gp, gn, gz = gp[horiz], gn[horiz], gz[horiz]
    gn[:, 2] = 0
    gn /= np.linalg.norm(gn, axis=1, keepdims=True)
    foot = gp + 1.5 * gn
    foot[:, 2] = gz
    keep = inside(foot)
    foot = foot[keep]
    t = first_hit(rays, foot + [0, 0, 10.0], np.tile([0.0, 0.0, -1.0], (len(foot), 1)), 20.0)
    dz_ground = 10.0 - t
    # Points that hit a neighbouring roof or a tree are not ground: drop clear outliers.
    dz_ground = dz_ground[~np.isnan(dz_ground) & (np.abs(dz_ground) < 3.0)]

    roof = _stats(dz_roof)
    roof_flat = _stats(dz_roof_flat)
    ground = _stats(dz_ground)
    walls = _stats(d_wall[ok])
    gate = {
        "limit_m": 0.5,
        "horizontal_shift_m": round(float(np.hypot(shift["dx_east_m"], shift["dy_north_m"])), 3),
        "vertical_flat_roof_median_m": roof_flat.get("median_m"),
    }
    gate["passed"] = bool(gate["horizontal_shift_m"] <= 0.5
                          and abs(gate["vertical_flat_roof_median_m"] or 99) <= 0.5)
    return {
        "schema": "berlin-lab/align-lod2@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "mesh": obj.name,
        "lod2": [g.name for g in gmls],
        "crs": "EPSG:25833+7837",
        "method": "ray casting from LoD2 surfaces into the photomesh, see align_lod2.py",
        "engine": engine,
        "sample_spacing_m": spacing,
        "buildings_compared": len(buildings),
        "roof_dz_mesh_minus_lod2": roof,
        "roof_flat_dz_mesh_minus_lod2": roof_flat,
        "ground_dz_mesh_minus_lod2_wall_foot": ground,
        "wall_offset_mesh_outside_lod2": walls,
        "wall_shift_fit": shift,
        "gate_m0_point1": gate,
        "seconds": round(time.perf_counter() - t0, 1),
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("obj", type=Path, help="photomesh OBJ in EPSG:25833 + DHHN2016")
    p.add_argument("gml", type=Path, nargs="+", help="LoD2 CityGML file(s)")
    p.add_argument("--spacing", type=float, default=1.0, help="mean sample spacing in metres")
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    report = align(a.obj, a.gml, a.spacing)
    text = json.dumps(report, indent=2)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
