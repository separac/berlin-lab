"""Hybrid block geometry: LoD2 shell, photomesh details and modelled trees (B-058, D-034).

The photomesh is "mushy" mostly because of its geometry: walls bulge, edges are
rounded, and trees are melted blobs fused with the ground. LoD2 has crisp planar
walls and roofs but no details. The hybrid takes the best of both for one block:

* ``canopy``: trees from the true orthophoto 2025 (colour infrared, NDVI) plus
  the canopy height of the photomesh; crowns are split by watershed around
  register trees and canopy-height maxima. Output ``canopy.json`` (one row per
  crown with position, ground, height, crown radius, genus) and ``canopy.npz``
  (rasters for the next steps).
* ``shell``: LoD2 walls and roofs replace photomesh faces that lie close to them
  (``--near``) or inside a building; photomesh faces stay where they stand out
  (columns, porticos, domes, ground, water). Tree crowns are cut out of the mesh
  and the ground below them is closed with a grid from the ground model.
* ``bake``: texture for the hybrid geometry from the same views as ``bl-detail``
  (original renders or AI-enhanced images), visibility checked against the new
  geometry *and* the depth of the old renders (so crowns in front of a wall do
  not paint the wall). Texels no view covers take the photomesh texture straight
  behind them, the ground under crowns a colour-matched, inpainted orthophoto.

Trees themselves are modelled by ``bl-tree-models`` from ``canopy.json``.

With ``--als`` (B-059, D-035, points from ``bl-als points``) the laser scan 2025
becomes the measured layer: ``canopy`` takes the ground from the ground echoes and
trunk, crown base and height of each tree from its leaf-off echoes; ``shell`` adds
boxes for dormers, chimneys and lift shafts where the laser surface rises above
the LoD2 roof and drops the photomesh blobs there.

Usage:
  bl-hybrid canopy Mesh.obj --views v1 --lod2 LoD2_33_391_5820_1_BE.xml --out hy
  bl-hybrid shell Mesh.obj --views v1 --lod2 LoD2_33_391_5820_1_BE.xml --canopy hy --out hy
  bl-hybrid bake Mesh.obj --views v1 --shell hy/hybrid-shell.npz --canopy hy \\
      --enhanced out-flux2 --enhancer flux2-klein-4b-q8 --out hy/bake-flux2
"""

from __future__ import annotations

import argparse
import io
import json
import time
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.convert_citygml import parse_citygml, triangulate
from berlin_lab_pipeline.detail_bake import (
    Camera,
    _sha256,
    dilate,
    load_tile,
    raster_uv,
    repack,
    sample_bilinear,
    sample_texture,
)

WMS_URL = "https://gdi.berlin.de/services/wms/truedop_2025_sommer"
WMS_LAYERS = {"cir": "truedop_2025_sommer_cir", "rgb": "truedop_2025_sommer_rgb"}
ORTHO_RES_M = 0.2  # native ground resolution of the TrueDOP 2025
NDVI_TREE = 0.22  # vegetation in the colour-infrared orthophoto
CANOPY_MIN_M = 2.0  # canopy height above ground for a tree pixel
CROWN_LIFT_M = 1.0  # photomesh faces this far above ground inside the canopy are crown

SOURCE_LOD2, SOURCE_MESH, SOURCE_FILL = 0, 1, 2


# ---------------------------------------------------------------- rasters


class Grid:
    """North-up raster over [e0, e1] x [n0, n1] in local metres (origin = views centre)."""

    def __init__(self, x0: float, y0: float, x1: float, y1: float, res: float):
        self.x0, self.y1, self.res = x0, y1, res
        self.w = int(round((x1 - x0) / res))
        self.h = int(round((y1 - y0) / res))

    def centres(self) -> np.ndarray:
        xs = self.x0 + (np.arange(self.w) + 0.5) * self.res
        ys = self.y1 - (np.arange(self.h) + 0.5) * self.res
        gx, gy = np.meshgrid(xs, ys)
        return np.column_stack([gx.ravel(), gy.ravel()])

    def index(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Column, row and inside flag of local points."""
        c = np.floor((xy[:, 0] - self.x0) / self.res).astype(int)
        r = np.floor((self.y1 - xy[:, 1]) / self.res).astype(int)
        ok = (c >= 0) & (c < self.w) & (r >= 0) & (r < self.h)
        return np.clip(c, 0, self.w - 1), np.clip(r, 0, self.h - 1), ok

    def sample(self, img: np.ndarray, xy: np.ndarray) -> np.ndarray:
        """Bilinear sample of a raster at local points."""
        px = (xy[:, 0] - self.x0) / self.res
        py = (self.y1 - xy[:, 1]) / self.res
        a = img if img.ndim == 3 else img[..., None]
        out = sample_bilinear(a.astype(np.float32), px, py)
        return out if img.ndim == 3 else out[:, 0]

    def window(self, r0: int, r1: int, c0: int, c1: int) -> Grid:
        """Grid of the sub-raster [r0:r1, c0:c1]."""
        g = Grid.__new__(Grid)
        g.x0, g.y1, g.res = self.x0 + c0 * self.res, self.y1 - r0 * self.res, self.res
        g.w, g.h = c1 - c0, r1 - r0
        return g

    def to_json(self) -> dict:
        return {"x0": self.x0, "y1": self.y1, "res": self.res, "w": self.w, "h": self.h}

    @staticmethod
    def from_arrays(d) -> Grid:
        g = Grid.__new__(Grid)
        g.x0, g.y1, g.res = float(d["grid_x0"]), float(d["grid_y1"]), float(d["grid_res"])
        g.h, g.w = d["surface"].shape
        return g


def fetch_ortho(layer: str, bbox_utm: tuple[float, float, float, float], w: int,
                h: int) -> np.ndarray:
    """One WMS GetMap of the TrueDOP 2025 as uint8 (h, w, 3)."""
    from PIL import Image

    q = {"SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": layer,
         "STYLES": "", "CRS": "EPSG:25833", "FORMAT": "image/png", "WIDTH": str(w),
         "HEIGHT": str(h), "BBOX": ",".join(f"{v:.2f}" for v in bbox_utm)}
    with urllib.request.urlopen(f"{WMS_URL}?{urllib.parse.urlencode(q)}", timeout=180) as r:
        data = r.read()
    img = Image.open(io.BytesIO(data)).convert("RGB")
    if img.size != (w, h):
        raise SystemExit(f"WMS returned {img.size}, expected {(w, h)}")
    return np.asarray(img)


def raster_polygons(grid: Grid, polys: list[np.ndarray]) -> np.ndarray:
    """Boolean mask of local (N, 2) polygons on the grid."""
    from PIL import Image, ImageDraw

    img = Image.new("L", (grid.w, grid.h), 0)
    d = ImageDraw.Draw(img)
    for p in polys:
        px = (p[:, 0] - grid.x0) / grid.res
        py = (grid.y1 - p[:, 1]) / grid.res
        if len(p) >= 3:
            d.polygon(list(zip(px.tolist(), py.tolist(), strict=True)), fill=1)
    return np.asarray(img, dtype=bool)


def fill_holes(values: np.ndarray, valid: np.ndarray, step: int = 4) -> np.ndarray:
    """Fill invalid raster cells by linear interpolation (nearest outside the hull)."""
    from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator

    rr, cc = np.nonzero(valid)
    sel = (rr % step == 0) & (cc % step == 0)
    if sel.sum() < 16:
        sel = np.ones(len(rr), dtype=bool)
    pts = np.column_stack([rr[sel], cc[sel]]).astype(np.float64)
    vals = values[rr[sel], cc[sel]]
    out = values.copy()
    hole = np.argwhere(~valid).astype(np.float64)
    if len(hole):
        lin = LinearNDInterpolator(pts, vals)(hole)
        bad = ~np.isfinite(lin)
        if bad.any():
            lin[bad] = NearestNDInterpolator(pts, vals)(hole[bad])
        out[~valid] = lin
    return out


# ---------------------------------------------------------------- inputs


def lod2_local(gmls: list[Path], centre: np.ndarray, crop: tuple[float, float, float, float],
               margin: float) -> list:
    """LoD2 buildings near the crop, rings shifted to local metres."""
    x0, y0, x1, y1 = crop
    out = []
    for g in gmls:
        for b in parse_citygml(g):
            p = b.points()
            lx, ly = p[:, 0] - centre[0], p[:, 1] - centre[1]
            if lx.max() < x0 - margin or lx.min() > x1 + margin or ly.max() < y0 - margin or \
                    ly.min() > y1 + margin:
                continue
            b.surfaces = [(k, [r - np.array([centre[0], centre[1], 0.0]) for r in rings])
                          for k, rings in b.surfaces]
            out.append(b)
    return out


def lod2_mesh(buildings: list, polygons: bool = False):
    """Vertices, faces and surface kind (0 wall, 1 roof, 2 ground, 3 other) of LoD2;
    with ``polygons`` also the polygon index of every triangle."""
    kinds = {"WallSurface": 0, "RoofSurface": 1, "GroundSurface": 2}
    vs, fs, ks, ps = [], [], [], []
    off = 0
    for b in buildings:
        for kind, rings in b.surfaces:
            try:
                v, f = triangulate(rings)
            except Exception:  # degenerate polygon
                continue
            if not len(f):
                continue
            vs.append(v)
            fs.append(f + off)
            ks.append(np.full(len(f), kinds.get(kind, 3)))
            ps.append(np.full(len(f), len(ps)))
            off += len(v)
    if polygons:
        return np.vstack(vs), np.vstack(fs), np.concatenate(ks), np.concatenate(ps)
    return np.vstack(vs), np.vstack(fs), np.concatenate(ks)


def caster_for(vertices: np.ndarray, faces: np.ndarray):
    import trimesh

    if not trimesh.ray.has_embree:
        raise SystemExit("bl-hybrid needs Embree: pip install embreex")
    mesh = trimesh.Trimesh(vertices, faces, process=False)
    return mesh, trimesh.ray.ray_pyembree.RayMeshIntersector(mesh)


def surface_height(ray, xy: np.ndarray, top: float = 500.0) -> np.ndarray:
    """Highest surface (first hit from above) at local points, NaN where empty."""
    o = np.column_stack([xy, np.full(len(xy), top)])
    d = np.tile([0, 0, -1.0], (len(xy), 1))
    out = np.full(len(xy), np.nan)
    for s in range(0, len(xy), 400_000):
        _, ri, loc = ray.intersects_id(o[s:s + 400_000], d[s:s + 400_000], multiple_hits=False,
                                       return_locations=True)
        out[s + ri] = loc[:, 2]
    return out


def tree_points(pts: dict, grid: Grid, crown: np.ndarray, offset: float, ground: np.ndarray,
                buildings: np.ndarray, pad_m: float = 1.0) -> np.ndarray:
    """Laser points above ground inside one crown (mask dilated by ``pad_m``), shifted onto
    the photomesh heights; (N, 3) local metres."""
    from scipy import ndimage

    rr, cc = np.nonzero(crown)
    if not len(rr):
        return np.zeros((0, 3))
    pad = int(round(pad_m / grid.res))
    r0, r1 = max(rr.min() - pad, 0), min(rr.max() + pad + 1, grid.h)
    c0, c1 = max(cc.min() - pad, 0), min(cc.max() + pad + 1, grid.w)
    sub = ndimage.binary_dilation(crown[r0:r1, c0:c1], iterations=pad) & \
        ~buildings[r0:r1, c0:c1]
    x0 = grid.x0 + c0 * grid.res
    y1 = grid.y1 - r0 * grid.res
    m = (pts["cls"] == 5) & (pts["x"] >= x0) & (pts["x"] < x0 + (c1 - c0) * grid.res) & \
        (pts["y"] <= y1) & (pts["y"] > y1 - (r1 - r0) * grid.res)
    xyz = np.column_stack([pts["x"][m], pts["y"][m], pts["z"][m] + offset]).astype(np.float64)
    c, r, ok = grid.index(xyz[:, :2])
    inside = ok & sub[np.clip(r - r0, 0, r1 - r0 - 1), np.clip(c - c0, 0, c1 - c0 - 1)]
    xyz = xyz[inside]
    g = ground[r[inside], c[inside]]
    return xyz[xyz[:, 2] > g + 0.8]


# ---------------------------------------------------------------- canopy


def segment_crowns(grid: Grid, chm: np.ndarray, ground: np.ndarray, canopy: np.ndarray,
                   wfs: list[dict], centre: np.ndarray, peak_window: float, min_height: float,
                   als_pts: dict | None = None, als_off: float = 0.0,
                   bmask: np.ndarray | None = None,
                   keep_points: bool = False) -> tuple[list[dict], np.ndarray]:
    """Single crowns from a canopy mask: register trees (WFS features) and canopy height
    maxima away from them seed a watershed. Returns one row per crown and the label image.
    With laser points the height, trunk and crown base come from the echoes (B-059);
    ``keep_points`` keeps them per row under ``_points`` (not JSON)."""
    from scipy import ndimage
    from skimage.segmentation import watershed

    px = max(1, int(round(1.0 / grid.res)))
    if bmask is None:
        bmask = np.zeros(canopy.shape, dtype=bool)
    # seeds: register trees inside the canopy, then canopy height maxima away from them
    smooth = ndimage.gaussian_filter(np.where(canopy, chm, 0.0), 0.8 / grid.res)
    near_canopy = ndimage.binary_dilation(canopy, iterations=px * 2)
    seeds: list[tuple[float, float, dict | None]] = []
    for f in wfs:
        if f.get("geometry", {}).get("type") != "Point":
            continue
        e, nn = f["geometry"]["coordinates"][:2]
        xy = np.array([[e - centre[0], nn - centre[1]]])
        c, r, inside = grid.index(xy)
        if inside[0] and near_canopy[r[0], c[0]]:
            seeds.append((xy[0, 0], xy[0, 1], f["properties"]))
    win = int(round(peak_window / grid.res)) | 1
    peaks = (smooth == ndimage.maximum_filter(smooth, size=win)) & (smooth > min_height)
    pk = np.argwhere(peaks)
    pxy = np.column_stack([grid.x0 + (pk[:, 1] + 0.5) * grid.res,
                           grid.y1 - (pk[:, 0] + 0.5) * grid.res])
    if seeds and len(pxy):
        from scipy.spatial import cKDTree

        d, _ = cKDTree(np.array([(sx, sy) for sx, sy, _ in seeds])).query(pxy)
        pxy = pxy[d > peak_window * 0.6]
    seeds.extend((float(x), float(y), None) for x, y in pxy)
    markers = np.zeros(canopy.shape, dtype=np.int32)
    for i, (x, y, _) in enumerate(seeds):
        c, r, inside = grid.index(np.array([[x, y]]))
        if inside[0]:
            markers[r[0], c[0]] = i + 1
    crowns = watershed(-smooth, markers, mask=canopy)

    veg = None
    if als_pts is not None:  # class-5 echoes sorted by northing, cut into bands per crown
        m5 = als_pts["cls"] == 5
        order = np.argsort(als_pts["y"][m5], kind="stable")
        veg = {k: als_pts[k][m5][order] for k in ("x", "y", "z", "cls")}
    pad = max(1, int(round(1.0 / grid.res))) + 1
    boxes = ndimage.find_objects(crowns)
    rows = []
    for i, (x, y, props) in enumerate(seeds):
        if i >= len(boxes) or boxes[i] is None:
            continue
        r0, r1 = max(boxes[i][0].start - pad, 0), min(boxes[i][0].stop + pad, grid.h)
        c0, c1 = max(boxes[i][1].start - pad, 0), min(boxes[i][1].stop + pad, grid.w)
        sel = crowns[r0:r1, c0:c1] == i + 1
        area = float(sel.sum()) * grid.res ** 2
        if area < 2.0:
            continue
        rr, cc = np.nonzero(sel)
        rr, cc = rr + r0, cc + c0
        wts = chm[rr, cc].clip(0.1)
        cx = float(np.average(grid.x0 + (cc + 0.5) * grid.res, weights=wts))
        cy = float(np.average(grid.y1 - (rr + 0.5) * grid.res, weights=wts))
        if props is not None:  # the register stands at the trunk
            cx, cy = x, y
        cc0, rr0, _ = grid.index(np.array([[cx, cy]]))
        g = float(ground[rr0[0], cc0[0]])
        top = float(np.percentile(chm[rr, cc], 98))
        reg_h = (props or {}).get("baumhoehe") or 0
        height = max(top, 0.8 * reg_h) if reg_h else top
        radius = float(np.sqrt(area / np.pi))
        extra = {}
        if als_pts is not None:
            sub = grid.window(r0, r1, c0, c1)
            lo, hi = np.searchsorted(veg["y"], [sub.y1 - sub.h * sub.res, sub.y1])
            tp = tree_points({k: v[lo:hi] for k, v in veg.items()}, sub, sel, als_off,
                             ground[r0:r1, c0:c1], bmask[r0:r1, c0:c1])
            if len(tp) >= 40:
                from berlin_lab_pipeline import als as als_mod

                als_top = float(np.percentile(tp[:, 2], 99.5)) - g
                height = max(height, als_top)
                tb = als_mod.trunk_and_base(tp, g, np.array([cx, cy]), height, radius)
                if props is None:  # the register position is surveyed, keep it
                    cx, cy = (float(v) for v in tb["trunk"])
                    cc0, rr0, _ = grid.index(np.array([[cx, cy]]))
                    g = float(ground[rr0[0], cc0[0]])
                extra = {"crown_base": round(tb["crown_base"], 2), "als_points": int(len(tp)),
                         "trunk_points": tb["trunk_points"]}
                if keep_points:
                    extra["_points"] = tp
        # bounding radius per direction for asymmetric crowns
        ang = np.arctan2(grid.y1 - (rr + 0.5) * grid.res - cy, grid.x0 + (cc + 0.5) * grid.res
                         - cx)
        dist = np.hypot(grid.x0 + (cc + 0.5) * grid.res - cx, grid.y1 - (rr + 0.5) *
                        grid.res - cy)
        sectors = []
        for a in range(8):
            lo = -np.pi + a * np.pi / 4
            s_ = (ang >= lo) & (ang < lo + np.pi / 4)
            sectors.append(round(float(np.percentile(dist[s_], 95)) if s_.sum() > 3 else
                                 radius, 2))
        rows.append({
            "id": (props or {}).get("gisid") or f"chm-{i}",
            "x": round(cx, 3), "y": round(cy, 3), "ground": round(g, 3),
            "height": round(height, 2), "crown_radius": round(radius, 2),
            "sectors": sectors,
            "genus": (props or {}).get("gattung_deutsch"),
            "genus_bot": (props or {}).get("gattung"),
            "species": (props or {}).get("art_dtsch"),
            "conifer": (props or {}).get("art_gruppe") == "Nadelbäume",
            "from_register": props is not None,
            "label": i + 1,
            **extra,
        })
    return rows, crowns


def cmd_canopy(args: argparse.Namespace) -> None:
    from scipy import ndimage

    t0 = time.time()
    vdoc = json.loads((args.views / "views.json").read_text())
    centre = np.array(vdoc["centre"])
    cx0, cy0, cx1, cy1 = vdoc["crop_local"]
    m = args.margin
    grid = Grid(np.floor(cx0 - m), np.floor(cy0 - m), np.ceil(cx1 + m), np.ceil(cy1 + m),
                ORTHO_RES_M)
    bbox_utm = (grid.x0 + centre[0], grid.y1 - grid.h * grid.res + centre[1],
                grid.x0 + grid.w * grid.res + centre[0], grid.y1 + centre[1])
    cir = fetch_ortho(WMS_LAYERS["cir"], bbox_utm, grid.w, grid.h).astype(np.float32)
    rgb = fetch_ortho(WMS_LAYERS["rgb"], bbox_utm, grid.w, grid.h)
    nir, red = cir[..., 0], cir[..., 1]
    ndvi = (nir - red) / np.maximum(nir + red, 1e-3)
    print(f"ortho {grid.w}x{grid.h} {time.time() - t0:.0f}s", flush=True)

    tile = load_tile(args.obj, centre)
    _, ray = caster_for(tile.vertices, tile.faces)
    surf = surface_height(ray, grid.centres()).reshape(grid.h, grid.w)

    buildings = lod2_local(args.lod2, centre, (cx0, cy0, cx1, cy1), m + 20)
    roofs = [r[:, :2] for b in buildings for k, rings in b.surfaces if k == "RoofSurface"
             for r in rings[:1]]
    bmask = raster_polygons(grid, roofs)
    px = max(1, int(round(1.0 / grid.res)))
    near_building = ndimage.binary_dilation(bmask, iterations=px)

    als_pts, als_off = None, 0.0
    if args.als:
        # laser scan 2025: ground from ground echoes, heights shifted onto the photomesh
        # (median roof difference; both are DHHN2016, the rest is mesh noise)
        from berlin_lab_pipeline import als as als_mod

        als_pts = dict(np.load(args.als))
        dsm_raw = als_mod.surface_model(als_pts, grid)
        on_roof = bmask & np.isfinite(dsm_raw) & np.isfinite(surf)
        als_off = float(np.median(surf[on_roof] - dsm_raw[on_roof])) if on_roof.sum() > 100 \
            else 0.0
        ground = als_mod.ground_model(als_pts, grid) + als_off
        als_dsm = dsm_raw + als_off
    else:
        # ground model: low, non-vegetated, non-building surface, opened and interpolated
        valid = np.isfinite(surf) & ~near_building & (ndvi < 0.12)
        s = np.where(valid, surf, np.inf)
        k = int(round(args.ground_window / grid.res)) | 1
        low = ndimage.minimum_filter(s, size=k)
        ok = np.isfinite(low) & valid & (surf - low < 0.6)
        ground = fill_holes(np.where(ok, surf, 0.0), ok)
        ground = ndimage.gaussian_filter(ground, 1.0 / grid.res)
    chm = np.where(np.isfinite(surf), surf - ground, 0.0)

    canopy = (ndvi > NDVI_TREE) & (chm > CANOPY_MIN_M) & ~bmask
    canopy = ndimage.binary_opening(canopy, iterations=2)
    canopy = ndimage.binary_closing(canopy, iterations=3)
    lab, n = ndimage.label(canopy)
    sizes = ndimage.sum(canopy, lab, range(1, n + 1)) * grid.res ** 2
    canopy = np.isin(lab, np.nonzero(sizes >= args.min_area)[0] + 1)

    wfs = json.loads(args.wfs.read_text()) if args.wfs else None
    if wfs is None:
        from berlin_lab_pipeline.trees import fetch_wfs
        wfs = fetch_wfs(bbox_utm)
    rows, crowns = segment_crowns(grid, chm, ground, canopy, wfs, centre, args.peak_window,
                                  args.min_height, als_pts, als_off, bmask)

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "canopy.npz", surface=surf.astype(np.float32),
                        ground=ground.astype(np.float32), chm=chm.astype(np.float32),
                        ndvi=ndvi.astype(np.float32), canopy=canopy, crowns=crowns,
                        buildings=bmask, rgb=rgb, grid_x0=grid.x0, grid_y1=grid.y1,
                        grid_res=grid.res, als_offset=als_off,
                        als_dsm=(als_dsm if als_pts is not None else np.zeros((0, 0)))
                        .astype(np.float32))
    doc = {
        "schema": "berlin-lab/canopy@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "task": "B-059" if args.als else "B-058",
        "frame": "local metres east/north of views centre, heights DHHN2016",
        "als": {"points": str(args.als), "offset_m": round(als_off, 3),
                "flight": "2025-11/12 leaf-off", "license": "dl-de/zero-2-0"} if args.als
        else None,
        "centre_utm": centre.tolist(),
        "sources": {"ortho": f"{WMS_URL} ({WMS_LAYERS['cir']}, {WMS_LAYERS['rgb']}), "
                    "dl-de/zero-2-0", "mesh": str(args.obj),
                    "register": "https://gdi.berlin.de/services/wfs/baumbestand"},
        "parameters": {"ndvi": NDVI_TREE, "canopy_min_m": CANOPY_MIN_M,
                       "min_area_m2": args.min_area, "peak_window_m": args.peak_window,
                       "ground_window_m": args.ground_window},
        "result": {"crowns": len(rows), "from_register": sum(r["from_register"] for r in rows),
                   "canopy_m2": round(float(canopy.sum()) * grid.res ** 2, 1),
                   "seconds": round(time.time() - t0, 1)},
        "trees": rows,
    }
    (out / "canopy.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    print(json.dumps(doc["result"]))


# ---------------------------------------------------------------- shell


def crop_faces_of(vertices: np.ndarray, faces: np.ndarray, crop) -> np.ndarray:
    x0, y0, x1, y1 = crop
    v = vertices
    inside = (v[:, 0] >= x0) & (v[:, 0] <= x1) & (v[:, 1] >= y0) & (v[:, 1] <= y1)
    return np.nonzero(inside[faces].any(axis=1))[0]


def surface_points(vertices: np.ndarray, faces: np.ndarray, spacing: float) -> np.ndarray:
    """Points on a regular barycentric lattice of every triangle, about ``spacing`` apart."""
    out = []
    tri = vertices[faces]
    edge = np.max(np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2), axis=1)
    steps = np.clip(np.ceil(edge / spacing).astype(int), 1, 400)
    for k in np.unique(steps):
        t = tri[steps == k]
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1))
        m = i + j <= k
        a, b = i[m] / k, j[m] / k
        w = np.column_stack([1 - a - b, a, b])  # (P, 3)
        out.append(np.einsum("pk,nkj->npj", w, t).reshape(-1, 3))
    return np.vstack(out)


def surface_distance(vertices: np.ndarray, faces: np.ndarray, pts: np.ndarray,
                     spacing: float = 0.2) -> np.ndarray:
    """Approximate distance from points to a triangle surface (error below spacing / 1.4)."""
    from scipy.spatial import cKDTree

    d, _ = cKDTree(surface_points(vertices, faces, spacing)).query(pts, workers=-1)
    return d


def small_pieces(vertices: np.ndarray, faces: np.ndarray, keep: np.ndarray,
                 min_faces: int) -> np.ndarray:
    """Kept faces in connected pieces smaller than ``min_faces``.

    The photomesh OBJ does not share vertices between faces, so corners are welded by
    position (1 cm) first.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    k = np.nonzero(keep)[0]
    _, weld = np.unique(np.round(vertices / 0.01).astype(np.int64), axis=0,
                        return_inverse=True)
    f = weld.ravel()[faces[k]]
    nf = len(f)
    used, inv = np.unique(f, return_inverse=True)
    inv = inv.reshape(-1, 3)
    # bipartite graph faces <-> vertices
    rows = np.repeat(np.arange(nf), 3)
    cols = inv.ravel() + nf
    n = nf + len(used)
    g = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n))
    _, lab = connected_components(g, directed=False)
    sizes = np.bincount(lab[:nf])
    out = np.zeros(len(keep), dtype=bool)
    out[k] = sizes[lab[:nf]] < min_faces
    return out


def face_samples(vertices: np.ndarray, faces: np.ndarray, sel: np.ndarray,
                 spacing: float) -> tuple[np.ndarray, np.ndarray]:
    """Lattice points on the selected faces and the face index of each point."""
    pts, owner = [], []
    for fi in np.nonzero(sel)[0]:
        p = surface_points(vertices, faces[fi:fi + 1], spacing)
        pts.append(p)
        owner.append(np.full(len(p), fi))
    if not pts:
        return np.zeros((0, 3)), np.zeros(0, dtype=int)
    return np.vstack(pts), np.concatenate(owner)


def outward_normals(solid, ray) -> np.ndarray:
    """Face normals turned to point out of the solid (LoD2 winding is not consistent).

    From just off the face along its normal, an odd number of crossings further along
    means the start point lies inside, so the normal pointed inwards.
    """
    n = solid.face_normals.copy()
    o = solid.triangles_center + n * 0.05
    _, ri, _ = ray.intersects_id(o, n, multiple_hits=True, return_locations=True)
    cnt = np.bincount(ri, minlength=len(n))
    n[cnt % 2 == 1] *= -1
    return n


def shared_walls(solid, polygon: np.ndarray, kind: np.ndarray, tol: float = 0.05) -> np.ndarray:
    """Wall faces lying on another wall face.

    Facing each other (neighbouring buildings, building parts) both hide nothing and go;
    facing the same way they are one polygon twice and the later copy goes. Either way
    coplanar faces would flicker against each other.
    """
    from scipy.spatial import cKDTree

    walls = kind == 0
    pts, owner = face_samples(solid.vertices, solid.faces, walls, 0.5)
    out = np.zeros(len(solid.faces), dtype=bool)
    if not len(pts):
        return out
    n_all = solid.face_normals
    tree = cKDTree(pts)
    # lattice points of two overlapping faces are at most half a diagonal apart
    pairs = tree.query_pairs(0.36, output_type="ndarray")
    if not len(pairs):
        return out
    a, b = pairs[:, 0], pairs[:, 1]
    other = polygon[owner[a]] != polygon[owner[b]]
    a, b = a[other], b[other]
    na, nb = n_all[owner[a]], n_all[owner[b]]
    dot = np.einsum("ij,ij->i", na, nb)
    # point a lies in the plane of b's face
    da = np.abs(np.einsum("ij,ij->i", pts[a] - pts[b], nb))
    inplane = da < tol
    covered = np.zeros(len(pts), dtype=bool)
    # opposite normals: wall between two buildings, both sides go
    opp = inplane & (dot < -0.98)
    covered[a[opp]] = True
    covered[b[opp]] = True
    # same normal: the same polygon twice (e.g. in MultiSurface and Solid), drop the later one
    dup = inplane & (dot > 0.98)
    later = np.where(polygon[owner[a[dup]]] > polygon[owner[b[dup]]], a[dup], b[dup])
    covered[later] = True
    share = np.bincount(owner, weights=covered, minlength=len(out)) / \
        np.maximum(np.bincount(owner, minlength=len(out)), 1)
    return walls & (share > 0.5)


def recessed_walls(solid, polygon: np.ndarray, lod2_ray, mesh_ray, kind: np.ndarray,
                   depth: float, share: float = 0.5) -> np.ndarray:
    """Wall faces with the photomesh mostly ``depth`` metres or more behind them.

    LoD2 closes porticos, arcades and colonnades with a flat wall at the column front;
    the photomesh sees the columns and the recessed wall behind. Those faces give way
    to the photomesh.
    """
    walls = kind == 0
    pts, owner = face_samples(solid.vertices, solid.faces, walls, 1.0)
    out = np.zeros(len(solid.faces), dtype=bool)
    if not len(pts):
        return out
    n = outward_normals(solid, lod2_ray)[owner]
    o = pts + n * 0.3
    _, ri, loc = mesh_ray.intersects_id(o, -n, multiple_hits=False, return_locations=True)
    d = np.full(len(pts), np.nan)
    d[ri] = np.linalg.norm(loc - o[ri], axis=1) - 0.3
    deep = (d > depth) & (d < 12)
    valid = np.isfinite(d)
    # decide per polygon, so a facade never loses just one of its triangles
    poly = polygon[owner]
    npoly = int(polygon.max()) + 1
    frac = np.bincount(poly, weights=deep, minlength=npoly) / \
        np.maximum(np.bincount(poly, weights=valid, minlength=npoly), 1)
    return walls & (frac[polygon] > share)


BOX_RES_M = 0.5  # raster for roof superstructures (laser scan has 15 to 19 points per m²)


def superstructures(als_path: Path, can, grid: Grid, lod2_ray, crop, args):
    """Boxes for dormers, chimneys and lift shafts where the laser surface rises above
    the LoD2 roof; returns box rows, vertices, faces and LoD2 kinds (0 wall, 1 roof)."""
    from berlin_lab_pipeline import als as als_mod

    pts = dict(np.load(als_path))
    x0, y0, x1, y1 = crop
    g = Grid(x0 - 2, y0 - 2, x1 + 2, y1 + 2, BOX_RES_M)
    dsm = als_mod.surface_model(pts, g) + float(can["als_offset"])
    roof = surface_height(lod2_ray, g.centres()).reshape(g.h, g.w)
    c, r, ok = grid.index(g.centres())
    bmask = (can["buildings"][r, c] & ok).reshape(g.h, g.w)
    veg = (can["ndvi"][r, c] > 0.15).reshape(g.h, g.w) | \
        (can["canopy"][r, c] & ok).reshape(g.h, g.w)
    roof_mask = bmask & np.isfinite(roof)
    boxes = als_mod.roof_superstructures(dsm, roof, roof_mask, veg, g.res,
                                         min_rise=args.box_rise)
    vs, fs, ks = [], [], []
    off = 0
    for b in boxes:
        v, f = als_mod.box_mesh(b, g)
        b["polygon"] = v[4:, :2].tolist()
        vs.append(v)
        fs.append(f + off)
        ks.append(np.array([1, 1] + [0] * 8))
        off += len(v)
    if not vs:
        return [], np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), np.zeros(0, int)
    return boxes, np.vstack(vs), np.vstack(fs), np.concatenate(ks)


def faces_in_boxes(cen: np.ndarray, boxes: list[dict], grid: Grid, pad: float) -> np.ndarray:
    """Photomesh face centres inside (or within ``pad`` of) a superstructure box."""
    from skimage.measure import points_in_poly

    hit = np.zeros(len(cen), dtype=bool)
    for b in boxes:
        poly = np.array(b["polygon"])
        ctr = poly.mean(axis=0)
        out = poly - ctr
        poly = poly + out / np.linalg.norm(out, axis=1, keepdims=True) * pad * np.sqrt(2)
        lo, hi = poly.min(axis=0) - pad, poly.max(axis=0) + pad
        cand = np.nonzero((cen[:, 0] > lo[0]) & (cen[:, 0] < hi[0]) & (cen[:, 1] > lo[1]) &
                          (cen[:, 1] < hi[1]) & (cen[:, 2] > b["bottom"] - 0.3) &
                          (cen[:, 2] < b["top"] + pad + 0.5))[0]
        if not len(cand):
            continue
        hit[cand[points_in_poly(cen[cand, :2], poly)]] = True
    return hit


def inside_buildings(ray, pts: np.ndarray) -> np.ndarray:
    """Point inside a LoD2 solid: odd number of crossings both upwards and downwards."""
    res = np.ones(len(pts), dtype=bool)
    for dz in (1.0, -1.0):
        d = np.tile([0, 0, dz], (len(pts), 1))
        _, ri, _ = ray.intersects_id(pts, d, multiple_hits=True, return_locations=True)
        cnt = np.bincount(ri, minlength=len(pts))
        res &= cnt % 2 == 1
    return res


def cmd_shell(args: argparse.Namespace) -> None:
    import trimesh

    t0 = time.time()
    vdoc = json.loads((args.views / "views.json").read_text())
    centre = np.array(vdoc["centre"])
    crop = vdoc["crop_local"]
    tile = load_tile(args.obj, centre)
    # load every raster once: indexing an NpzFile decompresses the array on each access
    can = dict(np.load(args.canopy / "canopy.npz"))
    grid = Grid.from_arrays(can)

    buildings = lod2_local(args.lod2, centre, crop, 30)
    lv, lf, lk, lp = lod2_mesh(buildings, polygons=True)
    sel = crop_faces_of(lv, lf, crop)
    solid = trimesh.Trimesh(lv, lf[sel], process=False)  # closed LoD2, for inside tests
    _, lray = caster_for(solid.vertices, solid.faces)
    kind_all = lk[sel]
    _, oray = caster_for(tile.vertices, tile.faces)
    # LoD2 faces to show: no ground surfaces, no walls shared with a neighbour, and no
    # walls in front of porticos and arcades (the photomesh lies well behind them)
    shared = shared_walls(solid, lp[sel], kind_all)
    recessed = recessed_walls(solid, lp[sel], lray, oray, kind_all, args.recess,
                              args.recess_share)
    show = (kind_all != 2) & ~shared & ~recessed
    lod2 = trimesh.Trimesh(solid.vertices, solid.faces[show], process=False)
    lod2_kind = kind_all[show]
    print(f"LoD2 faces {len(solid.faces)}: ground {(kind_all == 2).sum()}, shared walls "
          f"{shared.sum()}, recessed walls {recessed.sum()}", flush=True)

    mf = crop_faces_of(tile.vertices, tile.faces, crop)
    tri = tile.vertices[tile.faces[mf]]
    cen = tri.mean(axis=1)
    # distance of each photomesh face to the LoD2 surface: nearest of dense surface samples
    dist = surface_distance(lod2.vertices, lod2.faces, cen)
    near = dist < args.near
    inside = ~near & inside_buildings(lray, cen)
    if recessed.any():  # mesh behind a dropped portico wall stays
        behind = surface_distance(solid.vertices, solid.faces[recessed], cen) < args.recess_keep
        inside &= ~behind
    from scipy import ndimage

    c, r, ok = grid.index(cen[:, :2])
    # crown blobs reach past the orthophoto outline (their texture smears onto the ground)
    wide = ndimage.binary_dilation(can["canopy"], iterations=int(round(args.crown_pad /
                                                                       grid.res)))
    crown = ok & wide[r, c] & (cen[:, 2] > can["ground"][r, c] + CROWN_LIFT_M)
    preserve = getattr(args, "preserve_buildings", False)
    if preserve:
        # Keep the actual roof, facade ornament and stairs in the pilot.
        # The LoD2 footprint still protects buildings from tree removal.
        crown &= ~can["buildings"][r, c]
        keep = ~crown
        lod2 = trimesh.Trimesh(np.zeros((0, 3)), np.zeros((0, 3), dtype=int), process=False)
        lod2_kind = np.zeros(0, dtype=int)
    else:
        keep = ~(near | inside | crown)
    boxes, bv, bf, bk = [], np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), np.zeros(0, int)
    if args.als:
        # roof superstructures from the laser scan replace the photomesh blobs on roofs
        boxes, bv, bf, bk = superstructures(args.als, can, grid, lray, crop, args)
        on_box = faces_in_boxes(cen, boxes, grid, args.box_pad)
        print(f"superstructures {len(boxes)}, mesh faces replaced {(keep & on_box).sum()}",
              flush=True)
        keep &= ~on_box
    keep &= ~small_pieces(tile.vertices, tile.faces[mf], keep, args.min_piece)
    print(f"mesh faces {len(mf)}: near LoD2 {near.sum()}, inside {inside.sum()}, "
          f"crown {crown.sum()}, kept {keep.sum()} ({time.time() - t0:.0f}s)", flush=True)

    # ground grid under the crowns (cells of the canopy mask, dilated, outside buildings)
    step = max(1, int(round(args.fill_res / grid.res)))
    hole = wide & ~ndimage.binary_dilation(can["buildings"], iterations=1)
    if preserve:
        # Fill only beneath elevated crown surfaces, not intact paths or water.
        elevated = np.isfinite(can["surface"]) & (can["surface"] - can["ground"] > CROWN_LIFT_M)
        hole &= ndimage.binary_dilation(elevated, iterations=2)
    x0, y0, x1, y1 = crop
    gh, gw = hole.shape
    cells = []
    for rr in range(0, gh - step, step):
        for cc in range(0, gw - step, step):
            if hole[rr:rr + step, cc:cc + step].mean() > 0.3:
                cells.append((rr, cc))
    fv, ff = [], []
    vid: dict[tuple[int, int], int] = {}

    def vert(rr: int, cc: int) -> int:
        key = (rr, cc)
        if key not in vid:
            x = grid.x0 + cc * grid.res
            y = grid.y1 - rr * grid.res
            g = can["ground"][min(rr, gh - 1), min(cc, gw - 1)] + args.fill_lift
            vid[key] = len(fv)
            fv.append((x, y, g))
        return vid[key]

    for rr, cc in cells:
        a, b = vert(rr, cc), vert(rr, cc + step)
        d, e = vert(rr + step, cc), vert(rr + step, cc + step)
        ff += [(a, d, b), (b, d, e)]  # counter-clockwise seen from above (north-up rows)
    fv = np.array(fv, dtype=np.float64).reshape(-1, 3)
    ff = np.array(ff, dtype=np.int64).reshape(-1, 3)
    if len(ff):
        fc = fv[ff].mean(axis=1)
        inside_crop = (fc[:, 0] >= x0 - 1) & (fc[:, 0] <= x1 + 1) & (fc[:, 1] >= y0 - 1) & \
            (fc[:, 1] <= y1 + 1)
        ff = ff[inside_crop]

    # assemble: LoD2 (plus laser superstructures), kept photomesh faces, ground fill
    kf = tile.faces[mf[keep]]
    used, kl = np.unique(kf, return_inverse=True)
    kl = kl.reshape(-1, 3)
    verts = [lod2.vertices, bv, tile.vertices[used], fv]
    offs = np.cumsum([0] + [len(v) for v in verts])
    faces = np.vstack([lod2.faces, bf + offs[1], kl + offs[2], ff + offs[3]])
    n_planar = len(lod2.faces) + len(bf)
    source = np.concatenate([np.full(n_planar, SOURCE_LOD2),
                             np.full(len(kl), SOURCE_MESH), np.full(len(ff), SOURCE_FILL)])
    # for kept photomesh faces remember the original face for the fallback texture
    orig_face = np.concatenate([np.full(n_planar, -1), mf[keep], np.full(len(ff), -1)])
    kind = np.concatenate([lod2_kind, bk, np.full(len(kl) + len(ff), -1)])
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "hybrid-shell.npz", vertices=np.vstack(verts), faces=faces,
                        source=source, orig_face=orig_face, lod2_kind=kind,
                        centre=centre)
    result = {"lod2_faces": int(len(lod2.faces)),
              "lod2_ground_dropped": int((kind_all == 2).sum()),
              "lod2_shared_walls": int(shared.sum()), "lod2_recessed_walls": int(recessed.sum()),
              "mesh_faces_in": int(len(mf)),
              "mesh_faces_kept": int(keep.sum()), "mesh_near_lod2": int(near.sum()),
              "mesh_inside": int(inside.sum()), "mesh_crown": int(crown.sum()),
              "fill_faces": int(len(ff)), "superstructures": len(boxes),
              "superstructure_faces": int(len(bf)), "seconds": round(time.time() - t0, 1)}
    (out / "hybrid-shell.json").write_text(json.dumps({
        "schema": "berlin-lab/hybrid-shell@1", "task": "B-059" if args.als else "B-058",
        "superstructures": [{k: b[k] for k in ("area_m2", "fill", "top", "bottom")}
                            for b in boxes],
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "input": {"obj": str(args.obj), "obj_sha256": _sha256(args.obj),
                  "lod2": [str(p) for p in args.lod2]},
        "parameters": {"near_m": args.near, "fill_res_m": args.fill_res,
                       "recess_m": args.recess, "recess_share": args.recess_share,
                       "recess_keep_m": args.recess_keep,
                       "crown_pad_m": args.crown_pad, "min_piece": args.min_piece,
                       "preserve_buildings": preserve,
                       "crown_lift_m": CROWN_LIFT_M, "als": str(args.als) if args.als else None,
                       "box_rise_m": args.box_rise, "box_pad_m": args.box_pad},
        "result": result}, indent=1))
    print(json.dumps(result))


# ---------------------------------------------------------------- bake


def depth_map(ray, cam: Camera) -> np.ndarray:
    o, d = cam.rays()
    depth = np.full(len(d), np.inf, dtype=np.float32)
    _, ri, loc = ray.intersects_id(o, d, multiple_hits=False, return_locations=True)
    depth[ri] = (loc - cam.pos) @ cam.rot[2]
    return depth.reshape(cam.height, cam.width)


def fill_crowns(rgb_u8: np.ndarray, canopy: np.ndarray, res: float,
                jitter_m: float = 2.5, seed: int = 0) -> np.ndarray:
    """Orthophoto with tree crowns replaced by nearby ground (float 0..1).

    Low frequencies come from a blurred nearest-ground fill, fine texture from the
    high-pass of ground pixels found at a smoothly jittered position, so the area
    under a crown keeps paving or grass structure instead of a smear.
    """
    from scipy import ndimage

    img = rgb_u8.astype(np.float32) / 255.0
    hole = ndimage.binary_dilation(canopy, iterations=3)
    _, (ri, ci) = ndimage.distance_transform_edt(hole, return_indices=True)
    near = img[ri, ci]
    sigma = 1.0 / res
    low = np.stack([ndimage.gaussian_filter(near[..., k], sigma) for k in range(3)], -1)
    high = img - np.stack([ndimage.gaussian_filter(img[..., k], 0.6 / res) for k in range(3)],
                          -1)
    rng = np.random.default_rng(seed)
    h, w = canopy.shape
    j = jitter_m / res
    dy = ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), 3 / res) * j * 6
    dx = ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), 3 / res) * j * 6
    yy, xx = np.mgrid[0:h, 0:w]
    sy = np.clip((ri + dy).astype(int), 0, h - 1)
    sx = np.clip((ci + dx).astype(int), 0, w - 1)
    src_ok = ~hole[sy, sx]
    tex = np.where(src_ok[..., None], high[sy, sx], 0)
    out = img.copy()
    out[hole] = np.clip(low[hole] + tex[hole], 0, 1)
    del yy, xx
    return out


def colour_match(src: np.ndarray, ref: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-channel gain and offset that map the statistics of ``src`` onto ``ref``."""
    ms, ss = src.mean(axis=0), src.std(axis=0) + 1e-4
    mr, sr = ref.mean(axis=0), ref.std(axis=0)
    gain = sr / ss
    return gain, mr - gain * ms



def select_views(score: np.ndarray, faces: np.ndarray, iters: int = 8,
                 weight: float = 0.3) -> np.ndarray:
    """One view per face (B-062): best coverage, smoothed so neighbours share a view.

    ``score`` is (faces, views). A few rounds of iterated conditional modes with a
    Potts term over faces that share a corner: each face takes the view maximising
    its normalised score plus ``weight`` times the share of neighbours with that view.
    """
    norm = score / np.maximum(score.max(axis=1, keepdims=True), 1e-9)
    labels = score.argmax(axis=1)
    if iters <= 0:
        return labels
    # face adjacency through shared vertices
    nf = len(faces)
    fv = np.repeat(np.arange(nf), 3)
    vv = faces.reshape(-1)
    order = np.argsort(vv, kind="stable")
    vv, fv = vv[order], fv[order]
    starts = np.flatnonzero(np.r_[True, vv[1:] != vv[:-1]])
    pairs = []
    for a, b in zip(starts, np.r_[starts[1:], len(vv)], strict=True):
        group = fv[a:b]
        if len(group) > 1:
            g1, g2 = np.meshgrid(group, group)
            m = g1 != g2
            pairs.append(np.column_stack([g1[m], g2[m]]))
    if not pairs:
        return labels
    edges = np.unique(np.vstack(pairs), axis=0)
    deg = np.bincount(edges[:, 0], minlength=nf).astype(np.float32)
    has = norm > 0
    for _ in range(iters):
        votes = np.zeros_like(norm)
        np.add.at(votes, (edges[:, 0], labels[edges[:, 1]]), 1.0)
        votes /= np.maximum(deg[:, None], 1)
        total = np.where(has, norm + weight * votes, -np.inf)
        new = total.argmax(axis=1)
        new[~has.any(axis=1)] = labels[~has.any(axis=1)]
        if np.array_equal(new, labels):
            break
        labels = new
    return labels


def level_seams(sel: np.ndarray, view: np.ndarray, blend: np.ndarray,
                covered: np.ndarray) -> np.ndarray:
    """Even out exposure between the chosen views: per view a per-channel gain that
    brings its texels' mean onto the blended mean there (detail stays from one view)."""
    out = sel.astype(np.float64).copy()
    for v in np.unique(view[covered & (view >= 0)]):
        m = covered & (view == v)
        if m.sum() < 50:
            continue
        gain = np.clip(blend[m].mean(axis=0) / np.maximum(out[m].mean(axis=0), 1e-4),
                       0.8, 1.25)
        out[m] *= gain
    missing = covered & (view < 0)
    out[missing] = blend[missing]
    return np.clip(out, 0, 1)


def cmd_bake(args: argparse.Namespace) -> None:
    import trimesh
    from PIL import Image

    t0 = time.time()
    vdoc = json.loads((args.views / "views.json").read_text())
    centre = np.array(vdoc["centre"])
    sh = np.load(args.shell)
    V, F = sh["vertices"], sh["faces"]
    source, orig_face = sh["source"], sh["orig_face"]
    tile = load_tile(args.obj, centre)
    _, oray = caster_for(tile.vertices, tile.faces)
    _, nray = caster_for(V, F)
    can = dict(np.load(args.canopy / "canopy.npz"))
    grid = Grid.from_arrays(can)

    # weld the photomesh corners (stored per triangle) so xatlas builds charts instead
    # of one padded chart per triangle; face order stays the same
    key = np.round(V / 0.01).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    _, idx, uvpx, size, texel_m = repack(V[first], inv.reshape(-1)[F], args.texel,
                                         args.max_size)
    face_uv = uvpx[idx]
    ts = raster_uv(face_uv, size)
    tri = V[F]
    pos = np.einsum("nk,nkj->nj", ts.bary, tri[ts.fi])
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    nrm = fn[ts.fi]
    print(f"atlas {size} texel {texel_m * 100:.1f} cm, {len(F)} faces, {len(pos)} texels, "
          f"{time.time() - t0:.0f}s", flush=True)

    # fallback 1: original texture (kept photomesh faces directly, others along the normal)
    fallback = np.zeros((len(pos), 3), dtype=np.float32)
    have = np.zeros(len(pos), dtype=bool)
    src_t = source[ts.fi]
    mesh_t = np.nonzero(src_t == SOURCE_MESH)[0]
    if len(mesh_t):
        of = orig_face[ts.fi[mesh_t]]
        # barycentrics carry over: kept faces have the same corners in the same order
        fallback[mesh_t] = sample_texture(tile, of, ts.bary[mesh_t])
        have[mesh_t] = True
    rest = np.nonzero(src_t == SOURCE_LOD2)[0]
    for sign in (1.0, -1.0):  # look outwards first, then inwards
        if not len(rest):
            break
        o = pos[rest] + nrm[rest] * sign * args.transfer
        d = -nrm[rest] * sign
        fi, ri, loc = oray.intersects_id(o, d, multiple_hits=False, return_locations=True)
        hit_d = np.linalg.norm(loc - o[ri], axis=1)
        good = hit_d < 2 * args.transfer
        fi, ri, loc = fi[good], ri[good], loc[good]
        if len(fi):
            t3 = tile.vertices[tile.faces[fi]]
            bary = np.clip(trimesh.triangles.points_to_barycentric(t3, loc), 0, 1)
            bary /= bary.sum(axis=1, keepdims=True)
            fallback[rest[ri]] = sample_texture(tile, fi, bary)
            have[rest[ri]] = True
        rest = np.setdiff1d(rest, rest[ri])
    # fallback 2: orthophoto with crowns filled, colour-matched to the mesh ground; only for
    # surfaces that face up (roofs, ground), the orthophoto has no walls
    rgb = fill_crowns(can["rgb"], can["canopy"], grid.res)
    ortho_c = grid.sample(rgb, pos[:, :2])
    ground_ref = have & (nrm[:, 2] > 0.9)
    c_, r_, ok_ = grid.index(pos[:, :2])
    ground_ref &= ok_ & ~can["canopy"][r_, c_] & ~can["buildings"][r_, c_]
    if ground_ref.sum() > 1000:
        gain, off = colour_match(ortho_c[ground_ref], fallback[ground_ref])
        ortho_c = np.clip(ortho_c * gain + off, 0, 1)
    up = (nrm[:, 2] > 0.5) | (src_t == SOURCE_FILL)
    fallback[~have & up] = ortho_c[~have & up]
    have |= up
    print(f"fallback: original/ortho {have.mean():.1%} {time.time() - t0:.0f}s", flush=True)

    img_dir = args.enhanced or (args.views / "views")

    def view_samples():
        """Per view: visible texel indices, their weight and colour."""
        for vi, v in enumerate(vdoc["views"]):
            src = None
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                cands = sorted(p for p in img_dir.glob(f"{v['name']}*{ext}")
                               if "_depth" not in p.name)
                if cands:
                    src = cands[0]
                    break
            if src is None:
                continue
            cam0 = Camera.from_json(v)
            enh = np.asarray(Image.open(src).convert("RGB"), dtype=np.float32) / 255.0
            cam = cam0.scaled(enh.shape[1], enh.shape[0])
            old_depth = np.load(args.views / "views" / f"{v['name']}_depth.npy").astype(
                np.float32)
            new_depth = depth_map(nray, cam0.scaled(cam0.width // 2, cam0.height // 2))
            px, py, z = cam.project(pos)
            ok = (z > 0.5) & (px >= 0) & (px < cam.width) & (py >= 0) & (py < cam.height)
            ii = np.nonzero(ok)[0]
            ox = np.clip((px[ii] * cam0.width / cam.width).astype(int), 0, cam0.width - 1)
            oy = np.clip((py[ii] * cam0.height / cam.height).astype(int), 0, cam0.height - 1)
            nx_, ny_ = ox // 2, oy // 2
            zi = z[ii]
            vis_new = zi - new_depth[ny_, nx_] < np.maximum(0.1, 0.008 * zi)
            # kept photomesh faces are in the old renders exactly: tight test as in bl-detail.
            # LoD2 and fill faces lie up to --near off the old surface; anything in the old
            # render clearly in front of them (a column, a crown) occludes, so the test is
            # one-sided: in front by at most 0.35 m, behind by up to --old-tol
            dz = old_depth[oy, ox] - zi
            tight = np.abs(dz) < np.maximum(0.08, 0.006 * zi)
            loose = (dz > -args.front_tol) & (dz < np.maximum(args.old_tol, 0.012 * zi))
            vis_old = np.where(src_t[ii] == SOURCE_MESH, tight, loose)
            if args.export_progressive:
                # progressive texturing renders the new geometry itself: only it occludes
                vis_old = np.ones_like(vis_new)
            ii = ii[vis_new & vis_old]
            if getattr(args, "real_photos", False):
                # Photos only replace vertical surfaces. Keep the same roofs and ground.
                ii = ii[(np.abs(nrm[ii, 2]) < 0.5) & (src_t[ii] != SOURCE_FILL)]
            viewdir = cam.pos - pos[ii]
            dist = np.linalg.norm(viewdir, axis=1)
            cosang = np.einsum("ij,ij->i", viewdir / dist[:, None], nrm[ii])
            facing = cosang > (0.45 if getattr(args, "real_photos", False) else 0.15)
            ii, cosang, dist = ii[facing], cosang[facing], dist[facing]
            dens = cosang * (cam.focal / dist) * texel_m
            bx = np.minimum(px[ii], cam.width - px[ii]) / cam.width
            by = np.minimum(py[ii], cam.height - py[ii]) / cam.height
            edge = np.clip(np.minimum(bx, by) / 0.08, 0.05, 1)
            w = (np.minimum(dens, 1.5) ** args.sharpness) * edge
            if getattr(args, "real_photos", False):
                good = (dens >= 0.8) & (edge >= 0.5)
                ii, w = ii[good], w[good]
            print(f"{v['name']} {len(ii)} texels {time.time() - t0:.0f}s", flush=True)
            yield vi, ii, w, (lambda ii=ii, enh=enh, px=px, py=py:
                              sample_bilinear(enh, px[ii], py[ii])), (px[ii], py[ii])

    acc = np.zeros((len(pos), 3), dtype=np.float64)
    wsum = np.zeros(len(pos), dtype=np.float64)
    seen = 0
    labels = None
    if args.select:
        # pass 1: how well each view covers each face (weight per texel of the face)
        n_views = len(vdoc["views"])
        face_texels = np.bincount(ts.fi, minlength=len(F)).astype(np.float64)
        score = np.zeros((len(F), n_views), dtype=np.float32)
        for vi, ii, w, _, _ in view_samples():
            score[:, vi] = np.bincount(ts.fi[ii], weights=w, minlength=len(F)) / np.maximum(
                face_texels, 1)
        labels = select_views(score, F, args.smooth, args.smooth_weight)
        best = np.zeros(len(pos), dtype=np.float64)
        sel_col = np.zeros((len(pos), 3), dtype=np.float32)
        sel_view = np.full(len(pos), -1, dtype=np.int32)
    for vi, ii, w, colour_of, _ in view_samples():
        col = colour_of()
        if getattr(args, "real_photos", False):
            matched = have[ii]
            if matched.sum() > 100:
                gain, _ = colour_match(col[matched], fallback[ii[matched]])
                gain = np.clip(gain, .8, 1.25)
                delta = fallback[ii[matched]] - col[matched] * gain
                offset = np.clip(np.median(delta, axis=0), -.12, .12)
                col = np.clip(col * gain + offset, 0, 1)
        acc[ii] += w[:, None] * col
        wsum[ii] += w
        seen += int(len(ii) > 0)
        if labels is not None:
            # the face's own view wins wherever it sees the texel; elsewhere the best view
            own = labels[ts.fi[ii]] == vi
            better = own | (w > best[ii])  # best is inf once the own view has painted
            take = ii[better]
            sel_col[take] = col[better]
            best[take] = np.where(own[better], np.inf, w[better])
            sel_view[take] = vi
    # fill ground: views see crowns there in the old renders, so only the ortho is honest
    covered = (wsum > 0) & (src_t != SOURCE_FILL)
    colour = fallback.astype(np.float64)
    colour[covered] = acc[covered] / wsum[covered, None]
    if labels is not None:
        blend = colour.copy()
        colour[covered] = level_seams(sel_col, sel_view, blend, covered)[covered]
    if getattr(args, "real_photos", False):
        # Feather transitions to the original by four texels inside the photo coverage.
        from scipy.ndimage import distance_transform_edt
        mask = np.zeros((size[1], size[0]), dtype=bool)
        mask[ts.ys[covered], ts.xs[covered]] = True
        alpha = np.minimum(distance_transform_edt(mask)[ts.ys, ts.xs] / 4, 1)
        fade = covered & have
        colour[fade] = colour[fade] * alpha[fade, None] + fallback[fade] * (1 - alpha[fade, None])
    # walls no view sees and no photomesh backs: colour of the nearest seen wall texel
    reference_only = getattr(args, "real_photos", False) or not vdoc["views"]
    rest = ~have if reference_only else ~covered & ~have
    seen_wall = (have if reference_only else covered) & (np.abs(nrm[:, 2]) < 0.5)
    if rest.any() and seen_wall.any():
        from scipy.spatial import cKDTree

        ref = np.nonzero(seen_wall)[0]
        k = min(16, len(ref))
        _, j = cKDTree(pos[ref]).query(pos[rest], k=k, workers=-1)
        if reference_only:
            missing = np.flatnonzero(rest)
            unobserved = ~covered[missing]
            neighbours = ref[j.reshape(len(j), -1)][unobserved]
            colour[missing[unobserved]] = fallback[neighbours].mean(axis=1)
        else:
            colour[rest] = colour[ref[j.reshape(len(j), -1)]].mean(axis=1)
    img = np.zeros((size[1], size[0], 3), dtype=np.float32)
    valid = np.zeros((size[1], size[0]), dtype=bool)
    img[ts.ys, ts.xs] = colour
    valid[ts.ys, ts.xs] = True
    img = dilate(img, valid)

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    stem = args.obj.stem
    tex_name = f"{stem}-hybrid.jpg"
    Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(
        out / tex_name, quality=93)
    write_hybrid_obj(out / f"{stem}.obj", V + centre * np.array([1, 1, 0]), F, face_uv, size,
                     tex_name)
    manifest = {
        "schema": "berlin-lab/manifest@1",
        "id": str(uuid.uuid4()),
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "task": "B-058",
        "tool": "bl-hybrid bake",
        "input": {"obj": str(args.obj), "obj_sha256": _sha256(args.obj),
                  "shell": str(args.shell), "shell_sha256": _sha256(args.shell),
                  "views": str(args.views),
                  "enhanced": str(args.enhanced) if args.enhanced else None,
                  "enhancer": args.enhancer},
        "parameters": {"texel_m": round(texel_m, 4), "atlas": list(size),
                       "sharpness": args.sharpness, "transfer_m": args.transfer,
                       "old_depth_tol_m": args.old_tol, "front_tol_m": args.front_tol,
                       "select": args.select,
                       "smooth": args.smooth, "smooth_weight": args.smooth_weight},
        "result": {"faces": int(len(F)), "texels": int(len(pos)),
                   "texels_from_views": int(covered.sum()),
                   "texels_fallback_original_or_ortho": int((~covered & have).sum()),
                   "texels_fallback_nearest_wall": int((~covered & ~have).sum()),
                   "coverage": round(float(covered.mean()), 4), "views_used": seen,
                   "wall_texels": int((np.abs(nrm[:, 2]) < 0.5).sum()),
                   "wall_texels_from_views": int((covered & (np.abs(nrm[:, 2]) < 0.5)).sum()),
                   "seconds": round(time.time() - t0, 1)},
        "ai_modified": args.enhanced is not None,
        "real_photos": getattr(args, "real_photos", False),
        "photo_sources": [v["photo_source"] for v in vdoc["views"] if "photo_source" in v],
        "note": ("Geometry: preserved photomesh buildings + interpolated ground under crowns. "
                 if not (source == SOURCE_LOD2).any() else
                 "Geometry: LoD2 walls/roofs + photomesh details + ground under crowns. ") +
                ("Texture from AI-enhanced views; generated detail is "
                                        "plausible, not measured." if args.enhanced else
                                        "Texture from aligned real photographs on selected walls; "
                                        "otherwise original texture."
                                        if getattr(args, "real_photos", False) else
                                        "Texture from the original photomesh."),
    }
    (out / "build-manifest-hybrid.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest["result"]))
    if args.export_progressive:
        export_progressive(args.export_progressive, vdoc, view_samples, nray, ts, F, face_uv,
                           size, src_t, colour, args.min_share, out / tex_name, manifest)


def progressive_order(score: np.ndarray, area: np.ndarray, share: float = 0.5):
    """Greedy view order for progressive texturing (B-063).

    A face goes to the first view in the order that sees it with at least `share` of its
    best score; the next view is the one that claims the most still unclaimed area.
    Returns (order, position of each face's view in the order; faces no view sees: 0).
    """
    n_faces, n_views = score.shape
    best = score.max(axis=1)
    good = (score >= share * best[:, None]) & (best[:, None] > 0)
    open_ = best > 0
    order: list[int] = []
    pos = np.zeros(n_faces, dtype=np.int32)
    left = list(range(n_views))
    while left:
        gain = [(area * (good[:, v] & open_)).sum() for v in left]
        k = int(np.argmax(gain))
        v = left.pop(k)
        claim = good[:, v] & open_
        pos[claim] = len(order)
        open_ &= ~claim
        order.append(v)
    return order, pos


def export_progressive(out: Path, vdoc: dict, view_samples, nray, ts, F, face_uv, size,
                       src_t, base_colour, share: float, base_tex: Path, manifest: dict) -> None:
    """Per-view data for progressive texturing on the Mac (B-063).

    For each view in the greedy order: the texel shown at every pixel (texmap, -1 where
    the block is not hit) to render the current texture as the FLUX input, and the texels
    this view writes with their pixel positions. A texel is written by the first view that
    sees it once its face's own view has come (faces keep one view where possible).
    """
    from scipy import ndimage

    out.mkdir(parents=True, exist_ok=True)
    w_, h_ = size
    tid = np.full((h_, w_), -1, dtype=np.int32)
    tid[ts.ys, ts.xs] = np.arange(len(ts.ys), dtype=np.int32)
    # pixels that land just outside a chart take the nearest texel
    _, (iy, ix) = ndimage.distance_transform_edt(tid < 0, return_indices=True)
    tid = tid[iy, ix]
    face_texels = np.bincount(ts.fi, minlength=len(F)).astype(np.float64)
    n_views = len(vdoc["views"])
    score = np.zeros((len(F), n_views), dtype=np.float32)
    for vi, ii, w, _, _ in view_samples():
        score[:, vi] = np.bincount(ts.fi[ii], weights=w, minlength=len(F)) / np.maximum(
            face_texels, 1)
    order, fpos = progressive_order(score, face_texels, share)
    rank = {v: k for k, v in enumerate(order)}
    written = np.zeros(len(ts.ys), dtype=bool)
    samples = {vi: (ii, pxy) for vi, ii, _, _, pxy in view_samples()}
    views = []
    for vi in order:
        v = vdoc["views"][vi]
        if vi not in samples:
            continue
        ii, (px, py) = samples[vi]
        ok = ~written[ii] & (fpos[ts.fi[ii]] <= rank[vi])
        written[ii[ok]] = True
        cam = Camera.from_json(v)
        o, d = cam.rays()
        fi, ri, loc = nray.intersects_id(o, d, multiple_hits=False, return_locations=True)
        tri = nray.mesh.vertices[nray.mesh.faces[fi]]
        bary = trimesh_bary(tri, loc)
        uv = np.einsum("nk,nkj->nj", bary, face_uv[fi])
        tx = np.clip(uv[:, 0].astype(np.int64), 0, w_ - 1)
        ty = np.clip(uv[:, 1].astype(np.int64), 0, h_ - 1)
        texmap = np.full(cam.width * cam.height, -1, dtype=np.int32)
        texmap[ri] = tid[ty, tx]
        np.savez_compressed(out / f"{v['name']}.npz",
                            texmap=texmap.reshape(cam.height, cam.width),
                            write=ii[ok].astype(np.int32), px=px[ok].astype(np.float32),
                            py=py[ok].astype(np.float32))
        views.append({"name": v["name"], "writes": int(ok.sum())})
        print(f"progressive {len(views)}/{len(order)} {v['name']} writes {ok.sum()}",
              flush=True)
    np.savez_compressed(out / "atlas.npz", ys=ts.ys.astype(np.uint16),
                        xs=ts.xs.astype(np.uint16), size=np.array(size),
                        colour=(np.clip(base_colour, 0, 1) * 255 + 0.5).astype(np.uint8))
    import shutil

    shutil.copy(base_tex, out / "base.jpg")
    doc = {"task": "B-063", "order": views, "share": share, "texels": int(len(ts.ys)),
           "texels_written": int(written.sum()), "atlas": list(size),
           "base_manifest": manifest["id"]}
    (out / "progressive.json").write_text(json.dumps(doc, indent=1))
    print(json.dumps({k: doc[k] for k in ("texels", "texels_written")}))


def trimesh_bary(tri: np.ndarray, pts: np.ndarray) -> np.ndarray:
    import trimesh

    b = np.clip(trimesh.triangles.points_to_barycentric(tri, pts), 0, 1)
    return b / np.maximum(b.sum(axis=1, keepdims=True), 1e-12)


def write_hybrid_obj(path: Path, vertices: np.ndarray, faces: np.ndarray, face_uv: np.ndarray,
                     size: tuple[int, int], tex_name: str) -> None:
    """OBJ with one material; UVs per face corner (atlas pixels -> 0..1, v up)."""
    mtl = path.with_suffix(".mtl")
    mtl.write_text(f"newmtl hybrid\nKd 1 1 1\nmap_Kd {tex_name}\n")
    used, loc = np.unique(faces, return_inverse=True)
    loc = loc.reshape(-1, 3)
    uv = face_uv.reshape(-1, 2) / np.array(size, dtype=np.float64)
    uv[:, 1] = 1 - uv[:, 1]
    with path.open("w") as fh:
        fh.write(f"mtllib {mtl.name}\no hybrid\nusemtl hybrid\n")
        fh.write("".join(f"v {a:.4f} {b:.4f} {c:.4f}\n" for a, b, c in vertices[used]))
        fh.write("".join(f"vt {a:.6f} {b:.6f}\n" for a, b in uv))
        lines = []
        for i, (a, b, c) in enumerate(loc):
            t = 3 * i + 1
            lines.append(f"f {a + 1}/{t} {b + 1}/{t + 1} {c + 1}/{t + 2}\n")
        fh.write("".join(lines))


# ---------------------------------------------------------------- viewer


def cmd_clip(args: argparse.Namespace) -> None:
    """Outline (extras.clipPolygon) and companion tilesets (tree models) for the viewer."""
    from berlin_lab_pipeline.detail_bake import add_clip_extras

    add_clip_extras(args.tileset, args.views)
    doc = json.loads(args.tileset.read_text())
    comps = [{"url": u, "role": r} for u, r in
             (c.split("=", 1)[::-1] if "=" in c else (c, "extra") for c in args.companion)]
    if comps:
        doc["extras"]["companions"] = comps
    args.tileset.write_text(json.dumps(doc, indent=1))
    print(json.dumps(doc["extras"]))


# ---------------------------------------------------------------- cli


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("canopy", help="tree crowns from orthophoto NDVI and canopy height")
    c.add_argument("obj", type=Path)
    c.add_argument("--views", type=Path, required=True, help="bl-detail views folder")
    c.add_argument("--lod2", type=Path, nargs="+", required=True)
    c.add_argument("--wfs", type=Path, help="saved register GeoJSON features (else fetched)")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--margin", type=float, default=12.0)
    c.add_argument("--min-area", type=float, default=6.0, help="smallest crown patch, m²")
    c.add_argument("--min-height", type=float, default=4.0, help="smallest tree for a seed, m")
    c.add_argument("--peak-window", type=float, default=5.0, help="crown peak spacing, m")
    c.add_argument("--ground-window", type=float, default=9.0, help="ground opening, m")
    c.add_argument("--als", type=Path, help="als.npz from bl-als points (ground, trunks)")

    s = sub.add_parser("shell", help="LoD2 shell + photomesh details + ground under crowns")
    s.add_argument("obj", type=Path)
    s.add_argument("--views", type=Path, required=True)
    s.add_argument("--lod2", type=Path, nargs="+", required=True)
    s.add_argument("--canopy", type=Path, required=True, help="folder with canopy.npz")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--preserve-buildings", action="store_true",
                   help="retain the photomesh building geometry; replace crowns only")
    s.add_argument("--near", type=float, default=0.7,
                   help="photomesh faces closer than this to LoD2 are replaced, m")
    s.add_argument("--recess", type=float, default=0.6,
                   help="LoD2 walls with the photomesh this far behind give way, m")
    s.add_argument("--recess-share", type=float, default=0.3,
                   help="share of a wall polygon that must lie that far in front, 0..1")
    s.add_argument("--recess-keep", type=float, default=6.0,
                   help="keep photomesh this close behind a dropped wall, m")
    s.add_argument("--crown-pad", type=float, default=1.5,
                   help="widen the orthophoto canopy for cutting crowns, m")
    s.add_argument("--min-piece", type=int, default=40,
                   help="drop loose photomesh pieces with fewer faces")
    s.add_argument("--fill-res", type=float, default=0.6, help="ground grid under crowns, m")
    s.add_argument("--fill-lift", type=float, default=0.02, help="lift ground grid, m")
    s.add_argument("--als", type=Path, help="als.npz: roof superstructures from the laser scan")
    s.add_argument("--box-rise", type=float, default=0.6,
                   help="laser surface this far above the LoD2 roof is a superstructure, m")
    s.add_argument("--box-pad", type=float, default=0.5,
                   help="photomesh faces this close to a superstructure box are dropped, m")

    b = sub.add_parser("bake", help="texture the hybrid shell from (enhanced) views")
    b.add_argument("obj", type=Path)
    b.add_argument("--views", type=Path, required=True)
    b.add_argument("--shell", type=Path, required=True)
    b.add_argument("--canopy", type=Path, required=True)
    b.add_argument("--enhanced", type=Path, help="AI images; default: the original renders")
    b.add_argument("--enhancer", default=None)
    b.add_argument("--real-photos", action="store_true",
                   help="restrict aligned real photos to well-observed walls")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--texel", type=float, default=0.05)
    b.add_argument("--max-size", type=int, default=4096)
    b.add_argument("--sharpness", type=float, default=4.0)
    b.add_argument("--transfer", type=float, default=1.0,
                   help="search distance for the original texture behind LoD2, m")
    b.add_argument("--old-tol", type=float, default=1.2,
                   help="how far the old surface may lie behind a LoD2 texel, m")
    b.add_argument("--export-progressive", type=Path,
                   help="also write per-view data for progressive texturing (B-063)")
    b.add_argument("--min-share", type=float, default=0.5,
                   help="--export-progressive: a face's view sees it with this share of its best")
    b.add_argument("--front-tol", type=float, default=0.35,
                   help="new surface may lie this far in front of the old render, m")
    b.add_argument("--select", action="store_true",
                   help="one view per face instead of a weighted mix (B-062)")
    b.add_argument("--smooth", type=int, default=8, help="--select: smoothing rounds")
    b.add_argument("--smooth-weight", type=float, default=0.3,
                   help="--select: pull towards the neighbours' view")

    k = sub.add_parser("clip", help="outline and companion tilesets for the viewer")
    k.add_argument("tileset", type=Path)
    k.add_argument("--views", type=Path, required=True)
    k.add_argument("--companion", nargs="*", default=[],
                   help="role=relative/url/tileset.json, e.g. leaves=../trees/leaves/tileset.json")

    args = p.parse_args(argv)
    {"canopy": cmd_canopy, "shell": cmd_shell, "bake": cmd_bake, "clip": cmd_clip}[args.cmd](args)


if __name__ == "__main__":
    main()
