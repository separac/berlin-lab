"""Generate a georeferenced, explicitly synthetic city block from measured LoD2 shells.

The same rules and metre-scale material library apply to any selected convex block.
Neither the inferred windows nor the material choices represent surveyed details.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

from berlin_lab_pipeline.convert_citygml import newell_normal, parse_citygml, triangulate
from berlin_lab_pipeline.convert_obj import write_tile
from berlin_lab_pipeline.georef import build_chain

UP = np.array([0.0, 0.0, 1.0])
# A quiet, varied Berlin plaster palette, not a reconstruction of actual colours.
PLASTER = [
    (211, 199, 177),
    (190, 177, 154),
    (223, 215, 198),
    (193, 169, 144),
    (189, 191, 176),
    (211, 182, 170),
    (210, 202, 189),
    (174, 178, 170),
]
ROOFS = [(133, 76, 57), (155, 91, 67), (118, 91, 77), (102, 106, 105), (164, 111, 84)]


def stable_seed(value: str) -> int:
    return int.from_bytes(hashlib.sha256(value.encode()).digest()[:8], "little")


def inside(point, polygon) -> bool:
    """Ray crossing, with local arithmetic to avoid UTM precision loss."""
    x, y = point[:2]
    p = np.asarray(polygon)[:, :2]
    q = np.roll(p, -1, axis=0)
    mask = (p[:, 1] > y) != (q[:, 1] > y)
    a, b = p[mask], q[mask]
    return bool(
        np.count_nonzero(x < a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1]))
        % 2
    )


def ccw(poly):
    p = np.asarray(poly, dtype=float)
    a = p - p[0]
    if np.sum(a[:, 0] * np.roll(a[:, 1], -1) - a[:, 1] * np.roll(a[:, 0], -1)) < 0:
        p = p[::-1]
    return p


def offset_polygon(poly, distance):
    """Offset a convex CCW block polygon by metres, keeping sharp intersections."""
    p = ccw(poly)
    out = []
    for i, v in enumerate(p):
        a = v - p[i - 1]
        b = p[(i + 1) % len(p)] - v
        na = np.array([a[1], -a[0]]) / np.linalg.norm(a)
        nb = np.array([b[1], -b[0]]) / np.linalg.norm(b)
        bisector = na + nb
        out.append(v + distance * bisector / np.dot(bisector, na))
    return np.array(out)


def edge_distance(p, poly):
    a = np.asarray(poly)
    b = np.roll(a, -1, axis=0)
    v = b - a
    t = np.clip(np.sum((p - a) * v, axis=1) / np.sum(v * v, axis=1), 0, 1)
    return float(np.min(np.linalg.norm(p - a - t[:, None] * v, axis=1)))


def material_library(flat=False):
    """Compact repeating colour + tangent-space normal textures, no photos or AI."""
    from trimesh.visual.material import PBRMaterial

    def material(name, rgb, kind=None, rough=0.88, metal=0.0):
        if kind is None or flat:
            return PBRMaterial(
                name=name, baseColorFactor=[*rgb, 255], roughnessFactor=rough, metallicFactor=metal
            )
        n = 256
        rng = np.random.default_rng(stable_seed(name))
        y, x = np.mgrid[0:n, 0:n] / n
        fine = rng.normal(0, 1, (n, n))
        # Integer frequencies make the bands tile without seams.
        mottled = (
            np.sin(2 * np.pi * (3 * x + 2 * y))
            + np.sin(2 * np.pi * (7 * x - 5 * y))
            + np.cos(2 * np.pi * (11 * x + 9 * y))
        ) / 3
        h = fine * 0.009 + mottled * 0.04
        color = fine * 1.1 + mottled * 3
        if kind in {"roof", "pavers", "brick"}:
            rows, cols = (7, 5) if kind == "roof" else (8, 6)
            yy = (y * rows) % 1
            xx = (x * cols + 0.5 * (np.floor(y * rows) % 2)) % 1
            seam = (yy < 0.06) | (xx < 0.045)
            h += np.where(seam, -0.10, 0.05)
            color += np.where(seam, -24 if kind == "roof" else -14, 2)
            if kind == "roof":
                h += 0.05 * np.sin(2 * np.pi * xx)
                color += 7 * np.sin(2 * np.pi * xx)
        elif kind == "asphalt":
            color += fine * 4
        elif kind == "grass":
            color += fine * 7 + 7 * mottled
        albedo = np.clip(np.array(rgb)[None, None, :] + color[:, :, None], 0, 255).astype("uint8")
        dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.6
        dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.6
        normal = np.stack([-dx, dy, np.ones_like(dx)], -1)
        normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
        return PBRMaterial(
            name=name,
            baseColorTexture=Image.fromarray(albedo),
            normalTexture=Image.fromarray(np.uint8((normal * 0.5 + 0.5) * 255)),
            metallicFactor=metal,
            roughnessFactor=rough,
        )

    m = {f"plaster{i}": material(f"plaster{i}", c, "plaster") for i, c in enumerate(PLASTER)}
    m.update({f"roof{i}": material(f"roof{i}", c, "roof", 0.78) for i, c in enumerate(ROOFS)})
    m.update(
        {
            "stone": material("stone", (193, 187, 174), "plaster"),
            "base": material("base", (145, 137, 122), "plaster"),
            "brick": material("brick", (153, 111, 87), "brick"),
            "flat": material("flat", (100, 103, 99), "asphalt"),
            "sidewalk": material("sidewalk", (169, 164, 151), "pavers"),
            "road": material("road", (91, 93, 93), "asphalt"),
            "court": material("court", (119, 124, 92), "grass"),
            "frame": material("frame", (226, 218, 198)),
            "reveal": material("reveal", (119, 112, 100)),
            "glass0": material("glass0", (43, 58, 65), rough=0.27, metal=0.15),
            "glass1": material("glass1", (66, 78, 80), rough=0.34, metal=0.08),
            "glass2": material("glass2", (91, 96, 91), rough=0.45),
            "door": material("door", (65, 53, 43), rough=0.65),
            "iron": material("iron", (52, 57, 55), rough=0.55, metal=0.45),
            "bark": material("bark", (105, 88, 66), "plaster"),
            "leaf0": material("leaf0", (86, 108, 48)),
            "leaf1": material("leaf1", (107, 128, 57)),
            "leaf2": material("leaf2", (66, 89, 39)),
        }
    )
    return m


class Mesh:
    """Batch all instances of a material into one draw primitive."""

    def __init__(self):
        self.parts = defaultdict(list)

    def polygon(self, mat, rings, uv_basis=None, repeat=2.0):
        v, f = triangulate([np.asarray(r) for r in rings])
        if not len(f):
            return
        n = newell_normal(rings[0])
        if uv_basis is None:
            u = np.cross(UP, n)
            u = u / np.linalg.norm(u) if np.linalg.norm(u) > 0.01 else np.array([1.0, 0.0, 0.0])
            w = np.cross(n, u)
        else:
            u, w = uv_basis
        # A local anchor prevents floating point UV loss at ~5.8 million metres.
        uv = np.column_stack([(v - v[0]) @ u, (v - v[0]) @ w]) / repeat
        self.parts[mat].append((v, f, np.tile(n, (len(v), 1)), uv))

    def quad(self, mat, points, basis=None, repeat=2.0):
        self.polygon(mat, [np.asarray(points)], basis, repeat)

    def cloud(self, mat, v, f, normals, uv=None):
        if len(f):
            self.parts[mat].append((v, f, normals, np.zeros((len(v), 2)) if uv is None else uv))

    def scene(self, materials):
        import trimesh

        scene = trimesh.Scene()
        for mat, parts in self.parts.items():
            off = np.cumsum([0] + [len(v) for v, _, _, _ in parts[:-1]])
            v = np.vstack([v for v, _, _, _ in parts])
            f = np.vstack([f + i for (_, f, _, _), i in zip(parts, off, strict=True)])
            n = np.vstack([n for _, _, n, _ in parts])
            uv = np.vstack([uv for _, _, _, uv in parts])
            mesh = trimesh.Trimesh(
                vertices=v,
                faces=f,
                vertex_normals=n,
                process=False,
                visual=trimesh.visual.TextureVisuals(uv=uv, material=materials[mat]),
            )
            scene.add_geometry(mesh, geom_name=mat)
        return scene


def facade(mesh, rings, mat, ground, rng, exposed, street, detail):
    """Triangulate the original wall with real holes and recessed glazed windows."""
    r = rings[0]
    n = newell_normal(r)
    u = np.cross(UP, n)
    if np.linalg.norm(u) < 0.99:
        mesh.polygon(mat, rings)
        return 0
    u /= np.linalg.norm(u)
    vertical = np.cross(n, u)
    origin = r[0]
    local = np.column_stack([(r - origin) @ u, (r - origin) @ vertical])
    xa, za = local.min(axis=0)
    xb, zb = local.max(axis=0)
    basis = (u, vertical)

    def world(x, z, d=0):
        return origin + u * x + vertical * z + n * d

    def rect(x0, z0, x1, z1, d=0):
        return np.array([world(x0, z0, d), world(x1, z0, d), world(x1, z1, d), world(x0, z1, d)])

    def fits(x0, z0, x1, z1):
        return all(
            inside(p, local)
            for p in [
                (x0, z0),
                (x1, z0),
                (x1, z1),
                (x0, z1),
                ((x0 + x1) / 2, z0),
                ((x0 + x1) / 2, z1),
            ]
        )

    def panel(m, x0, z0, x1, z1, d):
        mesh.quad(m, rect(x0, z0, x1, z1, d), basis)

    def raised(m, x0, z0, x1, z1, d0, d1):
        a, b = rect(x0, z0, x1, z1, d0), rect(x0, z0, x1, z1, d1)
        mesh.quad(m, b, basis)
        for i in range(4):
            j = (i + 1) % 4
            mesh.quad(m, [a[i], a[j], b[j], b[i]])

    if not exposed or xb - xa < 2.4 or len(rings) > 1:
        mesh.polygon(mat, rings, basis)
        return 0
    # Ground floor + upper floors with a common floor datum for each building.
    z0 = ground - origin[2]
    floors = [z0 + 1.0, z0 + 4.55]
    while floors[-1] + 3.15 < zb - 0.6:
        floors.append(floors[-1] + 3.15)
    slots = max(1, round((xb - xa) / 2.75))
    spacing = (xb - xa) / slots
    openings = []
    door_slot = int(rng.integers(slots)) if street and slots >= 3 else -1
    for level, z in enumerate(floors):
        height = 2.25 if level == 0 else 1.9
        width = min(1.38, spacing * 0.57)
        for j in range(slots):
            x = xa + (j + 0.5) * spacing
            a, b = x - width / 2, x + width / 2
            c, d = z, z + height
            is_door = level == 0 and j == door_slot
            if is_door:
                c = z0 + 0.18
                d = z + height
            if not fits(a - 0.18, c - 0.18, b + 0.18, d + 0.18):
                continue
            openings.append((a, c, b, d, level, is_door))
    if not detail:
        mesh.polygon(mat, rings, basis)
        for a, c, b, d, _, is_door in openings:
            panel("door" if is_door else "glass0", a, c, b, d, 0.015)
        return len(openings)
    holes = [rect(a, c, b, d)[::-1] for a, c, b, d, _, _ in openings]
    mesh.polygon(mat, [*rings, *holes], basis)
    for i, (a, c, b, d, level, is_door) in enumerate(openings):
        front, back = rect(a, c, b, d), rect(a, c, b, d, -0.17)
        for j in range(4):
            k = (j + 1) % 4
            mesh.quad("reveal", [front[k], front[j], back[j], back[k]])
        panel("door" if is_door else f"glass{rng.integers(0, 3)}", a, c, b, d, -0.17)
        # A slender timber frame and mullion sit within the opening.
        w = 0.065
        for x0, z0_, x1, z1 in [
            (a, c, a + w, d),
            (b - w, c, b, d),
            (a, c, b, c + w),
            (a, d - w, b, d),
            ((a + b) / 2 - w / 2, c, (a + b) / 2 + w / 2, d),
            (a, d - 0.48, b, d - 0.48 + w),
        ]:
            panel("frame", x0, z0_, x1, z1, -0.12)
        # Deep cast-stone sills, jambs and moulded lintels on street facades.
        if not is_door:
            raised("stone", a - 0.13, c - 0.10, b + 0.13, c + 0.01, 0, 0.18)
        if street:
            raised("stone", a - 0.11, c, a - 0.025, d, 0, 0.07)
            raised("stone", b + 0.025, c, b + 0.11, d, 0, 0.07)
            raised("stone", a - 0.18, d + 0.03, b + 0.18, d + 0.16, 0, 0.16)
            if level == 1:
                raised("stone", a - 0.10, d + 0.16, b + 0.10, d + 0.23, 0, 0.10)
            # A small minority of openings get real projecting balcony slabs.
            if level in (1, 2, 3) and i % 7 == 1 and rng.random() < 0.55:
                left, right = a - 0.30, b + 0.30
                raised("stone", left, c - 0.22, right, c - 0.035, 0, 0.86)
                top = c + 0.80
                raised("iron", left, top, right, top + 0.055, 0.79, 0.86)
                for xx in np.linspace(left + 0.03, right - 0.03, 9):
                    raised("iron", xx - 0.018, c - 0.035, xx + 0.018, top, 0.80, 0.84)
                for xx in (left, right):
                    raised("iron", xx - 0.025, top, xx + 0.025, top + 0.055, 0.08, 0.86)
    if street:
        # Continuous horizontal string courses, cornice and rusticated base.
        for z, h, depth in [
            (z0 + 0.26, 0.25, 0.08),
            (z0 + 3.75, 0.22, 0.11),
            (z0 + 4.03, 0.12, 0.17),
            (zb - 0.48, 0.16, 0.17),
            (zb - 0.25, 0.18, 0.27),
        ]:
            if fits(xa + 0.035, z, xb - 0.035, z + h):
                raised("stone", xa + 0.04, z, xb - 0.04, z + h, 0, depth)
        for z in np.arange(z0 + 0.55, z0 + 3.65, 0.42):
            if fits(xa + 0.04, z, xb - 0.04, z + 0.032):
                # Stop the rustication lines at window openings.
                start = xa + 0.04
                for a, c, b, d, _, _ in sorted(openings):
                    if c - 0.04 < z < d + 0.04:
                        if a - 0.16 > start:
                            panel("base", start, z, a - 0.16, z + 0.032, 0.013)
                        start = max(start, b + 0.16)
                if start < xb - 0.04:
                    panel("base", start, z, xb - 0.04, z + 0.032, 0.013)
    return len(openings)


def observed_roofs(buildings, obj, bounds, texel=0.16):
    """Project measured aerial roof texels onto official planes with a height gate.

    The atlas is only used on roofs. Reject points whose measured surface is far
    from the shell; nearby valid texels fill small holes, never invented detail.
    Source texture loading is capped at 8192 px per image.
    """
    import trimesh
    from PIL import ImageDraw
    from scipy.ndimage import distance_transform_edt

    from berlin_lab_pipeline.detail_bake import Caster, Tile, sample_texture

    centre = np.array([(bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2, 0.0])
    photo = trimesh.load(obj, force="scene", process=False)
    v, f, uv, m, tex = [], [], [], [], []
    offset = 0
    for i, g in enumerate(photo.geometry.values()):
        verts = np.asarray(g.vertices) - centre
        v.append(verts)
        f.append(np.asarray(g.faces) + offset)
        uv.append(g.visual.uv)
        m.append(np.full(len(g.faces), i))
        offset += len(verts)
        img = g.visual.material.image.convert("RGB")
        img.thumbnail((8192, 8192), Image.Resampling.LANCZOS)
        tex.append(np.asarray(img, dtype=np.uint8))
    tile = Tile(centre, np.vstack(v), np.vstack(f), np.vstack(uv), np.concatenate(m), tex, [])
    caster = Caster(tile)
    x0, y0, x1, y1 = bounds
    width, height = np.ceil(np.array([x1 - x0, y1 - y0]) / texel).astype(int)
    width, height = int(width), int(height)
    if width * height > 4_000_000:
        raise ValueError("roof atlas exceeds four million texels; use a larger --roof-texel")
    # Keep one LoD2 roof-only intersector, in the same local coordinates.
    vs, fs = [], []
    offset = 0
    for b in buildings:
        for k, rings in b.surfaces:
            if k != "RoofSurface":
                continue
            p, faces = triangulate(rings)
            if not len(faces):
                continue
            vs.append(p - centre)
            fs.append(faces + offset)
            offset += len(p)
    roof = trimesh.Trimesh(np.vstack(vs), np.vstack(fs), process=False)
    target = trimesh.ray.ray_pyembree.RayMeshIntersector(roof)
    mask = Image.new("L", (width, height))
    draw = ImageDraw.Draw(mask)

    def pix(p):
        return [
            (float((x - x0) / (x1 - x0) * width), float((y1 - y) / (y1 - y0) * height))
            for x, y, *_ in p
        ]

    for b in buildings:
        for kind, rings in b.surfaces:
            if kind == "RoofSurface":
                draw.polygon(pix(rings[0]), fill=255)
                for hole in rings[1:]:
                    draw.polygon(pix(hole), fill=0)
    rows, cols = np.nonzero(np.asarray(mask))
    rgb = np.zeros((height, width, 3), np.uint8)
    valid = np.zeros((height, width), bool)
    total = 0
    for k in range(0, len(rows), 50000):
        rr, cc = rows[k : k + 50000], cols[k : k + 50000]
        xy = np.column_stack(
            [x0 + (cc + 0.5) / width * (x1 - x0), y1 - (rr + 0.5) / height * (y1 - y0)]
        )
        origins = np.column_stack([xy - centre[:2], np.full(len(xy), 200.0)])
        dirs = np.tile([0.0, 0.0, -1.0], (len(xy), 1))
        _, ri, loc = target.intersects_id(origins, dirs, multiple_hits=False, return_locations=True)
        roof_z = np.full(len(xy), np.nan)
        roof_z[ri] = loc[:, 2]
        fi, ri, loc = caster.first_hit(origins, dirs)
        ok = np.abs(loc[:, 2] - roof_z[ri]) < 1.6
        fi, ri, loc = fi[ok], ri[ok], loc[ok]
        if len(fi):
            bary = np.clip(
                trimesh.triangles.points_to_barycentric(tile.vertices[tile.faces[fi]], loc), 0, 1
            )
            bary /= bary.sum(axis=1, keepdims=True)
            c = sample_texture(tile, fi, bary)
            rgb[rr[ri], cc[ri]] = np.uint8(np.clip(c, 0, 255))
            valid[rr[ri], cc[ri]] = True
        total += int(np.isfinite(roof_z).sum())
    if not valid.any():
        return None, {"coverage": 0.0, "texel_m": texel}
    distance, indices = distance_transform_edt(~valid, return_indices=True)
    # Nearest fill is only a seam guard. Roofs with little evidence use the library.
    rgb = rgb[indices[0], indices[1]]
    rgb[distance > 1.5 / texel] = [125, 122, 116]
    coverage = float(valid.sum() / max(1, total))
    return (Image.fromarray(rgb), valid), {
        "coverage": round(coverage, 4),
        "texel_m": texel,
        "atlas_px": [width, height],
        "source": obj.name,
    }


def generate(
    gml,
    polygon,
    tree_files,
    out,
    seed=7,
    allow_ballpark=False,
    meshopt=False,
    roof_obj=None,
    roof_texel=0.12,
):
    import trimesh
    from trimesh.visual.material import PBRMaterial

    from berlin_lab_pipeline.convert_citygml import in_bbox
    from berlin_lab_pipeline.tree_lod import (
        _colour_attr,
        crown_body,
        grow_tree,
        leaf_tint,
        near_meshes,
    )
    from berlin_lab_pipeline.tree_models import leaf_atlas

    started = time.perf_counter()
    polygon = ccw(polygon)
    # Convex block chosen along measured street fronts; reject unsuitable input.
    edges = np.roll(polygon, -1, axis=0) - polygon
    turns = edges[:, 0] * np.roll(edges[:, 1], -1) - edges[:, 1] * np.roll(edges[:, 0], -1)
    if len(polygon) < 3 or np.any(turns <= 0):
        raise ValueError("block polygon must be strictly convex")
    bounds = (*polygon.min(0), *polygon.max(0))
    buildings = []
    for path in gml:
        for b in parse_citygml(path):
            if in_bbox(b, bounds, 0):
                p = b.points()
                if inside((p.min(0) + p.max(0)) / 2, polygon):
                    buildings.append(b)
    if not buildings:
        raise ValueError("no buildings in block")
    footprints = [
        (b.id, r[0][:, :2], b.points()[:, 2].max())
        for b in buildings
        for k, r in b.surfaces
        if k == "GroundSurface"
    ]
    # Ground height sampled from measured building bases, fitted plane.
    ground_points = np.vstack(
        [r[0] for b in buildings for k, r in b.surfaces if k == "GroundSurface"]
    )
    anchor = polygon.mean(0)
    coeff = np.linalg.lstsq(
        np.column_stack([ground_points[:, :2] - anchor, np.ones(len(ground_points))]),
        ground_points[:, 2],
        rcond=None,
    )[0]

    def elevation(p):
        return np.asarray(p - anchor) @ coeff[:2] + coeff[2] - 0.10

    def ground_ring(p, offset=0):
        return np.column_stack([p, elevation(p) + offset])

    outer = offset_polygon(polygon, 10)
    sidewalk = offset_polygon(polygon, 3.8)
    trees = [
        t
        for path in tree_files
        for t in json.loads(path.read_text())["trees"]
        if inside((t["x"], t["y"]), outer)
    ]
    materials = material_library()
    roof_data, roof_stats = None, None
    atlas_bounds = (*outer.min(0), *outer.max(0))
    if roof_obj is not None:
        roof_data, roof_stats = observed_roofs(buildings, roof_obj, atlas_bounds, roof_texel)
        if roof_data:
            materials["roof-observed"] = PBRMaterial(
                name="roof-observed",
                baseColorTexture=roof_data[0],
                metallicFactor=0.0,
                roughnessFactor=0.85,
            )
    chain = build_chain(allow_ballpark=allow_ballpark)
    out.mkdir(parents=True, exist_ok=True)
    stats = {}
    # Reuse the repository's existing branch/leaf model. No raw LiDAR downloads.
    trees = [t for t in trees if t["height"] >= 2 and t["crown_radius"] >= 0.6]
    atlas, atlas_mean = leaf_atlas(size=512)
    materials["leaves"] = PBRMaterial(
        name="leaves",
        baseColorTexture=atlas,
        alphaMode="MASK",
        alphaCutoff=0.45,
        doubleSided=True,
        metallicFactor=0.0,
        roughnessFactor=0.9,
    )
    for t in trees:
        t["_tint"] = leaf_tint(t["colour"], atlas_mean)
    skeletons = [grow_tree((t, None)) for t in trees]

    def build(detail, reference=False, coarse=False):
        mesh = Mesh()
        if not reference:
            mesh.polygon("road", [ground_ring(outer), ground_ring(sidewalk)[::-1]])
            mesh.polygon(
                "sidewalk",
                [ground_ring(sidewalk, 0.13), ground_ring(polygon, 0.13)[::-1]],
                repeat=1.6,
            )
            mesh.polygon("court", [ground_ring(polygon, 0.02)], repeat=2.0)
            # Kerb face, a physically raised edge between street and sidewalk.
            a, b = ground_ring(sidewalk), ground_ring(sidewalk, 0.13)
            for i in range(len(a)):
                j = (i + 1) % len(a)
                mesh.quad("stone", [a[j], a[i], b[i], b[j]])
        windows = 0
        for b in buildings:
            rng = np.random.default_rng(stable_seed(f"{seed}:{b.id}"))
            mat = f"plaster{rng.integers(len(PLASTER))}"
            roof = f"roof{rng.integers(len(ROOFS))}"
            zbase = b.points()[:, 2].min()
            for kind, rings in b.surfaces:
                if kind == "RoofSurface":
                    n = newell_normal(rings[0])
                    roof_mat = "flat" if n[2] > 0.99 else roof
                    if roof_data and detail:
                        # Gate each plane by the fraction of height-matched source texels.
                        x0, y0, x1, y1 = atlas_bounds
                        valid = roof_data[1]
                        h, w = valid.shape
                        ext = rings[0]
                        from PIL import ImageDraw

                        xpix = (ext[:, 0] - x0) / (x1 - x0) * w
                        ypix = (y1 - ext[:, 1]) / (y1 - y0) * h
                        xa, xb = max(0, int(xpix.min())), min(w, int(xpix.max()) + 1)
                        ya, yb = max(0, int(ypix.min())), min(h, int(ypix.max()) + 1)
                        if xb > xa and yb > ya:
                            mask = Image.new("L", (xb - xa, yb - ya))
                            d = ImageDraw.Draw(mask)
                            d.polygon(list(zip(xpix - xa, ypix - ya, strict=True)), fill=255)
                            m = np.asarray(mask) > 0
                            if m.any() and valid[ya:yb, xa:xb][m].mean() > 0.65:
                                v, f = triangulate(rings)
                                uv = np.column_stack(
                                    [(v[:, 0] - x0) / (x1 - x0), (v[:, 1] - y0) / (y1 - y0)]
                                )
                                mesh.cloud("roof-observed", v, f, np.tile(n, (len(v), 1)), uv)
                                continue
                    mesh.polygon(roof_mat, rings, repeat=2.0)
                elif kind == "WallSurface":
                    r = rings[0]
                    normal = newell_normal(r)
                    midpoint = r.mean(0)
                    probe = midpoint[:2] + normal[:2] * 0.55
                    blocked = any(
                        ident != b.id and midpoint[2] < top - 0.5 and inside(probe, foot)
                        for ident, foot, top in footprints
                    )
                    street = edge_distance(midpoint[:2], polygon) < 6.5
                    if reference or coarse:
                        mesh.polygon(mat, rings)
                    else:
                        windows += facade(mesh, rings, mat, zbase, rng, not blocked, street, detail)
        if coarse:
            # Measured crown envelopes and flat colours; no near-level bitmaps.
            scene = mesh.scene(material_library(flat=True))
            if trees:
                v, f, c = [], [], []
                offset = 0
                for t in trees:
                    a, b, colors = crown_body(t)
                    v.append(a)
                    f.append(b + offset)
                    c.append(colors)
                    offset += len(a)
                crown = trimesh.Trimesh(np.vstack(v), np.vstack(f), process=False)
                crown.visual = trimesh.visual.ColorVisuals(
                    crown, vertex_colors=_colour_attr(np.vstack(c))
                )
                scene.add_geometry(crown, geom_name="measured-crown-envelopes")
            return scene, windows
        if not reference and trees:
            (bv, bf, bn), (lv, lf, luv, ln, lc) = near_meshes(
                trees, skeletons, 0.05 if detail else 0.15, 180 if detail else 45
            )
            mesh.cloud("bark", bv, bf, bn)
            mesh.cloud("leaves", lv, lf, ln, luv)
            scene = mesh.scene(materials)
            if "leaves" in scene.geometry:
                scene.geometry["leaves"].visual.vertex_attributes["color"] = _colour_attr(lc)
            return scene, windows
        return mesh.scene(materials), windows

    for level, detail in [("coarse", False), ("far", False), ("near", True), ("reference", False)]:
        scene, windows = build(detail, level == "reference", level == "coarse")
        observed_faces = (
            len(scene.geometry["roof-observed"].faces) if "roof-observed" in scene.geometry else 0
        )
        tile = write_tile(
            scene, out / level, chain, meshopt=meshopt, normals=True, generator="procedural-city"
        )
        doc = json.loads((out / level / "tileset.json").read_text())
        doc["extras"] = {"renderMaterial": "pbr", "synthetic": True, "level": level}
        (out / level / "tileset.json").write_text(json.dumps(doc, indent=2) + "\n")
        stats[level] = {
            **tile["output"],
            "windows": windows,
            "observed_roof_triangles": observed_faces,
        }
    # REPLACE chain; every matrix is relative to its immediate parent.
    docs = {
        level: json.loads((out / level / "tileset.json").read_text())
        for level in ("coarse", "far", "near")
    }
    matrices = {
        level: np.array(doc["root"]["transform"]).reshape(4, 4).T for level, doc in docs.items()
    }
    for level, error in (("coarse", 20.0), ("far", 5.0), ("near", 0.0)):
        node = docs[level]["root"]
        node["content"]["uri"] = f"{level}/content.glb"
        node["geometricError"] = error

    def corners(box):
        from itertools import product

        a = np.array(box)
        return a[:3] + np.array(list(product([-1, 1], repeat=3))) @ a[3:].reshape(3, 3)

    for parent, child in (("far", "near"), ("coarse", "far")):
        p, c = docs[parent]["root"], docs[child]["root"]
        delta = np.linalg.inv(matrices[parent]) @ matrices[child]
        c["transform"] = delta.T.flatten().tolist()
        p["children"] = [c]
        # Bound both levels, including details outside coarse bounds.
        pv = corners(p["boundingVolume"]["box"])
        cv = corners(c["boundingVolume"]["box"]) @ delta[:3, :3].T + delta[:3, 3]
        lo, hi = np.vstack([pv, cv]).min(0), np.vstack([pv, cv]).max(0)
        p["boundingVolume"]["box"] = [
            *((lo + hi) / 2),
            (hi[0] - lo[0]) / 2,
            0,
            0,
            0,
            (hi[1] - lo[1]) / 2,
            0,
            0,
            0,
            (hi[2] - lo[2]) / 2,
        ]
    root = docs["coarse"]
    from pyproj import Transformer

    to_geo = Transformer.from_crs(25833, 4326, always_xy=True)
    lon, lat = to_geo.transform(outer[:, 0], outer[:, 1])
    root["extras"] = {
        "renderMaterial": "pbr",
        "synthetic": True,
        "clipPolygon": np.column_stack([lon, lat]).tolist(),
    }
    (out / "tileset.json").write_text(json.dumps(root, indent=2) + "\n")
    manifest = {
        "schema": "berlin-lab/procedural-city@1",
        "seed": seed,
        "polygon": polygon.tolist(),
        "input": [p.name for p in gml],
        "tree_inputs": [p.name for p in tree_files],
        "buildings": len(buildings),
        "trees": len(trees),
        "levels": stats,
        "elapsed_s": round(time.perf_counter() - started, 2),
        "provenance": {
            "measured": "LoD2 building shells, tree location and dimensions",
            "inferred": (
                "all facade detail, non-observed materials, road/courtyard surface and tree shape"
            ),
            "roof_textures": (
                "height-gated aerial colours if roof_obj provided; not measured 3D roof details"
            ),
        },
        "ballpark": chain.ballpark,
        "observed_roofs": roof_stats,
    }
    (out / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("gml", type=Path, nargs="+")
    p.add_argument(
        "--polygon",
        type=float,
        nargs="+",
        required=True,
        help="convex block E N pairs in EPSG:25833",
    )
    p.add_argument("--trees", type=Path, nargs="*", default=[])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--allow-ballpark", action="store_true")
    p.add_argument("--meshopt", action="store_true")
    p.add_argument(
        "--roof-obj", type=Path, help="optional delit photomesh for height-gated rooftop colours"
    )
    p.add_argument("--roof-texel", type=float, default=0.12)
    a = p.parse_args()
    print(
        json.dumps(
            generate(
                a.gml,
                np.array(a.polygon).reshape(-1, 2),
                a.trees,
                a.out,
                a.seed,
                a.allow_ballpark,
                a.meshopt,
                a.roof_obj,
                a.roof_texel,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
