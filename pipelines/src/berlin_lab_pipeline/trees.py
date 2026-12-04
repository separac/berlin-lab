"""Tree crowns from the Berlin tree register as shadow casters (B-034, D-031).

The Berlin tree register (Baumbestand, WFS on gdi.berlin.de) lists street and
park trees with position, height, crown diameter and species group. This step
turns each tree into a simple solid: a trunk (hexagonal prism) and a crown
(low-poly ellipsoid). The register has no crown base and no ground height, so:

* ground height: inverse-distance mean of the nearest LoD2 ground surface
  vertices (DHHN2016), the same height system as the buildings;
* crown base: ``max(2 m, 0.35 x tree height)``; crown top = tree height;
* crown radius: half the registered crown diameter.

Output, all in one folder:

* ``deciduous/tileset.json``: crowns of broadleaf trees (shown only in leaf season),
* ``evergreen/tileset.json``: trunks of all trees plus crowns of conifers,
* ``trees.json``: the same crowns as numbers in the local ENU frame of a target
  tileset (the photomesh), for the sun timeline of a tapped point in the viewer.

With ``--mesh`` the step also looks for crowns in the photomesh that the
register lacks (museum and private gardens are not in it): green texture
points above the ground and outside LoD2 roofs form a canopy height model, its
local maxima become extra crowns (column ``from_mesh``).

Usage:
  bl-trees --lod2 LoD2_33_391_5820_1_BE.xml LoD2_33_391_5819_1_BE.xml \
      --bbox 391242.4 5820013.6 391626.4 5820397.1 --margin 60 \
      --target tiles/tum-3912_58200/mobile/tileset.json --out tiles/trees-3912_58200 \
      --mesh tiles/tum-3912_58200/mobile/tileset.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.convert_citygml import parse_citygml
from berlin_lab_pipeline.convert_obj import write_tile
from berlin_lab_pipeline.georef import build_chain

WFS_URL = "https://gdi.berlin.de/services/wfs/baumbestand"
LAYERS = ("baumbestand:anlagenbaeume", "baumbestand:strassenbaeume")

CROWN_BASE_MIN_M = 2.0
CROWN_BASE_SHARE = 0.35
# Leaf season in Berlin, roughly: leaf-out in the second half of April, leaf fall
# in late October and early November. Month and day, both inclusive.
LEAF_SEASON = ((4, 20), (11, 5))

# Linear RGBA colours for the analysis view.
COLOURS = {
    "deciduous": (0.20, 0.42, 0.16, 1.0),
    "conifer": (0.10, 0.28, 0.14, 1.0),
    "trunk": (0.30, 0.22, 0.15, 1.0),
}


@dataclass
class Tree:
    id: str
    e: float
    n: float
    height: float
    crown_diameter: float
    trunk_girth_cm: float | None
    conifer: bool
    genus: str | None
    source: str = "register"

    @property
    def crown_radius(self) -> float:
        return max(self.crown_diameter, 1.0) / 2

    @property
    def crown_base(self) -> float:
        return min(max(CROWN_BASE_MIN_M, CROWN_BASE_SHARE * self.height), self.height - 1.0)


def fetch_wfs(bbox: tuple[float, float, float, float], page: int = 2000) -> list[dict]:
    """All tree features of both register layers inside bbox (EPSG:25833)."""
    features: list[dict] = []
    for layer in LAYERS:
        start = 0
        while True:
            q = {
                "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
                "TYPENAMES": layer, "OUTPUTFORMAT": "application/json",
                "COUNT": str(page), "STARTINDEX": str(start),
                "BBOX": ",".join(f"{v:.1f}" for v in bbox) + ",urn:ogc:def:crs:EPSG::25833",
            }
            with urllib.request.urlopen(f"{WFS_URL}?{urllib.parse.urlencode(q)}", timeout=120) as r:
                doc = json.load(r)
            batch = doc.get("features", [])
            for f in batch:
                f["properties"]["_layer"] = layer.split(":")[1]
            features += batch
            if len(batch) < page:
                break
            start += page
    return features


def parse_trees(features: list[dict]) -> tuple[list[Tree], int]:
    """Trees with a usable height; returns (trees, skipped)."""
    trees, skipped = [], 0
    for f in features:
        p = f["properties"]
        h = p.get("baumhoehe") or 0
        if h < 2 or f.get("geometry", {}).get("type") != "Point":
            skipped += 1
            continue
        e, n = f["geometry"]["coordinates"][:2]
        k = p.get("kronedurch") or 0.3 * h
        trees.append(Tree(
            id=str(p.get("gisid") or f.get("id")), e=float(e), n=float(n), height=float(h),
            crown_diameter=float(k), trunk_girth_cm=p.get("stammumfg"),
            conifer=p.get("art_gruppe") == "Nadelbäume", genus=p.get("gattung_deutsch"),
        ))
    return trees, skipped


def ground_points(gmls: list[Path]) -> np.ndarray:
    """(N, 3) vertices of all LoD2 ground surfaces (EPSG:25833 + DHHN2016)."""
    pts = [r for g in gmls for b in parse_citygml(g) for kind, rings in b.surfaces
           if kind == "GroundSurface" for r in rings]
    if not pts:
        raise SystemExit("no GroundSurface in the LoD2 files")
    return np.unique(np.round(np.vstack(pts), 2), axis=0)


def ground_height(points: np.ndarray, e: np.ndarray, n: np.ndarray, k: int = 12) -> np.ndarray:
    """Inverse-distance mean of the k nearest ground vertices per query point."""
    from scipy.spatial import cKDTree

    k = min(k, len(points))
    d, i = cKDTree(points[:, :2]).query(np.column_stack([e, n]), k=k)
    d, i = d.reshape(len(d), k), i.reshape(len(i), k)
    w = 1.0 / np.maximum(d, 1.0) ** 2
    return (points[i, 2] * w).sum(axis=1) / w.sum(axis=1)


GREEN_EXG = 0.04  # excess green 2g - r - b of the texture (0..1 colours)
CANOPY_MIN_M = 3.0  # lower canopy cells are bushes, cars or noise
CANOPY_MAX_M = 35.0


def roof_triangles_local(gmls: list[Path], chain, target_transform: np.ndarray) -> np.ndarray:
    """LoD2 roof triangles (T, 3, 3) in the target's local ENU frame."""
    from berlin_lab_pipeline.convert_citygml import build_meshes

    v, f, _ = build_meshes([b for g in gmls for b in parse_citygml(g)])["RoofSurface"]
    local = to_local(chain, target_transform, v[:, 0], v[:, 1], v[:, 2])
    return local[f]


def mesh_canopy(mesh_tileset: Path, chain, ground_src: np.ndarray, roofs_local: np.ndarray,
                register: list[Tree], cell: float = 1.0) -> tuple[list[Tree], dict]:
    """Tree crowns that the photomesh shows but the register lacks (private and museum gardens).

    Samples the textured mesh, keeps green surface points (excess green) higher than
    CANOPY_MIN_M above the LoD2 ground and outside LoD2 roofs, rasterises a canopy
    height model, finds crown tops as local maxima (5 m window) and gives each crown
    the canopy cells closest to it. Crowns near a register tree are dropped.
    """
    from scipy import ndimage
    from scipy.spatial import cKDTree

    from berlin_lab_pipeline.lod2_heightmap import rasterize_max
    from berlin_lab_pipeline.mesh_to_splats import load_mesh, read_tileset, sample_splats

    T, content = read_tileset(mesh_tileset)
    s = sample_splats(load_mesh(content), None, 0.5)
    p, rgb = s["positions"], s["colors"]
    e, n, u = p[:, 0], -p[:, 2], p[:, 1]
    exg = 2 * rgb[:, 1] - rgb[:, 0] - rgb[:, 2]
    green = exg > GREEN_EXG

    e0, n0 = np.floor(e.min()), np.floor(n.min())
    w = int(np.ceil((e.max() - e0) / cell)) + 1
    h = int(np.ceil((n.max() - n0) / cell)) + 1
    xs = e0 + (np.arange(w) + 0.5) * cell
    ys = n0 + (np.arange(h) + 0.5) * cell
    gx, gy = np.meshgrid(xs, ys)
    g_local = to_local(chain, T, ground_src[:, 0], ground_src[:, 1], ground_src[:, 2])
    ground = ground_height(g_local, gx.ravel(), gy.ravel()).reshape(h, w)

    i = ((e[green] - e0) / cell).astype(int)
    j = ((n[green] - n0) / cell).astype(int)
    top = np.full((h, w), -np.inf)
    np.maximum.at(top, (j, i), u[green])
    count = np.zeros((h, w), int)
    np.add.at(count, (j, i), 1)
    chm = top - ground
    roofs = ~np.isnan(rasterize_max(roofs_local, (e0, n0), cell, w, h))
    roofs = ndimage.binary_dilation(roofs, iterations=2)
    canopy = (count >= 2) & ~roofs & (chm >= CANOPY_MIN_M) & (chm <= CANOPY_MAX_M)
    canopy = ndimage.binary_opening(canopy)  # drop single cells and thin lines
    chm = np.where(canopy, chm, 0.0)

    smooth = ndimage.gaussian_filter(chm, 1.0)
    peaks = canopy & (smooth == ndimage.maximum_filter(smooth, size=5)) & (chm >= CANOPY_MIN_M)
    pj, pi = np.nonzero(peaks)
    stats = {"green_samples": int(green.sum()), "canopy_cells": int(canopy.sum()),
             "peaks": int(len(pi))}
    if not len(pi):
        return [], stats
    cj, ci = np.nonzero(canopy)
    d, owner = cKDTree(np.column_stack([pi, pj])).query(np.column_stack([ci, cj]),
                                                        distance_upper_bound=8 / cell)
    reg = np.array([[t.e, t.n] for t in register]) if register else np.zeros((0, 2))
    reg_local = to_local(chain, T, reg[:, 0], reg[:, 1], np.full(len(reg), 35.0)) if len(reg) \
        else np.zeros((0, 3))
    reg_r = np.array([t.crown_radius for t in register])
    reg_tree = cKDTree(reg_local[:, :2]) if len(reg) else None

    from pyproj import Transformer

    ecef_to_geo = Transformer.from_crs("EPSG:4978", "EPSG:4979", always_xy=True)
    crowns: list[Tree] = []
    dropped = 0
    for k in range(len(pi)):
        mine = (owner == k) & np.isfinite(d)
        area = mine.sum() * cell * cell
        if area < 4:
            continue
        ce = xs[ci[mine]].mean()
        cn = ys[cj[mine]].mean()
        r = float(np.clip(np.sqrt(area / np.pi), 1.5, 10.0))
        if reg_tree is not None:
            near = reg_tree.query_ball_point([ce, cn], r + reg_r.max())
            if any(np.hypot(*(reg_local[q, :2] - [ce, cn])) < max(3.0, reg_r[q]) + 0.5 * r
                   for q in near):
                dropped += 1
                continue
        height = float(chm[cj[mine], ci[mine]].max())
        x, y, z = (T @ np.array([ce, cn, ground[int((cn - n0) / cell), int((ce - e0) / cell)],
                                 1.0]))[:3]
        lon, lat, hell = ecef_to_geo.transform(x, y, z)
        se, sn, _ = chain.to_geo3d.transform(lon, lat, hell, direction="INVERSE")
        crowns.append(Tree(id=f"mesh-{k}", e=float(se), n=float(sn), height=height,
                           crown_diameter=2 * r, trunk_girth_cm=None, conifer=False,
                           genus=None, source="mesh"))
    stats.update({"crowns": len(crowns), "dropped_near_register": dropped})
    return crowns, stats


def _ellipsoid(subdivisions: int = 1):
    import trimesh

    return trimesh.creation.icosphere(subdivisions=subdivisions)


def tree_meshes(trees: list[Tree], ground: np.ndarray) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """(vertices, faces) per part in source coordinates; flat-shaded crowns, prism trunks."""
    import trimesh

    unit = _ellipsoid()
    parts: dict[str, list] = {"deciduous": [], "conifer": [], "trunk": []}
    for t, z0 in zip(trees, ground, strict=True):
        r = t.crown_radius
        half = (t.height - t.crown_base) / 2
        v = unit.vertices * np.array([r, r, half]) + np.array([t.e, t.n, z0 + t.crown_base + half])
        parts["conifer" if t.conifer else "deciduous"].append((v, unit.faces))
        girth = (t.trunk_girth_cm or 60) / 100
        trunk = trimesh.creation.cylinder(radius=max(girth / (2 * np.pi), 0.1),
                                          height=t.crown_base + half, sections=6)
        tv = trunk.vertices + np.array([t.e, t.n, z0 + (t.crown_base + half) / 2])
        parts["trunk"].append((tv, trunk.faces))
    out = {}
    for kind, items in parts.items():
        if not items:
            continue
        offs = np.cumsum([0] + [len(v) for v, _ in items[:-1]])
        out[kind] = (np.vstack([v for v, _ in items]),
                     np.vstack([f + o for (_, f), o in zip(items, offs, strict=True)]))
    return out


def _scene(meshes: dict[str, tuple[np.ndarray, np.ndarray]], kinds: tuple[str, ...]):
    import trimesh
    from trimesh.visual.material import PBRMaterial

    scene = trimesh.Scene()
    for kind in kinds:
        if kind not in meshes:
            continue
        v, f = meshes[kind]
        mesh = trimesh.Trimesh(vertices=v, faces=f, process=False)
        # Flat shading: unshare vertices so every triangle carries its own normal.
        mesh.unmerge_vertices()
        mesh.visual = trimesh.visual.TextureVisuals(material=PBRMaterial(
            name=kind, baseColorFactor=COLOURS[kind], metallicFactor=0.0, roughnessFactor=1.0))
        scene.add_geometry(mesh, geom_name=kind)
    return scene


def to_local(chain, target_transform: np.ndarray, e, n, h) -> np.ndarray:
    """EPSG:25833 + DHHN2016 -> local ENU (east, north, up) of the target tileset."""
    x, y, z = chain.to_ecef.transform(np.asarray(e), np.asarray(n), np.asarray(h))
    ecef = np.column_stack([x, y, z, np.ones(len(np.atleast_1d(x)))])
    return (np.linalg.inv(target_transform) @ ecef.T).T[:, :3]


def read_transform(tileset: Path) -> np.ndarray:
    doc = json.loads(tileset.read_text(encoding="utf-8"))
    return np.array(doc["root"]["transform"], dtype=np.float64).reshape(4, 4).T


def in_bbox(trees: list[Tree], bbox, margin: float) -> list[Tree]:
    x0, y0, x1, y1 = bbox
    return [t for t in trees
            if x0 - margin <= t.e <= x1 + margin and y0 - margin <= t.n <= y1 + margin]


def build(trees: list[Tree], gmls: list[Path], target: Path, out: Path, meshopt: bool = False,
          allow_ballpark: bool = False, mesh: Path | None = None) -> dict:
    import pyproj
    import trimesh

    chain = build_chain(allow_ballpark=allow_ballpark)
    gpts = ground_points(gmls)
    canopy_stats = None
    if mesh is not None:
        extra, canopy_stats = mesh_canopy(mesh, chain, gpts,
                                          roof_triangles_local(gmls, chain, read_transform(mesh)),
                                          trees)
        trees = trees + extra
    ground = ground_height(gpts, np.array([t.e for t in trees]), np.array([t.n for t in trees]))
    meshes = tree_meshes(trees, ground)
    tiles = {}
    for name, kinds in (("deciduous", ("deciduous",)), ("evergreen", ("conifer", "trunk"))):
        if not any(k in meshes for k in kinds):
            continue
        tile = write_tile(_scene(meshes, kinds), out / name, chain, meshopt=meshopt,
                          generator="trees", normals=True)
        tiles[name] = {**tile["output"], "tileset": f"{name}/tileset.json"}

    T = read_transform(target)
    base = to_local(chain, T, [t.e for t in trees], [t.n for t in trees],
                    ground + np.array([t.crown_base for t in trees]))
    top = to_local(chain, T, [t.e for t in trees], [t.n for t in trees],
                   ground + np.array([t.height for t in trees]))
    gnd = to_local(chain, T, [t.e for t in trees], [t.n for t in trees], ground)
    rows = [[round(float(b[0]), 2), round(float(b[1]), 2), round(float(g[2]), 2),
             round(float(b[2]), 2), round(float(tp[2]), 2), round(t.crown_radius, 2),
             0 if t.conifer else 1, 1 if t.source == "mesh" else 0]
            for t, b, tp, g in zip(trees, base, top, gnd, strict=True)]
    doc = {
        "schema": "berlin-lab/trees@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "trees (B-034)",
        "source": "Baumbestand Berlin (Anlagen- und Straßenbäume), WFS " + WFS_URL,
        "frame": "local ENU (east, north, up) of the target tileset, metres",
        "target": target.name,
        "transform": [float(x) for x in T.T.flatten()],  # column-major, like 3D Tiles
        "columns": ["east", "north", "ground", "crown_base", "top", "crown_radius", "deciduous",
                    "from_mesh"],
        "model": {
            "crown": "ellipsoid, radius = crown diameter / 2, from crown base to tree height",
            "crown_base": f"max({CROWN_BASE_MIN_M} m, {CROWN_BASE_SHARE} x height)",
            "ground": "inverse-distance mean of the 12 nearest LoD2 ground surface vertices",
            "from_mesh": "crowns found in the photomesh where the register has no tree "
                         "(green texture, canopy height model, local maxima)",
        },
        "leaf_season": {"from": list(LEAF_SEASON[0]), "to": list(LEAF_SEASON[1])},
        "tilesets": {k: v["tileset"] for k, v in tiles.items()},
        "trees": rows,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "trees.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n", encoding="utf-8")
    manifest = {
        "schema": "berlin-lab/build-manifest@1",
        "run_id": uuid.uuid4().hex[:12],
        "created": doc["created"],
        "step": "trees (B-034)",
        "input": {"register": doc["source"],
                  "lod2": [{"file": g.name, "sha256": hashlib.sha256(g.read_bytes()).hexdigest()}
                           for g in gmls],
                  "target": target.name},
        "parameters": {"crown_base_min_m": CROWN_BASE_MIN_M,
                       "crown_base_share": CROWN_BASE_SHARE, "leaf_season": LEAF_SEASON,
                       "mesh": mesh.name if mesh else None, "green_exg": GREEN_EXG,
                       "canopy_min_m": CANOPY_MIN_M},
        "trees": {"total": len(trees), "conifer": sum(t.conifer for t in trees),
                  "from_mesh": sum(t.source == "mesh" for t in trees)},
        "mesh_canopy": canopy_stats,
        "ground_m": {"min": round(float(ground.min()), 2), "max": round(float(ground.max()), 2)},
        "transformation": chain.description,
        "ballpark": chain.ballpark,
        "tools": {"trimesh": trimesh.__version__, "pyproj": pyproj.__version__,
                  "numpy": np.__version__, "proj": pyproj.proj_version_str},
        "meshopt": meshopt,
        "tiles": tiles,
    }
    (out / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                             encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--lod2", type=Path, nargs="+", required=True,
                   help="LoD2 CityGML files for the ground height")
    p.add_argument("--bbox", type=float, nargs=4, required=True,
                   metavar=("E0", "N0", "E1", "N1"), help="EPSG:25833")
    p.add_argument("--margin", type=float, default=60.0,
                   help="also take trees this far outside the bbox (their shadows reach in)")
    p.add_argument("--geojson", type=Path, nargs="*",
                   help="use saved WFS responses instead of fetching")
    p.add_argument("--save-geojson", type=Path, help="write the fetched features here")
    p.add_argument("--target", type=Path, required=True,
                   help="tileset whose local frame trees.json uses (the photomesh)")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mesh", type=Path,
                   help="photomesh tileset: add crowns it shows but the register lacks")
    p.add_argument("--meshopt", action="store_true")
    p.add_argument("--allow-ballpark", action="store_true")
    a = p.parse_args(argv)

    t0 = time.time()
    x0, y0, x1, y1 = a.bbox
    m = a.margin
    if a.geojson:
        features = [f for g in a.geojson
                    for f in json.loads(g.read_text(encoding="utf-8"))["features"]]
    else:
        features = fetch_wfs((x0 - m, y0 - m, x1 + m, y1 + m))
        if a.save_geojson:
            a.save_geojson.write_text(json.dumps({"type": "FeatureCollection",
                                                  "features": features}), encoding="utf-8")
    trees, skipped = parse_trees(features)
    trees = in_bbox(trees, a.bbox, m)
    if not trees:
        raise SystemExit("no trees inside the bounding box")
    result = build(trees, a.lod2, a.target.resolve(), a.out.resolve(), a.meshopt,
                   a.allow_ballpark, a.mesh.resolve() if a.mesh else None)
    result["skipped_features"] = skipped
    result["seconds"] = round(time.time() - t0, 1)
    print(json.dumps({k: result[k] for k in ("trees", "mesh_canopy", "ground_m", "tiles",
                                              "skipped_features", "seconds")}, indent=2))


if __name__ == "__main__":
    main()
