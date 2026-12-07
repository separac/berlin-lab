"""Gaussian splats from AI-restored views with known cameras (B-061).

The restored views of B-060 look right as images, but baking them onto the old
photo mesh smears them again (inconsistent views, mushy geometry). Here the
views train a 3D Gaussian splat scene directly:

``export``  views.json + restored images -> COLMAP text dataset (exact cameras,
            seed points back-projected from the render depth, coloured from the
            restored images). Train it with Brush or any 3DGS trainer.
``import``  trained 3DGS PLY -> SPZ glTF tileset for CesiumJS, cropped to the
            block and georeferenced like the mesh tiles.

Frame: the views' local frame is UTM33 (EPSG:25833) minus ``centre``, z = NHN
height; COLMAP gets that frame unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

SH_C0 = 0.28209479177387814


def rotmat_to_quat(R: np.ndarray) -> np.ndarray:
    """Quaternion (w, x, y, z) of a 3x3 rotation matrix."""
    t = np.trace(R)
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s]
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        q = [(R[2, 1] - R[1, 2]) / s, 0.25 * s, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s]
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        q = [(R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s, 0.25 * s, (R[1, 2] + R[2, 1]) / s]
    else:
        s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        q = [(R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, 0.25 * s]
    q = np.array(q)
    return q / np.linalg.norm(q) * (1 if q[0] >= 0 else -1)


def quat_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Hamilton product of (w, x, y, z) quaternions, broadcasting over rows."""
    aw, ax, ay, az = np.moveaxis(np.asarray(a, dtype=np.float64), -1, 0)
    bw, bx, by, bz = np.moveaxis(np.asarray(b, dtype=np.float64), -1, 0)
    return np.stack([
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    ], axis=-1)


def quat_to_rotmat(q: np.ndarray) -> np.ndarray:
    """(N, 4) w, x, y, z -> (N, 3, 3)."""
    q = q / np.linalg.norm(q, axis=1, keepdims=True)
    w, x, y, z = q.T
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
        np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
        np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1),
    ], axis=1)


def colmap_pose(rot: np.ndarray, pos: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """COLMAP world->camera (qvec w,x,y,z; tvec) from rows right/down/forward + position."""
    R = np.asarray(rot, dtype=np.float64)  # already world -> camera (OpenCV axes)
    return rotmat_to_quat(R), -R @ np.asarray(pos, dtype=np.float64)


def seed_points(cam, depth: np.ndarray, img: np.ndarray, stride: int, crop: np.ndarray | None,
                margin: float) -> tuple[np.ndarray, np.ndarray]:
    from berlin_lab_pipeline.restorer import backproject

    h, w = depth.shape
    ys, xs = np.mgrid[stride // 2:h:stride, stride // 2:w:stride]
    px = np.column_stack([xs.ravel() + 0.5, ys.ravel() + 0.5])
    pts, ok = backproject(cam, depth, px)
    if crop is not None:
        ok &= ((pts[:, 0] > crop[0] - margin) & (pts[:, 0] < crop[2] + margin)
               & (pts[:, 1] > crop[1] - margin) & (pts[:, 1] < crop[3] + margin))
    ih, iw = img.shape[:2]
    cx = np.clip((px[:, 0] * iw / w).astype(int), 0, iw - 1)
    cy = np.clip((px[:, 1] * ih / h).astype(int), 0, ih - 1)
    return pts[ok], img[cy[ok], cx[ok]]


def cmd_export(args: argparse.Namespace) -> None:
    from PIL import Image

    from berlin_lab_pipeline.detail_bake import Camera

    meta = json.loads(args.views.read_text(encoding="utf-8"))
    vdir = args.views.parent / "views"
    if not vdir.is_dir():  # views.json next to the PNGs and depth maps
        vdir = args.views.parent
    out: Path = args.out
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "sparse" / "0").mkdir(parents=True, exist_ok=True)
    crop = np.array(meta["crop_local"])
    cams, imgs, pts, cols, used = [], [], [], [], []
    for i, v in enumerate(meta["views"]):
        src = args.images / f"{v['name']}.png"
        if not src.exists():
            continue
        img = np.asarray(Image.open(src).convert("RGB"))
        cam = Camera.from_json(v).scaled(img.shape[1], img.shape[0])
        shutil.copyfile(src, out / "images" / src.name)
        cid = len(cams) + 1
        cams.append(f"{cid} PINHOLE {cam.width} {cam.height} {cam.focal:.6f} {cam.focal:.6f} "
                    f"{cam.width / 2:.6f} {cam.height / 2:.6f}")
        q, t = colmap_pose(cam.rot, cam.pos)
        imgs.append(f"{cid} {' '.join(f'{x:.9f}' for x in q)} {' '.join(f'{x:.6f}' for x in t)} "
                    f"{cid} {src.name}\n\n")  # second line: no 2D points
        dpath = vdir / f"{v['name']}_depth.npy"
        if dpath.exists():
            depth = np.load(dpath).astype(np.float32)
            p, c = seed_points(Camera.from_json(v), depth, img, args.stride, crop, args.margin)
            pts.append(p)
            cols.append(c)
        used.append(v["name"])
        print(f"[{i + 1}/{len(meta['views'])}] {v['name']}", flush=True)
    P = np.vstack(pts) if pts else np.zeros((0, 3))
    C = np.vstack(cols) if cols else np.zeros((0, 3), np.uint8)
    # Thin duplicates from overlapping views on a voxel grid.
    if len(P) and args.voxel > 0:
        _, keep = np.unique(np.floor(P / args.voxel).astype(np.int64), axis=0, return_index=True)
        P, C = P[keep], C[keep]
    sp = out / "sparse" / "0"
    (sp / "cameras.txt").write_text("# Camera list\n" + "\n".join(cams) + "\n", encoding="utf-8")
    (sp / "images.txt").write_text("# Image list (no 2D points)\n" + "".join(imgs),
                                   encoding="utf-8")
    with (sp / "points3D.txt").open("w", encoding="utf-8") as f:
        f.write("# 3D point list\n")
        for j, (p, c) in enumerate(zip(P, C, strict=True)):
            f.write(f"{j + 1} {p[0]:.4f} {p[1]:.4f} {p[2]:.4f} {c[0]} {c[1]} {c[2]} 0\n")
    manifest = {
        "schema": "berlin-lab/splat-views-export@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "views": str(args.views),
        "views_sha256": hashlib.sha256(args.views.read_bytes()).hexdigest(),
        "images": str(args.images),
        "centre": meta["centre"],
        "crop_local": meta["crop_local"],
        "frame": "EPSG:25833 minus centre, z = NHN height (EPSG:7837)",
        "cameras": len(used),
        "seed_points": int(len(P)),
        "params": {"stride": args.stride, "margin": args.margin, "voxel": args.voxel},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("cameras", "seed_points")}))


def read_ply(path: Path) -> dict[str, np.ndarray]:
    """Read a binary little-endian 3DGS PLY into a dict of float arrays."""
    types = {"float": "<f4", "float32": "<f4", "double": "<f8", "uchar": "u1", "uint8": "u1",
             "int": "<i4", "uint": "<u4", "short": "<i2", "ushort": "<u2"}
    with path.open("rb") as f:
        if f.readline().strip() != b"ply":
            raise ValueError(f"{path} is not a PLY file")
        n, props, fmt = 0, [], ""
        in_vertex = False
        while True:
            line = f.readline().decode("ascii").strip()
            if line.startswith("format"):
                fmt = line.split()[1]
            elif line.startswith("element"):
                _, name, count = line.split()
                in_vertex = name == "vertex"
                if in_vertex:
                    n = int(count)
            elif line.startswith("property") and in_vertex:
                _, t, name = line.split()
                props.append((name, types[t]))
            elif line == "end_header":
                break
        if fmt != "binary_little_endian":
            raise ValueError(f"unsupported PLY format {fmt}")
        data = np.frombuffer(f.read(n * np.dtype(props).itemsize), dtype=props, count=n)
    return {name: data[name].astype(np.float64) for name, _ in props}


def grid_to_yup(chain, centre: np.ndarray, origin_local: np.ndarray):
    """Map views-local points to glTF Y-up ENU around ``origin_local``; returns
    (function, 3x3 rotation for directions, root transform 4x4)."""
    from berlin_lab_pipeline.convert_obj import enu_frame

    o = centre + origin_local
    ecef0 = np.array(chain.to_ecef.transform(*o))
    R = enu_frame(ecef0)

    def to_enu(local: np.ndarray) -> np.ndarray:
        u = local + centre
        x, y, z = chain.to_ecef.transform(u[:, 0], u[:, 1], u[:, 2])
        return (np.column_stack([x, y, z]) - ecef0) @ R

    # Grid -> ENU Jacobian by finite differences, then nearest rotation (meridian convergence).
    d = 10.0
    J = np.column_stack([
        (to_enu(origin_local[None] + d * np.eye(3)[k][None]) - to_enu(origin_local[None]))[0] / d
        for k in range(3)
    ])
    U, _, Vt = np.linalg.svd(J)
    Rg = U @ Vt
    M = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])  # ENU -> glTF Y-up (E, U, -N)

    def to_yup(local: np.ndarray) -> np.ndarray:
        return to_enu(local) @ M.T

    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = ecef0
    return to_yup, M @ Rg, T


C1 = 0.4886025119029199
C2 = (1.0925484305920792, -1.0925484305920792, 0.31539156525252005, -1.0925484305920792,
      0.5462742152960396)
C3 = (-0.5900435899266435, 2.890611442640554, -0.4570457994644658, 0.3731763325901154,
      -0.4570457994644658, 1.445305721320277, -0.5900435899266435)


def sh_basis(d: np.ndarray, degree: int) -> np.ndarray:
    """Real SH basis without the DC term as in 3DGS, (..., 3) unit dirs -> (..., n)."""
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    out = [-C1 * y, C1 * z, -C1 * x]
    if degree >= 2:
        xx, yy, zz, xy, yz, xz = x * x, y * y, z * z, x * y, y * z, x * z
        out += [C2[0] * xy, C2[1] * yz, C2[2] * (2 * zz - xx - yy), C2[3] * xz, C2[4] * (xx - yy)]
    if degree >= 3:
        out += [C3[0] * y * (3 * xx - yy), C3[1] * xy * z, C3[2] * y * (4 * zz - xx - yy),
                C3[3] * z * (2 * zz - 3 * xx - 3 * yy), C3[4] * x * (4 * zz - xx - yy),
                C3[5] * z * (xx - yy), C3[6] * x * (xx - 3 * yy)]
    return np.stack(out, axis=-1)


def bake_sh(pos: np.ndarray, dc: np.ndarray, rest: np.ndarray, cams: np.ndarray,
            chunk: int = 100_000) -> np.ndarray:
    """Colour (0..1) averaged over the directions from the training cameras.

    SPZ v2 in Cesium carries only the DC term. Dropping the higher bands of a
    trainer that put colour into them leaves dark speckles, so their mean over
    the views goes into the base colour instead. ``rest`` is (N, 3, n) channel-major.
    """
    n = rest.shape[2]
    degree = {3: 1, 8: 2, 15: 3}[n]
    out = np.empty_like(dc)
    for a in range(0, len(pos), chunk):
        p = pos[a:a + chunk]
        d = p[:, None, :] - cams[None, :, :]
        d /= np.linalg.norm(d, axis=2, keepdims=True)
        basis = sh_basis(d, degree).mean(axis=1)  # (m, n)
        out[a:a + chunk] = dc[a:a + chunk] * SH_C0 + np.einsum("mcn,mn->mc", rest[a:a + chunk],
                                                               basis)
    return np.clip(out + 0.5, 0, 1)


def proper_axis_maps() -> list[np.ndarray]:
    """The 24 signed axis permutations with determinant +1."""
    import itertools

    out = []
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            M = np.zeros((3, 3))
            for r, (c, sg) in enumerate(zip(perm, signs, strict=True)):
                M[r, c] = sg
            if np.linalg.det(M) > 0:
                out.append(M)
    return out


def detect_axes(pos: np.ndarray, seed: np.ndarray, sample: int = 20000) -> tuple[np.ndarray, float]:
    """Axis map that brings trainer positions closest to the seed points (median NN distance)."""
    from scipy.spatial import cKDTree

    rng = np.random.default_rng(0)
    pick = pos[rng.choice(len(pos), min(sample, len(pos)), replace=False)]
    tree = cKDTree(seed)
    best, best_d = np.eye(3), float("inf")
    for M in proper_axis_maps():
        d = float(np.median(tree.query(pick @ M.T, k=1)[0]))
        if d < best_d:
            best, best_d = M, d
    return best, best_d


def read_points3d(path: Path) -> np.ndarray:
    rows = [ln.split()[1:4] for ln in path.read_text(encoding="utf-8").splitlines()
            if ln and not ln.startswith("#")]
    return np.array(rows, dtype=np.float64)


def cmd_import(args: argparse.Namespace) -> None:
    from berlin_lab_pipeline.georef import build_chain
    from berlin_lab_pipeline.mesh_to_splats import write_tileset

    meta = json.loads(args.views.read_text(encoding="utf-8"))
    centre = np.array(meta["centre"], dtype=np.float64)
    crop = np.array(meta["crop_local"])
    g = read_ply(args.ply)
    pos = np.column_stack([g["x"], g["y"], g["z"]])
    alpha = 1 / (1 + np.exp(-g["opacity"]))
    scale = np.exp(np.column_stack([g["scale_0"], g["scale_1"], g["scale_2"]]))
    quat = np.column_stack([g["rot_0"], g["rot_1"], g["rot_2"], g["rot_3"]])  # w, x, y, z
    quat /= np.linalg.norm(quat, axis=1, keepdims=True)
    dc = np.column_stack([g["f_dc_0"], g["f_dc_1"], g["f_dc_2"]])
    n_rest = sum(1 for k in g if k.startswith("f_rest_"))
    rest = None
    if n_rest and not args.dc_only:
        rest = np.stack([g[f"f_rest_{k}"] for k in range(n_rest)], axis=1).reshape(-1, 3,
                                                                                   n_rest // 3)
    del g

    axes = np.eye(3)
    if args.seed:
        axes, med = detect_axes(pos, read_points3d(args.seed))
        print(f"axis map {axes.astype(int).tolist()}, median distance to seed {med:.3f} m")
        if not np.allclose(axes, np.eye(3)):
            pos = pos @ axes.T
            quat = quat_mul(np.broadcast_to(rotmat_to_quat(axes), quat.shape), quat)

    m = args.margin
    keep = ((pos[:, 0] > crop[0] - m) & (pos[:, 0] < crop[2] + m)
            & (pos[:, 1] > crop[1] - m) & (pos[:, 1] < crop[3] + m)
            & (alpha >= args.min_alpha) & (scale.max(axis=1) <= args.max_scale)
            & np.isfinite(pos).all(axis=1))
    stats = {"input": int(len(pos)), "in_crop": int(keep.sum())}
    pos, alpha, scale, quat, dc = pos[keep], alpha[keep], scale[keep], quat[keep], dc[keep]
    if rest is not None:
        rest = rest[keep]
        # SH live in the trainer's frame: views frame = axes @ trainer frame.
        cams = np.array([v["pos"] for v in meta["views"]], dtype=np.float64)
        cams = cams[np.linspace(0, len(cams) - 1, min(24, len(cams))).astype(int)]
        colour = bake_sh(pos @ axes, dc, rest, cams @ axes)
        del rest
    else:
        colour = np.clip(dc * SH_C0 + 0.5, 0, 1)
    if args.max_splats and len(pos) > args.max_splats:
        # Keep the splats that cover most: opacity times the two largest axes.
        s2 = np.sort(scale, axis=1)
        top = np.argsort(-(alpha * s2[:, 1] * s2[:, 2]))[: args.max_splats]
        pos, alpha, scale, quat, colour = pos[top], alpha[top], scale[top], quat[top], colour[top]
    stats["kept"] = int(len(pos))

    chain = build_chain()
    mid_z = float(np.median(pos[:, 2]))
    origin = np.array([(crop[0] + crop[2]) / 2, (crop[1] + crop[3]) / 2, mid_z])
    to_yup, Rd, T = grid_to_yup(chain, centre, origin)
    q_rot = rotmat_to_quat(Rd)
    q = quat_mul(np.broadcast_to(q_rot, quat.shape), quat)
    rotm = quat_to_rotmat(q)
    normals = rotm[np.arange(len(q)), :, np.argmin(scale, axis=1)]
    splats = {
        "positions": to_yup(pos).astype(np.float32),
        "colors": colour.astype(np.float32),
        "alphas": alpha.astype(np.float32),
        "scales": scale.astype(np.float32),
        "rotations": np.column_stack([q[:, 1], q[:, 2], q[:, 3], q[:, 0]]).astype(np.float32),
        "normals": normals.astype(np.float32),
    }
    result = write_tileset(args.out, splats, T, args.name, args.embed, args.tiles)
    ts = args.out / "tileset.json"
    (args.out / result["tileset"]).replace(ts)
    result["tileset"] = ts.name
    tileset = json.loads(ts.read_text(encoding="utf-8"))
    from berlin_lab_pipeline.detail_bake import clip_polygon

    tileset.setdefault("extras", {}).update(clip_polygon(meta["crop_utm"]))
    tileset["extras"]["splats"] = True
    tileset["asset"]["extras"] = {"ai": "splats trained on FLUX.2 Berlin restored views (B-061)"}
    ts.write_text(json.dumps(tileset, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "schema": "berlin-lab/splat-views-import@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "ply": str(args.ply),
        "ply_sha256": hashlib.sha256(args.ply.read_bytes()).hexdigest(),
        "trainer": args.trainer,
        "axis_map": axes.astype(int).tolist(),
        "sh_baked": not args.dc_only,
        "params": {"max_splats": args.max_splats, "margin": m, "min_alpha": args.min_alpha,
                   "max_scale": args.max_scale, "tiles": args.tiles, "embed": args.embed},
        "stats": stats,
        "result": result,
    }
    (args.out / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                                  encoding="utf-8")
    print(json.dumps({**stats, "tileset": str(ts), "bytes": result["content_bytes"]}))


def composite(black: np.ndarray, white: np.ndarray, under: np.ndarray) -> np.ndarray:
    """Splat render over ``under``: alpha from the same view on black and on white."""
    k = black.astype(np.float32)
    w = white.astype(np.float32)
    alpha = np.clip(1 - (w - k).mean(axis=2, keepdims=True) / 255, 0, 1)
    return np.clip(k + (1 - alpha) * under.astype(np.float32), 0, 255).astype(np.uint8)


def cmd_composite(args: argparse.Namespace) -> None:
    """Splat renders of the training views (NAME_k.png on black, NAME_w.png on white)
    over the mesh renders, as input for the next restorer round."""
    from PIL import Image

    args.out.mkdir(parents=True, exist_ok=True)
    n = 0
    for kpath in sorted(args.renders.glob("*_k.png")):
        name = kpath.name[:-6]
        wpath, under = kpath.with_name(f"{name}_w.png"), args.under / f"{name}.png"
        if not (wpath.exists() and under.exists()):
            continue
        k = np.asarray(Image.open(kpath).convert("RGB"))
        w = np.asarray(Image.open(wpath).convert("RGB"))
        u = np.asarray(Image.open(under).convert("RGB").resize(k.shape[1::-1]))
        Image.fromarray(composite(k, w, u)).save(args.out / f"{name}.png")
        n += 1
    print(json.dumps({"composited": n, "out": str(args.out)}))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="bl-splat-views", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="COLMAP text dataset from views + restored images")
    e.add_argument("--views", type=Path, required=True, help="views.json from bl-detail views")
    e.add_argument("--images", type=Path, required=True, help="restored images (view_NNN.png)")
    e.add_argument("--out", type=Path, required=True)
    e.add_argument("--stride", type=int, default=8, help="pixel stride for seed points")
    e.add_argument("--margin", type=float, default=40.0, help="seed points beyond the crop (m)")
    e.add_argument("--voxel", type=float, default=0.15, help="seed point thinning (m)")
    e.set_defaults(fn=cmd_export)
    i = sub.add_parser("import", help="3DGS PLY -> SPZ tileset")
    i.add_argument("--views", type=Path, required=True)
    i.add_argument("--ply", type=Path, required=True)
    i.add_argument("--out", type=Path, required=True)
    i.add_argument("--name", default="content", help="content file stem")
    i.add_argument("--margin", type=float, default=2.0, help="keep splats this far past the crop")
    i.add_argument("--min-alpha", type=float, default=0.03)
    i.add_argument("--max-scale", type=float, default=4.0, help="drop splats larger than this (m)")
    i.add_argument("--seed", type=Path, help="sparse/0/points3D.txt: detect the trainer's axes")
    i.add_argument("--max-splats", type=int, default=0, help="keep the N most covering splats")
    i.add_argument("--dc-only", action="store_true", help="ignore higher SH bands")
    i.add_argument("--tiles", type=int, default=1)
    i.add_argument("--embed", action="store_true", help="glTF JSON with embedded buffer (.json)")
    i.add_argument("--trainer", default="brush", help="recorded in the manifest")
    i.set_defaults(fn=cmd_import)
    c = sub.add_parser("composite", help="splat renders over mesh renders (next round input)")
    c.add_argument("--renders", type=Path, required=True)
    c.add_argument("--under", type=Path, required=True, help="mesh renders view_NNN.png")
    c.add_argument("--out", type=Path, required=True)
    c.set_defaults(fn=cmd_composite)
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
