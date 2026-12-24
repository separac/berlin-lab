"""Remove baked cast shadows from a photomesh texture using its own geometry (B-052).

The aerial photos were taken with the sun at one direction, so their cast
shadows are part of the texture. A pure image model cannot tell shadow from
dark material inside the small, unrelated islands of a texture atlas (B-029).
The geometry can: for each texel we know its 3D position, so we can ask
whether it saw the sun.

Steps:
  1. Texel geometry: rasterise every triangle into UV space, giving 3D position
     and face normal per covered texel.
  2. Sun fit: try sun directions and keep the one whose ray-cast shadow mask
     correlates best with dark texels (log luminance). That is the sun at
     capture time; with SolarCore/pvlib it also dates the flight.
  3. Mask: ray-cast all texels towards that sun (Embree via trimesh).
  4. Brighten: inside the mask multiply by the local ratio lit/shadow per colour
     channel (in linear light), estimated in a neighbourhood so different
     materials keep their brightness; soft mask edges.

Output is a copy of the OBJ with corrected textures, ready for ``bl-convert``.

Usage:
  bl-delight-geo tile.obj --out ~/berlin-lab-data/raw/mesh/tum/delit
  bl-delight-geo tile.obj --out out/ --sun 239 49     # skip the fit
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

LUMA = np.array([0.2126, 0.7152, 0.0722])


@dataclass
class Texels:
    """Covered texels of one texture: pixel coordinates, 3D position, normal, colour."""

    width: int
    height: int
    ys: np.ndarray
    xs: np.ndarray
    pos: np.ndarray
    nrm: np.ndarray


def texel_geometry(vertices: np.ndarray, faces: np.ndarray, uv: np.ndarray, size: tuple[int, int],
                   normals: np.ndarray) -> Texels:
    """Rasterise triangles in UV space (v up, as trimesh loads OBJ) and interpolate positions."""
    from PIL import Image, ImageDraw

    w, h = size
    px = np.column_stack([uv[:, 0] * w, (1 - uv[:, 1]) * h])
    idmap = Image.new("I", (w, h), 0)
    draw = ImageDraw.Draw(idmap)
    for i, f in enumerate(faces):
        draw.polygon([tuple(px[f[0]]), tuple(px[f[1]]), tuple(px[f[2]])], fill=i + 1)
    ids = np.asarray(idmap, dtype=np.int64)
    ys, xs = np.nonzero(ids)
    fi = ids[ys, xs] - 1
    a, b, c = (px[faces[fi, k]] for k in range(3))
    p = np.column_stack([xs + 0.5, ys + 0.5])
    v0, v1, v2 = b - a, c - a, p - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    w1 = np.clip((v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den, 0, 1)
    w2 = np.clip((v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den, 0, 1)
    s = np.maximum(w1 + w2, 1)  # pixels on edges fall slightly outside; clamp onto the triangle
    w1, w2 = w1 / s, w2 / s
    w0 = 1 - w1 - w2
    pos = (w0[:, None] * vertices[faces[fi, 0]] + w1[:, None] * vertices[faces[fi, 1]]
           + w2[:, None] * vertices[faces[fi, 2]])
    return Texels(w, h, ys, xs, pos, normals[fi])


def sun_vector_enu(azimuth: float, elevation: float) -> np.ndarray:
    """Unit vector towards the sun in East-North-Up (same convention as SolarCore)."""
    az, el = np.radians(azimuth), np.radians(elevation)
    return np.array([np.sin(az) * np.cos(el), np.cos(az) * np.cos(el), np.sin(el)])


class ShadowCaster:
    """Ray casts against the whole tile. Coordinates are local (centred) metres, Z up."""

    def __init__(self, vertices: np.ndarray, faces: np.ndarray):
        import trimesh

        mesh = trimesh.Trimesh(vertices, faces, process=False)
        if not trimesh.ray.has_embree:
            raise SystemExit("bl-delight-geo needs Embree: pip install embreex")
        self.intersector = trimesh.ray.ray_pyembree.RayMeshIntersector(mesh)

    def shadowed(self, pos: np.ndarray, nrm: np.ndarray, sun: np.ndarray, eps: float = 0.08,
                 chunk: int = 1_000_000) -> np.ndarray:
        """True where the texel faces away from the sun or something blocks the ray."""
        out = np.empty(len(pos), dtype=bool)
        for i in range(0, len(pos), chunk):
            p, n = pos[i:i + chunk], nrm[i:i + chunk]
            origins = p + n * eps + sun * eps
            dirs = np.broadcast_to(sun, origins.shape).copy()
            out[i:i + chunk] = self.intersector.intersects_any(origins, dirs) | (n @ sun <= 0.02)
        return out


def fit_sun(caster: ShadowCaster, pos: np.ndarray, nrm: np.ndarray, rgb: np.ndarray,
            grid_to_enu: float = 0.0, samples: int = 80_000, seed: int = 0) -> dict:
    """Sun direction whose shadow mask best matches dark texels (most negative correlation).

    ``grid_to_enu``: rotation in degrees from the data's grid north to true north
    (UTM meridian convergence); the result is a true azimuth.
    """
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(pos), min(samples, len(pos)), replace=False)
    p, n = pos[idx], nrm[idx]
    lum = np.log(0.02 + rgb[idx] @ LUMA)

    def score(az: float, el: float) -> float:
        sun = sun_vector_enu(az - grid_to_enu, el)
        sh = caster.shadowed(p, n, sun)
        if sh.all() or not sh.any():
            return 0.0
        return float(np.corrcoef(sh.astype(float), lum)[0, 1])

    coarse = [(score(az, el), az, el) for el in range(10, 75, 5) for az in range(0, 360, 10)]
    _, az0, el0 = min(coarse)
    fine = [(score(az, el), az, el)
            for el in np.arange(max(5, el0 - 5), min(85, el0 + 5) + 0.1, 1.0)
            for az in np.arange(az0 - 10, az0 + 10.1, 1.0)]
    r, az, el = min(fine)
    return {"azimuth": float(az % 360), "elevation": float(el), "correlation": r,
            "coarse_best": [float(az0), float(el0)], "samples": int(len(idx))}


LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def cap_gain(gain: np.ndarray, max_gain: float) -> np.ndarray:
    """Limit the brightness of a gain (..., 3) without touching its colour.

    Shadows of the Berlin flight need about three times more red than blue. A limit per channel
    held back red and green only, which left shaded facades blue (B-087).
    """
    gain = np.maximum(gain, 1e-3)
    luma = gain @ LUMA
    return gain * (np.clip(luma, 1.0, max_gain) / luma)[..., None]


def _smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def neutralise(lin: np.ndarray, lit_colour: np.ndarray, shadow_gain: np.ndarray,
               valid: np.ndarray) -> np.ndarray:
    """Take the blue of the sky out of shade that the ray cast could not see, in place.

    The photomesh closes colonnades and arcades to a flat wall, so the geometry calls them
    sunlit although the picture shows shade. Such texels are dark and as blue as the measured
    shadows of the same flight. Only the colour changes; brightness stays, because deep shade
    belongs to a colonnade. Much bluer things (tarpaulins, signs) keep their colour. Returns the
    weight per texel.
    """
    from scipy.ndimage import gaussian_filter

    shift = float(np.log(shadow_gain[0] / shadow_gain[2]))
    if shift < 0.2:
        return np.zeros(valid.shape, np.float32)
    red, blue = (gaussian_filter(lin[..., c], 1.5) + 1e-3 for c in (0, 2))
    cast = np.log(blue / red)
    excess = cast - float(np.log(lit_colour[2] / lit_colour[0]))
    luma = lin @ LUMA
    w = (_smoothstep(0.35 * shift, 0.8 * shift, excess)
         * (1 - _smoothstep(1.5 * shift, 2.0 * shift, excess))
         * (1 - _smoothstep(0.35, 0.8, luma / float(lit_colour @ LUMA))) * valid)
    power = w * np.clip(cast / shift, 0, 1.3)  # to grey, not on to the warm tone of lit walls
    for c in range(3):
        lin[..., c] *= np.exp(power * float(np.log(shadow_gain[c])))
    lin *= (luma / np.maximum(lin @ LUMA, 1e-6))[..., None]
    return w


def block_mean(a: np.ndarray, k: int) -> np.ndarray:
    """Mean over k x k blocks; edges are repeated where the size is no multiple of k."""
    if k == 1:
        return a
    h, w = a.shape
    a = np.pad(a, ((0, -h % k), (0, -w % k)), mode="edge")
    return a.reshape(a.shape[0] // k, k, a.shape[1] // k, k).mean(axis=(1, 3))


def brighten_shadows(img: np.ndarray, valid: np.ndarray, mask: np.ndarray, sigma: float,
                     max_gain: float = 4.0) -> tuple[np.ndarray, list[float]]:
    """Multiply shadowed texels by the local lit/shadow ratio (linear light, per channel).

    img: HxWx3 sRGB in 0..1; valid/mask: HxW in {0,1}. Returns new image and the
    global per-channel gain used where the neighbourhood has no lit or no shadow texels.
    The gain varies over ``sigma`` texels, so it is worked out on a coarser grid.
    """
    from PIL import Image
    from scipy.ndimage import gaussian_filter

    def blur(a: np.ndarray, s: float) -> np.ndarray:
        return gaussian_filter(a, s, mode="nearest")

    h, w = mask.shape
    k = max(1, int(sigma // 6))
    lin = np.power(img, 2.2, dtype=np.float32)
    lit = valid * (1 - mask)
    sh_b, lit_b = mask.astype(bool), lit.astype(bool)
    lit_colour, gl = np.ones(3, np.float32), np.ones(3, np.float32)
    if sh_b.any() and lit_b.any():
        lit_colour = np.array([np.median(lin[..., c][lit_b]) for c in range(3)], np.float32)
        gl = lit_colour / np.array([max(np.median(lin[..., c][sh_b]), 1e-4) for c in range(3)],
                                   np.float32)
    gl = cap_gain(gl, max_gain)
    wl, ws = (blur(block_mean(m, k), sigma / k) for m in (lit, mask))
    conf = np.clip(np.minimum(wl, ws) * 4, 0, 1)[..., None]
    lm, sm = (np.stack([blur(block_mean(lin[..., c] * m, k), sigma / k) for c in range(3)], -1)
              / np.maximum(n, 1e-4)[..., None] for m, n in ((lit, wl), (mask, ws)))
    gain = conf * cap_gain(lm / np.maximum(sm, 1e-4), max_gain) + (1 - conf) * gl
    soft = np.clip(blur(mask, 1.2) / np.maximum(blur(valid, 1.2), 1e-3), 0, 1) * valid
    for c in range(3):
        g = np.asarray(Image.fromarray(gain[..., c].astype(np.float32)).resize(
            (gain.shape[1] * k, gain.shape[0] * k), Image.Resampling.BILINEAR))[:h, :w]
        lin[..., c] *= 1 + (g - 1) * soft
    neutralise(lin, np.maximum(lit_colour, 1e-4), gl, valid)
    return np.clip(lin, 0, 1) ** (1 / 2.2), [float(x) for x in gl]


def meridian_convergence(east: float, north: float) -> float:
    """Degrees between UTM 33N grid north and true north at a point (EPSG:25833)."""
    from pyproj import Proj

    return float(Proj("EPSG:25833").get_factors(*Proj("EPSG:25833")(east, north, inverse=True))
                 .meridian_convergence)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def delight(obj: Path, out: Path, sun: tuple[float, float] | None = None,
            max_gain: float = 4.0) -> dict:
    import trimesh
    from PIL import Image

    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    scene = trimesh.load(obj, force="scene", process=False)
    geoms = list(scene.geometry.values())
    allv = np.vstack([g.vertices for g in geoms])
    centre = (allv.min(axis=0) + allv.max(axis=0)) / 2  # float32 ray casting needs small numbers
    offsets = np.cumsum([0] + [len(g.vertices) for g in geoms])
    faces = np.vstack([g.faces + o for g, o in zip(geoms, offsets[:-1], strict=True)])
    caster = ShadowCaster(allv - centre, faces)
    convergence = meridian_convergence(centre[0], centre[1])

    textures = []
    for g in geoms:
        img = g.visual.material.image
        tx = texel_geometry(g.vertices - centre, g.faces, g.visual.uv, img.size, g.face_normals)
        rgb = np.asarray(img.convert("RGB"), dtype=np.float32) / 255
        textures.append((g, img, tx, rgb))

    if sun is None:
        g, img, tx, rgb = max(textures, key=lambda t: len(t[2].pos))
        fit = fit_sun(caster, tx.pos, tx.nrm, rgb[tx.ys, tx.xs], grid_to_enu=convergence)
        sun = (fit["azimuth"], fit["elevation"])
    else:
        fit = {"azimuth": sun[0], "elevation": sun[1], "given": True}
    sun_grid = sun_vector_enu(sun[0] - convergence, sun[1])

    report = []
    for g, img, tx, rgb in textures:
        t = time.time()
        sh = caster.shadowed(tx.pos, tx.nrm, sun_grid)
        valid = np.zeros((tx.height, tx.width), np.float32)
        valid[tx.ys, tx.xs] = 1
        mask = np.zeros_like(valid)
        mask[tx.ys, tx.xs] = sh
        res, gl = brighten_shadows(rgb, valid, mask, sigma=max(6.0, 24 * tx.width / 4096),
                                   max_gain=max_gain)
        name = Path(getattr(img, "filename", "") or f"{g.visual.material.name}.jpg").name
        Image.fromarray((res * 255 + 0.5).astype(np.uint8)).save(out / name, quality=92)
        mask_png = out / f"{Path(name).stem}.shadowmask.png"
        Image.fromarray((mask * 255).astype(np.uint8)).save(mask_png)
        report.append({"texture": name, "size": [tx.width, tx.height], "texels": int(len(sh)),
                       "shadow_fraction": round(float(sh.mean()), 4),
                       "global_gain_linear": [round(x, 3) for x in gl],
                       "seconds": round(time.time() - t, 1)})

    # Copy OBJ and MTL so bl-convert finds the corrected textures next to them.
    shutil.copy2(obj, out / obj.name)
    for mtl in obj.parent.glob("*.mtl"):
        shutil.copy2(mtl, out / mtl.name)

    manifest = {
        "schema": "berlin-lab/build-manifest@1",
        "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "delight_geo (B-052)",
        "input": {"file": obj.name, "sha256": _sha256(obj)},
        "ai_modified": False,
        "texture_modified": "baked cast shadows brightened from a geometry ray-cast mask",
        "sun_at_capture": fit,
        "meridian_convergence_deg": round(convergence, 4),
        "parameters": {"max_gain": max_gain, "gain_limit": "luma",
                       "neutralised": "dark sky-blue texels", "ray_eps_m": 0.08},
        "textures": report,
        "tools": {"trimesh": trimesh.__version__, "numpy": np.__version__,
                  "pillow": Image.__version__ if hasattr(Image, "__version__") else None},
        "seconds": round(time.time() - t0, 1),
    }
    text = json.dumps(manifest, indent=2) + "\n"
    (out / "delight-manifest.json").write_text(text, encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("obj", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--sun", type=float, nargs=2, metavar=("AZ", "EL"), default=None,
                   help="sun azimuth and elevation at capture time in degrees (skips the fit)")
    p.add_argument("--max-gain", type=float, default=4.0)
    a = p.parse_args(argv)
    m = delight(a.obj, a.out, tuple(a.sun) if a.sun else None, a.max_gain)
    print(json.dumps({"sun_at_capture": m["sun_at_capture"], "seconds": m["seconds"]}, indent=2))


if __name__ == "__main__":
    main()
