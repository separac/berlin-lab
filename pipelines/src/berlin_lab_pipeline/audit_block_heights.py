"""Measure differences between official roof planes and a photomesh, not true roof heights."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.convert_citygml import in_bbox, parse_citygml, triangulate
from berlin_lab_pipeline.procedural_city import inside


def audit(obj, gml, polygon):
    import trimesh

    buildings = [
        b
        for path in gml
        for b in parse_citygml(path)
        if in_bbox(b, (*polygon.min(0), *polygon.max(0)), 0)
        and inside((b.points().min(0) + b.points().max(0)) / 2, polygon)
    ]
    centre = np.array([*polygon.mean(0), 0])
    scene = trimesh.load(obj, force="scene", process=False, skip_materials=True)
    mesh = trimesh.util.concatenate(list(scene.geometry.values()))
    mesh.vertices -= centre
    ray = trimesh.ray.ray_pyembree.RayMeshIntersector(mesh)
    rng = np.random.default_rng(42)
    result, residuals = [], []
    for b in buildings:
        samples = []
        for kind, rings in b.surfaces:
            if kind != "RoofSurface":
                continue
            v, f = triangulate(rings)
            for tri in v[f]:
                area = np.linalg.norm(np.cross(tri[1] - tri[0], tri[2] - tri[0])) / 2
                n = max(1, int(area * 3))
                x = rng.random((n, 2))
                x[x.sum(1) > 1] = 1 - x[x.sum(1) > 1]
                samples.append(
                    tri[0] + x[:, 0, None] * (tri[1] - tri[0]) + x[:, 1, None] * (tri[2] - tri[0])
                )
        if not samples:
            continue
        pts = np.vstack(samples)
        origins = np.column_stack([pts[:, :2] - centre[:2], np.full(len(pts), 200.0)])
        _, idx, loc = ray.intersects_id(
            origins,
            np.tile([0.0, 0.0, -1.0], (len(pts), 1)),
            multiple_hits=False,
            return_locations=True,
        )
        if not len(idx):
            continue
        delta = loc[:, 2] - pts[idx, 2]
        residuals.extend(delta.tolist())
        result.append(
            {
                "building_id": b.id,
                "lod2_height_m": round(float(np.ptp(b.points()[:, 2])), 2),
                "roof_samples": len(idx),
                "median_signed_delta_m": round(float(np.median(delta)), 3),
                "p95_abs_delta_m": round(float(np.quantile(abs(delta), 0.95)), 3),
                "p99_photo_height_above_ground_m": round(
                    float(np.quantile(loc[:, 2], 0.99) - b.points()[:, 2].min()), 2
                ),
            }
        )
    r = np.array(residuals)
    if not len(r):
        raise ValueError("no roof rays hit the photomesh")
    return {
        "buildings": len(result),
        "roof_samples": len(r),
        "median_signed_delta_m": round(float(np.median(r)), 3),
        "median_abs_delta_m": round(float(np.median(abs(r))), 3),
        "p95_abs_delta_m": round(float(np.quantile(abs(r), 0.95)), 3),
        "share_within_1m": round(float((abs(r) < 1).mean()), 4),
        "per_building": sorted(result, key=lambda x: -x["p95_abs_delta_m"]),
        "note": "First vertical photomesh hit can be a tree or neighbouring roof. "
        "Large deviations flag inspection, not proof of incorrect LoD2 heights.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--obj", type=Path, required=True)
    p.add_argument("--gml", type=Path, nargs="+", required=True)
    p.add_argument("--polygon", type=float, nargs="+", required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = audit(a.obj, a.gml, np.array(a.polygon).reshape(-1, 2))
    a.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "per_building"}, indent=2))


if __name__ == "__main__":
    main()
