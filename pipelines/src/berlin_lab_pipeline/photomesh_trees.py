"""Preserve original building geometry and texture texels; replace only identified trees.

A deliberately conservative comparison with the procedural-city pilot. A masked
triangle must be outside protected building footprints and within a measured
crown envelope. Ground under the mask is inferred, not surveyed.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from berlin_lab_pipeline.convert_citygml import in_bbox, parse_citygml
from berlin_lab_pipeline.convert_obj import write_tile
from berlin_lab_pipeline.georef import build_chain
from berlin_lab_pipeline.procedural_city import Mesh, inside, material_library, offset_polygon
from berlin_lab_pipeline.texture_lod import build_cell, uv_islands


def in_polygon(points, ring):
    """Vectorised point-in-polygon for triangles or raster cells."""
    result = np.zeros(len(points), bool)
    for a, b in zip(ring, np.roll(ring, -1, axis=0), strict=True):
        if abs(b[1] - a[1]) < 1e-8:
            continue
        result ^= ((a[1] > points[:, 1]) != (b[1] > points[:, 1])) & (
            points[:, 0] < a[0] + (points[:, 1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
        )
    return result


def near_polygon(points, ring, margin=0.7):
    mask = in_polygon(points, ring)
    for a, b in zip(ring, np.roll(ring, -1, axis=0), strict=True):
        d = b - a
        if np.dot(d, d) < 1e-8:
            continue
        u = np.clip((points - a) @ d / np.dot(d, d), 0, 1)
        mask |= np.sum((points - a - u[:, None] * d) ** 2, axis=1) < margin**2
    return mask


def measured_facades(obj, buildings, outer, centre, evidence=None):
    """Scan all walls of the block and keep those whose windows were really seen (B-079)."""
    from berlin_lab_pipeline import facades as fc

    # Windows are read from the untouched photo texture, colours from the delit one.
    tile = fc.load_mesh(evidence or obj, centre)
    walls = fc.find_facades(tile, buildings, lambda p: inside(p, outer))
    if evidence:
        del tile
        tile = fc.load_mesh(obj, centre)
        ray = fc.intersector(tile)
        for w, _, ok in walls:
            if ok:
                fc.scan(w, tile, ray)
    return walls


def facade_geometry(walls):
    import trimesh
    from trimesh.visual.material import PBRMaterial

    from berlin_lab_pipeline import facades as fc

    chosen = [(w, g) for w, g, ok in walls if ok]
    if not chosen:
        return None, []
    atlas = fc.Atlas([w.rgb.shape[:2] for w, _ in chosen])
    batch = fc.Batch()
    stats = [fc.build_facade(batch, w, atlas, i, g) for i, (w, g) in enumerate(chosen)]
    v, f, uv = batch.arrays()
    buf = io.BytesIO()
    Image.fromarray(atlas.image).save(buf, format="JPEG", quality=92, subsampling=0)
    buf.seek(0)
    image = Image.open(buf)
    image.load()
    mat = PBRMaterial(name="measured-facades", baseColorTexture=image, roughnessFactor=1.0,
                      metallicFactor=0.0, doubleSided=True)
    return trimesh.Trimesh(v, f, process=False,
                           visual=trimesh.visual.TextureVisuals(uv=uv, material=mat)), stats


def build(obj, gml, tree_files, polygon, out, meshopt=True, facades=False, evidence=None):
    import trimesh
    from pyproj import Transformer
    from scipy.ndimage import binary_dilation
    from trimesh.visual.material import PBRMaterial

    from berlin_lab_pipeline.tree_lod import _colour_attr, grow_tree, leaf_tint, near_meshes
    from berlin_lab_pipeline.tree_models import leaf_atlas

    Image.MAX_IMAGE_PIXELS = None
    outer = offset_polygon(polygon, 10)
    bounds = (*outer.min(0), *outer.max(0))
    buildings = [b for path in gml for b in parse_citygml(path) if in_bbox(b, bounds, 12)]
    footprints = [r[0][:, :2] for b in buildings for k, r in b.surfaces if k == "GroundSurface"]
    trees = [
        t
        for path in tree_files
        for t in json.loads(path.read_text())["trees"]
        if inside((t["x"], t["y"]), outer) and t["height"] >= 2 and t["crown_radius"] >= 0.6
    ]
    walls = []
    if facades:
        centre = np.array([*polygon.mean(0), 0.0])
        walls = measured_facades(obj, buildings, outer, centre, evidence)
    source = trimesh.load(obj, force="scene", process=False)
    images = []
    parts = [[] for _ in range(4)]
    removed = []
    retained_ground = []
    preserved = 0
    removed_count = 0
    protected_count = 0
    lo, hi = outer.min(0), outer.max(0)
    for i, g in enumerate(source.geometry.values()):
        verts = np.asarray(g.vertices)
        tri = verts[g.faces]
        cen = tri.mean(axis=1)
        keep = in_polygon(cen[:, :2], outer)
        sel = np.flatnonzero(keep)
        c = cen[sel]
        protected = np.zeros(len(c), bool)
        for f in footprints:
            a, b = f.min(0) - 0.7, f.max(0) + 0.7
            subset = np.flatnonzero(np.all((c[:, :2] >= a) & (c[:, :2] <= b), axis=1))
            if len(subset):
                protected[subset] |= near_polygon(c[subset, :2], f, 0.7)
        crown = np.zeros(len(c), bool)
        for t in trees:
            delta = c[:, :2] - [t["x"], t["y"]]
            ang = np.arctan2(delta[:, 1], delta[:, 0])
            sectors = np.asarray(t.get("sectors") or [t["crown_radius"]] * 8)
            radius = sectors[np.clip(((ang + np.pi) / (np.pi / 4)).astype(int), 0, 7)]
            crown |= (
                (np.linalg.norm(delta, axis=1) < radius + 0.7)
                & (c[:, 2] > t["ground"] + 1.4)
                & (c[:, 2] < t["ground"] + t["height"] + 2.0)
            )
        erase = crown & ~protected
        removed.append(tri[sel[erase]])
        removed_count += int(erase.sum())
        protected_count += int((crown & protected).sum())
        if walls:
            from berlin_lab_pipeline.facades import covered

            nrm = np.cross(tri[sel, 1] - tri[sel, 0], tri[sel, 2] - tri[sel, 0])
            nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
            for w, ground_z, ok in walls:
                if ok:
                    erase |= covered(w, c, nrm, ground_z)
        kept = sel[~erase]
        preserved += len(kept)
        # Keep faces at their original coordinates, including roof ridges, dormers and balconies.
        uvs = g.visual.uv[g.faces]
        labels = uv_islands(g.visual.uv, g.faces)
        images.append(np.asarray(g.visual.material.image.convert("RGB")))
        cell = np.clip(((cen[kept, :2] - lo) / (hi - lo) * 2).astype(int), 0, 1)
        key = cell[:, 0] * 2 + cell[:, 1]
        for j in range(4):
            q = kept[key == j]
            if len(q):
                parts[j].append((i, tri[q], uvs[q], labels[q]))
        # Ground triangles that actually remain beneath the crowns.
        for t in trees:
            delta = cen[kept, :2] - [t["x"], t["y"]]
            low = (np.linalg.norm(delta, axis=1) < t["crown_radius"] + 1.5) & (
                abs(cen[kept, 2] - t["ground"]) < 1.2
            )
            if low.any():
                retained_ground.append(tri[kept[low]])
    photo = trimesh.Scene()
    sizes = []
    for i, items in enumerate(parts):
        if not items:
            continue
        v, uv, atlas = build_cell(items, images, 8)
        buf = io.BytesIO()
        Image.fromarray(atlas).save(buf, format="JPEG", quality=96, subsampling=0)
        buf.seek(0)
        image = Image.open(buf)
        image.load()
        mat = PBRMaterial(
            name=f"original-texels-{i}",
            baseColorTexture=image,
            roughnessFactor=1.0,
            metallicFactor=0.0,
            doubleSided=True,
        )
        mesh = trimesh.Trimesh(
            v,
            np.arange(len(v)).reshape(-1, 3),
            process=False,
            visual=trimesh.visual.TextureVisuals(uv=uv, material=mat),
        )
        photo.add_geometry(mesh, geom_name=f"preserved-{i}")
        sizes.append(list(image.size))
    facade_mesh, facade_stats = facade_geometry(walls) if walls else (None, [])
    if facade_mesh is not None:
        photo.add_geometry(facade_mesh, geom_name="measured-facades")
    # Fill just the removed crown projections where no measured ground remains.
    res = 0.55
    w, h = np.ceil((hi - lo) / res).astype(int)
    projected = Image.new("L", (int(w), int(h)))
    ground = Image.new("L", projected.size)

    def draw_triangles(image, triangles):
        d = ImageDraw.Draw(image)
        for tris in triangles:
            for t in tris:
                d.polygon([tuple(q) for q in (t[:, :2] - lo) / res], fill=255)

    draw_triangles(projected, removed)
    draw_triangles(ground, retained_ground)
    mask = np.asarray(projected) > 0
    mask = binary_dilation(mask, iterations=1) & ~(np.asarray(ground) > 0)
    rows, cols = np.nonzero(mask)
    centres = lo + np.column_stack([cols + 0.5, rows + 0.5]) * res
    protected = np.zeros(len(centres), bool)
    for f in footprints:
        protected |= near_polygon(centres, f, 0.4)
    centres = centres[~protected]
    filled = Mesh()
    for x, y in centres:
        if not inside((x, y), outer):
            continue
        t = min(trees, key=lambda t: (x - t["x"]) ** 2 + (y - t["y"]) ** 2)
        z = t["ground"] - 0.12
        q = np.array(
            [
                [x - res / 2, y - res / 2, z],
                [x + res / 2, y - res / 2, z],
                [x + res / 2, y + res / 2, z],
                [x - res / 2, y + res / 2, z],
            ]
        )
        filled.quad("sidewalk", q)
    for name, g in filled.scene(material_library()).geometry.items():
        photo.add_geometry(g, geom_name="ground-fill-" + name)

    chain = build_chain()
    info = write_tile(
        photo, out, chain, meshopt=meshopt, generator="photomesh-trees", normals=False
    )
    atlas, mean = leaf_atlas(size=512)
    materials = material_library()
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
        t["_tint"] = leaf_tint(t["colour"], mean)
    skeletons = [grow_tree((t, None)) for t in trees]
    (bv, bf, bn), (lv, lf, luv, ln, lc) = near_meshes(trees, skeletons, 0.05, 180)
    m = Mesh()
    m.cloud("bark", bv, bf, bn)
    m.cloud("leaves", lv, lf, ln, luv)
    tree_scene = m.scene(materials)
    tree_scene.geometry["leaves"].visual.vertex_attributes["color"] = _colour_attr(lc)
    ti = write_tile(
        tree_scene, out / "trees", chain, meshopt=meshopt, normals=True, generator="photomesh-trees"
    )
    p = out / "tileset.json"
    doc = json.loads(p.read_text())
    lon, lat = Transformer.from_crs(25833, 4326, always_xy=True).transform(*outer.T)
    doc["extras"] = {
        "clipPolygon": np.column_stack([lon, lat]).tolist(),
        "companions": [{"url": "trees/tileset.json", "role": "trees", "clipToPatch": True}],
    }
    p.write_text(json.dumps(doc, indent=2))
    report = {
        "buildings_protected": len(buildings),
        "trees": len(trees),
        "photomesh_triangles_kept": preserved,
        "canopy_triangles_removed": removed_count,
        "overlapping_building_triangles_protected": protected_count,
        "ground_cells_inferred": len(centres),
        "atlas_sizes": sizes,
        "photo": info["output"],
        "trees_asset": ti["output"],
    }
    if walls:
        from berlin_lab_pipeline.facades import summary

        report["facades"] = summary(walls, facade_stats)
        (out / "facades.json").write_text(
            json.dumps([{**w.detected, "rebuilt": ok} for w, _, ok in walls], indent=1))
    (out / "build-manifest.json").write_text(json.dumps(report, indent=2))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--obj", type=Path, required=True)
    p.add_argument("--gml", type=Path, nargs="+", required=True)
    p.add_argument("--trees", type=Path, nargs="+", required=True)
    p.add_argument("--polygon", type=float, nargs="+", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--facades", action="store_true",
                   help="rebuild walls from measured windows and balconies (B-079)")
    p.add_argument("--evidence-obj", type=Path,
                   help="original photomesh to read windows from when --obj is the delit one")
    a = p.parse_args()
    print(
        json.dumps(
            build(a.obj, a.gml, a.trees, np.array(a.polygon).reshape(-1, 2), a.out,
                  facades=a.facades, evidence=a.evidence_obj), indent=2
        )
    )


if __name__ == "__main__":
    main()
