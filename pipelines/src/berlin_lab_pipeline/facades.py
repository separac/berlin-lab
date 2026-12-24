"""Measured facades: read real windows, balconies and colours out of the photomesh (B-079, D-046).

The photomesh wall geometry is soft, but its texture still holds every window. Projected
onto the flat LoD2 wall, that texture becomes an undistorted facade picture plus a relief
map. ``scan`` makes these pictures, ``detect`` finds the window grid and the projecting
parts in them. No image model and no street photo is involved: whatever is not visible in
the survey flight stays marked as such.

Usage (one tile of the batch; the result is a normal photomesh OBJ for the next steps):
  bl-facades raw/Mesh_X.obj --delit delit/Mesh_X.obj --gml LoD2_*.xml --out facades/X
  bl-texture-lod delit/Mesh_X.obj --near-obj facades/X/Mesh_X.obj --out tiles/X --meshopt

Facade coordinates: ``s`` in metres to the viewer's right, ``z`` in metres (DHHN2016).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.convert_citygml import Building, newell_normal
from berlin_lab_pipeline.detail_bake import Tile, sample_texture

UP = np.array([0.0, 0.0, 1.0])
RES = 0.05  # metres per facade pixel, about the texel size of the survey texture


@dataclass
class Wall:
    """One planar facade: polygon rings in (s, z), frame, and what the photomesh shows there."""

    building: str
    index: int
    origin: np.ndarray  # (3,), z = 0
    u: np.ndarray
    n: np.ndarray
    rings: list[np.ndarray]  # (N, 2) in (s, z)
    rgb: np.ndarray | None = None  # (H, W, 3) uint8, row 0 on top
    relief: np.ndarray | None = None  # (H, W) metres in front of the wall, NaN = nothing seen
    offset: float = 0.0  # metres the photomesh wall lies in front of the LoD2 wall
    detected: dict = field(default_factory=dict)

    @property
    def box(self) -> tuple[float, float, float, float]:
        lo, hi = self.rings[0].min(0), self.rings[0].max(0)
        return float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])

    def world(self, s, z, d=0.0) -> np.ndarray:
        s, z, d = np.broadcast_arrays(np.asarray(s, float), np.asarray(z, float), d)
        return self.origin + s[..., None] * self.u + z[..., None] * UP + d[..., None] * self.n


def walls_of(b: Building, min_width: float = 5.0, min_height: float = 6.0) -> list[Wall]:
    """Vertical outer walls of a building that are large enough to carry windows."""
    out = []
    for i, (kind, rings) in enumerate(b.surfaces):
        if kind != "WallSurface":
            continue
        n = newell_normal(rings[0])
        u = np.cross(UP, n)
        if np.linalg.norm(u) < 0.99:
            continue
        u /= np.linalg.norm(u)
        origin = np.array([*rings[0][0][:2], 0.0])
        local = [np.column_stack([(r - origin) @ u, r[:, 2]]) for r in rings]
        size = np.ptp(local[0], axis=0)
        if size[0] >= min_width and size[1] >= min_height:
            out.append(Wall(b.id, i, origin, u, np.cross(u, UP), local))
    return out


def load_mesh(obj: Path, centre: np.ndarray) -> Tile:
    """Photomesh as triangle soup around ``centre``; textures stay uint8 (8192 px atlases)."""
    import trimesh
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    scene = trimesh.load(obj, force="scene", process=False)
    v, f, uv, mat, tex, names = [], [], [], [], [], []
    off = 0
    for i, (name, g) in enumerate(scene.geometry.items()):
        v.append(np.asarray(g.vertices) - centre)
        f.append(np.asarray(g.faces) + off)
        off += len(g.vertices)
        uv.append(np.asarray(g.visual.uv))
        mat.append(np.full(len(g.faces), i))
        tex.append(np.asarray(g.visual.material.image.convert("RGB")))
        names.append(name)
    return Tile(centre, np.vstack(v), np.vstack(f), np.vstack(uv), np.concatenate(mat), tex, names)


def intersector(tile: Tile):
    import trimesh

    mesh = trimesh.Trimesh(tile.vertices, tile.faces, process=False)
    return trimesh.ray.ray_pyembree.RayMeshIntersector(mesh)


def scan(wall: Wall, tile: Tile, ray, reach: float = 2.2, behind: float = 1.5,
         near: float = 0.5) -> None:
    """Orthographic picture and relief of the photomesh seen straight onto the wall.

    Rays start ``reach`` in front of the wall. Where a tree or parked van blocks them, a
    second ray from ``near`` looks for the wall behind it.
    """
    import trimesh

    s0, z0, s1, z1 = wall.box
    w, h = max(1, round((s1 - s0) / RES)), max(1, round((z1 - z0) / RES))
    s, z = np.meshgrid(s0 + (np.arange(w) + 0.5) * RES, z1 - (np.arange(h) + 0.5) * RES)
    base = wall.world(s.ravel(), z.ravel()) - tile.centre
    rgb = np.zeros((h * w, 3), np.float32)
    relief = np.full(h * w, np.nan, np.float32)
    # Vertical faces only for the far start: canopy and awning tops are not facade.
    for start in (reach, near):
        todo = np.flatnonzero(np.isnan(relief))
        if not len(todo):
            break
        o = base[todo] + wall.n * start
        fi, ri, loc = ray.intersects_id(o, np.tile(-wall.n, (len(o), 1)), multiple_hits=False,
                                        return_locations=True)
        d = start - np.linalg.norm(loc - o[ri], axis=1)
        ok = d > -behind
        fi, ri, loc, d = fi[ok], ri[ok], loc[ok], d[ok]
        if not len(fi):
            continue
        tri = tile.vertices[tile.faces[fi]]
        bary = np.clip(trimesh.triangles.points_to_barycentric(tri, loc), 0, 1)
        bary /= np.maximum(bary.sum(axis=1, keepdims=True), 1e-9)
        rgb[todo[ri]] = sample_texture(tile, fi, bary)
        relief[todo[ri]] = d
    wall.rgb = np.clip(rgb, 0, 255).reshape(h, w, 3).astype(np.uint8)
    wall.relief = relief.reshape(h, w)


def settle(wall: Wall) -> None:
    """Move the wall from the LoD2 plane to where the photomesh actually has it.

    LoD2 walls stand on cadastral outlines; insulation and plaster lie 0.2 to 0.4 m in front
    of them, some whole fronts more than 0.7 m (benchmarks/facades-prenzlauer-berg.json).
    """
    shift = float(np.clip(np.nanmedian(wall.relief), -0.5, 1.4))
    wall.origin = wall.origin + wall.n * shift
    wall.relief = wall.relief - shift
    wall.offset += shift


# ---------------------------------------------------------------- detection

STEP = 2  # detection runs on 10 cm cells


def _shrink(a: np.ndarray, k: int = STEP) -> np.ndarray:
    h, w = a.shape[0] // k * k, a.shape[1] // k * k
    a = a[:h, :w].reshape(h // k, k, w // k, k, *a.shape[2:])
    return a.mean(axis=(1, 3))


def contrast_map(rgb: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """How far every cell differs from the plaster around it, relative to its brightness.

    Dark panes in a light wall and white frames in a brick wall both score. Dividing by the
    local brightness keeps shaded facades comparable with sunny ones.
    """
    from scipy.ndimage import distance_transform_edt, gaussian_filter, percentile_filter

    if not valid.any():
        return np.zeros(valid.shape, np.float32)
    near = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    filled = rgb[near[0], near[1]].astype(np.float32)
    lum = filled.mean(-1)
    # Panes are darker than plaster, so the plaster sits in the upper part of the histogram
    # even where windows and their frames cover half of the wall.
    small = lum[::2, ::2]
    ref = percentile_filter(small, 62, size=(19, 25), mode="reflect")
    ref = np.repeat(np.repeat(ref, 2, 0), 2, 1)[: lum.shape[0], : lum.shape[1]]
    ref = gaussian_filter(ref, 4) + 12
    chroma = filled / (lum[..., None] + 12)
    tone = np.stack([percentile_filter(chroma[::2, ::2, c], 50, size=(19, 25), mode="reflect")
                     for c in range(3)], -1)
    tone = np.repeat(np.repeat(tone, 2, 0), 2, 1)[: lum.shape[0], : lum.shape[1]]
    d = (lum - ref) / ref
    colour = np.linalg.norm(chroma - tone, axis=-1)
    e = np.sqrt(np.where(d < 0, d, 0.6 * d) ** 2 + (0.8 * colour) ** 2)
    e = np.clip(e, 0, 0.6)
    # Cornices and shop fascias run through; what a whole row shares is not a window.
    band = percentile_filter(np.where(valid, e, 0)[:, ::2], 20, size=(1, 35), mode="nearest")
    band = np.repeat(band, 2, 1)[:, : lum.shape[1]]
    return np.where(valid, np.clip(e - band, 0, 0.6), 0)


class _Sums:
    """Summed area table for mean values in metre boxes around many centres."""

    def __init__(self, a: np.ndarray):
        self.t = np.pad(a.astype(np.float64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        self.shape = a.shape

    def total(self, r, c, hh, hw):
        h, w = self.shape
        r0, r1 = np.clip(r - hh, 0, h), np.clip(r + hh, 0, h)
        c0, c1 = np.clip(c - hw, 0, w), np.clip(c + hw, 0, w)
        return (self.t[r1, c1] - self.t[r0, c1] - self.t[r1, c0] + self.t[r0, c0],
                (r1 - r0) * (c1 - c0))


def _response(e: _Sums, r, c, hh: int, hw: int, ring: int = 3) -> np.ndarray:
    """How clearly a window-sized box stands out from the wall on *both* sides of it.

    Comparing with the brighter flank rejects edges and cornices; the strips above and below
    count half, because lintels and sills often touch the window.
    """
    def mean(r0, r1, c0, c1):
        h, w = e.shape
        r0, r1, c0, c1 = (np.clip(x, 0, m) for x, m in ((r0, h), (r1, h), (c0, w), (c1, w)))
        t = e.t[r1, c1] - e.t[r0, c1] - e.t[r1, c0] + e.t[r0, c0]
        return t / np.maximum((r1 - r0) * (c1 - c0), 1)

    box = mean(r - hh, r + hh, c - hw, c + hw)
    left = mean(r - hh, r + hh, c - hw - ring, c - hw)
    right = mean(r - hh, r + hh, c + hw, c + hw + ring)
    above = mean(r - hh - 2, r - hh, c - hw, c + hw)
    below = mean(r + hh, r + hh + 2, c - hw, c + hw)
    side = box - np.maximum(left, right)
    # Without a strip of its own wall on either side it is the corner, not a window.
    side = np.where((c - hw >= 2) & (c + hw <= e.shape[1] - 2), side, 0)
    return 0.8 * side + 0.2 * (box - np.minimum(above, below))


def _peaks(profile: np.ndarray, gap: int, floor: float) -> list[int]:
    """Indices of maxima above ``floor``, greedily, at least ``gap`` cells apart."""
    out: list[int] = []
    for i in np.argsort(-profile):
        if profile[i] < floor:
            break
        if all(abs(i - j) >= gap for j in out):
            out.append(int(i))
    return sorted(out)


def readable(relief: np.ndarray, back: float = 0.45, slope: float = 0.9) -> np.ndarray:
    """Cells where the photomesh follows the wall, so its texture is not smeared.

    Set-back attics, eaves and tree trunks lie away from the wall plane; at the edges of
    balconies and bays the soft surface turns sideways and stretches the picture.
    """
    from scipy.ndimage import gaussian_filter

    seen = np.isfinite(relief)
    r = np.where(seen, relief, 0)
    gy, gx = np.gradient(gaussian_filter(r, 1), RES * STEP)
    return seen & (relief > -back) & (np.hypot(gx, gy) < slope)


def _separate(cells: list[tuple], gap: float) -> list[tuple]:
    """Keep the strongest cell among neighbours closer than ``gap`` cells."""
    out: list[tuple] = []
    for x in sorted(cells, key=lambda x: -x[2]):
        if all(abs(x[1] - y[1]) >= gap for y in out):
            out.append(x)
    return sorted(out, key=lambda x: x[1])


SIZES = [(hh, hw) for hh in range(6, 14) for hw in range(4, 10)]


def detect_windows(wall: Wall, threshold: float = 0.075) -> list[dict]:
    """Window rectangles on a floor x axis grid; each one is backed by its own contrast."""
    from scipy.ndimage import gaussian_filter1d, maximum_filter

    rgb, relief = _shrink(wall.rgb.astype(np.float32)), _shrink(wall.relief)
    good = readable(relief)
    e = contrast_map(rgb, good)
    h, w = e.shape
    if h < 40 or w < 30:
        return []
    sums, vis = _Sums(e), _Sums(good.astype(np.float32))
    rr, cc = np.mgrid[0:h, 0:w]
    seen, area = vis.total(rr, cc, 9, 6)
    clear = seen / np.maximum(area, 1) > 0.8

    def responses(hh, hw):
        q = np.where(clear, np.maximum(_response(sums, rr, cc, hh, hw), 0), 0)
        q[:hh] = q[-hh:] = 0
        q[:, :hw] = q[:, -hw:] = 0
        return q

    # The typical window size of this facade: the box whose best places stand out most.
    def salience(size):
        q = responses(*size)
        top = q[(q == maximum_filter(q, size=(25, 13))) & (q > threshold)]
        return float(np.sort(top)[::-1][: max(4, h * w // 900)].sum()) * (size[0] * size[1]) ** 0.15

    hh0, hw0 = max(((8, 4), (9, 5), (10, 6)), key=salience)
    resp = responses(hh0, hw0)
    rows = gaussian_filter1d(np.sort(resp, axis=1)[:, -max(3, min(w // 5, 14)):].mean(1), 2)
    floors = _peaks(rows, 27, max(threshold * 0.8, rows.max() * 0.25))
    out = []
    if not floors:
        return out
    # Axes: columns shared by the floors, but every floor may drop or add one.
    band = np.stack([resp[max(0, r - 3): r + 4].max(0) for r in floors])
    axis = gaussian_filter1d(np.clip(band, 0, 0.25).mean(0), 1.5)
    gap = 2 * hw0 + 4
    axes = _peaks(axis, gap, max(threshold * 0.45, axis.max() * 0.2))
    res = RES * STEP
    s0, _, _, z1 = wall.box
    for level, r0 in enumerate(floors):
        cells = []
        for a in axes:
            r, c = np.mgrid[max(0, r0 - 4): min(h, r0 + 5), max(0, a - 4): min(w, a + 5)]
            q = resp[r, c]
            k = np.unravel_index(np.argmax(q), q.shape)
            if q[k] >= threshold:
                cells.append((int(r[k]), int(c[k]), float(q[k])))
        cells = _separate(cells, gap)
        if not cells:
            continue
        r, c = np.array([x[0] for x in cells]), np.array([x[1] for x in cells])
        # One window size per floor: the box that separates best from its surroundings.
        best = max(SIZES, key=lambda q: float(np.median(_response(sums, r, c, *q)))
                   * (q[0] * q[1]) ** 0.35)
        rc = int(np.median(r))
        for x in cells:
            row = rc if abs(x[0] - rc) <= 2 else x[0]
            out.append({
                "s": round(s0 + x[1] * res, 3), "z": round(z1 - row * res, 3),
                "w": round(2 * best[1] * res, 2), "h": round(2 * best[0] * res, 2),
                "floor": level, "score": round(x[2], 3),
            })
    return out


REACH = 16  # cells around a window centre that ``refine`` looks at


def _patches(e: np.ndarray, good: np.ndarray, at: list[tuple[int, int]]) -> np.ndarray:
    """Median picture of equal windows; unreadable cells do not vote."""
    k = REACH
    src = np.pad(np.where(good, e, np.nan), k, constant_values=np.nan)
    stack = np.stack([src[r: r + 2 * k, c: c + 2 * k] for r, c in at])
    votes = np.isfinite(stack).sum(axis=0)
    mid = np.zeros(stack.shape[1:])
    enough = votes >= max(2, len(at) // 3)
    mid[enough] = np.nanmedian(stack[:, enough], axis=0)
    return np.where(enough, mid, np.nan)


def _best_box(p: np.ndarray, start: tuple[int, int, int, int], reach: tuple[int, int]):
    """Box (left, right, top, bottom) in patch cells that stands out most from its surroundings.

    Same measure as the detection, but every edge moves on its own, so wide windows and
    windows beside the detected centre fit too. ``reach`` is the free space sideways and in
    height before the neighbouring window begins.
    """
    k = REACH
    t = np.pad(np.nan_to_num(p), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    n = np.pad(np.isfinite(p).astype(float), ((1, 0), (1, 0))).cumsum(0).cumsum(1)

    def mean(r0, r1, c0, c1):
        r0, r1, c0, c1 = (np.clip(x, 0, 2 * k) for x in (r0, r1, c0, c1))
        a = [q[r1, c1] - q[r0, c1] - q[r1, c0] + q[r0, c0] for q in (t, n)]
        return a[0] / np.maximum(a[1], 1)

    def score(a, c, b, d):
        box = mean(b, d, a, c)
        side = box - np.maximum(mean(b, d, a - 3, a), mean(b, d, c, c + 3))
        ends = box - np.minimum(mean(b - 2, b, a, c), mean(d, d + 2, a, c))
        return (0.8 * side + 0.2 * ends) * ((c - a) * (d - b)) ** 0.35

    mx, my = reach
    a, c, b, d = (x.ravel() for x in np.meshgrid(
        np.arange(k - mx, k - 2), np.arange(k + 3, k + mx + 1),
        np.arange(k - my, k - 3), np.arange(k + 4, k + my + 1), indexing="ij"))
    ok = (c - a >= 7) & (d - b >= 10) & (d - b >= 0.6 * (c - a)) & (d - b <= 32) & (c - a <= 30)
    a, c, b, d = a[ok], c[ok], b[ok], d[ok]
    if not len(a):
        return start, False
    q = score(a, c, b, d)
    i = int(np.argmax(q))
    # The detected box stays unless another one is clearly better.
    if q[i] < 1.08 * score(*(np.array([x]) for x in start))[0]:
        return start, False
    return (int(a[i]), int(c[i]), int(b[i]), int(d[i])), True


def refine(wall: Wall, windows: list[dict]) -> list[dict]:
    """Measure window size and position per floor on the median of all its windows.

    One window is ten blurred pixels wide; the median of a whole row shows its edges clearly.
    """
    rgb, good = _shrink(wall.rgb.astype(np.float32)), readable(_shrink(wall.relief))
    e = contrast_map(rgb, good)
    sums = _Sums(e)
    s0, _, s1, z1 = wall.box
    res = RES * STEP
    out = []
    mids = sorted({q["floor"]: q["z"] for q in windows}.values())
    storey = min(np.diff(mids), default=9.0)
    for f in sorted({q["floor"] for q in windows}):
        row = sorted((dict(q) for q in windows if q["floor"] == f), key=lambda q: q["s"])
        out += row
        if len(row) < 3:
            continue
        gap = min(np.diff([q["s"] for q in row])) / res
        for again in (False, True):
            at = [(round((z1 - q["z"]) / res), round((q["s"] - s0) / res)) for q in row]
            hw, hh = round(row[0]["w"] / 2 / res), round(row[0]["h"] / 2 / res)
            k = REACH
            reach = (int(np.clip(gap - hw - 2, hw, k - 1)),
                     int(np.clip(storey / res / 2, hh, k)))
            (a, c, b, d), moved = _best_box(_patches(e, good, at),
                                            (k - hw, k + hw, k - hh, k + hh), reach)
            if not moved or (c - a) + 3 > gap:
                break
            if again:  # the second look, on windows now in line, only settles the width
                b, d = k - hh, k + hh
            for q, (r0, c0) in zip(row, at, strict=True):
                # Each window then settles on its own place, sideways only: rows stay level.
                x0 = c0 + (a + c) / 2 - k
                y = r0 + (b + d) / 2 - k
                shift = np.arange(-3, 4)
                own = _response(sums, round(y), np.round(x0 + shift).astype(int),
                                (d - b) // 2, (c - a) // 2)
                best = shift[np.argmax(own - 0.004 * np.abs(shift))]
                q["s"], q["z"] = round(float(s0 + (x0 + best) * res), 3), round(z1 - y * res, 3)
                q["w"], q["h"] = round((c - a) * res, 2), round((d - b) * res, 2)
    return [q for q in out if q["s"] - q["w"] / 2 > s0 and q["s"] + q["w"] / 2 < s1]


SPANDREL = 0.55  # metres; less wall than this between two windows on one axis is no storey
TALLEST = 6.0  # metres, for a joined window


def _stacked(upper: dict, lower: dict) -> bool:
    """Two boxes above each other without a spandrel in between."""
    gap = (upper["z"] - upper["h"] / 2) - (lower["z"] + lower["h"] / 2)
    return upper["z"] > lower["z"] and gap < SPANDREL


def seam(wall: Wall, pairs: list[tuple[dict, dict]]) -> float:
    """Contrast where two boxes meet over the contrast inside them, median of all pairs.

    Near 1 the pane runs through, near 0 there is plaster in between.
    """
    e = contrast_map(_shrink(wall.rgb.astype(np.float32)), readable(_shrink(wall.relief)))
    s0, _, _, z1 = wall.box
    res = RES * STEP

    def mean(s, top, foot, w):
        r0, r1 = (int(np.clip(round((z1 - z) / res), 0, len(e))) for z in (top, foot))
        c = round((s - s0) / res)
        half = max(1, round(w / 2 / res) - 1)
        part = e[r0:max(r1, r0 + 1), max(0, c - half): c + half + 1]
        return float(part.mean()) if part.size else 0.0

    out = []
    for a, b in pairs:
        s, w = (a["s"] + b["s"]) / 2, min(a["w"], b["w"])
        z = (a["z"] - a["h"] / 2 + b["z"] + b["h"] / 2) / 2
        inside = np.mean([mean(s, q["z"] + 0.4, q["z"] - 0.4, w) for q in (a, b)])
        # The plaster between two storeys is wider than the boxes say when these are too tall.
        out.append(min(mean(s, z + d + 0.15, z + d - 0.15, w) for d in (-0.5, -0.25, 0, 0.25, 0.5))
                   / max(inside, 0.02))
    return float(np.median(out))


def join_tall(windows: list[dict], wall: Wall | None = None) -> list[dict]:
    """Rows that touch on the same axes are one row of tall windows, read as two storeys.

    The detector knows boxes up to 2.8 m; the tall windows of a piano nobile answer twice.
    """
    rows: dict[int, list[dict]] = {}
    for q in windows:
        rows.setdefault(q["floor"], []).append(dict(q))
    out: list[list[dict]] = []
    for f in sorted(rows, key=lambda f: -float(np.median([q["z"] for q in rows[f]]))):
        low, high = rows[f], out[-1] if out else []
        pairs = [(a, b) for a in high for b in low
                 if abs(a["s"] - b["s"]) < 0.3 * max(a["w"], b["w"]) and _stacked(a, b)]
        top = float(np.median([a["z"] + a["h"] / 2 for a, _ in pairs] or [np.inf]))
        foot = float(np.median([b["z"] - b["h"] / 2 for _, b in pairs] or [0.0]))
        if len(pairs) < max(2, 0.6 * min(len(high), len(low))) or top - foot > TALLEST or (
                wall is not None and seam(wall, pairs) < 0.55):
            out.append(low)
            continue
        size = {"z": round((top + foot) / 2, 3), "h": round(top - foot, 2),
                "w": round(max(float(np.median([p[k]["w"] for p in pairs])) for k in (0, 1)), 2),
                "floor": high[0]["floor"]}
        # What stands alone in the lower row is a window whose upper half was missed.
        alone = [q for q in low if all(abs(q["s"] - a["s"]) > size["w"] for a in high)]
        out[-1] = [{**q, **size} for q in high + alone]
    return [q for row in out for q in sorted(row, key=lambda q: q["s"])]


def tangled(windows: list[dict]) -> float:
    """Share of windows that touch or cover another one; on a facade read correctly, none."""
    if not windows:
        return 0.0
    s, z, w, h = (np.array([q[k] for q in windows]) for k in "szwh")
    beside = np.abs(s[:, None] - s) < (w[:, None] + w) / 2 - 0.05
    above = np.abs(z[:, None] - z) < (h[:, None] + h) / 2 + 0.25
    return float(((beside & above).sum(1) > 1).mean())


# ---------------------------------------------------------------- reading the facade


def _green(rgb: np.ndarray) -> np.ndarray:
    r, g, b = (rgb[..., i].astype(np.float32) for i in range(3))
    return (g > r * 1.04) & (g > b * 1.12)


def wall_top(wall: Wall, share: float = 0.55) -> float:
    """Height up to which the photomesh really stands in the wall plane.

    LoD2 walls often reach the ridge of a set-back attic; the measured mesh is better there.
    """
    good = readable(_shrink(wall.relief))
    rows = good.mean(axis=1)
    start = next((i for i in range(len(rows) - 5) if rows[i: i + 5].min() > share), None)
    z1 = wall.box[3]
    return z1 if start is None else z1 - start * RES * STEP


def complete_grid(wall: Wall, windows: list[dict], ground: float) -> list[dict]:
    """Add windows hidden by balconies, trees or cars, only on axes measured elsewhere.

    ``status``: ``measured`` (own contrast), ``hidden`` (floor and axis are both measured, this
    crossing cannot be read) or ``extrapolated`` (whole floor hidden, continued downwards).
    """
    out = [{**q, "status": "measured"} for q in windows]
    if len(windows) < 4:
        return out
    s0, _, s1, z1 = wall.box
    res = RES * STEP
    good = readable(_shrink(wall.relief), slope=0.6) & (np.nan_to_num(_shrink(wall.relief)) < 0.45)
    vis = _Sums(good.astype(np.float32))
    floors = sorted({q["floor"] for q in windows})
    info = {}
    for f in floors:
        row = [q for q in windows if q["floor"] == f]
        info[f] = (float(np.median([q["z"] for q in row])), row[0]["w"], row[0]["h"], len(row))
    # Axes: cluster the measured positions; an axis needs two floors as evidence.
    axes: list[list[float]] = []
    for s in sorted(q["s"] for q in windows):
        if axes and s - np.mean(axes[-1]) < 0.55:
            axes[-1].append(s)
        else:
            axes.append([s])
    axes = [float(np.median(a)) for a in axes if len(a) >= min(2, len(floors))]
    if not axes:
        return out

    def add(level, z, w, h, status):
        for s in axes:
            if s - w / 2 < s0 + 0.15 or s + w / 2 > s1 - 0.15:
                continue
            if any(q["floor"] == level and abs(q["s"] - s) < max(1.0, w) for q in out):
                continue
            r, c = int((z1 - z) / res), int((s - s0) / res)
            seen, area = vis.total(r, c, int(h / 2 / res), int(w / 2 / res))
            if status == "hidden" and seen / max(area, 1) > 0.6:
                continue  # clearly visible wall without a window
            out.append({"s": round(s, 3), "z": round(z, 3), "w": w, "h": h, "floor": level,
                        "score": 0.0, "status": status})

    for f, (z, w, h, _) in info.items():
        add(f, z, w, h, "hidden")
    # Continue the floors down to the pavement where trees and cars hide the wall.
    zs = sorted((v[0] for v in info.values()), reverse=True)
    if len(zs) >= 2:
        pitch = float(np.median(-np.diff(zs)))
        _, w, h, _ = info[max(floors, key=lambda f: info[f][3])]
        z, level = zs[-1] - pitch, max(floors) + 1
        while 2.4 <= pitch <= 4.8 and z - h / 2 > ground + 0.5:
            add(level, z, w, h, "extrapolated")
            z, level = z - pitch, level + 1
    return out


def projections(wall: Wall, windows: list[dict], ground: float) -> tuple[list[dict], list[dict]]:
    """Bays (relief stays high over several floors) and balconies (one slab per floor)."""
    from scipy.ndimage import binary_opening, label

    relief = _shrink(wall.relief)
    seen = np.isfinite(relief)
    relief = np.nan_to_num(relief, nan=-1.0)
    green = _green(_shrink(wall.rgb.astype(np.float32)))
    res = RES * STEP
    s0, z0, s1, z1 = wall.box
    mask = binary_opening((relief > 0.42) & ~green, np.ones((5, 9)))
    lab, n = label(mask)
    bays = []
    for i in range(1, n + 1):
        r, c = np.nonzero(lab == i)
        width, height = np.ptp(c) * res, np.ptp(r) * res
        if not (2.0 <= width <= 9 and height >= 6.5):
            continue
        c0, c1 = np.percentile(c, [6, 94]).astype(int)
        r0, r1 = r.min(), r.max()
        profile = np.median(relief[r0: r1 + 1, c0: c1 + 1], axis=1)
        fill = (relief[r0: r1 + 1, c0: c1 + 1] > 0.35).mean()
        body = profile[5: max(6, int(len(profile) * 0.7))]
        # Between balconies the wall falls back; a bay keeps its depth.
        if fill < 0.8 or np.percentile(body, 10) < 0.62 * np.percentile(body, 80):
            continue
        near = [q for q in windows if s0 + c0 * res < q["s"] < s0 + c1 * res
                and q["status"] == "measured"]
        if len(near) < 4:
            continue
        depth = float(np.clip(np.median(profile), 0.45, 1.5))
        bays.append({"s0": round(s0 + c0 * res, 2), "s1": round(s0 + (c1 + 1) * res, 2),
                     "z0": round(z1 - r1 * res, 2), "z1": round(z1 - r0 * res, 2),
                     "depth": round(depth, 2)})
    balconies = []
    for f in sorted({q["floor"] for q in windows}):
        row = [q for q in windows if q["floor"] == f and q["status"] != "extrapolated"]
        if not row:
            continue
        bottom = float(np.median([q["z"] - q["h"] / 2 for q in row]))
        r0, r1 = int((z1 - bottom + 0.1) / res), int((z1 - bottom + 1.7) / res)
        zone = np.where(green, 0, relief)[max(0, r0): r1]
        # Awnings, vans and tree trunks project too, but not above the ground floor.
        if zone.shape[0] < 6 or bottom < ground + 2.8:
            continue
        on = np.percentile(zone, 75, axis=0) > 0.5
        on = binary_opening(on, np.ones(9))
        lab, n = label(on)
        for i in range(1, n + 1):
            c = np.flatnonzero(lab == i)
            a, b = s0 + c[0] * res, s0 + (c[-1] + 1) * res
            if not 1.2 <= b - a <= 9 or any(y["s0"] - 0.6 < (a + b) / 2 < y["s1"] + 0.6
                                            and y["z0"] < bottom < y["z1"] for y in bays):
                continue
            behind = [q for q in row if a - 0.2 < q["s"] < b + 0.2]
            if not behind or seen[max(0, r0): r1, c].mean() < 0.75:
                continue
            # The soft mesh loses some of the depth of a thin slab.
            depth = float(np.clip(1.15 * np.percentile(zone[:, c], 85), 0.8, 1.6))
            balconies.append({"s0": round(a, 2), "s1": round(b, 2), "floor": f,
                              "z": round(bottom - 0.42, 2), "depth": round(depth, 2)})
    return bays, balconies


def cornices(wall: Wall, windows: list[dict], top: float) -> list[dict]:
    """Horizontal mouldings: dark lines (their shadow) that run through the facade."""
    from scipy.ndimage import gaussian_filter1d, median_filter

    rgb, relief = _shrink(wall.rgb.astype(np.float32)), _shrink(wall.relief)
    good = readable(relief)
    lum = np.where(good, rgb.mean(-1), np.nan)
    res = RES * STEP
    s0, _, _, z1 = wall.box
    with np.errstate(all="ignore"):
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            line = np.nanmedian(lum, axis=1)
    ok = good.mean(axis=1) > 0.4
    line = np.where(ok, line, np.nan)
    if not ok.any():
        return []
    line = np.interp(np.arange(len(line)), np.flatnonzero(ok), line[ok])
    dip = (median_filter(line, 21) - gaussian_filter1d(line, 0.8)) / (median_filter(line, 21) + 12)
    out = []
    for r in _peaks(np.where(ok, dip, 0), 9, 0.10):
        z = z1 - (r + 0.5) * res
        # A row of dark windows also darkens the median; mouldings lie between the floors.
        if any(abs(z - q["z"]) < q["h"] / 2 - 0.1 for q in windows) or z > top - 0.15:
            continue
        out.append({"z": round(z + 0.12, 2), "strength": round(float(dip[r]), 3)})
    return out


def flatness(wall: Wall, d: dict, ground: float) -> dict:
    """How well "a flat wall with these windows, bays and balconies" describes the photomesh.

    ``back`` and ``front``: share of the wall more than 0.4 m behind or before its plane without
    a detected part to explain it. ``panes``: window area over wall area. Colonnades, pilasters
    and loggias stand out in the first two, walls whose windows were mostly missed in the third.
    """
    relief = _shrink(wall.relief)
    s0, _, s1, z1 = wall.box
    z = (z1 - (np.arange(relief.shape[0]) + 0.5) * RES * STEP)[:, None]
    s = (s0 + (np.arange(relief.shape[1]) + 0.5) * RES * STEP)[None]
    use = np.isfinite(relief) & (z < d["top"]) & (z > ground + 3)
    parts = [(b, b["z0"] - 0.5, b["z1"] + 0.5) for b in d["bays"]]
    parts += [(b, b["z"] - 0.6, b["z"] + 2.8) for b in d["balconies"]]
    for b, low, high in parts:
        use &= ~((z > low) & (z < high) & (s > b["s0"] - 0.5) & (s < b["s1"] + 0.5))
    rest = relief[use] if use.sum() >= 50 else np.zeros(1)
    area = (s1 - s0) * max(d["top"] - ground, 1.0)
    return {"back": round(float((rest < -0.4).mean()), 3),
            "front": round(float((rest > 0.4).mean()), 3),
            "panes": round(sum(q["w"] * q["h"] for q in d["windows"]) / area, 3)}


def analyse(wall: Wall, ground: float) -> dict:
    """Everything that is known about a scanned wall, ready for the manifest."""
    found = join_tall(refine(wall, detect_windows(wall)), wall)
    top = wall_top(wall)
    found = [q for q in found if q["z"] + q["h"] / 2 < top + 0.1]
    windows = complete_grid(wall, found, ground)
    windows = [q for q in windows if q["z"] + q["h"] / 2 < top - 0.05]
    bays, balconies = projections(wall, windows, ground)
    relief = _shrink(wall.relief)
    wall.detected = {
        "building": wall.building, "surface": wall.index,
        "offset_from_lod2": round(wall.offset, 2), "top": round(top, 2),
        "readable": round(float(readable(relief).mean()), 3), "windows": windows,
        "bays": bays, "balconies": balconies, "cornices": cornices(wall, windows, top),
    }
    wall.detected["fit"] = {**flatness(wall, wall.detected, ground),
                            "tangled": round(tangled([q for q in windows
                                                      if q["status"] == "measured"]), 3)}
    return wall.detected


def trustworthy(d: dict) -> bool:
    """Rebuild a facade only when most of its windows were really seen and the wall is flat.

    The limits come from Prenzlauer Berg (flat fronts) against the monuments in Mitte: a
    portico rebuilt as a flat wall is worse than any soft photomesh.
    """
    fit = d.get("fit")
    if fit and (fit["back"] > 0.15 or fit["back"] + fit["front"] > 0.42 or fit["panes"] < 0.06
                or fit.get("tangled", 0) > 0.2):
        return False
    measured = sum(q["status"] == "measured" for q in d["windows"])
    return measured >= 5 and measured >= 0.4 * len(d["windows"]) and d["readable"] >= 0.3


# ---------------------------------------------------------------- texture


def _mean(rgb: np.ndarray, sel: np.ndarray, fallback) -> tuple[int, int, int]:
    return tuple(int(x) for x in (np.median(rgb[sel], axis=0) if sel.sum() > 20 else fallback))


def facade_texture(wall: Wall) -> tuple[np.ndarray, dict]:
    """Real plaster without windows and without smears, plus measured frame and glass colours.

    Hidden parts take the colour of the same height elsewhere on the facade, so cornices,
    painted bands and a differently coloured ground floor run on.
    """
    from scipy.ndimage import binary_dilation, gaussian_filter, gaussian_filter1d

    rgb = wall.rgb.astype(np.float32)
    h, w, _ = rgb.shape
    s0, _, _, z1 = wall.box
    good = readable(_shrink(wall.relief), slope=0.6)
    good = np.kron(good, np.ones((STEP, STEP), bool))
    good = np.pad(good, ((0, h - good.shape[0]), (0, w - good.shape[1])), mode="edge")
    relief = np.nan_to_num(wall.relief, nan=9.0)
    good &= (relief < 0.42) & ~binary_dilation(_green(rgb), iterations=2)
    holes = np.zeros((h, w), bool)
    panes = np.zeros((h, w), bool)
    for q in wall.detected["windows"]:
        c0, c1 = (q["s"] - q["w"] / 2 - s0) / RES, (q["s"] + q["w"] / 2 - s0) / RES
        r0, r1 = (z1 - q["z"] - q["h"] / 2) / RES, (z1 - q["z"] + q["h"] / 2) / RES
        # Generous margin: the photo shows the window slightly larger than the opening.
        a = slice(max(0, int(r0) - 5), max(0, int(r1) + 6))
        holes[a, max(0, int(c0) - 5): max(0, int(c1) + 6)] = True
        if q["status"] == "measured":
            panes[max(0, int(r0)): max(0, int(r1)), max(0, int(c0)): max(0, int(c1))] = True
    keep = good & ~holes
    base = _mean(rgb, keep, (190, 185, 175))
    rows = np.full((h, 3), np.nan)
    n = keep.sum(axis=1)
    for r in np.flatnonzero(n > max(12, 0.06 * w)):
        rows[r] = np.median(rgb[r, keep[r]], axis=0)
    known = np.isfinite(rows[:, 0])
    if known.any():
        idx = np.arange(h)
        rows = np.stack([np.interp(idx, idx[known], rows[known, c]) for c in range(3)], -1)
    else:
        rows[:] = base
    rows = gaussian_filter1d(rows, 0.7, axis=0)
    # Local tint: how the plaster near by deviates from the row colour (stains, sun and shade).
    weight = gaussian_filter(keep.astype(np.float32), 14) + 1e-3
    ratio = np.stack([gaussian_filter(np.where(keep, rgb[..., c] / (rows[:, None, c] + 1), 0), 14)
                      for c in range(3)], -1) / weight[..., None]
    trust = np.clip(weight[..., None] * 4, 0, 1)
    ratio = np.clip(ratio * trust + (1 - trust), 0.75, 1.25)
    fill = rows[:, None] * ratio
    alpha = gaussian_filter(keep.astype(np.float32), 1.2)[..., None]
    alpha = np.where(keep[..., None], alpha, 0)
    tex = rgb * alpha + fill * (1 - alpha)
    lum = rgb.mean(-1)
    colours = {"plaster": base}
    if panes.sum() > 200:
        lo, hi = np.percentile(lum[panes], [22, 75])
        colours["glass"] = _mean(rgb, panes & (lum <= lo), (45, 55, 62))
        colours["frame"] = _mean(rgb, panes & (lum >= hi), (225, 220, 210))
    else:
        colours |= {"glass": (45, 55, 62), "frame": (225, 220, 210)}
    return np.clip(tex, 0, 255).astype(np.uint8), colours


# ---------------------------------------------------------------- geometry


def clip_below(ring: np.ndarray, z: float) -> np.ndarray:
    """Part of a ring in (s, z) below a height (Sutherland-Hodgman)."""
    out = []
    for a, b in zip(ring, np.roll(ring, -1, axis=0), strict=True):
        ia, ib = a[1] <= z, b[1] <= z
        if ia:
            out.append(a)
        if ia != ib:
            t = (z - a[1]) / (b[1] - a[1])
            out.append(a + t * (b - a))
    return np.array(out).reshape(-1, 2)


class Atlas:
    """All facades of a block in one picture, so the whole block is one draw call."""

    def __init__(self, sizes: list[tuple[int, int]], width: int = 2048, pad: int = 4):
        self.pad = pad
        order = sorted(range(len(sizes)), key=lambda i: -sizes[i][0])
        self.width = max(width, max((w for _, w in sizes), default=0) + 2 * pad)
        self.at = [(0, 0)] * len(sizes)
        x = y = shelf = 0
        for i in order:
            h, w = sizes[i][0] + 2 * pad, sizes[i][1] + 2 * pad
            if x + w > self.width:
                x, y, shelf = 0, y + shelf, 0
            self.at[i] = (y + pad, x + pad)
            x, shelf = x + w, max(shelf, h)
        self.swatch_row = y + shelf
        rows = 1 + 4 * len(sizes) * 8 // self.width
        self.height = self.swatch_row + 8 * rows
        self.image = np.zeros((self.height, self.width, 3), np.uint8)
        self.count = 0

    def put(self, i: int, tex: np.ndarray) -> None:
        r, c = self.at[i]
        p = self.pad
        h, w = tex.shape[:2]
        self.image[r - p: r + h + p, c - p: c + w + p] = np.pad(tex, ((p, p), (p, p), (0, 0)),
                                                                mode="edge")

    def swatch(self, colour) -> tuple[float, float]:
        """UV of a flat colour patch."""
        r = self.swatch_row + 8 * (self.count * 8 // self.width)
        c = self.count * 8 % self.width
        self.count += 1
        self.image[r: r + 8, c: c + 8] = colour
        return (c + 4) / self.width, 1 - (r + 4) / self.height


class Batch:
    """Triangles with atlas UVs; ``kind`` tells the viewer's shader what a surface is."""

    KINDS = ("wall", "glass", "reveal")

    def __init__(self):
        self.kind: list[np.ndarray] = []
        self.v: list[np.ndarray] = []
        self.uv: list[np.ndarray] = []
        self.f: list[np.ndarray] = []
        self.off = 0

    def add(self, v, f, uv, kind: str = "wall") -> None:
        self.kind.append(np.full(len(f), self.KINDS.index(kind)))
        self.v.append(v)
        self.f.append(np.asarray(f) + self.off)
        self.uv.append(np.broadcast_to(uv, (len(v), 2)))
        self.off += len(v)

    def quad(self, p, uv, kind: str = "wall") -> None:
        self.add(np.asarray(p), [[0, 1, 2], [0, 2, 3]], uv, kind)

    def arrays(self):
        return np.vstack(self.v), np.vstack(self.f), np.vstack(self.uv)


TEXTURE_REDUCE = 2  # stored facade texture against the scan resolution
REVEAL = 0.20  # assumed: typical depth from plaster to sash, not measurable in the photomesh


def build_facade(batch: Batch, wall: Wall, atlas: Atlas, slot: int, ground: float,
                 lift: float = 0.0) -> dict:
    """Real openings in the measured wall; frame, reveal and railing profiles are modelled."""
    from berlin_lab_pipeline.convert_citygml import triangulate

    d = wall.detected
    rng = np.random.default_rng(slot)
    s0, _, s1, z1 = wall.box
    r0, c0 = atlas.at[slot]
    tex, colours = facade_texture(wall)
    atlas.put(slot, tex)
    flat = {k: atlas.swatch(v) for k, v in {
        "frame": colours["frame"], "glass": colours["glass"],
        "stone": tuple(int(x * 0.97) for x in colours["plaster"]), "iron": (52, 55, 56)}.items()}
    top = min(d["top"], z1)

    def uv(sz):
        sz = np.asarray(sz)
        return np.column_stack([(c0 + (sz[:, 0] - s0) / RES) / atlas.width,
                                1 - (r0 + (z1 - sz[:, 1]) / RES) / atlas.height])

    def panel(rings, depth):
        rings = [np.asarray(r) for r in rings if len(r) >= 3]
        if not rings:
            return
        world = [wall.world(r[:, 0], r[:, 1], depth) for r in rings]
        v, f = triangulate(world)
        if len(f):
            batch.add(v, f, uv(np.vstack(rings)))

    def rect(a, b, c, e):
        return np.array([[a, b], [c, b], [c, e], [a, e]])

    def box(a, b, c, e, d0, d1, mat):
        """Front, top, bottom and side faces of a bar on the wall; ``mat`` None = facade photo."""
        f, k = wall.world(*rect(a, b, c, e).T, d1), wall.world(*rect(a, b, c, e).T, d0)
        t = uv(rect(a, b, c, e)) if mat is None else flat[mat]
        batch.quad(f, t)
        for i in range(4):
            j = (i + 1) % 4
            batch.quad([k[i], k[j], f[j], f[i]],
                       t if mat is not None else np.array([t[i], t[j], t[j], t[i]]))

    bays = d["bays"]
    openings: list[tuple] = []
    for q in d["windows"]:
        a, c = q["s"] - q["w"] / 2, q["s"] + q["w"] / 2
        b, e = q["z"] - q["h"] / 2, q["z"] + q["h"] / 2
        bay = next((y for y in bays if y["s0"] < q["s"] < y["s1"] and y["z0"] < q["z"] < y["z1"]),
                   None)
        slab = next((y for y in d["balconies"] if y["floor"] == q["floor"]
                     and y["s0"] - 0.1 < q["s"] < y["s1"] + 0.1), None)
        if slab and bay is None:
            b = slab["z"] + 0.05  # a balcony needs a door
        limit = (bay["s0"] + 0.12, bay["s1"] - 0.12) if bay else (s0 + 0.12, s1 - 0.12)
        a, c = max(a, limit[0]), min(c, limit[1])
        if c - a < 0.45 or e > top - 0.05 or b < ground + 0.25:
            continue
        if any(a < o[2] + 0.12 and c > o[0] - 0.12 and b < o[3] + 0.15 and e > o[1] - 0.15
               for o in openings):
            continue
        openings.append((a, b, c, e, bay["depth"] if bay else 0.0, bay))

    outer = clip_below(wall.rings[0], top)
    panel([outer, *[rect(*o[:4])[::-1] for o in openings if o[5] is None]], lift)
    for y in bays:
        zt = min(y["z1"], top)
        zb = max(y["z0"], ground)
        ring = rect(y["s0"], zb, y["s1"], zt)
        panel([ring, *[rect(*o[:4])[::-1] for o in openings if o[5] is y
                       and o[1] > zb + 0.05 and o[3] < zt - 0.05]], y["depth"])
        f, k = wall.world(*ring.T, y["depth"]), wall.world(*ring.T, 0)
        t = uv(ring)
        for i in range(4):
            j = (i + 1) % 4
            batch.quad([k[i], k[j], f[j], f[i]], np.array([t[i], t[j], t[j], t[i]]))
    # Returns at both ends: neighbours stand a little further back or forward.
    zl = float(outer[:, 1].min())
    for s in (s0, s1):
        p = wall.world([s] * 4, [zl, top, top, zl], [lift, lift, lift - 0.7, lift - 0.7])
        batch.quad(p, uv([[min(max(s, s0 + 0.1), s1 - 0.1), z] for z in (zl, top, top, zl)]))
    for a, b, c, e, depth, _ in openings:
        ring = rect(a, b, c, e)
        front, back = wall.world(*ring.T, depth), wall.world(*ring.T, depth - REVEAL)
        t = uv(ring)
        for i in range(4):
            j = (i + 1) % 4
            batch.quad([front[j], front[i], back[i], back[j]], np.array([t[j], t[i], t[i], t[j]]),
                       "reveal")
        # Old sashes never hang quite true: a tilt of up to half a degree gives every window
        # its own reflection.
        tilt = rng.uniform(-0.008, 0.008, 2)
        lean = tilt[0] * (ring[:, 0] - (a + c) / 2) + tilt[1] * (ring[:, 1] - (b + e) / 2)
        batch.quad(back + wall.n * lean[:, None], flat["glass"], "glass")
        g, z = 0.075, depth - REVEAL
        bars = [(a, b, a + g, e), (c - g, b, c, e), (a + g, b, c - g, b + g),
                (a + g, e - g, c - g, e)]
        # Double casement; wide windows get one sash per metre.
        sashes = max(1 + (c - a > 0.85), round((c - a) / 1.0))
        for x in np.linspace(a, c, sashes + 1)[1:-1]:
            bars.append((x - 0.05, b + g, x + 0.05, e - g))
        if e - b > 1.55:  # top light
            zz = e - 0.3 * min(e - b, 2.4)
            bars += [(a + g, zz - 0.035, c - g, zz + 0.035)]
        for bar in bars:
            batch.quad(wall.world(*rect(*bar).T, z + 0.05), flat["frame"])
        box(a - 0.08, b - 0.08, c + 0.08, b, depth, depth + 0.12, None)
    for y in d["cornices"]:
        z = min(y["z"], top - 0.02)
        size = 0.10 + 0.12 * min(1.0, y["strength"] / 0.3)
        if z - 0.16 > ground and all(not (z - 0.2 < o[3] and z > o[1]) for o in openings):
            box(s0, z - 0.16, s1, z, lift, lift + size, None)
    for y in d["balconies"]:
        a, c, z, depth = y["s0"], y["s1"], y["z"], y["depth"]
        box(a, z - 0.16, c, z, 0, depth, "stone")
        rail = z + 0.95
        box(a, rail - 0.05, c, rail, depth - 0.05, depth, "iron")
        for s in np.arange(a, c + 1e-6, max(0.12, (c - a) / round((c - a) / 0.13))):
            batch.quad(wall.world(*rect(s - 0.014, z, s + 0.014, rail - 0.05).T, depth - 0.025),
                       flat["iron"])
        for s in (a, c - 0.04):
            box(s, rail - 0.05, s + 0.04, rail, 0, depth, "iron")
            for q in np.arange(0.13, depth - 0.05, 0.13):
                batch.quad(wall.world([s + 0.02] * 4, [z, z, rail - 0.05, rail - 0.05],
                                      [q, q + 0.028, q + 0.028, q]), flat["iron"])
    return {"openings": len(openings), "colours": colours}


def covered(wall: Wall, centroids: np.ndarray, normals: np.ndarray, ground: float) -> np.ndarray:
    """Photomesh triangles that the rebuilt facade replaces."""
    d = centroids - wall.origin
    s, t, z = d @ wall.u, d @ wall.n, centroids[:, 2]
    s0, _, s1, _ = wall.box
    hit = (s > s0) & (s < s1) & (z < wall.detected["top"]) & (z > ground - 0.5)
    hit &= (t > -0.75) & (t < 0.55)
    for y in (*wall.detected["bays"], *wall.detected["balconies"]):
        lo = y.get("z0", y["z"] - 1.8 if "z" in y else 0)
        hi = y.get("z1", y["z"] + 1.3 if "z" in y else 0)
        hit |= (s > y["s0"] - 0.6) & (s < y["s1"] + 0.6) & (z > lo) & (z < hi) \
            & (t > -0.75) & (t < y["depth"] + 0.7)
    # The pavement stays, also where it swells up towards the wall.
    return hit & ~((z < ground + 0.6) & (np.abs(normals[:, 2]) > 0.6))


# ---------------------------------------------------------------- whole tiles


def split(tri: np.ndarray, uv: np.ndarray, value: np.ndarray):
    """Cut triangles where a per-corner ``value`` changes sign; UVs are interpolated."""
    side = value > 0
    cut = side.any(axis=1) & ~side.all(axis=1)
    if not cut.any():
        return tri, uv, value
    t, q, d, k = tri[cut], uv[cut], value[cut], side[cut]
    # Rotate so that corner 0 is alone on its side.
    lone = np.where(k.sum(axis=1) == 1, k.argmax(axis=1), (~k).argmax(axis=1))
    order = (lone[:, None] + np.arange(3)) % 3
    row = np.arange(len(t))[:, None]
    t, q, d = t[row, order], q[row, order], d[row, order]
    f1 = (d[:, 0] / (d[:, 0] - d[:, 1]))[:, None]
    f2 = (d[:, 0] / (d[:, 0] - d[:, 2]))[:, None]
    a, b = t[:, 0] + f1 * (t[:, 1] - t[:, 0]), t[:, 0] + f2 * (t[:, 2] - t[:, 0])
    ua, ub = q[:, 0] + f1 * (q[:, 1] - q[:, 0]), q[:, 0] + f2 * (q[:, 2] - q[:, 0])
    zero = np.zeros(len(t))
    tris = [np.stack(x, 1) for x in ((t[:, 0], a, b), (a, t[:, 1], t[:, 2]), (a, t[:, 2], b))]
    uvs = [np.stack(x, 1) for x in ((q[:, 0], ua, ub), (ua, q[:, 1], q[:, 2]), (ua, q[:, 2], ub))]
    vals = [np.stack(x, 1) for x in ((d[:, 0], zero, zero), (zero, d[:, 1], d[:, 2]),
                                     (zero, d[:, 2], zero))]
    return (np.concatenate([tri[~cut], *tris]), np.concatenate([uv[~cut], *uvs]),
            np.concatenate([value[~cut], *vals]))


def carve(tri: np.ndarray, uv: np.ndarray, walls: list[tuple[Wall, float]]):
    """Remove the soft walls from a triangle soup, cut exactly at the wall edges."""
    removed = 0
    for wall, ground in walls:
        s0, _, s1, _ = wall.box
        lo = np.minimum(tri.min(axis=1), 1e12)
        hi = tri.max(axis=1)
        reach = 2.8
        corner = np.array([wall.world(s, 0, d) for s in (s0, s1) for d in (-1.0, reach)])
        near = np.flatnonzero(
            (hi[:, 0] > corner[:, 0].min()) & (lo[:, 0] < corner[:, 0].max())
            & (hi[:, 1] > corner[:, 1].min()) & (lo[:, 1] < corner[:, 1].max())
            & (lo[:, 2] < wall.detected["top"]) & (hi[:, 2] > ground - 0.5))
        if not len(near):
            continue
        t, q = tri[near], uv[near]
        for plane in ("left", "right", "top"):
            if plane == "top":
                value = t[..., 2] - wall.detected["top"]
            else:
                value = (t - wall.origin) @ wall.u - (s0 if plane == "left" else s1)
            t, q, _ = split(t, q, value)
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        gone = covered(wall, t.mean(axis=1), n, ground)
        if not gone.any():
            continue  # leave the triangles unsplit
        removed += int(gone.sum())
        rest = np.ones(len(tri), bool)
        rest[near] = False
        tri = np.concatenate([tri[rest], t[~gone]])
        uv = np.concatenate([uv[rest], q[~gone]])
    return tri, uv, removed


def drop_loose(parts, walls: list[tuple[Wall, float]], reach: float = 4.0,
               max_area: float = 30.0):
    """Drop shreds of crowns and old wall that hang in the air in front of a rebuilt facade."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    if not parts or not walls:
        return parts, 0
    tri = np.concatenate([p[1] for p in parts])
    _, idx = np.unique(np.round(tri.reshape(-1, 3), 2), axis=0, return_inverse=True)
    idx = idx.reshape(-1, 3)
    n = int(idx.max()) + 1
    pairs = np.concatenate([idx[:, :2], idx[:, 1:]])
    _, label = connected_components(
        coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n)))
    label = label[idx[:, 0]]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2
    small = np.bincount(label, area) < max_area
    centre = tri.mean(axis=1)
    front = np.zeros(len(tri), bool)
    for w, ground in walls:
        d = centre - w.origin
        s, t = d @ w.u, d @ w.n
        front |= ((s > w.box[0] - 1) & (s < w.box[2] + 1) & (t > -1.5) & (t < reach)
                  & (centre[:, 2] > ground + 0.8) & (centre[:, 2] < w.detected["top"] + 0.5))
    # A component goes as a whole, and only if most of it hangs in front of the wall.
    share = np.bincount(label, area * front) / np.maximum(np.bincount(label, area), 1e-9)
    gone = (small & (share > 0.6))[label]
    out, at = [], 0
    for name, t, uv, tex in parts:
        keep = ~gone[at:at + len(t)]
        at += len(t)
        out.append((name, t[keep], uv[keep], tex))
    return out, int(gone.sum())


_job: dict = {}  # shared with forked workers, so the tile is not copied to them


def _scan_and_analyse(i: int):
    wall, ground = _job["walls"][i]
    scan(wall, _job["tile"], _job["ray"])
    if not _job["analyse"]:
        return wall, ground, True
    if np.isfinite(wall.relief).mean() < 0.25:
        return None  # party wall or fully hidden
    settle(wall)
    analyse(wall, ground)
    return wall, ground, trustworthy(wall.detected)


def scan_walls(tile: Tile, walls: list[tuple[Wall, float]], measure: bool = True) -> list:
    """Scan walls on all cores, in the given order; with ``measure`` also read the windows."""
    import multiprocessing as mp
    import os

    _job.update(tile=tile, ray=intersector(tile), walls=walls, analyse=measure)
    try:
        workers = min(os.cpu_count() or 1, 8, len(walls))
        if workers < 2 or "fork" not in mp.get_all_start_methods():
            return [_scan_and_analyse(i) for i in range(len(walls))]
        with mp.get_context("fork").Pool(workers) as pool:
            return pool.map(_scan_and_analyse, range(len(walls)), chunksize=4)
    finally:
        _job.clear()


def find_facades(tile: Tile, buildings: list[Building], inside) -> list[tuple[Wall, float, bool]]:
    """Scan and analyse every wall whose middle lies ``inside`` the area."""
    walls = [(w, float(b.points()[:, 2].min())) for b in buildings for w in walls_of(b)
             if inside(w.world(np.mean(w.box[::2]), 0))]
    return [r for r in scan_walls(tile, walls) if r is not None]


def summary(walls, stats) -> dict:
    kept = [w for w, _, ok in walls if ok]
    return {
        "walls_scanned": len(walls), "walls_rebuilt": len(kept),
        "windows": {k: sum(q["status"] == k for w in kept for q in w.detected["windows"])
                    for k in ("measured", "hidden", "extrapolated")},
        "openings_built": sum(q["openings"] for q in stats),
        "bays": sum(len(w.detected["bays"]) for w in kept),
        "balconies": sum(len(w.detected["balconies"]) for w in kept),
        "modelled_not_measured": "reveal depth, sash bars, railing bars, moulding depth",
    }


def tile_textures(obj: Path, tile: Tile) -> list[str]:
    """Texture file of every material, in the order of ``tile.textures``."""
    from berlin_lab_pipeline.fetch_tum import textures_from_mtl

    text = obj.with_suffix(".mtl").read_text()
    by_name, name = {}, None
    for line in text.splitlines():
        key, _, value = line.strip().partition(" ")
        if key == "newmtl":
            name = value.strip()
        elif key == "map_Kd":
            by_name[name] = value.strip()
    if all(n in by_name for n in tile.texture_names):
        return [by_name[n] for n in tile.texture_names]
    files = textures_from_mtl(text)
    if len(files) != len(tile.texture_names):
        raise ValueError(f"{obj.name}: cannot match materials to texture files")
    return files


def write_obj(path: Path, parts: list[tuple[str, np.ndarray, np.ndarray, str]]) -> None:
    """Triangle soup per material: (name, triangles, uv, texture file)."""
    lines = []
    with path.open("w") as f:
        f.write(f"mtllib {path.stem}.mtl\n")
        base = 1
        for name, tri, uv, tex in parts:
            v, q = tri.reshape(-1, 3), uv.reshape(-1, 2)
            f.write(f"usemtl {name}\n")
            np.savetxt(f, v, fmt="v %.3f %.3f %.3f")
            np.savetxt(f, q, fmt="vt %.7f %.7f")
            i = np.repeat(np.arange(base, base + len(v)).reshape(-1, 3), 2, axis=1)
            np.savetxt(f, i, fmt="f %d/%d %d/%d %d/%d")
            base += len(v)
            lines.append(f"newmtl {name}\nKd 1 1 1\nmap_Kd {tex}\n")
    path.with_suffix(".mtl").write_text("\n".join(lines))


def rebuild_tile(obj: Path, gml: list[Path], out: Path, delit: Path | None = None) -> dict:
    """Photomesh tile with its readable walls replaced by measured facades."""
    from PIL import Image

    from berlin_lab_pipeline.convert_citygml import in_bbox, parse_citygml

    t0 = time.time()
    probe = np.loadtxt((x[2:] for x in obj.open() if x.startswith("v ")), max_rows=300,
                       usecols=(0, 1, 2))
    centre = np.array([*np.round(probe[:, :2].mean(axis=0)), 0.0])
    tile = load_mesh(obj, centre)
    # The tile's own extent, without the few triangles that hang over the edge.
    lo, hi = (np.percentile(tile.vertices[:, :2], q, axis=0) + centre[:2] for q in (0.5, 99.5))
    buildings = [b for g in gml for b in parse_citygml(g) if in_bbox(b, (*lo, *hi), 40)]
    walls = find_facades(tile, buildings,
                         lambda p: lo[0] < p[0] < hi[0] and lo[1] < p[1] < hi[1])
    chosen = [(w, g) for w, g, ok in walls if ok]
    if delit:
        del tile
        tile = load_mesh(delit, centre)
        chosen = [r[:2] for r in scan_walls(tile, chosen, measure=False)]
    source = delit or obj
    atlas = Atlas([w.rgb.shape[:2] for w, _ in chosen], width=4096)
    batch = Batch()
    stats = [build_facade(batch, w, atlas, i, g) for i, (w, g) in enumerate(chosen)]

    out.mkdir(parents=True, exist_ok=True)
    corner = tile.vertices + centre
    parts, removed = [], 0
    for i, tex in enumerate(tile_textures(source, tile)):
        f = tile.faces[tile.material == i]
        tri, uv, n = carve(corner[f], tile.uv[f], chosen)
        removed += n
        shutil.copyfile(source.parent / tex, out / Path(tex).name)
        parts.append((f"photo{i}", tri, uv, Path(tex).name))
    parts, loose = drop_loose(parts, chosen)
    faces = 0
    if chosen:
        v, f, uv = batch.arrays()
        faces = len(f)
        # Walls are scanned at 5 cm to place the windows; the photo itself holds about 10 cm.
        picture = Image.fromarray(atlas.image).reduce(TEXTURE_REDUCE)
        picture.save(out / "facades.jpg", quality=94, subsampling=0)
        kind = np.concatenate(batch.kind)
        for i, name in enumerate(Batch.KINDS):
            sel = f[kind == i]
            parts.append((f"facades-{name}", v[sel], uv[sel], "facades.jpg"))
    write_obj(out / obj.name, parts)
    (out / "facades.json").write_text(
        json.dumps([{**w.detected, "rebuilt": ok} for w, _, ok in walls], indent=1))
    report = {
        "schema": "berlin-lab/build-manifest@1", "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"), "step": "facades (B-079)",
        "input": [{"file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                  for p in (obj, *gml)],
        "colours_from": source.parent.parent.name + "/" + source.name,
        "buildings": len(buildings), **summary(walls, stats),
        "photomesh_triangles": int(sum(len(p[1]) for p in parts[: len(tile.texture_names)])),
        "photomesh_triangles_removed": removed,
        "loose_remnants_removed": loose, "facade_triangles": faces,
        "atlas_px": [atlas.width // TEXTURE_REDUCE, atlas.height // TEXTURE_REDUCE],
        "seconds": round(time.time() - t0, 1),
    }
    (out / "facades-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("obj", type=Path, help="untouched photomesh tile, windows are read here")
    p.add_argument("--delit", type=Path, help="same tile from bl-delight-geo, for the colours")
    p.add_argument("--gml", type=Path, nargs="+", required=True, help="LoD2 CityGML files")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    print(json.dumps(rebuild_tile(a.obj, a.gml, a.out, a.delit), indent=2))


if __name__ == "__main__":
    main()
