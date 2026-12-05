"""Generative texture detail for one block: render, enhance with AI, bake back (B-057).

Image models fail on texture atlases because the atlas is made of small islands
without image context (B-029, B-055). Here the model sees ordinary pictures of
the city instead, and the result goes back into the texture through the
geometry (same idea as Orbit2Ground, CVPR 2026):

  1. ``views``: ray-cast pictures of the block from drone-like and low oblique
     cameras (Embree via trimesh). Each view also stores its depth map.
  2. Enhance the pictures outside this tool (``scripts/detail_enhance_mac.sh``:
     SeedVR2 or FLUX.2 Klein via mflux on the Mac mini). Output size may differ;
     cameras are scaled.
  3. ``bake``: repack the block's triangles into a fresh atlas at a chosen texel
     size (xatlas). Every new texel knows its 3D point; it takes its colour from
     the views that see it, weighted towards the most frontal and closest one.
     ``--mode detail`` keeps the colours of the original and takes only the fine
     detail from the AI pictures (high-pass in image space), which limits how far
     the result can drift from reality. Texels no view sees keep the original.
     Output: an OBJ (rest of the tile untouched plus the block with its new
     texture) for ``bl-convert``, and a manifest.
  4. ``compare``: render the same cameras from two OBJs side by side.

Usage:
  bl-detail views tile.obj --crop E0 N0 E1 N1 --out work/views
  bl-detail bake tile.obj --views work/views --enhanced work/seedvr2 --out work/obj-seedvr2
  bl-detail bake tile.obj --views work/views --out work/obj-base      # no AI: same pipeline
  bl-detail compare work/obj-base/*.obj work/obj-seedvr2/*.obj --views work/views --out cmp/
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

# ---------------------------------------------------------------- mesh loading


@dataclass
class Tile:
    """Whole tile as one triangle soup in local metres (origin = ``centre``)."""

    centre: np.ndarray
    vertices: np.ndarray  # (V, 3)
    faces: np.ndarray  # (F, 3)
    uv: np.ndarray  # (V, 2), v up as trimesh loads OBJ
    material: np.ndarray  # (F,) index into textures
    textures: list[np.ndarray]  # float32 RGB 0..1
    texture_names: list[str]


def load_tile(obj: Path, centre: np.ndarray | None = None) -> Tile:
    import trimesh
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    scene = trimesh.load(obj, force="scene", process=False)
    geoms = list(scene.geometry.items())
    if centre is None:
        lo = np.min([g.bounds[0] for _, g in geoms], axis=0)
        hi = np.max([g.bounds[1] for _, g in geoms], axis=0)
        centre = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.0])
    vs, fs, uvs, mats, texs, names = [], [], [], [], [], []
    off = 0
    for i, (name, g) in enumerate(geoms):
        vs.append(np.asarray(g.vertices) - centre)
        fs.append(np.asarray(g.faces) + off)
        uvs.append(np.asarray(g.visual.uv))
        mats.append(np.full(len(g.faces), i))
        img = g.visual.material.image.convert("RGB")
        texs.append(np.asarray(img, dtype=np.float32) / 255.0)
        names.append(name)
        off += len(g.vertices)
    return Tile(centre, np.vstack(vs), np.vstack(fs), np.vstack(uvs), np.concatenate(mats),
                texs, names)


def sample_bilinear(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Sample ``img`` (H, W, C) at pixel coordinates (pixel centres at +0.5)."""
    h, w = img.shape[:2]
    x = np.clip(x - 0.5, 0, w - 1.001)
    y = np.clip(y - 0.5, 0, h - 1.001)
    x0, y0 = x.astype(np.int64), y.astype(np.int64)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    a = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    b = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return a * (1 - fy) + b * fy


def sample_texture(tile: Tile, fi: np.ndarray, bary: np.ndarray) -> np.ndarray:
    """Colour of the original texture at barycentric points of faces ``fi``."""
    uv = np.einsum("nk,nkj->nj", bary, tile.uv[tile.faces[fi]])
    out = np.zeros((len(fi), 3), dtype=np.float32)
    for m, tex in enumerate(tile.textures):
        sel = tile.material[fi] == m
        if sel.any():
            h, w = tex.shape[:2]
            out[sel] = sample_bilinear(tex, uv[sel, 0] * w, (1 - uv[sel, 1]) * h)
    return out


# ---------------------------------------------------------------- cameras


@dataclass
class Camera:
    pos: np.ndarray
    rot: np.ndarray  # rows: right, down, forward (camera -> world is rot.T)
    fov_deg: float
    width: int
    height: int

    @property
    def focal(self) -> float:
        return self.width / 2 / np.tan(np.radians(self.fov_deg) / 2)

    def to_json(self) -> dict:
        return {"pos": self.pos.round(4).tolist(), "rot": self.rot.round(6).tolist(),
                "fov_deg": self.fov_deg, "width": self.width, "height": self.height}

    @staticmethod
    def from_json(d: dict) -> Camera:
        return Camera(np.array(d["pos"]), np.array(d["rot"]), d["fov_deg"], d["width"],
                      d["height"])

    def scaled(self, width: int, height: int) -> Camera:
        return Camera(self.pos, self.rot, self.fov_deg, width, height)

    def rays(self) -> tuple[np.ndarray, np.ndarray]:
        xs, ys = np.meshgrid(np.arange(self.width) + 0.5, np.arange(self.height) + 0.5)
        d = np.stack([(xs - self.width / 2) / self.focal, (ys - self.height / 2) / self.focal,
                      np.ones_like(xs)], axis=-1).reshape(-1, 3)
        d = d @ self.rot
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        return np.broadcast_to(self.pos, d.shape).copy(), d

    def project(self, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Pixel x, y and distance along the view axis."""
        c = (pts - self.pos) @ self.rot.T
        z = c[:, 2]
        zs = np.where(z > 1e-6, z, 1e-6)
        return c[:, 0] / zs * self.focal + self.width / 2, c[:, 1] / zs * self.focal + \
            self.height / 2, z


def look_at(pos: np.ndarray, target: np.ndarray, fov: float, size: int) -> Camera:
    fwd = target - pos
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0, 0, 1.0])
    if np.linalg.norm(right) < 1e-6:  # straight down: image up = north
        right = np.array([1.0, 0, 0])
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    return Camera(pos.astype(float), np.stack([right, down, fwd]), fov, size, size)


class Caster:
    def __init__(self, tile: Tile):
        import trimesh

        if not trimesh.ray.has_embree:
            raise SystemExit("bl-detail needs Embree: pip install embreex")
        self.tile = tile
        self.mesh = trimesh.Trimesh(tile.vertices, tile.faces, process=False)
        self.ray = trimesh.ray.ray_pyembree.RayMeshIntersector(self.mesh)

    def first_hit(self, origins: np.ndarray, dirs: np.ndarray):
        idx_tri, idx_ray, loc = self.ray.intersects_id(origins, dirs, multiple_hits=False,
                                                       return_locations=True)
        return idx_tri, idx_ray, loc

    def render(self, cam: Camera) -> tuple[np.ndarray, np.ndarray]:
        """RGB (H, W, 3) float and depth along the view axis (inf where empty)."""
        import trimesh

        o, d = cam.rays()
        fi, ri, loc = self.first_hit(o, d)
        rgb = np.zeros((len(d), 3), dtype=np.float32)
        rgb[:] = (0.55, 0.68, 0.85)  # sky
        depth = np.full(len(d), np.inf, dtype=np.float32)
        if len(fi):
            tri = self.tile.vertices[self.tile.faces[fi]]
            bary = np.clip(trimesh.triangles.points_to_barycentric(tri, loc), 0, 1)
            bary /= bary.sum(axis=1, keepdims=True)
            rgb[ri] = sample_texture(self.tile, fi, bary)
            depth[ri] = (loc - cam.pos) @ cam.rot[2]
        return rgb.reshape(cam.height, cam.width, 3), depth.reshape(cam.height, cam.width)


def ground_height(caster: Caster, xy: np.ndarray) -> np.ndarray:
    o = np.column_stack([xy, np.full(len(xy), 500.0)])
    d = np.tile([0, 0, -1.0], (len(xy), 1))
    _, ri, loc = caster.first_hit(o, d)
    z = np.full(len(xy), np.nan)
    z[ri] = loc[:, 2]
    return z


def good_view(caster: Caster, cam: Camera, crop: np.ndarray, probe: int = 48) -> bool:
    """Coarse probe: little sky, mostly the block itself, nothing right in front of the lens."""
    small = cam.scaled(probe, probe)
    o, d = small.rays()
    _, ri, loc = caster.first_hit(o, d)
    if len(ri) < 0.75 * len(d):
        return False
    x0, y0, x1, y1 = crop
    inside = (loc[:, 0] >= x0) & (loc[:, 0] <= x1) & (loc[:, 1] >= y0) & (loc[:, 1] <= y1)
    dist = np.linalg.norm(loc - cam.pos, axis=1)
    return bool(inside.mean() > 0.6 and np.percentile(dist, 10) > 8)


def plan_cameras(caster: Caster, crop: np.ndarray, size: int, fov: float, seed: int = 0,
                 n_close: int = 72) -> tuple[list[Camera], list[str]]:
    """Aerial ring, close oblique views around random targets in the block, nadir grid."""
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = crop
    c = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
    span = max(x1 - x0, y1 - y0)
    zg = np.nanpercentile(ground_height(caster, rng.uniform([x0, y0], [x1, y1], (400, 2))), 10)
    cams, kinds = [], []
    for az in np.radians(np.arange(0, 360, 15)):  # 24 aerial obliques of the whole block
        p = np.array([c[0] + np.sin(az) * span * 0.9, c[1] + np.cos(az) * span * 0.9,
                      zg + span * 0.55])
        cams.append(look_at(p, np.array([*c, zg + 8]), fov, size))
        kinds.append("aerial")
    tries = 0
    while sum(k == "close" for k in kinds) < n_close and tries < n_close * 20:
        tries += 1
        t = rng.uniform([x0, y0], [x1, y1])
        tz = ground_height(caster, t[None])[0]
        if np.isnan(tz):
            continue
        az, dist = rng.uniform(0, 2 * np.pi), rng.uniform(22, 40)
        h = rng.uniform(10, 26)
        p = np.array([t[0] + np.sin(az) * dist, t[1] + np.cos(az) * dist, zg + h])
        gz = ground_height(caster, p[None, :2])[0]
        if np.isnan(gz) or p[2] - gz < 6:  # inside or too close above a building
            continue
        target = np.array([t[0], t[1], max(tz, zg) + 4])
        cam = look_at(p, target, fov, size)
        if not good_view(caster, cam, crop):
            continue
        cams.append(cam)
        kinds.append("close")
    for gx in np.linspace(x0, x1, 3):  # nadir grid for roofs
        for gy in np.linspace(y0, y1, 3):
            cams.append(look_at(np.array([gx, gy, zg + span * 0.5]), np.array([gx, gy, zg]),
                                fov, size))
            kinds.append("nadir")
    return cams, kinds


def _save_png(path: Path, rgb: np.ndarray) -> None:
    from PIL import Image

    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_views(args: argparse.Namespace) -> None:
    t0 = time.time()
    tile = load_tile(args.obj)
    crop = np.array(args.crop, dtype=float) - np.tile(tile.centre[:2], 2)
    caster = Caster(tile)
    cams, kinds = plan_cameras(caster, crop, args.size, args.fov, args.seed, args.close)
    out = args.out
    (out / "views").mkdir(parents=True, exist_ok=True)
    meta = []
    for i, (cam, kind) in enumerate(zip(cams, kinds, strict=True)):
        rgb, depth = caster.render(cam)
        name = f"view_{i:03d}"
        _save_png(out / "views" / f"{name}.png", rgb)
        np.save(out / "views" / f"{name}_depth.npy", depth.astype(np.float16))
        meta.append({"name": name, "kind": kind, **cam.to_json()})
        print(f"{name} {kind} {time.time() - t0:.0f}s", flush=True)
    doc = {
        "schema": "berlin-lab/detail-views@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "obj": str(args.obj), "obj_sha256": _sha256(args.obj),
        "centre": tile.centre.tolist(), "crop_utm": list(args.crop),
        "crop_local": crop.tolist(), "fov_deg": args.fov, "size": args.size,
        "seconds": round(time.time() - t0, 1), "views": meta,
    }
    (out / "views.json").write_text(json.dumps(doc, indent=1))
    print(json.dumps({k: doc[k] for k in ("crop_utm", "seconds")} | {"views": len(meta)}))


# ---------------------------------------------------------------- bake


@dataclass
class TexelSet:
    width: int
    height: int
    ys: np.ndarray
    xs: np.ndarray
    fi: np.ndarray  # face index into the crop face list
    bary: np.ndarray  # (N, 3)


def raster_uv(faces_uv: np.ndarray, size: tuple[int, int]) -> TexelSet:
    """Texels covered by triangles given in UV pixels (N, 3, 2), image y down."""
    from PIL import Image, ImageDraw

    w, h = size
    idmap = Image.new("I", (w, h), 0)
    draw = ImageDraw.Draw(idmap)
    for i, t in enumerate(faces_uv):
        draw.polygon([tuple(t[0]), tuple(t[1]), tuple(t[2])], fill=i + 1, outline=i + 1)
    ids = np.asarray(idmap, dtype=np.int64)
    ys, xs = np.nonzero(ids)
    fi = ids[ys, xs] - 1
    a, b, c = (faces_uv[fi, k] for k in range(3))
    p = np.column_stack([xs + 0.5, ys + 0.5])
    v0, v1, v2 = b - a, c - a, p - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    w1 = np.clip((v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den, 0, 1)
    w2 = np.clip((v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den, 0, 1)
    s = np.maximum(w1 + w2, 1)
    w1, w2 = w1 / s, w2 / s
    return TexelSet(w, h, ys, xs, fi, np.column_stack([1 - w1 - w2, w1, w2]))


def repack(vertices: np.ndarray, faces: np.ndarray, texel_m: float, max_size: int):
    """New UV layout for the block; returns (vmapping, faces, uv in pixels y down, size)."""
    import xatlas

    tpu = 1.0 / texel_m
    while True:
        atlas = xatlas.Atlas()
        atlas.add_mesh(vertices.astype(np.float32), faces.astype(np.uint32))
        po = xatlas.PackOptions()
        po.texels_per_unit = tpu
        po.padding = 3
        po.bilinear = True
        po.bruteForce = False
        atlas.generate(pack_options=po)
        if max(atlas.width, atlas.height) <= max_size:
            break
        tpu *= 0.98 * max_size / max(atlas.width, atlas.height)
    vmap, idx, uv = atlas[0]
    size = (atlas.width, atlas.height)
    uvpx = np.column_stack([uv[:, 0] * size[0], uv[:, 1] * size[1]])
    return vmap, idx, uvpx, size, 1.0 / tpu


def gaussian(img: np.ndarray, sigma: float) -> np.ndarray:
    from scipy.ndimage import gaussian_filter

    return gaussian_filter(img, sigma=(sigma, sigma, 0), mode="nearest")


def tree_faces(cen_utm: np.ndarray, trees_json: Path, margin: float = 1.25) -> np.ndarray:
    """Faces inside a tree crown of ``bl-trees`` (register plus mesh crowns, D-031).

    Image models turn the blobby mesh crowns into walls or rock (B-057), so these
    faces keep their original texture. Crowns are ellipsoids; the radius is scaled
    by ``margin`` and the crown reaches 1 m further down and up than modelled.
    """
    from berlin_lab_pipeline.georef import build_chain
    from berlin_lab_pipeline.trees import to_local

    doc = json.loads(trees_json.read_text())
    T = np.array(doc["transform"], dtype=np.float64).reshape(4, 4).T
    t = np.array(doc["trees"], dtype=np.float64)
    p = to_local(build_chain(), T, cen_utm[:, 0], cen_utm[:, 1], cen_utm[:, 2])
    out = np.zeros(len(p), dtype=bool)
    for e, n, _g, base, top, r, *_ in t:
        zc, hz = (base + top) / 2, (top - base) / 2 + 1.0
        rr = r * margin
        near = (np.abs(p[:, 0] - e) < rr) & (np.abs(p[:, 1] - n) < rr)
        q = p[near]
        inside = ((q[:, 0] - e) ** 2 + (q[:, 1] - n) ** 2) / rr**2 + ((q[:, 2] - zc) / hz) ** 2 <= 1
        out[np.nonzero(near)[0][inside]] = True
    return out


def dilate(img: np.ndarray, valid: np.ndarray, steps: int = 8) -> np.ndarray:
    """Fill a few pixels around islands so bilinear filtering and mip maps keep colours."""
    from scipy.ndimage import distance_transform_edt

    _, (iy, ix) = distance_transform_edt(~valid, return_indices=True)
    out = img[iy, ix]
    return out


def cmd_bake(args: argparse.Namespace) -> None:
    from PIL import Image

    t0 = time.time()
    vdoc = json.loads((args.views / "views.json").read_text())
    tile = load_tile(args.obj, np.array(vdoc["centre"]))
    x0, y0, x1, y1 = vdoc["crop_local"]
    # every face that reaches into the block, so a viewer can clip the base tile exactly
    # at the block outline and the patch (clipped to the inside) leaves no gap
    v = tile.vertices
    inside_v = (v[:, 0] >= x0) & (v[:, 0] <= x1) & (v[:, 1] >= y0) & (v[:, 1] <= y1)
    crop_faces = np.nonzero(inside_v[tile.faces].any(axis=1))[0]
    tri = tile.vertices[tile.faces[crop_faces]]  # (F, 3, 3)
    used, local_f = np.unique(tile.faces[crop_faces], return_inverse=True)
    local_f = local_f.reshape(-1, 3)
    _, idx, uvpx, size, texel_m = repack(tile.vertices[used], local_f, args.texel,
                                         args.max_size)
    face_uv = uvpx[idx]  # (F, 3, 2) in atlas pixels; xatlas keeps the face order
    ts = raster_uv(face_uv, size)
    pos = np.einsum("nk,nkj->nj", ts.bary, tri[ts.fi])
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    fn = np.cross(e1, e2)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    nrm = fn[ts.fi]
    orig = sample_texture(tile, crop_faces[ts.fi], ts.bary)
    trees = tree_faces(tri.mean(axis=1) + tile.centre, args.trees) if args.trees else \
        np.zeros(len(crop_faces), dtype=bool)
    print(f"atlas {size} texel {texel_m * 100:.1f} cm, {len(crop_faces)} faces, "
          f"{len(ts.ys)} texels, {time.time() - t0:.0f}s", flush=True)

    acc = np.zeros((len(pos), 3), dtype=np.float64)
    wsum = np.zeros(len(pos), dtype=np.float64)
    seen = 0
    if args.enhanced is not None:
        for v in vdoc["views"]:
            src = None
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                cands = sorted(args.enhanced.glob(f"{v['name']}*{ext}"))
                if cands:
                    src = cands[0]
                    break
            if src is None:
                continue
            cam0 = Camera.from_json(v)
            enh = np.asarray(Image.open(src).convert("RGB"), dtype=np.float32) / 255.0
            cam = cam0.scaled(enh.shape[1], enh.shape[0])
            depth = np.load(args.views / "views" / f"{v['name']}_depth.npy").astype(np.float32)
            if args.mode == "detail":
                ren = np.asarray(Image.open(args.views / "views" / f"{v['name']}.png")
                                 .convert("RGB").resize(enh.shape[1::-1], Image.BICUBIC),
                                 dtype=np.float32) / 255.0
            if args.mode == "detail":
                s = args.detail_sigma * enh.shape[1] / cam0.width
                enh = gaussian(ren, s) + (enh - gaussian(enh, s))
            px, py, z = cam.project(pos)
            ok = (z > 0.5) & (px >= 0) & (px < cam.width) & (py >= 0) & (py < cam.height)
            ii = np.nonzero(ok)[0]
            dx = np.clip((px[ii] * cam0.width / cam.width).astype(int), 0, cam0.width - 1)
            dy = np.clip((py[ii] * cam0.height / cam.height).astype(int), 0, cam0.height - 1)
            dref = depth[dy, dx]
            vis = np.abs(z[ii] - dref) < np.maximum(0.08, 0.006 * z[ii])
            ii = ii[vis]
            viewdir = cam.pos - pos[ii]
            dist = np.linalg.norm(viewdir, axis=1)
            cosang = np.einsum("ij,ij->i", viewdir / dist[:, None], nrm[ii])
            facing = cosang > 0.15
            ii, cosang, dist = ii[facing], cosang[facing], dist[facing]
            # projected texel density: frontal and near views win
            dens = cosang * (cam.focal / dist) * texel_m
            # fade out near the image border, where diffusion output is least reliable
            bx = np.minimum(px[ii], cam.width - px[ii]) / cam.width
            by = np.minimum(py[ii], cam.height - py[ii]) / cam.height
            edge = np.clip(np.minimum(bx, by) / 0.08, 0.05, 1)
            w = (np.minimum(dens, 1.5) ** args.sharpness) * edge
            col = sample_bilinear(enh, px[ii], py[ii])
            acc[ii] += w[:, None] * col
            wsum[ii] += w
            seen += 1
            print(f"{v['name']} {len(ii)} texels {time.time() - t0:.0f}s", flush=True)
    covered = (wsum > 0) & ~trees[ts.fi]  # tree crowns keep the original texture
    colour = orig.astype(np.float64).copy()
    colour[covered] = acc[covered] / wsum[covered, None]
    img = np.zeros((size[1], size[0], 3), dtype=np.float32)
    valid = np.zeros((size[1], size[0]), dtype=bool)
    img[ts.ys, ts.xs] = colour
    valid[ts.ys, ts.xs] = True
    img = dilate(img, valid)

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    stem = args.obj.stem
    tex_name = f"{stem}-detail.jpg"
    Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(
        out / tex_name, quality=93)
    write_obj(tile, args.obj, out, crop_faces, face_uv, size, tex_name, args.patch_only)
    manifest = {
        "schema": "berlin-lab/manifest@1",
        "id": str(uuid.uuid4()),
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "task": "B-057",
        "tool": "bl-detail bake",
        "input": {"obj": str(args.obj), "obj_sha256": _sha256(args.obj),
                  "views": str(args.views),
                  "enhanced": str(args.enhanced) if args.enhanced else None,
                  "enhancer": args.enhancer},
        "parameters": {"texel_m": round(texel_m, 4), "atlas": list(size), "mode": args.mode,
                       "detail_sigma": args.detail_sigma, "sharpness": args.sharpness,
                       "trees": str(args.trees) if args.trees else None},
        "result": {"crop_faces": int(len(crop_faces)), "tree_faces": int(trees.sum()),
                   "texels": int(len(ts.ys)),
                   "texels_from_views": int(covered.sum()),
                   "coverage": round(float(covered.mean()), 4), "views_used": seen,
                   "seconds": round(time.time() - t0, 1)},
        "ai_modified": args.enhanced is not None,
        "note": "Texture of the block re-baked from AI-enhanced views; generated detail is "
                "plausible, not measured." if args.enhanced else
                "Texture of the block re-baked from the original (no AI) as a fair baseline.",
    }
    (out / "build-manifest-detail.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest["result"] | manifest["parameters"]))


def clip_polygon(crop_utm: list[float]) -> dict:
    """Block outline as longitude/latitude degrees (EPSG:25833 -> WGS 84) for the viewer."""
    from pyproj import Transformer

    e0, n0, e1, n1 = crop_utm
    t = Transformer.from_crs("EPSG:25833", "EPSG:4326", always_xy=True)
    ring = [t.transform(e, n) for e, n in ((e0, n0), (e1, n0), (e1, n1), (e0, n1))]
    return {"clipPolygon": [[round(lon, 8), round(lat, 8)] for lon, lat in ring],
            "crop_utm": list(crop_utm)}


def add_clip_extras(tileset: Path, views: Path) -> None:
    """Write the block outline into a patch tileset (root extras) for the viewer."""
    vdoc = json.loads((views / "views.json").read_text())
    doc = json.loads(tileset.read_text())
    doc.setdefault("extras", {}).update(clip_polygon(vdoc["crop_utm"]))
    tileset.write_text(json.dumps(doc, indent=1))


def write_obj(tile: Tile, src_obj: Path, out: Path, crop_faces: np.ndarray,
              face_uv: np.ndarray, size: tuple[int, int], tex_name: str,
              patch_only: bool = False) -> None:
    """The block with the new texture, plus (unless ``patch_only``) the rest of the tile."""
    keep = np.zeros(len(tile.faces), dtype=bool) if patch_only else \
        np.ones(len(tile.faces), dtype=bool)
    keep[crop_faces] = False
    mtl = out / f"{src_obj.stem}.mtl"
    lines = []
    for name in ([] if patch_only else tile.texture_names):
        tex = _texture_file(src_obj, name)
        shutil.copy2(tex, out / tex.name)
        lines += [f"newmtl {name}", "Kd 1 1 1", f"map_Kd {tex.name}", ""]
    lines += ["newmtl detail", "Kd 1 1 1", f"map_Kd {tex_name}", ""]
    mtl.write_text("\n".join(lines))
    with (out / src_obj.name).open("w") as fh:
        fh.write(f"mtllib {mtl.name}\n")
        c = tile.centre
        nv = 0
        nt = 0
        for m, name in enumerate(tile.texture_names):
            sel = np.nonzero(keep & (tile.material == m))[0]
            if not len(sel):
                continue
            used = np.unique(tile.faces[sel])
            remap = np.full(len(tile.vertices), -1)
            remap[used] = np.arange(len(used))
            fh.write(f"o {name}\nusemtl {name}\n")
            v = tile.vertices[used] + c
            fh.write("".join(f"v {a:.4f} {b:.4f} {z:.4f}\n" for a, b, z in v))
            fh.write("".join(f"vt {a:.6f} {b:.6f}\n" for a, b in tile.uv[used]))
            f = remap[tile.faces[sel]] + 1 + nv
            ft = remap[tile.faces[sel]] + 1 + nt
            fh.write("".join(f"f {a}/{x} {b}/{y} {d}/{z}\n"
                             for (a, b, d), (x, y, z) in zip(f, ft, strict=True)))
            nv += len(used)
            nt += len(used)
        fh.write("o detail\nusemtl detail\n")
        tri = tile.vertices[tile.faces[crop_faces]].reshape(-1, 3) + c
        fh.write("".join(f"v {a:.4f} {b:.4f} {z:.4f}\n" for a, b, z in tri))
        uv = face_uv.reshape(-1, 2) / np.array(size)
        fh.write("".join(f"vt {a:.6f} {1 - b:.6f}\n" for a, b in uv))
        for i in range(len(crop_faces)):
            a = nv + 3 * i + 1
            t = nt + 3 * i + 1
            fh.write(f"f {a}/{t} {a + 1}/{t + 1} {a + 2}/{t + 2}\n")


def _texture_file(obj: Path, material: str) -> Path:
    """Texture file of a material from the OBJ's MTL (names as trimesh reports them)."""
    mtl_name = None
    for line in obj.read_text(errors="ignore").splitlines()[:50]:
        if line.startswith("mtllib"):
            mtl_name = line.split(maxsplit=1)[1].strip()
            break
    cur = None
    for line in (obj.parent / mtl_name).read_text().splitlines():
        parts = line.strip().split(maxsplit=1)
        if not parts:
            continue
        if parts[0] == "newmtl":
            cur = parts[1]
        elif parts[0] == "map_Kd" and cur is not None and (cur == material
                                                           or material.endswith(cur)):
            return obj.parent / parts[1]
    raise SystemExit(f"no texture for material {material} in {mtl_name}")


# ---------------------------------------------------------------- compare


def cmd_compare(args: argparse.Namespace) -> None:
    from PIL import Image, ImageDraw

    vdoc = json.loads((args.views / "views.json").read_text())
    centre = np.array(vdoc["centre"])
    casters = [Caster(load_tile(p, centre)) for p in args.objs]
    labels = args.labels or [p.parent.name for p in args.objs]
    args.out.mkdir(parents=True, exist_ok=True)
    picks = [v for v in vdoc["views"] if v["name"] in set(args.pick)] if args.pick else \
        [v for v in vdoc["views"] if v["kind"] == "close"][: args.n]
    for v in picks:
        cam = Camera.from_json(v).scaled(args.size, args.size)
        tiles = []
        for c, label in zip(casters, labels, strict=True):
            rgb, _ = c.render(cam)
            im = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))
            ImageDraw.Draw(im).rectangle([0, 0, 8 * len(label) + 12, 22], fill=(0, 0, 0))
            ImageDraw.Draw(im).text((6, 5), label, fill=(255, 255, 255))
            tiles.append(im)
        sheet = Image.new("RGB", (args.size * len(tiles), args.size))
        for i, im in enumerate(tiles):
            sheet.paste(im, (i * args.size, 0))
        sheet.save(args.out / f"{v['name']}.jpg", quality=90)
        print(v["name"], flush=True)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="bl-detail", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("views", help="render views of a block")
    v.add_argument("obj", type=Path)
    v.add_argument("--crop", type=float, nargs=4, required=True,
                   metavar=("E0", "N0", "E1", "N1"), help="block in EPSG:25833 metres")
    v.add_argument("--out", type=Path, required=True)
    v.add_argument("--size", type=int, default=1024)
    v.add_argument("--fov", type=float, default=50.0)
    v.add_argument("--close", type=int, default=72, help="number of close oblique views")
    v.add_argument("--seed", type=int, default=0)
    b = sub.add_parser("bake", help="bake (enhanced) views into a new atlas for the block")
    b.add_argument("obj", type=Path)
    b.add_argument("--views", type=Path, required=True)
    b.add_argument("--enhanced", type=Path, help="folder with enhanced images view_NNN*.png")
    b.add_argument("--enhancer", default=None, help="model name for the manifest")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--texel", type=float, default=0.05, help="target texel size in metres")
    b.add_argument("--max-size", type=int, default=8192)
    b.add_argument("--mode", choices=["full", "detail"], default="full")
    b.add_argument("--detail-sigma", type=float, default=3.0,
                   help="detail mode: blur radius in render pixels splitting colour and detail")
    b.add_argument("--patch-only", action="store_true",
                   help="write only the block: a patch over the base tileset, clipped in viewer")
    b.add_argument("--trees", type=Path,
                   help="trees.json from bl-trees: faces in tree crowns keep the original texture")
    b.add_argument("--sharpness", type=float, default=4.0,
                   help="exponent favouring the best view (higher: less blending blur)")
    x = sub.add_parser("clip", help="write the block outline into a patch tileset.json")
    x.add_argument("tileset", type=Path)
    x.add_argument("--views", type=Path, required=True)
    c = sub.add_parser("compare", help="render the same cameras from several OBJs")
    c.add_argument("objs", type=Path, nargs="+")
    c.add_argument("--views", type=Path, required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--labels", nargs="*")
    c.add_argument("--pick", nargs="*", help="view names")
    c.add_argument("--n", type=int, default=6)
    c.add_argument("--size", type=int, default=768)
    args = p.parse_args(argv)
    if args.cmd == "clip":
        add_clip_extras(args.tileset, args.views)
        return
    {"views": cmd_views, "bake": cmd_bake, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    main()
