"""Offline, reproducible visual-quality pilot from existing source data.

The canopy mask uses measured tree positions and radii. Ground beneath crowns is
an estimate, not a measured DTM. Real photos are accepted only with known
attribution, acceptable registration and sufficient projected pixel density.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image
from scipy import ndimage

from berlin_lab_pipeline import hybrid as h
from berlin_lab_pipeline.detail_bake import Camera, load_tile, sample_texture
from berlin_lab_pipeline.restorer import load_photo


def select_photos(align, meta, max_photos):
    """Filter modern, attributable images. Keep attribution for each selected source."""
    accepted = []
    for row in align:
        m = meta.get(row["file"], {})
        year = re.search(r"\b(20\d{2})\b", str(m.get("date", "")))
        if (row.get("ok") and row.get("inliers", 0) >= 100 and row.get("err", 99) <= 3
                and year and int(year[1]) >= 2015 and m.get("author") and m.get("url")
                and m.get("license") in ("CC BY 4.0", "CC BY-SA 4.0", "CC0")
                and row["cam"]["pos"][2] > 25):
            accepted.append((row, m))
    return sorted(accepted, key=lambda x: -x[0]["inliers"])[:max_photos]


def build(args):
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    bank = json.loads(args.bank.read_text())
    centre = np.array(bank["centre"])
    crop = np.array(bank["crop_utm"])
    local = crop - np.tile(centre[:2], 2)
    vdoc = {"centre": centre.tolist(), "crop_utm": crop.tolist(),
            "crop_local": local.tolist(), "views": []}
    baseline = out / "reference"
    baseline.mkdir(exist_ok=True)
    (baseline / "views.json").write_text(json.dumps(vdoc))
    tile = load_tile(args.obj, centre)
    _, ray = h.caster_for(tile.vertices, tile.faces)
    grid = h.Grid(*[local[0] - 12, local[1] - 12, local[2] + 12, local[3] + 12], 0.4)
    xy = grid.centres()
    buildings = h.lod2_local(args.lod2, centre, local, 32)
    bmask = h.raster_polygons(grid, [r[:, :2] for b in buildings for k, rings in b.surfaces
                                      if k == "RoofSurface" for r in rings[:1]])
    trees = []
    for path in args.trees:
        for t in json.loads(path.read_text())["trees"]:
            if (crop[0]-14 < t["x"] < crop[2]+14 and crop[1]-14 < t["y"] < crop[3]+14):
                trees.append(t)
    angle = -np.pi + (np.arange(8) + .5) * np.pi / 4
    polys = []
    for t in trees:
        rad = np.asarray(t.get("sectors") or [t["crown_radius"]] * 8)
        polys.append(np.column_stack([np.cos(angle)*rad+t["x"]-centre[0],
                                      np.sin(angle)*rad+t["y"]-centre[1]]))
    canopy = h.raster_polygons(grid, polys) & ~bmask
    surf = np.full(len(xy), np.nan)
    rgb = np.zeros((len(xy), 3), dtype=np.float32)
    origins = np.column_stack([xy, np.full(len(xy), 500)])
    directions = np.tile([0., 0., -1.], (len(xy), 1))
    fi, ri, loc = ray.intersects_id(origins, directions, multiple_hits=False, return_locations=True)
    surf[ri] = loc[:, 2]
    bary = trimesh.triangles.points_to_barycentric(tile.vertices[tile.faces[fi]], loc)
    rgb[ri] = sample_texture(tile, fi, bary)
    surf = surf.reshape(grid.h, grid.w)
    rgb = rgb.reshape(grid.h, grid.w, 3)
    valid = np.isfinite(surf) & ~ndimage.binary_dilation(bmask | canopy, iterations=3)
    low = ndimage.minimum_filter(np.where(valid, surf, np.inf), size=21)
    valid &= surf - low < 0.6
    ground = h.fill_holes(np.where(valid, surf, 0), valid)
    ground = ndimage.gaussian_filter(ground, 1.0 / grid.res)
    # A local tree's measured base can anchor the interpolation after aligning
    # height datums. Limit influence to points near the tree.
    anchors = []
    for t in trees:
        c, r, ok = grid.index(np.array([[t["x"]-centre[0], t["y"]-centre[1]]]))
        if ok[0] and t.get("als_points", 0) > 0:
            anchors.append((r[0], c[0], t["ground"]))
    if anchors:
        rr, cc, zz = np.asarray(anchors).T
        rr, cc = rr.astype(int), cc.astype(int)
        offset = np.median(ground[rr, cc] - zz)
        residual = np.clip(zz + offset - ground[rr, cc], -1, 1)
        impulse, weight = np.zeros_like(ground), np.zeros_like(ground)
        np.add.at(impulse, (rr, cc), residual)
        np.add.at(weight, (rr, cc), 1)
        smooth = ndimage.gaussian_filter(weight, 4)
        ground += np.where(smooth > 0.001, ndimage.gaussian_filter(impulse, 4) /
                           np.maximum(smooth, 0.001), 0)
    # Photo fallback uses existing image pixels; unknown ground is filled by
    # nearby ground in hybrid.fill_crowns, never described as recorded imagery.
    valid_rgb = np.isfinite(surf)
    _, nearest = ndimage.distance_transform_edt(~valid_rgb, return_indices=True)
    rgb = rgb[nearest[0], nearest[1]]
    np.savez_compressed(out / "canopy.npz", surface=surf, ground=ground, canopy=canopy,
                        buildings=bmask, rgb=(np.clip(rgb, 0, 1)*255).astype(np.uint8),
                        grid_x0=grid.x0, grid_y1=grid.y1, grid_res=grid.res)
    report = {"trees": len(trees), "tree_ground_anchors": len(anchors),
              "canopy_m2": round(float(canopy.sum()) * grid.res**2, 1),
              "ground_observed_fraction": round(float(valid.mean()), 3),
              "ground_method": "interpolated photomesh + aligned tree ground anchors",
              "imagery": "existing photomesh, not new orthophoto"}
    (out / "ground.json").write_text(json.dumps(report, indent=2))
    print(report, flush=True)

    photo = out / "photo"
    (photo / "views").mkdir(parents=True, exist_ok=True)
    rows = [json.loads(line) for line in args.align.read_text().splitlines()]
    meta = {r["file"]: r for r in map(json.loads, args.meta.read_text().splitlines())}
    for i, (row, m) in enumerate(select_photos(rows, meta, args.max_photos)):
        cam = Camera.from_json(row["cam"])
        # Make depth dimensions divisible by two for the visibility test.
        width, height = cam.width // 2 * 2, cam.height // 2 * 2
        cam = cam.scaled(width, height)
        image = load_photo(args.meta.parent / Path(row["file"]).name, 3072)
        name = f"photo_{i:03d}"
        Image.fromarray((image * 255 + .5).astype(np.uint8)).save(
            photo / "views" / f"{name}.jpg", quality=96)
        np.save(photo / "views" / f"{name}_depth.npy", h.depth_map(ray, cam))
        vdoc["views"].append({"name": name, "pos": cam.pos.tolist(), "rot": cam.rot.tolist(),
                              "fov_deg": cam.fov_deg, "width": width, "height": height,
                              "photo_source": {**m, "inliers": row["inliers"],
                                               "alignment_error_px": row["err"]}})
        print(name, m["title"], flush=True)
    (photo / "views.json").write_text(json.dumps(vdoc, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("obj", "bank", "align", "meta", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    p.add_argument("--lod2", type=Path, nargs="+", required=True)
    p.add_argument("--trees", type=Path, nargs="+", required=True)
    p.add_argument("--max-photos", type=int, default=12)
    build(p.parse_args())


if __name__ == "__main__":
    main()
