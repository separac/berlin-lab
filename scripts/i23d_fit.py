"""Fit an image-to-3D building model (TRELLIS.2 GLB) into the hybrid shell (B-062, test).

1. Map the Y-up GLB onto the LoD2 footprint of one building (minimum-area rectangle,
   back of the model at the rectangle's -x end) and scale it uniformly by the width.
2. Per-axis scale and shift by ICP against LoD2 points plus photomesh vertices near the
   footprint.
3. Drop small pieces, decimate, replace the shell faces inside the model's extent (the
   rest, e.g. a free-standing staircase, stays) and write a new shell for `bl-hybrid bake`
   (model faces count as LoD2 faces: fallback texture along the normal).

Run from the work folder that holds views/ and delit/:
  python scripts/i23d_fit.py model.glb hy/hybrid-shell.npz hy/trellis/hybrid-shell.npz \
      --lod2 LoD2_33_391_5820_1_BE.xml --building DEBE01YYK00000rL --obj delit/Mesh.obj
Needs fast-simplification (pip).
"""

import argparse
import json
from pathlib import Path

import cv2
import fast_simplification
import numpy as np
import trimesh
from berlin_lab_pipeline.detail_bake import load_tile
from berlin_lab_pipeline.hybrid import SOURCE_LOD2, lod2_local
from scipy.spatial import cKDTree


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("glb", type=Path)
    p.add_argument("shell", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--lod2", type=Path, required=True)
    p.add_argument("--building", required=True)
    p.add_argument("--obj", type=Path, required=True, help="photomesh tile (OBJ)")
    p.add_argument("--views", type=Path, default=Path("views"))
    p.add_argument("--faces", type=int, default=80000, help="faces after decimation")
    p.add_argument("--min-piece", type=int, default=200)
    a = p.parse_args()

    vdoc = json.loads((a.views / "views.json").read_text())
    c, crop = np.array(vdoc["centre"]), vdoc["crop_local"]
    b = next(x for x in lod2_local([a.lod2], c, crop, 0) if a.building in str(getattr(x, "id", "")))
    P = np.vstack([r for _, rings in b.surfaces for r in rings])
    z0 = P[:, 2].min()
    (cx, cy), (w, h), ang = cv2.minAreaRect(P[:, :2].astype(np.float32))
    if w < h:
        w, h, ang = h, w, ang + 90
    t = np.radians(ang)
    R = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])

    def to_rect(xy):
        return (xy - [cx, cy]) @ R

    tile = load_tile(a.obj, c)
    uv = to_rect(tile.vertices[:, :2])
    near = (np.abs(uv[:, 0]) < w / 2 + 12) & (np.abs(uv[:, 1]) < h / 2 + 6) & \
        (tile.vertices[:, 2] > z0 - 1.5)
    T = np.vstack([np.column_stack([to_rect(P[:, :2]), P[:, 2]]),
                   np.column_stack([uv[near], tile.vertices[near, 2]])])
    tree = cKDTree(T)

    s = trimesh.load(a.glb).to_geometry()
    m = np.column_stack([s.vertices[:, 0], -s.vertices[:, 2], s.vertices[:, 1]])
    lo, hi = m.min(0), m.max(0)
    sc = h / np.ptp(m[:, 1])
    q = np.column_stack([(m[:, 0] - lo[0]) * sc - w / 2, (m[:, 1] - (lo[1] + hi[1]) / 2) * sc,
                         (m[:, 2] - lo[2]) * sc + z0])
    rng = np.random.default_rng(0)
    S, sh = np.ones(3), np.zeros(3)
    for _ in range(25):
        idx = rng.choice(len(q), min(40000, len(q)), replace=False)
        d, j = tree.query(q[idx] * S + sh)
        k = d < np.percentile(d, 75)
        for ax in range(3):
            X = np.column_stack([q[idx][k, ax], np.ones(k.sum())])
            S[ax], sh[ax] = np.linalg.lstsq(X, T[j[k], ax], rcond=None)[0]
        S = np.clip(S, 0.7, 1.4)
    qq = q * S + sh
    med = float(np.median(tree.query(qq[::20])[0]))
    world = np.column_stack([qq[:, :2] @ R.T + [cx, cy], qq[:, 2]])

    mesh = trimesh.Trimesh(world, s.faces, process=True)
    parts = [x for x in mesh.split(only_watertight=False) if len(x.faces) >= a.min_piece]
    mesh = trimesh.util.concatenate(parts)
    vs, fs = fast_simplification.simplify(mesh.vertices.astype(np.float32),
                                          mesh.faces.astype(np.int32),
                                          target_reduction=max(0.0, 1 - a.faces / len(mesh.faces)))
    mesh = trimesh.Trimesh(vs.astype(float), fs, process=True)
    umax = to_rect(mesh.vertices[:, :2])[:, 0].max()

    d = dict(np.load(a.shell))
    V, F = d["vertices"], d["faces"]
    fc = V[F].mean(1)
    fu = to_rect(fc[:, :2])
    rm = (fu[:, 0] > -w / 2 - 1.5) & (fu[:, 0] < umax) & (np.abs(fu[:, 1]) < h / 2 + 1.5) & \
        (fc[:, 2] > z0 + 0.5)
    used, inv = np.unique(F[~rm], return_inverse=True)
    n = len(mesh.faces)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        a.out, vertices=np.vstack([V[used], mesh.vertices]),
        faces=np.vstack([inv.reshape(-1, 3), mesh.faces + len(used)]),
        source=np.concatenate([d["source"][~rm], np.full(n, SOURCE_LOD2)]),
        orig_face=np.concatenate([d["orig_face"][~rm], np.full(n, -1)]),
        lod2_kind=np.concatenate([d["lod2_kind"][~rm], np.full(n, -1)]), centre=d["centre"])
    print(json.dumps({"scale": S.round(3).tolist(), "shift_m": sh.round(2).tolist(),
                      "median_m": round(med, 3), "model_faces": n,
                      "shell_faces_removed": int(rm.sum()), "footprint_m": [round(w, 1), round(h, 1)],
                      "model_length_m": round(float(umax + w / 2), 1)}))


if __name__ == "__main__":
    main()
