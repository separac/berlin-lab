"""Berlin airborne laser scan 2025 for the hybrid pipeline (B-059, D-035).

Berlin flew the whole city in leaf-off conditions (23 November and 2 to 4 December
2025) and publishes the classified point cloud as LAS 1.4 under dl-de/zero-2-0:
about 15 to 19 points per m², up to nine echoes per pulse, classes 2 (ground),
5 (everything else above ground: roofs, trees, cars) and 7 (noise).

The ATOM feed only offers nine region archives of about 60 GB each. The server
answers HTTP range requests, so ``fetch`` reads the archive directory and pulls
single 1 km tiles out of it (about 330 MB compressed, 7 minutes from the cloud).

What the hybrid takes from it:

* ``points``: the points of a block plus margin in the local frame of the views,
  as ``als.npz`` (x, y, z, class, return number, number of returns).
* ground model (DTM) from class 2 and a surface model (DSM) from the highest echo;
  both on any :class:`~berlin_lab_pipeline.hybrid.Grid`.
* tree structure: leaf-off pulses go through the crowns, so trunk, crown base and
  main branches are measured instead of invented (see ``bl-tree-models --als``).
* roof superstructures (dormers, chimneys, lift shafts) that LoD2 leaves out.

Usage:
  bl-als fetch 391_5820 392_5821 --data-dir ~/berlin-lab-data
  bl-als points --las ~/berlin-lab-data/raw/als/3dm_33_391_5820_1_be.las \\
      --views work/v1 --out hy/als.npz
"""

from __future__ import annotations

import argparse
import io
import json
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

ATOM_BASE = "https://gdi.berlin.de/data/a_als/atom/"
REGIONS = ["Mitte", "Nord", "Nordost", "Nordwest", "Ost", "Sued", "Suedost", "Suedwest",
           "West"]
LICENSE = "dl-de/zero-2-0"
FLIGHT = "2025-11-23, 2025-12-02 to 2025-12-04 (leaf-off)"
CLASS_GROUND, CLASS_ABOVE, CLASS_NOISE = 2, 5, 7


def tile_name(tile: str) -> str:
    """'391_5820' -> '3dm_33_391_5820_1_be.las' (1 km sheet, lower left corner in km)."""
    e, n = tile.split("_")
    return f"3dm_33_{int(e)}_{int(n)}_1_be.las"


# ---------------------------------------------------------------- range download


class HttpFile(io.RawIOBase):
    """Seekable read-only file over HTTP range requests, with retries."""

    def __init__(self, url: str, retries: int = 6, timeout: float = 120.0):
        self.url, self.pos, self.retries, self.timeout = url, 0, retries, timeout
        req = urllib.request.Request(url, method="HEAD")
        with self._open(req) as r:
            self.size = int(r.headers["Content-Length"])

    def _open(self, req):
        last = None
        for i in range(self.retries):
            try:
                return urllib.request.urlopen(req, timeout=self.timeout)
            except Exception as e:  # network hiccups on long transfers
                last = e
                time.sleep(min(60, 2 ** i))
        raise SystemExit(f"download failed after {self.retries} tries: {last}")

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, off: int, whence: int = 0) -> int:
        base = {0: 0, 1: self.pos, 2: self.size}[whence]
        self.pos = base + off
        return self.pos

    def read(self, n: int = -1) -> bytes:
        if n < 0:
            n = self.size - self.pos
        if n <= 0 or self.pos >= self.size:
            return b""
        end = min(self.pos + n, self.size) - 1
        for i in range(self.retries):
            req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{end}"})
            try:
                with self._open(req) as r:
                    data = r.read()
                break
            except Exception:
                if i == self.retries - 1:
                    raise
                time.sleep(min(60, 2 ** i))
        self.pos += len(data)
        return data

    def readinto(self, b) -> int:
        d = self.read(len(b))
        b[:len(d)] = d
        return len(d)


def open_region(region: str) -> zipfile.ZipFile:
    raw = HttpFile(f"{ATOM_BASE}{region}.zip")
    return zipfile.ZipFile(io.BufferedReader(raw, buffer_size=4 << 20))


def fetch(tiles: list[str], data_dir: Path, regions: list[str] | None = None) -> list[Path]:
    """Pull 1 km LAS tiles out of the region archives into ``raw/als/``."""
    from berlin_lab_pipeline import manifest

    out_dir = data_dir / "raw" / "als"
    out_dir.mkdir(parents=True, exist_ok=True)
    wanted = {tile_name(t): t for t in tiles}
    done: list[Path] = []
    for region in regions or REGIONS:
        missing = [n for n in wanted if not (out_dir / n).exists()]
        if not missing:
            break
        z = open_region(region)
        names = set(z.namelist())
        for name in missing:
            if name not in names:
                continue
            dest = out_dir / name
            tmp = dest.with_suffix(".part")
            t0 = time.time()
            with z.open(name) as src, open(tmp, "wb") as dst:
                while chunk := src.read(8 << 20):
                    dst.write(chunk)
            tmp.replace(dest)
            print(f"{name} from {region}.zip: {dest.stat().st_size / 1e6:.0f} MB, "
                  f"{time.time() - t0:.0f}s", flush=True)
            manifest.add(dest, data_dir, manifest.DEFAULT_MANIFEST, {"source": "als", "publisher":
                                             "Senatsverwaltung für Stadtentwicklung Berlin",
                                             "license": LICENSE, "flight": FLIGHT,
                                             "url": f"{ATOM_BASE}{region}.zip#{name}",
                                             "crs": "EPSG:25833+7837"})
    for name in wanted:
        p = out_dir / name
        if not p.exists():
            raise SystemExit(f"{name} not found in the region archives")
        done.append(p)
    return done


# ---------------------------------------------------------------- points and rasters


def load_points(las_paths: list[Path], centre: np.ndarray, bbox_local: tuple[float, ...],
                drop_noise: bool = True) -> dict[str, np.ndarray]:
    """Points inside a local box (x0, y0, x1, y1), shifted to the local frame."""
    import laspy

    x0, y0, x1, y1 = bbox_local
    parts: dict[str, list[np.ndarray]] = {k: [] for k in ("x", "y", "z", "cls", "ret", "nret")}
    for p in las_paths:
        with laspy.open(p) as f:
            h = f.header
            if h.maxs[0] < x0 + centre[0] or h.mins[0] > x1 + centre[0] or \
                    h.maxs[1] < y0 + centre[1] or h.mins[1] > y1 + centre[1]:
                continue
            for chunk in f.chunk_iterator(4_000_000):
                x = np.asarray(chunk.x) - centre[0]
                y = np.asarray(chunk.y) - centre[1]
                m = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
                cls = np.asarray(chunk.classification)
                if drop_noise:
                    m &= cls != CLASS_NOISE
                if not m.any():
                    continue
                parts["x"].append(x[m].astype(np.float32))
                parts["y"].append(y[m].astype(np.float32))
                parts["z"].append((np.asarray(chunk.z)[m] - centre[2]).astype(np.float32))
                parts["cls"].append(cls[m].astype(np.uint8))
                parts["ret"].append(np.asarray(chunk.return_number)[m].astype(np.uint8))
                parts["nret"].append(np.asarray(chunk.number_of_returns)[m].astype(np.uint8))
    if not parts["x"]:
        raise SystemExit("no laser points in the box: wrong tiles?")
    return {k: np.concatenate(v) for k, v in parts.items()}


def ground_model(pts: dict, grid, smooth_m: float = 0.6) -> np.ndarray:
    """DTM on the grid: mean height of ground echoes per cell, holes interpolated."""
    from scipy import ndimage

    from berlin_lab_pipeline.hybrid import fill_holes

    g = pts["cls"] == CLASS_GROUND
    xy = np.column_stack([pts["x"][g], pts["y"][g]])
    c, r, ok = grid.index(xy)
    s = np.zeros((grid.h, grid.w))
    n = np.zeros((grid.h, grid.w))
    np.add.at(s, (r[ok], c[ok]), pts["z"][g][ok])
    np.add.at(n, (r[ok], c[ok]), 1)
    valid = n > 0
    dtm = fill_holes(np.where(valid, s / np.maximum(n, 1), 0.0), valid)
    return ndimage.gaussian_filter(dtm, smooth_m / grid.res) if smooth_m > 0 else dtm


def surface_model(pts: dict, grid, above_only: bool = True) -> np.ndarray:
    """DSM on the grid: highest echo per cell, NaN where no point fell."""
    m = pts["cls"] == CLASS_ABOVE if above_only else np.ones(len(pts["x"]), dtype=bool)
    xy = np.column_stack([pts["x"][m], pts["y"][m]])
    c, r, ok = grid.index(xy)
    dsm = np.full((grid.h, grid.w), -np.inf)
    np.maximum.at(dsm, (r[ok], c[ok]), pts["z"][m][ok])
    dsm[~np.isfinite(dsm)] = np.nan
    return dsm


def trunk_and_base(xyz: np.ndarray, ground: float, guess: np.ndarray, height: float,
                   radius: float) -> dict:
    """Trunk foot and crown base of one tree from its leaf-off points.

    Pulses hit the trunk between about 1 and 3 m above ground; their horizontal
    median is the trunk. The crown base is where points start to spread out: the
    lowest height with points more than a third of the crown radius off the trunk.
    """
    rel = xyz[:, 2] - ground
    near = np.hypot(xyz[:, 0] - guess[0], xyz[:, 1] - guess[1]) < max(1.5, radius * 0.45)
    low = near & (rel > 0.8) & (rel < 3.0)
    trunk = guess.copy()
    trunk_pts = int(low.sum())
    if trunk_pts >= 6:
        cand = np.median(xyz[low, :2], axis=0)
        if np.hypot(*(cand - guess)) < radius * 0.6:
            trunk = cand
    off = np.hypot(xyz[:, 0] - trunk[0], xyz[:, 1] - trunk[1])
    spread = (off > max(1.0, radius / 3)) & (rel > 1.5)
    base = float(np.percentile(rel[spread], 3)) if spread.sum() > 30 else 0.3 * height
    base = float(np.clip(base, 1.8, 0.65 * height))
    return {"trunk": trunk, "crown_base": base, "trunk_points": trunk_pts}


def roof_superstructures(dsm: np.ndarray, roof: np.ndarray, roof_mask: np.ndarray,
                         vegetation: np.ndarray, res: float, min_rise: float = 0.6,
                         max_rise: float = 12.0, min_area: float = 1.0,
                         max_area: float = 40.0, min_fill: float = 0.45,
                         slender_area: float = 3.0, slender_rise: float = 3.0) -> list[dict]:
    """Boxes for dormers, chimneys and lift shafts: DSM above the LoD2 roof.

    ``dsm`` laser surface, ``roof`` LoD2 roof height (NaN outside), both on the same
    grid; returns oriented boxes in pixel units plus heights.
    """
    import cv2
    from scipy import ndimage

    rise = dsm - roof
    inner = ndimage.binary_erosion(roof_mask, iterations=1)
    cand = inner & ~vegetation & np.isfinite(rise) & (rise > min_rise) & (rise < max_rise)
    cand = ndimage.binary_opening(cand, iterations=1)
    lab, n = ndimage.label(cand)
    boxes = []
    for i, sl in enumerate(ndimage.find_objects(lab), start=1):
        if sl is None:
            continue
        m = lab[sl] == i
        area = float(m.sum()) * res * res
        if area < min_area or area > max_area:
            continue
        rr, cc = np.nonzero(m)
        pts = np.column_stack([cc + sl[1].start + 0.5, rr + sl[0].start + 0.5]).astype(
            np.float32)
        (cx, cy), (w, h), ang = cv2.minAreaRect(pts)
        w, h = w + 1.0, h + 1.0  # cell centres -> cell edges
        fill = m.sum() / max(w * h, 1e-6)
        if fill < min_fill:
            continue
        sub_dsm = dsm[sl][m]
        sub_roof = roof[sl][m]
        top = float(np.percentile(sub_dsm, 75))
        if area < slender_area and top - float(np.nanmin(sub_roof)) > slender_rise:
            continue  # tall and thin: statues, antennas, flagpoles stay photomesh
        boxes.append({"centre_px": (float(cx), float(cy)), "size_px": (float(w), float(h)),
                      "angle_deg": float(ang), "top": top,
                      "bottom": float(np.nanmin(sub_roof)) - 0.2, "area_m2": round(area, 2),
                      "fill": round(float(fill), 2)})
    return boxes


def box_mesh(box: dict, grid) -> tuple[np.ndarray, np.ndarray]:
    """Closed box (without bottom) in local metres: 8 vertices, 10 triangles."""
    import cv2

    corners = cv2.boxPoints((box["centre_px"], box["size_px"], box["angle_deg"]))
    xy = np.column_stack([grid.x0 + corners[:, 0] * grid.res,
                          grid.y1 - corners[:, 1] * grid.res])
    # counter-clockwise seen from above
    ctr = xy.mean(axis=0)
    order = np.argsort(np.arctan2(xy[:, 1] - ctr[1], xy[:, 0] - ctr[0]))
    xy = xy[order]
    lo, hi = box["bottom"], box["top"]
    v = np.vstack([np.column_stack([xy, np.full(4, lo)]), np.column_stack([xy, np.full(4, hi)])])
    f = [(4, 5, 6), (4, 6, 7)]  # top
    for a in range(4):
        b = (a + 1) % 4
        f += [(a, b, b + 4), (a, b + 4, a + 4)]  # outward walls
    return v, np.array(f, dtype=np.int64)


def cmd_points(args: argparse.Namespace) -> None:
    t0 = time.time()
    vdoc = json.loads((args.views / "views.json").read_text())
    centre = np.array(vdoc["centre"], dtype=np.float64)
    x0, y0, x1, y1 = vdoc["crop_local"]
    m = args.margin
    pts = load_points(args.las, centre, (x0 - m, y0 - m, x1 + m, y1 + m))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out, **pts, centre=centre,
                        sources=np.array([str(p) for p in args.las]))
    area = (x1 - x0 + 2 * m) * (y1 - y0 + 2 * m)
    print(json.dumps({"points": int(len(pts["x"])), "per_m2": round(len(pts["x"]) / area, 1),
                      "ground_share": round(float(np.mean(pts["cls"] == CLASS_GROUND)), 3),
                      "seconds": round(time.time() - t0, 1)}))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="pull 1 km LAS tiles out of the region archives")
    f.add_argument("tiles", nargs="+", help="lower left corner in km, e.g. 391_5820")
    f.add_argument("--data-dir", type=Path, required=True)
    f.add_argument("--region", nargs="*", help="archives to search first (default: all)")
    q = sub.add_parser("points", help="points of a block (views crop plus margin)")
    q.add_argument("--las", type=Path, nargs="+", required=True)
    q.add_argument("--views", type=Path, required=True)
    q.add_argument("--out", type=Path, required=True)
    q.add_argument("--margin", type=float, default=15.0)
    args = p.parse_args(argv)
    if args.cmd == "fetch":
        for path in fetch(args.tiles, args.data_dir, args.region):
            print(path)
    else:
        cmd_points(args)


if __name__ == "__main__":
    main()
