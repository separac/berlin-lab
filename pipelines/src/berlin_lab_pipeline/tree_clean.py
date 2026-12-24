"""Take the baked tree blobs out of a photomesh tile and close the ground (B-079).

The photomesh drapes every crown to the ground like a blanket, which hides facades and
clashes with the modelled trees of bl-tree-lod. This step removes the triangles inside the
measured crown outlines (trees.json), never inside a building footprint, and closes the
holes with a height field and colours interpolated from the ground around them. The closed
ground is inferred, not surveyed; the manifest says how much there is.

Usage (result is a normal tile OBJ, so bl-facades and bl-texture-lod can follow):
  bl-tree-clean delit/X/Mesh_X.obj --trees trees/trees.json --gml LoD2_*.xml --out clean/X
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

CELL_M = 0.5
FOOTPRINT_MARGIN_M = 0.7


def crown_mask(points: np.ndarray, trees: list[dict]) -> np.ndarray:
    """Points inside a measured crown outline (eight sectors), above the trunk foot."""
    from scipy.spatial import cKDTree

    hit = np.zeros(len(points), bool)
    if not len(points):
        return hit
    index = cKDTree(points[:, :2])
    for t in trees:
        sectors = np.asarray(t.get("sectors") or [t["crown_radius"]] * 8, dtype=float)
        near = np.asarray(index.query_ball_point([t["x"], t["y"]], sectors.max() + 0.7), dtype=int)
        if not len(near):
            continue
        d = points[near, :2] - [t["x"], t["y"]]
        angle = np.arctan2(d[:, 1], d[:, 0])
        radius = sectors[np.clip(((angle + np.pi) / (np.pi / 4)).astype(int), 0, 7)]
        z = points[near, 2] - t["ground"]
        hit[near] |= (np.hypot(*d.T) < radius + 0.7) & (z > 1.4) & (z < t["height"] + 2.0)
    return hit


class Grid:
    """Raster over the tile; row 0 is the south edge."""

    def __init__(self, lo: np.ndarray, hi: np.ndarray, cell: float = CELL_M) -> None:
        self.lo, self.cell = np.asarray(lo, dtype=float), cell
        self.w, self.h = (int(np.ceil(x / cell)) for x in np.asarray(hi) - self.lo)

    def index(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        c = np.floor((xy - self.lo) / self.cell).astype(int)
        return np.clip(c[:, 1], 0, self.h - 1), np.clip(c[:, 0], 0, self.w - 1)

    def polygons(self, rings) -> np.ndarray:
        from PIL import Image, ImageDraw

        image = Image.new("L", (self.w, self.h))
        draw = ImageDraw.Draw(image)
        for r in rings:
            draw.polygon([tuple(p) for p in (r[:, :2] - self.lo) / self.cell], fill=255)
        return np.asarray(image) > 0


def calm(colours: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Known cells that look like ground: no dark gaps, white roofs or bright car paint."""
    peak, low = colours.max(axis=-1), colours.min(axis=-1)
    grey = (peak - low < 50) & (peak > 70) & (peak < 215)
    grass = (colours[..., 1] >= peak) & (peak > 55) & (peak < 190)
    ok = known & (grey | grass)
    return ok if ok.any() else known


def spread(values: np.ndarray, known: np.ndarray, sigmas=(1, 2, 4, 8, 16, 32, 64),
           keep: bool = True) -> np.ndarray:
    """Fill unknown cells smoothly from the known ones, near ones first.

    With ``keep=False`` the known cells are smoothed as well.
    """
    from scipy.ndimage import gaussian_filter

    out = np.where(known[..., None], values, 0.0)
    todo = ~known if keep else np.ones_like(known)
    weight = known.astype(np.float32)
    for sigma in sigmas:
        w = gaussian_filter(weight, sigma)
        ok = todo & (w > 0.02)
        for k in range(values.shape[2]):
            v = gaussian_filter(np.where(known, values[..., k], 0.0).astype(np.float32), sigma)
            out[..., k][ok] = v[ok] / w[ok]
        todo &= ~ok
        if not todo.any():
            break
    if todo.any() and known.any():
        out[todo] = values[known].mean(axis=0)
    return out


def ground_patch(heights, colours, known, holes, grid: Grid):
    """Triangles (soup), UVs and texture that close ``holes`` in the ground."""
    from PIL import Image
    from scipy.ndimage import gaussian_filter

    z = gaussian_filter(spread(heights[..., None], known)[..., 0], 1.0)
    paint = spread(colours, calm(colours, known), (3, 6, 12, 24, 48), keep=False)
    # Corner heights are the mean of the four cells around them.
    pad = np.pad(z, 1, mode="edge")
    corner = (pad[:-1, :-1] + pad[1:, :-1] + pad[:-1, 1:] + pad[1:, 1:]) / 4
    r, c = np.nonzero(holes)
    dr, dc = np.array([0, 0, 1, 0, 1, 1]), np.array([0, 1, 1, 0, 1, 0])
    rr, cc = r[:, None] + dr, c[:, None] + dc
    tri = np.stack([grid.lo[0] + cc * grid.cell, grid.lo[1] + rr * grid.cell,
                    corner[rr, cc] - 0.03], axis=-1)
    uv = np.stack([cc / grid.w, rr / grid.h], axis=-1)
    rgb = np.clip(gaussian_filter(paint, (4, 4, 0)), 0, 255).astype(np.uint8)
    image = Image.fromarray(rgb[::-1]).resize((grid.w * 2, grid.h * 2), Image.BICUBIC)
    grain = np.random.default_rng(7).normal(0, 3.0, (grid.h * 2, grid.w * 2, 1))
    image = np.clip(np.asarray(image) + grain, 0, 255).astype(np.uint8)
    return tri.reshape(-1, 3, 3), uv.reshape(-1, 3, 2), image


def clean_tile(obj: Path, trees_file: Path, gml: list[Path], out: Path) -> dict:
    from PIL import Image
    from scipy.ndimage import binary_closing, binary_dilation

    from berlin_lab_pipeline.convert_citygml import in_bbox, parse_citygml
    from berlin_lab_pipeline.facades import load_mesh, tile_textures, write_obj

    t0 = time.time()
    tile = load_mesh(obj, np.zeros(3))
    lo, hi = tile.vertices[:, :2].min(axis=0), tile.vertices[:, :2].max(axis=0)
    trees = [t for t in json.loads(trees_file.read_text())["trees"]
             if t["height"] >= 2 and t["crown_radius"] >= 0.6
             and np.all([t["x"], t["y"]] > lo - 15) and np.all([t["x"], t["y"]] < hi + 15)]
    if not trees:
        raise SystemExit(f"{trees_file}: no trees inside this tile")
    buildings = [b for g in gml for b in parse_citygml(g) if in_bbox(b, (*lo, *hi), 10)]
    grid = Grid(lo, hi)
    prints = grid.polygons([r[0] for b in buildings for k, r in b.surfaces
                            if k == "GroundSurface"])
    margin = int(np.ceil(FOOTPRINT_MARGIN_M / grid.cell))
    protected = binary_dilation(prints, iterations=margin)

    corners = tile.vertices[tile.faces]
    centroid = corners.mean(axis=1)
    crown = crown_mask(centroid, trees)
    # At a house only triangles that stay close to it are kept; long shreds belong to the crown.
    close = binary_dilation(prints, iterations=3 * margin)
    safe = protected[grid.index(centroid[:, :2])]
    for i in range(3):
        safe &= close[grid.index(corners[:, i, :2])]
    erase = crown & ~safe

    # Terrain level from the tree feet, to tell ground triangles from cars, walls and roofs.
    from scipy.spatial import cKDTree

    feet = np.array([[t["x"], t["y"], t["ground"]] for t in trees])
    k = min(4, len(feet))
    _, near = cKDTree(feet[:, :2]).query(centroid[:, :2], k=k)
    level = feet[near.reshape(len(centroid), k), 2].mean(axis=1)
    n = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    flat = np.abs(n[:, 2]) > 0.8 * np.maximum(np.linalg.norm(n, axis=1), 1e-9)
    ground = ~erase & flat & (np.abs(centroid[:, 2] - level) < 1.2) & ~safe

    holes = binary_closing(grid.polygons(corners[erase]), iterations=1)
    # Every triangle that is still there and low covers the ground too (kerbs, parked cars).
    low = ~erase & (centroid[:, 2] < level + 1.4)
    holes &= ~grid.polygons(corners[low]) & ~prints
    holes = binary_dilation(holes, iterations=1) & ~prints

    # Height and colour of the visible ground, sampled at the triangle centres.
    total = np.zeros((grid.h, grid.w, 4))
    count = np.zeros((grid.h, grid.w))
    for i, image in enumerate(tile.textures):
        sel = np.flatnonzero(ground & (tile.material == i))
        uv = tile.uv[tile.faces[sel]].mean(axis=1)
        h, w = image.shape[:2]
        rgb = image[np.clip(((1 - uv[:, 1]) * h).astype(int), 0, h - 1),
                    np.clip((uv[:, 0] * w).astype(int), 0, w - 1), :3]
        cell = grid.index(centroid[sel, :2])
        np.add.at(total, cell, np.column_stack([centroid[sel, 2], rgb]))
        np.add.at(count, cell, 1)
    known = count > 0
    if not known.any():
        raise SystemExit("no ground triangles found next to the trees")
    mean = total / np.maximum(count, 1)[..., None]
    tri, uv, image = ground_patch(mean[..., 0], mean[..., 1:], known, holes, grid)

    out.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, tex in enumerate(tile_textures(obj, tile)):
        f = tile.faces[(tile.material == i) & ~erase]
        shutil.copyfile(obj.parent / tex, out / Path(tex).name)
        parts.append((f"photo{i}", tile.vertices[f], tile.uv[f], Path(tex).name))
    Image.fromarray(image).save(out / "ground.jpg", quality=92)
    parts.append(("ground", tri, uv, "ground.jpg"))
    write_obj(out / obj.name, parts)
    report = {
        "schema": "berlin-lab/build-manifest@1", "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"), "step": "tree-clean (B-079)",
        "input": [{"file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                  for p in (obj, trees_file, *gml)],
        "parameters": {"cell_m": grid.cell, "footprint_margin_m": FOOTPRINT_MARGIN_M},
        "trees": len(trees), "triangles": len(corners), "triangles_removed": int(erase.sum()),
        "crown_triangles_kept_at_buildings": int((crown & safe).sum()),
        "ground_inferred_m2": round(float(holes.sum() * grid.cell**2)),
        "seconds": round(time.time() - t0, 1),
    }
    (out / "tree-clean-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("obj", type=Path)
    p.add_argument("--trees", type=Path, required=True, help="trees.json from bl-tree-lod")
    p.add_argument("--gml", type=Path, nargs="+", required=True, help="LoD2 CityGML files")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    print(json.dumps(clean_tile(a.obj, a.trees, a.gml, a.out), indent=2))


if __name__ == "__main__":
    main()
