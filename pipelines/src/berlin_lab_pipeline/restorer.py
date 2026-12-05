"""Berlin restorer: train pairs "photomesh render -> real photo" for a FLUX.2 edit LoRA (B-060).

B-057 showed that FLUX.2 Klein adds a lot of detail to rendered views but invents
things (autumn leaves, a copper roof turned to glass) because it has never seen
what this place looks like. Orbit2Ground (CVPR 2026) fine-tunes its restorer on
paired renders instead. Here the pairs come from real photos of the block: each
photo is registered against the mesh, the mesh is rendered from the same camera,
and (render, photo) becomes one training example.

Steps:
  1. ``bank``: render a bank of candidate cameras (street level on open ground,
     elevated ring around the block) at low resolution, with depth.
  2. ``align``: for each photo find candidate cameras (GPS within a radius and/or
     DINOv2 retrieval), match features render <-> photo (SIFT or LightGlue),
     solve the pose with PnP RANSAC on the render's depth (focal searched when
     unknown), re-render at the new pose and refine once more. Keeps photos with
     enough inliers and a small reprojection error.
  3. ``pairs``: render each aligned camera at training size and write the
     mflux edit-training layout (``NNN_in.png``, ``NNN_out.png``, ``NNN_in.txt``),
     plus a held-out set for evaluation and a manifest.
  4. ``evaluate``: LPIPS / masked L1 between photos and the restored renders of
     held-out cameras, one row per model variant.

All coordinates are the tile's local metres (UTM33 minus the tile centre),
cameras use the ``detail_bake.Camera`` convention (rows right, down, forward),
which is also OpenCV's.

Usage (Mac mini, see scripts/restorer_mac.sh):
  bl-restorer bank tile.obj --crop E0 N0 E1 N1 --out work/bank
  bl-restorer align tile.obj --bank work/bank --photos photos/ --out work/align
  bl-restorer pairs tile.obj --align work/align --out work/pairs --holdout 20
  bl-restorer evaluate --holdout work/pairs/holdout --variant flux2=out-flux2 ...
"""

from __future__ import annotations

import argparse
import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from .detail_bake import Camera, Caster, _save_png, _sha256, ground_height, load_tile, look_at

PROMPT = (
    "Turn this blurry 3D city render into a sharp photograph of the same place in Berlin. "
    "Keep the buildings, geometry, camera angle and layout. Realistic stone, plaster, "
    "windows, roofs, paving and summer trees."
)

# ---------------------------------------------------------------- cameras


def camera_yaw_pitch(pos: np.ndarray, yaw_deg: float, pitch_deg: float, fov: float,
                     width: int, height: int) -> Camera:
    """Camera at ``pos`` looking towards compass ``yaw`` (0 = north, 90 = east), pitch up > 0."""
    y, p = math.radians(yaw_deg), math.radians(pitch_deg)
    fwd = np.array([math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), math.sin(p)])
    right = np.cross(fwd, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    return Camera(np.asarray(pos, float), np.stack([right, down, fwd]), fov, width, height)


def fov_from_exif(meta: dict) -> float | None:
    f35 = meta.get("focal35")
    if f35:
        try:
            return float(np.degrees(2 * np.arctan(36.0 / 2 / float(f35))))
        except (TypeError, ValueError):
            return None
    return None


def latlon_to_local(lat: float, lon: float, centre: np.ndarray) -> np.ndarray:
    from pyproj import Transformer

    tr = Transformer.from_crs("EPSG:4326", "EPSG:25833", always_xy=True)
    e, n = tr.transform(lon, lat)
    return np.array([e - centre[0], n - centre[1]])


def plan_bank(caster: Caster, crop: np.ndarray, margin: float = 60.0, step: float = 8.0,
              yaw_step: float = 30.0, fov: float = 65.0, size: int = 384
              ) -> tuple[list[Camera], list[str]]:
    """Street-level cameras on open ground around the block plus an elevated ring."""
    x0, y0, x1, y1 = crop
    gx = np.arange(x0 - margin, x1 + margin + 1e-6, step)
    gy = np.arange(y0 - margin, y1 + margin + 1e-6, step)
    xy = np.array([(a, b) for a in gx for b in gy])
    z = ground_height(caster, xy)
    zg = np.nanpercentile(z, 10)
    open_ground = np.isfinite(z) & (z < zg + 2.5)  # not on a roof, not in a hole
    cams, kinds = [], []
    for (x, y), zz in zip(xy[open_ground], z[open_ground], strict=True):
        for yaw in np.arange(0, 360, yaw_step):
            for pitch in (5.0, 18.0):
                cams.append(camera_yaw_pitch(np.array([x, y, zz + 1.7]), yaw, pitch, fov, size,
                                             size))
                kinds.append("street")
    c = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
    for r in (80.0, 140.0, 220.0):
        for h in (25.0, 45.0, 70.0):
            for az in np.radians(np.arange(0, 360, 15)):
                p = np.array([c[0] + np.sin(az) * r, c[1] + np.cos(az) * r, zg + h])
                cams.append(look_at(p, np.array([*c, zg + 10]), fov, size))
                kinds.append("elevated")
    return cams, kinds


def cmd_bank(args: argparse.Namespace) -> None:
    t0 = time.time()
    tile = load_tile(args.obj)
    crop = np.array(args.crop, float) - np.tile(tile.centre[:2], 2)
    caster = Caster(tile)
    cams, kinds = plan_bank(caster, crop, args.margin, args.step, fov=args.fov, size=args.size)
    out = args.out
    (out / "img").mkdir(parents=True, exist_ok=True)
    meta = []
    for i, (cam, kind) in enumerate(zip(cams, kinds, strict=True)):
        rgb, depth = caster.render(cam)
        hit = float(np.isfinite(depth).mean())
        if hit < 0.25:  # mostly sky: useless as a candidate
            continue
        name = f"bank_{i:05d}"
        _save_png(out / "img" / f"{name}.png", rgb)
        np.save(out / "img" / f"{name}_depth.npy", depth.astype(np.float16))
        meta.append({"name": name, "kind": kind, "hit": round(hit, 3), **cam.to_json()})
        if i % 200 == 0:
            print(f"{i}/{len(cams)} {time.time() - t0:.0f}s", flush=True)
    doc = {"schema": "berlin-lab/restorer-bank@1", "obj": str(args.obj),
           "centre": tile.centre.tolist(), "crop_utm": list(args.crop),
           "seconds": round(time.time() - t0, 1), "cams": meta}
    (out / "bank.json").write_text(json.dumps(doc))
    print(json.dumps({"cams": len(meta), "seconds": doc["seconds"]}))


# ---------------------------------------------------------------- matching


class Matcher:
    """Keypoints + descriptors and mutual matches; SIFT by default, LightGlue optional."""

    def __init__(self, kind: str = "sift", max_kp: int = 4000):
        self.kind = kind
        if kind == "sift":
            import cv2

            self.cv2 = cv2
            self.sift = cv2.SIFT_create(nfeatures=max_kp)
        elif kind == "lightglue":
            import kornia.feature as KF
            import torch

            self.torch = torch
            self.dev = "mps" if torch.backends.mps.is_available() else (
                "cuda" if torch.cuda.is_available() else "cpu")
            self.disk = KF.DISK.from_pretrained("depth").to(self.dev).eval()
            self.lg = KF.LightGlueMatcher("disk").to(self.dev).eval()
            self.max_kp = max_kp
        else:
            raise ValueError(kind)

    def match(self, a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Matched pixel coordinates (N, 2) in ``a`` and ``b`` (RGB float 0..1)."""
        if self.kind == "sift":
            cv2 = self.cv2
            ga = cv2.cvtColor((a * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
            gb = cv2.cvtColor((b * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
            clahe = cv2.createCLAHE(2.0, (8, 8))  # renders are flat, photos contrasty
            ka, da = self.sift.detectAndCompute(clahe.apply(ga), None)
            kb, db = self.sift.detectAndCompute(clahe.apply(gb), None)
            if da is None or db is None or len(ka) < 8 or len(kb) < 8:
                return np.zeros((0, 2)), np.zeros((0, 2))
            bf = cv2.BFMatcher(cv2.NORM_L2)
            m = bf.knnMatch(da, db, k=2)
            good = [p[0] for p in m if len(p) == 2 and p[0].distance < 0.8 * p[1].distance]
            pa = np.array([ka[g.queryIdx].pt for g in good]).reshape(-1, 2)
            pb = np.array([kb[g.trainIdx].pt for g in good]).reshape(-1, 2)
            return pa, pb
        torch = self.torch
        with torch.inference_mode():
            ta = torch.from_numpy(a).permute(2, 0, 1)[None].float().to(self.dev)
            tb = torch.from_numpy(b).permute(2, 0, 1)[None].float().to(self.dev)
            fa = self.disk(ta, self.max_kp, pad_if_not_divisible=True)[0]
            fb = self.disk(tb, self.max_kp, pad_if_not_divisible=True)[0]
            import kornia.feature as KF

            lafa = KF.laf_from_center_scale_ori(fa.keypoints[None],
                                                torch.ones(1, len(fa.keypoints), 1, 1,
                                                           device=self.dev))
            lafb = KF.laf_from_center_scale_ori(fb.keypoints[None],
                                                torch.ones(1, len(fb.keypoints), 1, 1,
                                                           device=self.dev))
            _, idx = self.lg(fa.descriptors, fb.descriptors, lafa, lafb,
                             hw1=torch.tensor(a.shape[:2]), hw2=torch.tensor(b.shape[:2]))
            idx = idx.cpu().numpy()
            return (fa.keypoints.cpu().numpy()[idx[:, 0]], fb.keypoints.cpu().numpy()[idx[:, 1]])


def backproject(cam: Camera, depth: np.ndarray, px: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """World points for render pixels ``px`` (N, 2) using the view-axis depth; mask of valid."""
    h, w = depth.shape
    xi = np.clip(px[:, 0].astype(int), 0, w - 1)
    yi = np.clip(px[:, 1].astype(int), 0, h - 1)
    z = depth[yi, xi].astype(np.float64)
    ok = np.isfinite(z) & (z > 0.5)
    d = np.stack([(px[:, 0] - w / 2) / cam.focal, (px[:, 1] - h / 2) / cam.focal,
                  np.ones(len(px))], axis=1) * z[:, None]
    return cam.pos + d @ cam.rot, ok


def solve_pnp(pts3: np.ndarray, px: np.ndarray, width: int, height: int, fov: float,
              reproj: float = 6.0) -> tuple[Camera | None, int, float]:
    import cv2

    if len(pts3) < 12:
        return None, 0, float("inf")
    f = width / 2 / math.tan(math.radians(fov) / 2)
    K = np.array([[f, 0, width / 2], [0, f, height / 2], [0, 0, 1.0]])
    try:
        ok, rvec, tvec, inl = cv2.solvePnPRansac(pts3.astype(np.float64), px.astype(np.float64),
                                                 K, None, iterationsCount=2000,
                                                 reprojectionError=reproj, confidence=0.999,
                                                 flags=cv2.SOLVEPNP_EPNP)
    except cv2.error:  # degenerate point sets (all on one small patch)
        return None, 0, float("inf")
    if not ok or inl is None or len(inl) < 12:
        return None, 0 if inl is None else len(inl), float("inf")
    inl = inl[:, 0]
    rvec, tvec = cv2.solvePnPRefineLM(pts3[inl], px[inl].astype(np.float64), K, None, rvec, tvec)
    R, _ = cv2.Rodrigues(rvec)
    pos = (-R.T @ tvec).ravel()
    proj, _ = cv2.projectPoints(pts3[inl], rvec, tvec, K, None)
    err = float(np.median(np.linalg.norm(proj[:, 0] - px[inl], axis=1)))
    return Camera(pos, R, fov, width, height), len(inl), err


# ---------------------------------------------------------------- align


def load_photo(path: Path, long_side: int) -> np.ndarray:
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    s = long_side / max(img.size)
    if s < 1:
        img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    return np.asarray(img, dtype=np.float32) / 255.0


class Retriever:
    """DINOv2 global descriptors (CLS) for render/photo retrieval (optional, needs torch)."""

    def __init__(self):
        import torch

        self.torch = torch
        self.dev = "mps" if torch.backends.mps.is_available() else "cpu"
        self.model = torch.hub.load("facebookresearch/dinov2", "dinov2_vits14").to(self.dev)
        self.model.eval()

    def embed(self, img: np.ndarray) -> np.ndarray:
        torch = self.torch
        from PIL import Image

        im = Image.fromarray((img * 255).astype(np.uint8)).resize((224, 224))
        x = (np.asarray(im, np.float32) / 255 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        with torch.inference_mode():
            t = torch.from_numpy(x.transpose(2, 0, 1)[None]).float().to(self.dev)
            v = self.model(t)[0].cpu().numpy()
        return v / np.linalg.norm(v)


def align_one(caster: Caster, matcher: Matcher, photo: np.ndarray, cands: list[dict],
              fovs: list[float], work: int = 640) -> dict | None:
    """Best pose for one photo over candidate bank cameras; two refinement rounds."""
    h, w = photo.shape[:2]
    best = None
    for c in cands:
        bank_cam = Camera.from_json(c)
        rgb, depth = c["_img"], c["_depth"]
        pr, pp = matcher.match(rgb, photo)
        if len(pr) < 12:
            continue
        pts3, ok = backproject(bank_cam, depth, pr)
        for fov in fovs:
            cam, n, err = solve_pnp(pts3[ok], pp[ok], w, h, fov)
            if cam is not None and (best is None or n > best["inliers"]):
                best = {"cam": cam, "inliers": n, "err": err, "seed": c["name"], "fov": fov}
    if best is None:
        return None
    for _ in range(2):  # refine: render at the estimate in photo geometry and match again
        cam = best["cam"]
        s = work / max(w, h)
        rc = Camera(cam.pos, cam.rot, cam.fov_deg, round(w * s), round(h * s))
        rgb, depth = caster.render(rc)
        small = photo if s >= 1 else _resize(photo, rc.width, rc.height)
        pr, pp = matcher.match(rgb, small)
        if len(pr) < 12:
            break
        pts3, ok = backproject(rc, depth, pr)
        fovs2 = [best["fov"] * k for k in (0.94, 1.0, 1.06)] if best["fov"] else fovs
        cand = None
        for fov in fovs2:
            c2, n, err = solve_pnp(pts3[ok], pp[ok] / s, w, h, fov, reproj=4.0)
            if c2 is not None and (cand is None or n > cand[1]):
                cand = (c2, n, err, fov)
        if cand is None or cand[1] < best["inliers"] * 0.5:
            break
        best.update(cam=cand[0], inliers=cand[1], err=cand[2], fov=cand[3])
    return best


def _resize(img: np.ndarray, w: int, h: int) -> np.ndarray:
    from PIL import Image

    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((w, h),
                                                                              Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


def read_meta(photos: Path) -> list[dict]:
    rows = []
    for line in (photos / "meta.jsonl").read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def cmd_align(args: argparse.Namespace) -> None:
    t0 = time.time()
    tile = load_tile(args.obj)
    caster = Caster(tile)
    bank = json.loads((args.bank / "bank.json").read_text())
    cams = bank["cams"]
    pos = np.array([c["pos"][:2] for c in cams])
    fwd = np.array([c["rot"][2] for c in cams])
    retr = Retriever() if args.retrieval == "dinov2" else None
    emb = None
    if retr is not None:
        cache = args.bank / "dinov2.npy"
        if cache.exists():
            emb = np.load(cache)
        else:
            emb = np.stack([retr.embed(_load_png(args.bank / "img" / f"{c['name']}.png"))
                            for c in cams])
            np.save(cache, emb)
    matcher = Matcher(args.matcher)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    results, done = [], set()
    res_file = out / "align.jsonl"
    if res_file.exists():  # resumable
        for line in res_file.read_text().splitlines():
            r = json.loads(line)
            done.add(r["file"])
            results.append(r)
    rows = read_meta(args.photos)
    if args.limit:
        rows = rows[: args.limit]
    with res_file.open("a") as fh:
        for k, m in enumerate(rows):
            if m["file"] in done:
                continue
            rec = {"file": m["file"], "ok": False}
            try:
                photo = load_photo(args.photos / Path(m["file"]).name, args.long_side)
                score = np.zeros(len(cams))
                gps = None
                if m.get("lat") is not None and m.get("lon") is not None:
                    gps = latlon_to_local(float(m["lat"]), float(m["lon"]), tile.centre)
                    d = np.linalg.norm(pos - gps, axis=1)
                    score -= d / args.gps_radius
                    if m.get("heading") is not None:
                        hd = math.radians(float(m["heading"]))
                        score += 0.5 * (fwd[:, 0] * math.sin(hd) + fwd[:, 1] * math.cos(hd))
                if emb is not None:
                    score += 4.0 * (emb @ retr.embed(photo))
                elif gps is None:
                    rec["reason"] = "no gps and no retrieval"
                    raise StopIteration
                order = np.argsort(-score)[: args.candidates]
                cands = []
                for i in order:
                    c = dict(cams[i])
                    c["_img"] = _load_png(args.bank / "img" / f"{c['name']}.png")
                    c["_depth"] = np.load(args.bank / "img" / f"{c['name']}_depth.npy").astype(
                        np.float32)
                    cands.append(c)
                fx = fov_from_exif(m)
                fovs = [fx] if fx else [45.0, 55.0, 65.0, 75.0]
                best = align_one(caster, matcher, photo, cands, fovs)
                if best is not None:
                    rec.update(inliers=best["inliers"], err=round(best["err"], 2),
                               seed=best["seed"], fov=round(best["fov"], 2),
                               width=photo.shape[1], height=photo.shape[0],
                               cam=best["cam"].to_json())
                    rec["ok"] = bool(best["inliers"] >= args.min_inliers
                                     and best["err"] <= args.max_err)
            except StopIteration:
                pass
            except Exception as e:  # noqa: BLE001 - one bad photo must not stop the night run
                rec["reason"] = f"{type(e).__name__}: {e}"
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            results.append(rec)
            if k % 10 == 0:
                n_ok = sum(r["ok"] for r in results)
                print(f"{k}/{len(rows)} ok={n_ok} {time.time() - t0:.0f}s", flush=True)
    n_ok = sum(r["ok"] for r in results)
    print(json.dumps({"photos": len(results), "aligned": n_ok,
                      "seconds": round(time.time() - t0, 1)}))


def _load_png(path: Path) -> np.ndarray:
    from PIL import Image

    return np.asarray(Image.open(path).convert("RGB"), np.float32) / 255.0


# ---------------------------------------------------------------- pairs


def fit_size(w: int, h: int, max_side: int, mult: int = 16) -> tuple[int, int]:
    s = max_side / max(w, h)
    return max(mult, round(w * s / mult) * mult), max(mult, round(h * s / mult) * mult)


def edge_agreement(a: np.ndarray, b: np.ndarray) -> float:
    """Correlation of gradient magnitudes: low when render and photo are misaligned."""
    def grad(x):
        g = x.mean(axis=2)
        gx = np.abs(np.diff(g, axis=1))[:-1]
        gy = np.abs(np.diff(g, axis=0))[:, :-1]
        m = gx + gy
        return (m - m.mean()) / (m.std() + 1e-6)

    ga, gb = grad(a), grad(b)
    return float((ga * gb).mean())


def cmd_pairs(args: argparse.Namespace) -> None:
    t0 = time.time()
    tile = load_tile(args.obj)
    caster = Caster(tile)
    recs = [json.loads(x) for x in (args.align / "align.jsonl").read_text().splitlines() if x]
    recs = [r for r in recs if r["ok"]]
    recs.sort(key=lambda r: (-r["inliers"], r["err"]))
    rng = np.random.default_rng(args.seed)
    hold = set(rng.choice(len(recs), size=min(args.holdout, len(recs) // 5), replace=False)
               .tolist()) if recs else set()
    train_dir, hold_dir = args.out / "train", args.out / "holdout"
    train_dir.mkdir(parents=True, exist_ok=True)
    hold_dir.mkdir(parents=True, exist_ok=True)
    rows, n_train, n_hold = [], 0, 0
    for i, r in enumerate(recs):
        cam = Camera.from_json(r["cam"])
        w, h = fit_size(cam.width, cam.height, args.size)
        cam = cam.scaled(w, h)
        rgb, depth = caster.render(cam)
        photo = _resize(load_photo(args.photos / Path(r["file"]).name, 4096), w, h)
        mesh_cover = float(np.isfinite(depth).mean())
        agree = edge_agreement(rgb, photo)
        keep = mesh_cover >= args.min_cover and agree >= args.min_edge
        row = {"file": r["file"], "inliers": r["inliers"], "err": r["err"],
               "cover": round(mesh_cover, 3), "edge": round(agree, 3), "kept": keep}
        if keep:
            is_hold = i in hold
            d = hold_dir if is_hold else train_dir
            name = f"{(n_hold if is_hold else n_train):04d}"
            _save_png(d / f"{name}_in.png", rgb)
            _save_png(d / f"{name}_out.png", photo)
            (d / f"{name}_in.txt").write_text(PROMPT)
            if is_hold:
                (d / f"{name}_cam.json").write_text(json.dumps(cam.to_json()))
                n_hold += 1
            else:
                n_train += 1
            row.update(split="holdout" if is_hold else "train", name=name)
        rows.append(row)
    doc = {"schema": "berlin-lab/restorer-pairs@1",
           "created": datetime.now(UTC).isoformat(timespec="seconds"),
           "obj": str(args.obj), "obj_sha256": _sha256(args.obj), "prompt": PROMPT,
           "size": args.size, "train": n_train, "holdout": n_hold,
           "filters": {"min_cover": args.min_cover, "min_edge": args.min_edge},
           "seconds": round(time.time() - t0, 1), "pairs": rows}
    (args.out / "pairs.json").write_text(json.dumps(doc, indent=1))
    (args.out / "prompt.txt").write_text(PROMPT)
    print(json.dumps({"train": n_train, "holdout": n_hold, "seconds": doc["seconds"]}))


# ---------------------------------------------------------------- evaluate


def cmd_evaluate(args: argparse.Namespace) -> None:
    """Score restored held-out renders against the real photos (mesh-covered pixels only)."""
    try:
        import lpips  # type: ignore
        import torch

        net = lpips.LPIPS(net="alex", verbose=False)
    except Exception:  # noqa: BLE001 - LPIPS is optional, L1 still works
        net = None
    hold = args.holdout
    names = sorted(p.name[:-7] for p in hold.glob("*_in.png"))
    variants = {"render": hold} | dict(v.split("=", 1) for v in args.variant)
    table = {}
    for label, folder in variants.items():
        folder = Path(folder)
        l1s, lps = [], []
        for n in names:
            photo = _load_png(hold / f"{n}_out.png")
            src = hold / f"{n}_in.png" if label == "render" else folder / f"{n}_in.png"
            if not src.exists():
                continue
            img = _resize(_load_png(src), photo.shape[1], photo.shape[0])
            l1s.append(float(np.abs(img - photo).mean()))
            if net is not None:
                def t(x):
                    return torch.from_numpy(x.transpose(2, 0, 1)[None] * 2 - 1).float()

                lps.append(float(net(t(img), t(photo)).item()))
        table[label] = {"n": len(l1s), "l1": round(float(np.mean(l1s)), 4) if l1s else None,
                        "lpips": round(float(np.mean(lps)), 4) if lps else None}
    print(json.dumps(table, indent=1))
    if args.out:
        args.out.write_text(json.dumps(table, indent=1))


# ---------------------------------------------------------------- cli


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="bl-restorer", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bank", help="render candidate cameras")
    b.add_argument("obj", type=Path)
    b.add_argument("--crop", type=float, nargs=4, required=True, metavar=("E0", "N0", "E1", "N1"))
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--margin", type=float, default=60.0)
    b.add_argument("--step", type=float, default=8.0)
    b.add_argument("--fov", type=float, default=65.0)
    b.add_argument("--size", type=int, default=384)
    a = sub.add_parser("align", help="register photos against the mesh")
    a.add_argument("obj", type=Path)
    a.add_argument("--bank", type=Path, required=True)
    a.add_argument("--photos", type=Path, required=True, help="folder with meta.jsonl")
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--matcher", choices=["sift", "lightglue"], default="sift")
    a.add_argument("--retrieval", choices=["gps", "dinov2"], default="gps")
    a.add_argument("--candidates", type=int, default=12)
    a.add_argument("--gps-radius", type=float, default=40.0)
    a.add_argument("--long-side", type=int, default=1024)
    a.add_argument("--min-inliers", type=int, default=40)
    a.add_argument("--max-err", type=float, default=3.0)
    a.add_argument("--limit", type=int, default=0)
    q = sub.add_parser("pairs", help="write mflux edit-training pairs")
    q.add_argument("obj", type=Path)
    q.add_argument("--align", type=Path, required=True)
    q.add_argument("--photos", type=Path, required=True)
    q.add_argument("--out", type=Path, required=True)
    q.add_argument("--size", type=int, default=1024, help="long side, multiple of 16")
    q.add_argument("--holdout", type=int, default=20)
    q.add_argument("--min-cover", type=float, default=0.6)
    q.add_argument("--min-edge", type=float, default=0.05)
    q.add_argument("--seed", type=int, default=0)
    e = sub.add_parser("evaluate", help="LPIPS/L1 of restored held-out renders vs photos")
    e.add_argument("--holdout", type=Path, required=True)
    e.add_argument("--variant", action="append", default=[], help="label=folder")
    e.add_argument("--out", type=Path)
    args = p.parse_args(argv)
    {"bank": cmd_bank, "align": cmd_align, "pairs": cmd_pairs, "evaluate": cmd_evaluate}[
        args.cmd](args)


if __name__ == "__main__":
    main()
