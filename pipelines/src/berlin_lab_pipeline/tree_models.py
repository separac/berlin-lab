"""Tree models for the hybrid block: branches plus leaf cards, shaped by the canopy (B-058).

The photomesh melts trees into blobs that are fused with the ground; ellipsoids
(B-034) are fine as shadow casters but look like lollipops. This step grows one
model per crown from ``bl-hybrid canopy``:

* envelope: crown base to measured height; horizontal radius per 45° sector from
  the orthophoto crown outline, so leaning and squeezed crowns keep their shape;
* branches: space colonisation (Runions et al. 2007) towards attraction points in
  the envelope, radii by the pipe model, tubes with 3 to 7 sides; with the laser
  scan 2025 in ``canopy.json`` (B-059) the attraction points are the leaf-off echoes
  of the crown, so trunk foot, crown base and branch layout are measured;
* leaves: alpha-masked cards (leaf clusters drawn procedurally into one atlas) at
  the outer twigs, tinted per tree with the sunlit crown colour of the orthophoto;
  normals point away from the crown centre, so the crown shades like a volume.

Output: two 3D Tiles tilesets (``wood/`` and ``leaves/``, glTF with meshopt) in
EPSG:25833+7837 like the other tiles, plus a build manifest with numbers per tree.

Usage:
  bl-tree-models hy/canopy.json --canopy-npz hy/canopy.npz --out hy/tree-models --meshopt
"""

from __future__ import annotations

import argparse
import json
import time
import uuid
import zlib
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

ATLAS = 1024  # leaf atlas size, 2 x 2 cluster cells
BARK = (0.055, 0.045, 0.036)  # linear base colour of bark (glTF factors are linear)


# ---------------------------------------------------------------- leaf atlas


def leaf_atlas(seed: int = 7, size: int = ATLAS):
    """RGBA image with four leaf clusters (2 x 2 cells) on transparent background."""
    from PIL import Image, ImageDraw, ImageFilter

    rng = np.random.default_rng(seed)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    cell = size // 2
    for ci in range(4):
        ox, oy = (ci % 2) * cell, (ci // 2) * cell
        layer = Image.new("RGBA", (cell, cell), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        c = cell / 2
        # twigs first
        for _ in range(5):
            a = rng.uniform(0, 2 * np.pi)
            ln = rng.uniform(0.25, 0.45) * cell
            d.line([(c, c), (c + np.cos(a) * ln, c + np.sin(a) * ln)], fill=(70, 55, 40, 255),
                   width=3)
        n = 110
        for i in range(n):
            depth = i / n  # later leaves lie on top and are lit more
            r = cell * 0.44 * np.sqrt(rng.uniform(0.0, 1))
            a = rng.uniform(0, 2 * np.pi)
            px, py = c + np.cos(a) * r, c + np.sin(a) * r
            ln = cell * rng.uniform(0.07, 0.11)
            wd = ln * rng.uniform(0.45, 0.6)
            rot = rng.uniform(0, 2 * np.pi)
            t = np.linspace(0, 2 * np.pi, 14, endpoint=False)
            # leaf outline: pointed ellipse
            lx = ln * np.cos(t) * (1 + 0.15 * np.cos(t))
            ly = wd * np.sin(t) * (1 - 0.35 * np.abs(np.cos(t)) ** 3)
            xs = px + lx * np.cos(rot) - ly * np.sin(rot)
            ys = py + lx * np.sin(rot) + ly * np.cos(rot)
            light = 0.55 + 0.45 * depth + rng.normal(0, 0.06)
            base = np.array([150, 190, 105]) * light + rng.normal(0, 9) + rng.normal(0, 3, 3)
            col = tuple(int(v) for v in np.clip(base, 0, 255)) + (255,)
            d.polygon(list(zip(xs.tolist(), ys.tolist(), strict=True)), fill=col)
            # midrib
            d.line([(px - np.cos(rot) * ln * 0.8, py - np.sin(rot) * ln * 0.8),
                    (px + np.cos(rot) * ln * 0.8, py + np.sin(rot) * ln * 0.8)],
                   fill=tuple(int(v * 0.8) for v in col[:3]) + (255,), width=1)
        layer = layer.filter(ImageFilter.SMOOTH)
        if ci >= 2:  # bottom row: the same clusters in the shade of the crown (inner leaves)
            arr = np.asarray(layer).astype(np.float32)
            arr[..., :3] *= np.array([0.42, 0.48, 0.42])
            layer = Image.fromarray(arr.astype(np.uint8))
        img.alpha_composite(layer, (ox, oy))
    # bleed colour into transparent pixels so mipmaps do not darken the edges
    arr = np.asarray(img).copy()
    a = arr[..., 3] > 0
    top = np.zeros_like(a)
    top[: size // 2] = True  # sunlit cells set the tint reference
    mean = arr[a & top][:, :3].mean(axis=0)
    arr[~a, :3] = mean.astype(np.uint8)
    return Image.fromarray(arr), mean / 255.0


# ---------------------------------------------------------------- growth


def crown_radius_at(sectors: np.ndarray, ang: np.ndarray) -> np.ndarray:
    """Interpolated crown radius for angles (sector k spans -pi + k pi/4 .. +pi/4)."""
    k = (ang + np.pi) / (np.pi / 4) - 0.5
    k0 = np.floor(k).astype(int) % 8
    f = k - np.floor(k)
    return sectors[k0] * (1 - f) + sectors[(k0 + 1) % 8] * f


def envelope_points(rng, n: int, base: float, top: float, sectors: np.ndarray) -> np.ndarray:
    """Attraction points in a dome-shaped crown, denser towards the outside."""
    pts = []
    cz = base + (top - base) * 0.45
    hz_up, hz_dn = top - cz, cz - base
    while sum(len(p) for p in pts) < n:
        m = n * 3
        q = rng.uniform(-1, 1, (m, 3))
        rr = np.linalg.norm(q, axis=1)
        q = q[(rr <= 1) & (rr > 0.35)]
        ang = np.arctan2(q[:, 1], q[:, 0])
        rad = crown_radius_at(sectors, ang) * 0.92
        z = np.where(q[:, 2] > 0, q[:, 2] * hz_up, q[:, 2] * hz_dn)
        # flatter bottom, rounder top
        shrink = np.where(q[:, 2] < 0, 1 - 0.35 * q[:, 2] ** 2, 1 - 0.15 * q[:, 2] ** 2)
        pts.append(np.column_stack([q[:, 0] * rad * shrink, q[:, 1] * rad * shrink, cz + z]))
    return np.vstack(pts)[:n]


def laser_attractors(rng, xyz: np.ndarray, base: float, voxel: float = 0.35,
                     max_n: int = 2600) -> np.ndarray:
    """Attraction points from leaf-off laser echoes (relative to the trunk foot).

    Without leaves the pulses hit branches, so growing towards them follows the real
    branch structure. Voxel thinning keeps one point per ``voxel``; points below the
    crown base belong to the trunk and are left out."""
    p = xyz[xyz[:, 2] > base * 0.9]
    if not len(p):
        return p
    key = np.floor(p / voxel).astype(np.int64)
    _, first = np.unique(key, axis=0, return_index=True)
    p = p[first]
    if len(p) > max_n:
        p = p[rng.choice(len(p), max_n, replace=False)]
    return p


def grow(rng, height: float, base: float, sectors: np.ndarray, conifer: bool = False,
         laser: np.ndarray | None = None, step_scale: float = 1.0, max_attr: int = 1600):
    """Space colonisation; returns node positions (relative to trunk foot) and parents.

    ``laser``: measured attraction points (see :func:`laser_attractors`); the crown
    envelope then only adds a thin outer layer for the leaf mass. ``step_scale`` and
    ``max_attr`` coarsen the skeleton for the light near level of large areas."""
    from scipy.spatial import cKDTree

    radius = float(np.mean(sectors))
    vol = 4 / 3 * np.pi * radius ** 2 * (height - base) / 2
    n_attr = int(np.clip(vol * 0.5, min(350, max_attr), max_attr))
    if laser is not None and len(laser) >= 60:
        shell = envelope_points(rng, max(80, n_attr // 4), base, height, sectors)
        attr = np.vstack([laser, shell])
    else:
        attr = envelope_points(rng, n_attr, base, height, sectors)
    step = np.clip(height * 0.03, 0.35, 0.8) * step_scale
    di, dk = step * 6, step * 1.6
    lean = rng.normal(0, 0.03, 2)
    nodes = [np.zeros(3)]
    parents = [-1]
    # trunk up to the crown base
    k = max(2, int(base / step))
    for i in range(1, k + 1):
        p = np.array([lean[0] * i * step, lean[1] * i * step, i * step * base / (k * step)])
        nodes.append(p)
        parents.append(len(nodes) - 2)
    alive = np.ones(len(attr), dtype=bool)
    for _ in range(120 if laser is not None else 90):
        arr = np.array(nodes)
        tree = cKDTree(arr)
        a = attr[alive]
        if not len(a):
            break
        d, j = tree.query(a, distance_upper_bound=di)
        ok = np.isfinite(d)
        if not ok.any():
            break
        grow_dir: dict[int, np.ndarray] = {}
        for p, node in zip(a[ok], j[ok], strict=True):
            v = p - arr[node]
            v /= max(np.linalg.norm(v), 1e-6)
            grow_dir[node] = grow_dir.get(node, 0) + v
        added = 0
        for node, v in grow_dir.items():
            v = v / max(np.linalg.norm(v), 1e-6) + np.array([0, 0, 0.12])
            v /= np.linalg.norm(v)
            q = arr[node] + v * step
            nodes.append(q)
            parents.append(node)
            added += 1
        arr = np.array(nodes)
        tree = cKDTree(arr)
        d2, _ = tree.query(attr, distance_upper_bound=dk)
        alive &= ~np.isfinite(d2)
        if not added:
            break
    return np.array(nodes), np.array(parents)


def pipe_radii(parents: np.ndarray, trunk_r: float, tip_r: float = 0.018,
               exponent: float = 2.4) -> np.ndarray:
    """Branch radii from the tips down (pipe model), scaled to the trunk radius."""
    n = len(parents)
    children = np.zeros(n, dtype=int)
    for p in parents[1:]:
        children[p] += 1
    r = np.full(n, tip_r)
    acc = np.zeros(n)
    # parents always come before children, so go backwards
    for i in range(n - 1, 0, -1):
        if children[i] == 0:
            acc[i] = tip_r ** exponent
        r[i] = acc[i] ** (1 / exponent)
        acc[parents[i]] += acc[i]
    r[0] = acc[0] ** (1 / exponent) if acc[0] > 0 else trunk_r
    scale = trunk_r / max(r[0], 1e-6)
    return np.maximum(r * min(scale, 1.0) if scale < 1 else r * scale ** 0.5, tip_r)


def tubes(nodes: np.ndarray, parents: np.ndarray, radii: np.ndarray, min_r: float = 0.025):
    """Vertices, faces, normals of tapered tubes along every node -> parent segment."""
    vs, fs, ns = [], [], []
    off = 0
    for i in range(1, len(nodes)):
        r1 = radii[i]
        if r1 < min_r:
            continue
        p0, p1 = nodes[parents[i]], nodes[i]
        r0 = radii[parents[i]]
        axis = p1 - p0
        ln = np.linalg.norm(axis)
        if ln < 1e-4:
            continue
        axis /= ln
        sides = 7 if r1 > 0.15 else 5 if r1 > 0.05 else 3
        ref = np.array([0, 0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0, 0])
        u = np.cross(axis, ref)
        u /= np.linalg.norm(u)
        w = np.cross(axis, u)
        t = np.linspace(0, 2 * np.pi, sides, endpoint=False)
        ring = np.outer(np.cos(t), u) + np.outer(np.sin(t), w)
        vs.append(np.vstack([p0 + ring * r0, p1 + ring * r1]))
        ns.append(np.vstack([ring, ring]))
        a = np.arange(sides)
        b = (a + 1) % sides
        fs.append(np.vstack([np.column_stack([a, b, a + sides]),
                             np.column_stack([b, b + sides, a + sides])]) + off)
        off += 2 * sides
    if not vs:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=int), np.zeros((0, 3))
    return np.vstack(vs), np.vstack(fs), np.vstack(ns)


def leaf_cards(rng, nodes: np.ndarray, radii: np.ndarray, height: float, centre: np.ndarray,
               extent: tuple[float, float] = (5.0, 5.0), max_r: float = 0.06,
               extra: float = 0.7, inner_from: float = 0.25, cards: int | None = None,
               cover: float = 1.0):
    """Quads at the outer twigs: vertices, faces, uvs, normals.

    ``extra``: chance of a second card per twig; ``inner_from``: relative depth from
    which cards take the shaded clusters. Laser-grown crowns have twigs all through
    the volume, so they use fewer extra cards and shade only the core. ``cards`` sets
    the number of cards (no extra ones): with fewer twigs some twigs carry several,
    with more twigs a sample carries larger cards so the crown keeps its cover.
    ``cover``: factor on the card size."""
    tips = np.nonzero(radii < max_r)[0]
    tips = tips[nodes[tips, 2] > 1.5]
    size = np.clip(height / 20, 0.6, 1.3) * 1.9 * cover
    if cards is not None and len(tips):
        if len(tips) > cards:
            size *= min(np.sqrt(len(tips) / cards), 3.0)
        tips = rng.choice(tips, cards, replace=len(tips) < cards)
        extra = 0.0
    vs, fs, uvs, ns = [], [], [], []
    cells = np.array([[0, 0.5], [0.5, 0.5], [0, 0], [0.5, 0]])  # uv origin per cell (v up)
    for i in tips:
        for _ in range(1 + int(rng.random() < extra)):
            c = nodes[i] + rng.normal(0, size * 0.3, 3)
            out = c - centre
            out /= max(np.linalg.norm(out), 1e-6)
            nrm = out * 0.6 + rng.normal(0, 0.5, 3) + np.array([0, 0, 0.3])
            nrm /= np.linalg.norm(nrm)
            ref = np.array([0, 0, 1.0]) if abs(nrm[2]) < 0.9 else np.array([1.0, 0, 0])
            u = np.cross(nrm, ref)
            u /= np.linalg.norm(u)
            w = np.cross(nrm, u)
            rot = rng.uniform(0, 2 * np.pi)
            u, w = u * np.cos(rot) + w * np.sin(rot), -u * np.sin(rot) + w * np.cos(rot)
            s = size * rng.uniform(0.8, 1.2) / 2
            q = np.array([c - u * s - w * s, c + u * s - w * s, c + u * s + w * s,
                          c - u * s + w * s])
            # cards deep inside the crown take the shaded clusters (cheap ambient occlusion)
            depth = 1 - np.linalg.norm((c - centre) / np.array([extent[0], extent[0],
                                                                 extent[1]]))
            inner = depth > inner_from + 0.15 * rng.random()
            o = cells[2 + rng.integers(2)] if inner else cells[rng.integers(2)]
            uv = o + np.array([[0, 0], [0.5, 0], [0.5, 0.5], [0, 0.5]])
            base = len(vs) * 4
            vs.append(q)
            uvs.append(uv)
            # shading normal: away from the crown centre, a little up
            sn = out + np.array([0, 0, 0.35])
            ns.append(np.tile(sn / np.linalg.norm(sn), (4, 1)))
            fs.append(np.array([[base, base + 1, base + 2], [base, base + 2, base + 3]]))
    if not vs:
        return (np.zeros((0, 3)), np.zeros((0, 3), dtype=int), np.zeros((0, 2)),
                np.zeros((0, 3)))
    return np.vstack(vs), np.vstack(fs), np.vstack(uvs), np.vstack(ns)


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def crown_tint(npz, tree: dict, atlas_mean: np.ndarray) -> np.ndarray:
    """Linear base colour factor that brings the atlas to the sunlit crown colour of the
    orthophoto (the atlas is drawn bright, so the factor stays at or below one)."""
    lab = npz["crowns"] == tree["label"]
    if lab.sum() < 10:
        return np.full(3, 0.6)
    rgb = npz["rgb"][lab].astype(np.float64) / 255.0
    lum = rgb.mean(axis=1)
    lit = rgb[lum >= np.percentile(lum, 60)].mean(axis=0)
    tint = srgb_to_linear(lit) / np.maximum(srgb_to_linear(atlas_mean), 1e-3)
    if tint.max() > 1:
        tint = tint / tint.max()
    return np.clip(tint, 0.05, 1.0)


def plausible_tints(tints: dict, atlas_mean: np.ndarray) -> dict:
    """Crowns that lie in a building shadow on the orthophoto come out dark and blue.
    Those (leaf colour darker than 60 % of the block median, or bluer than green)
    take the median tint of the block."""
    if not tints:
        return tints
    keys = list(tints)
    arr = np.array([tints[k] for k in keys])
    leaf = arr * srgb_to_linear(atlas_mean)
    lum = leaf.mean(axis=1)
    med = np.median(arr, axis=0)
    out = {}
    for k, v, c, lv in zip(keys, arr, leaf, lum, strict=True):
        out[k] = med if (lv < 0.6 * np.median(lum) or c[2] > c[1]) else v
    return out


# ---------------------------------------------------------------- build


def gltf_dedup(glb: Path) -> None:
    """Merge identical textures and materials with glTF Transform (in place)."""
    import shutil
    import subprocess

    from berlin_lab_pipeline import REPO_ROOT

    npx = shutil.which("npx")
    if npx is None:
        return
    tmp = glb.with_name(glb.stem + ".dedup.glb")
    subprocess.run([npx, "--no-install", "gltf-transform", "dedup", str(glb.resolve()),
                    str(tmp.resolve())], cwd=REPO_ROOT, check=True, capture_output=True)
    tmp.replace(glb)


def tree_laser(als: dict | None, npz, tree: dict, foot_local: np.ndarray) -> np.ndarray | None:
    """Laser points of one crown relative to its trunk foot, or None."""
    if als is None or npz is None or "crown_base" not in tree:
        return None
    from berlin_lab_pipeline.hybrid import Grid, tree_points

    grid = Grid.from_arrays(npz)
    xyz = tree_points(als, grid, npz["crowns"] == tree["label"], float(npz["als_offset"]),
                      npz["ground"], npz["buildings"])
    return xyz - foot_local if len(xyz) else None


def build(canopy_json: Path, canopy_npz: Path | None, out: Path, meshopt: bool = False,
          allow_ballpark: bool = False, use_als: bool = True) -> dict:
    import trimesh
    from trimesh.visual import TextureVisuals
    from trimesh.visual.material import PBRMaterial

    from berlin_lab_pipeline.convert_obj import meshopt_compress, write_tile
    from berlin_lab_pipeline.georef import build_chain

    t0 = time.time()
    doc = json.loads(canopy_json.read_text())
    centre = np.array(doc["centre_utm"])
    npz = dict(np.load(canopy_npz)) if canopy_npz else None
    als_doc = doc.get("als") if use_als else None
    als = dict(np.load(als_doc["points"])) if als_doc else None
    atlas, atlas_mean = leaf_atlas()
    out.mkdir(parents=True, exist_ok=True)
    scene = trimesh.Scene()
    bark_v, bark_f, bark_n = [], [], []
    boff = 0
    rows = []
    tris = 0
    tints = plausible_tints({t["label"]: crown_tint(npz, t, atlas_mean)
                             for t in doc["trees"]}, atlas_mean) if npz is not None else {}
    for t in doc["trees"]:
        rng = np.random.default_rng(zlib.crc32(str(t["id"]).encode()))
        h = float(t["height"])
        base = float(t["crown_base"]) if als is not None and "crown_base" in t else \
            max(2.5, 0.3 * h)
        sectors = np.array(t.get("sectors") or [t["crown_radius"]] * 8, dtype=float)
        sectors = np.clip(sectors, 1.0, None)
        foot_local = np.array([t["x"], t["y"], t["ground"] - 0.3])
        rel = tree_laser(als, npz, t, foot_local)
        laser = laser_attractors(rng, rel, base) if rel is not None else None
        nodes, parents = grow(rng, h, base, sectors, t.get("conifer", False), laser)
        trunk_r = np.clip(0.012 * h + 0.08, 0.12, 0.5)
        radii = pipe_radii(parents, trunk_r)
        foot = np.array([t["x"] + centre[0], t["y"] + centre[1], t["ground"] - 0.3])
        v, f, n = tubes(nodes, parents, radii)
        bark_v.append(v + foot)
        bark_f.append(f + boff)
        bark_n.append(n)
        boff += len(v)
        crown_c = np.array([0, 0, base + (h - base) * 0.45])
        dense = laser is not None and len(laser) >= 60
        lv, lf, luv, ln = leaf_cards(rng, nodes, radii, h, crown_c,
                                     (float(np.mean(sectors)), (h - base) / 2),
                                     extra=0.35 if dense else 0.7,
                                     inner_from=0.5 if dense else 0.25)
        tint = tints[t["label"]] if t["label"] in tints else np.ones(3)
        mat = PBRMaterial(name=f"leaves_{t['label']}", baseColorTexture=atlas,
                          baseColorFactor=[*(tint * 255).astype(int).tolist(), 255],
                          alphaMode="MASK", alphaCutoff=0.45, doubleSided=True,
                          metallicFactor=0.0, roughnessFactor=0.85)
        leaves = trimesh.Trimesh(lv + foot, lf, vertex_normals=ln, process=False,
                                 visual=TextureVisuals(uv=luv, material=mat))
        scene.add_geometry(leaves, geom_name=f"leaves_{t['label']}")
        tris += len(f) + len(lf)
        rows.append({"id": t["id"], "laser_attractors": int(len(laser)) if laser is not None
                     else 0, "nodes": int(len(nodes)), "bark_faces": int(len(f)),
                     "leaf_cards": int(len(lf) // 2), "height": h, "crown_base": round(base, 2),
                     "trunk_radius": round(float(trunk_r), 3),
                     "tint": [round(float(x), 3) for x in tint]})
    bark_mat = PBRMaterial(name="bark", baseColorFactor=[int(c * 255) for c in BARK] + [255],
                           metallicFactor=0.0, roughnessFactor=0.95)
    bark = trimesh.Trimesh(np.vstack(bark_v), np.vstack(bark_f), vertex_normals=np.vstack(bark_n),
                           process=False)
    bark.visual = TextureVisuals(uv=np.zeros((len(bark.vertices), 2)), material=bark_mat)
    wood = trimesh.Scene()
    wood.add_geometry(bark, geom_name="bark")
    chain = build_chain(allow_ballpark=allow_ballpark)
    tiles = {}
    # wood and leaves apart, so the viewer can drop the leaves outside the leaf season
    for name, sc in (("wood", wood), ("leaves", scene)):
        tile = write_tile(sc, out / name, chain, meshopt=False, generator="tree_models",
                          normals=True)
        glb = out / name / "content.glb"
        gltf_dedup(glb)  # one leaf atlas instead of a copy per tree material
        if meshopt:
            meshopt_compress(glb)
        tiles[name] = {"tileset": f"{name}/tileset.json", "content_bytes": glb.stat().st_size,
                       "triangles": tile.get("output", {}).get("triangles")}
    atlas.save(out / "leaf-atlas.png")
    manifest = {
        "schema": "berlin-lab/build-manifest@1",
        "id": str(uuid.uuid4()),
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "task": "B-059" if als is not None else "B-058",
        "tool": "bl-tree-models",
        "input": {"canopy": str(canopy_json)},
        "parameters": {"atlas": ATLAS, "growth": "space colonisation, step 3 % of height",
                       "attractors": "leaf-off laser echoes (voxel 0.35 m) plus crown shell"
                       if als is not None else "crown envelope",
                       "leaves": "procedural clusters, alpha mask 0.45, tinted from orthophoto"},
        "result": {"trees": len(rows), "triangles": int(tris),
                   "seconds": round(time.time() - t0, 1), "tiles": tiles},
        "ai_modified": False,
        "note": ("Modelled trees: position, height, crown base and branch layout measured "
                 "(laser scan 2025 leaf-off, orthophoto); twigs and leaves are generated."
                 if als is not None else
                 "Modelled trees: position, height and crown outline measured (orthophoto, "
                 "photomesh); branches and leaves are generated, not measured."),
        "trees": rows,
    }
    (out / "build-manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("canopy", type=Path, help="canopy.json from bl-hybrid canopy")
    p.add_argument("--canopy-npz", type=Path, help="canopy.npz for the crown colour")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--meshopt", action="store_true")
    p.add_argument("--allow-ballpark", action="store_true")
    p.add_argument("--no-als", action="store_true", help="ignore laser points in canopy.json")
    args = p.parse_args(argv)
    m = build(args.canopy, args.canopy_npz, args.out, args.meshopt, args.allow_ballpark,
              not args.no_als)
    print(json.dumps(m["result"]))


if __name__ == "__main__":
    main()
