"""Texture detail levels for one photomesh tile (B-054, D-030).

The phone variant of the TUM tile shows the 8192 px photo atlas at 2048 px, so
close up the facades look soft. This step splits the mesh into a quadtree and
gives every cell its own small texture atlas, cut out of the full-resolution
photos. Far away the viewer shows one coarse tile; zooming in, CesiumJS loads
the finer cells, and only those that are on screen.

How a cell gets its atlas: the source atlas consists of thousands of small UV
islands without spatial order. A cell only needs the islands of its own
triangles, so their pixel rectangles (plus a margin against bleeding) are copied
1:1 from the source image, packed into a new atlas and the UVs are moved along.
No resampling at the finest level, so the leaves are as sharp as the source.

Level k has 2^k x 2^k cells; its texture scale is 2^(k - levels + 1) of the
source (1.0 at the leaves). The geometry stays the same at every level, only the
textures change; the geometric error of a level is its texel size times the
viewer's screen-space error (16), so a tile refines once a texel covers more than
about one screen pixel.

Usage:
  bl-texture-lod tile.obj --out ~/berlin-lab-data/tiles/tum-3912_58200/lod --meshopt
  bl-texture-lod tile.obj --out out/ --levels 4 --leaf-scale 1.0 --name tileset-delit
"""

from __future__ import annotations

import argparse
import io
import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.convert_obj import (
    _pillow_version,
    _sha256,
    enu_box,
    georeference_geoms,
    meshopt_compress,
    tile_transform,
)
from berlin_lab_pipeline.georef import build_chain

SSE = 16  # maximumScreenSpaceError in the viewer


def georeference_at(geoms, chain, centre, R, offset) -> None:
    """Like ``georeference_geoms``, but in the frame of an already converted tile."""
    for g in geoms:
        v = np.asarray(g.vertices, dtype=np.float64) + np.asarray(offset)
        enu = (np.column_stack(chain.to_ecef.transform(*v.T)) - centre) @ R
        g.vertices = np.column_stack([enu[:, 0], enu[:, 2], -enu[:, 1]])


# COLOR_0 alpha per surface kind of bl-facades and bl-water (SUN_SHADER_GLSL reads it).
SURFACE_ALPHA = {"facades-glass": 0, "water": 64, "facades-reveal": 128}


def uv_islands(uv: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Island label per face: faces sharing a UV coordinate belong together.

    The OBJ loader gives every face its own vertices, so connectivity has to come
    from identical texture coordinates, not from vertex indices.
    """
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components

    q = np.round(np.asarray(uv, dtype=np.float64) * 2**20).astype(np.int64)
    _, inv = np.unique(q[:, 0] * 2**22 + q[:, 1], return_inverse=True)
    keyed = inv.ravel()[faces]
    rows = np.repeat(np.arange(len(faces)), 3)
    a = sp.csr_matrix((np.ones(len(rows), dtype=np.int8), (rows, keyed.ravel())),
                      shape=(len(faces), int(inv.max()) + 1))
    _, labels = connected_components(a @ a.T, directed=False)
    return labels


def shelf_pack(sizes: list[tuple[int, int]], align: int = 4) -> tuple[int, int, list]:
    """Pack rectangles (w, h) into a power-of-two-wide atlas; returns (W, H, offsets)."""
    if not sizes:
        return align, align, []
    area = sum(w * h for w, h in sizes)
    widest = max(w for w, _ in sizes)
    width = 1
    while width < max(widest, np.sqrt(area * 1.1)):
        width *= 2
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][1])
    while True:
        offsets: list = [None] * len(sizes)
        x = y = row_h = 0
        for i in order:
            w, h = sizes[i]
            if x + w > width:
                x, y, row_h = 0, y + row_h, 0
            offsets[i] = (x, y)
            x += w
            row_h = max(row_h, h)
        height = y + row_h
        if height <= 2 * width:
            break
        width *= 2
    height = -(-height // align) * align
    return width, height, offsets


def texel_size(geoms, images) -> float:
    """Area-weighted texel size in metres at full source resolution."""
    a3 = apx = 0.0
    for g, img in zip(geoms, images, strict=True):
        v = np.asarray(g.vertices)[g.faces]
        a3 += float(np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1).sum())
        t = np.asarray(g.visual.uv)[g.faces] * [img.shape[1], img.shape[0]]
        e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        apx += float(np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum())
    return float(np.sqrt(a3 / apx))


def build_cell(parts, images_k, pad: int):
    """One cell: (vertices, uv, atlas) from per-geometry face subsets.

    ``parts`` holds (geometry index, vertices[F,3,3], uv[F,3,2], island labels[F]).
    """
    rects, keys, rect_owner = [], [], []
    for gi, _v, uv, lab in parts:
        h, w = images_k[gi].shape[:2]
        px = np.stack([uv[..., 0] * w, (1 - uv[..., 1]) * h], axis=-1)  # F,3,2 (x, row)
        order = np.argsort(lab, kind="stable")
        lab_s = lab[order]
        starts = np.flatnonzero(np.r_[True, lab_s[1:] != lab_s[:-1]])
        lo = np.minimum.reduceat(px[order].min(axis=1), starts)
        hi = np.maximum.reduceat(px[order].max(axis=1), starts)
        x0 = np.clip(np.floor(lo[:, 0]).astype(int) - pad, 0, w - 1)
        y0 = np.clip(np.floor(lo[:, 1]).astype(int) - pad, 0, h - 1)
        x1 = np.clip(np.ceil(hi[:, 0]).astype(int) + pad, x0 + 1, w)
        y1 = np.clip(np.ceil(hi[:, 1]).astype(int) + pad, y0 + 1, h)
        rect_of_face = np.empty(len(lab), dtype=int)
        rect_of_face[order] = np.repeat(np.arange(len(starts)) + len(rects),
                                        np.diff(np.r_[starts, len(lab)]))
        rects.extend(zip(x0, y0, x1, y1, strict=True))
        rect_owner.extend([gi] * len(starts))
        keys.append((gi, px, rect_of_face))
    width, height, offsets = shelf_pack([(x1 - x0, y1 - y0) for x0, y0, x1, y1 in rects])
    atlas = np.zeros((height, width, 3), dtype=np.uint8)
    for (x0, y0, x1, y1), (dx, dy), gi in zip(rects, offsets, rect_owner, strict=True):
        atlas[dy:dy + y1 - y0, dx:dx + x1 - x0] = images_k[gi][y0:y1, x0:x1]
    verts, uvs = [], []
    rects_a, offsets_a = np.asarray(rects), np.asarray(offsets)
    for (_gi, px, rect_of_face), (_, v, _, _) in zip(keys, parts, strict=True):
        r = rects_a[rect_of_face]  # F,4
        o = offsets_a[rect_of_face]  # F,2
        nx = px[..., 0] - r[:, None, 0] + o[:, None, 0]
        ny = px[..., 1] - r[:, None, 1] + o[:, None, 1]
        uvs.append(np.stack([nx / width, 1 - ny / height], axis=-1).reshape(-1, 2))
        verts.append(v.reshape(-1, 3))
    return np.vstack(verts), np.vstack(uvs), atlas


def weld(verts, uvs, surface=None):
    """Share corners with the same place (0.1 mm), texture point and surface mark.

    The atlas step gives every triangle its own three corners; most of them are equal to a
    neighbour's. Shared corners halve the compressed geometry without moving anything."""
    key = np.column_stack([np.round(np.asarray(verts) * 1e4), np.round(np.asarray(uvs) * 2**20),
                           np.zeros(len(verts)) if surface is None else surface]).astype(np.int64)
    key = np.ascontiguousarray(key)
    rows = key.view(np.dtype((np.void, key.dtype.itemsize * key.shape[1]))).ravel()
    _, first, inverse = np.unique(rows, return_index=True, return_inverse=True)
    # keep the original order of first use, good for the vertex cache
    order = np.argsort(first)
    rank = np.empty(len(order), np.int64)
    rank[order] = np.arange(len(order))
    first = first[order]
    return verts[first], uvs[first], None if surface is None else surface[first], \
        rank[inverse.ravel()].reshape(-1, 3)


def glb_triangles(path: Path) -> int:
    data = path.read_bytes()
    doc = json.loads(data[20:20 + int.from_bytes(data[12:16], "little")])
    return sum(doc["accessors"][p["indices"]]["count"] // 3
               for m in doc["meshes"] for p in m["primitives"])


def export_cell(path: Path, verts, uvs, atlas, template, quality: int, meshopt: bool,
                surface=None, simplify_m: float = 0.0) -> dict:
    import trimesh
    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray(atlas).save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    img = Image.open(buf)
    img.load()
    material = template.copy()
    material.baseColorTexture = img
    verts, uvs, surface, faces = weld(np.asarray(verts), np.asarray(uvs), surface)
    mesh = trimesh.Trimesh(verts, faces, process=False,
                           visual=trimesh.visual.TextureVisuals(uv=uvs, material=material))
    if surface is not None:
        # COLOR_0 is white, so colours stay; alpha tells the viewer's shader what it lights.
        rgba = np.full((len(verts), 4), 255, np.uint8)
        rgba[:, 3] = surface
        mesh.visual.vertex_attributes["color"] = rgba
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(mesh.export(file_type="glb", include_normals=False))
    triangles = len(faces)
    if meshopt:
        meshopt_compress(path, simplify_m / float(np.ptp(verts, axis=0).max()))
        if simplify_m > 0:
            triangles = glb_triangles(path)
    return {"texture": [atlas.shape[1], atlas.shape[0]], "bytes": path.stat().st_size,
            "triangles": triangles}


def build(obj: Path, out: Path, levels: int = 4, leaf_scale: float = 1.0, pad: int = 4,
          quality: int = 88, meshopt: bool = False, name: str = "tileset",
          offset=(0.0, 0.0, 0.0), allow_ballpark: bool = False, near_obj: Path | None = None,
          near_error: float = 4.0, trees_url: str | None = None,
          simplify_px: float = 0.0) -> dict:
    import pyproj
    import trimesh
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    t0 = time.time()
    chain = build_chain(allow_ballpark=allow_ballpark)
    scene = trimesh.load(obj, force="scene", process=False)
    geoms = [g for g in scene.geometry.values() if len(g.faces)]
    centre, R, _, _, triangles = georeference_geoms(geoms, chain, offset)
    images = [np.asarray(g.visual.material.image.convert("RGB")) for g in geoms]
    template = geoms[0].visual.material.to_pbr()
    texel = texel_size(geoms, images)

    def soup(geoms):
        tri_v = [np.asarray(g.vertices)[g.faces] for g in geoms]
        # Cells by face centroid in the ENU ground plane (glTF x = east, -z = north).
        return ([uv_islands(g.visual.uv, g.faces) for g in geoms], tri_v,
                [np.asarray(g.visual.uv)[g.faces] for g in geoms],
                [np.column_stack([v[:, :, 0].mean(1), -v[:, :, 2].mean(1)]) for v in tri_v])

    labels, tri_v, tri_uv, cen = soup(geoms)
    alpha = [SURFACE_ALPHA.get(g.visual.material.name, 255) for g in geoms]
    allc = np.vstack(cen)
    lo, hi = allc.min(axis=0), allc.max(axis=0) + 1e-6

    report, tiles_by_level = [], []
    for k in range(levels):
        if near_obj and k == levels - 1:
            # Detailed geometry (bl-facades) replaces the plain photomesh at the finest level.
            near = [g for g in trimesh.load(near_obj, force="scene", process=False)
                    .geometry.values() if len(g.faces)]
            alpha = [SURFACE_ALPHA.get(g.visual.material.name, 255) for g in near]
            georeference_at(near, chain, centre, R, offset)
            images = [np.asarray(g.visual.material.image.convert("RGB")) for g in near]
            labels, tri_v, tri_uv, cen = soup(near)
        n, scale = 2**k, leaf_scale * 2.0 ** (k - levels + 1)
        images_k = []
        for img in images:
            if scale >= 1:
                images_k.append(img)
                continue
            h, w = img.shape[:2]
            size = (max(1, round(w * scale)), max(1, round(h * scale)))
            small = Image.fromarray(img).resize(size, Image.Resampling.LANCZOS)
            images_k.append(np.asarray(small))
        level_texel = texel / min(scale, 1.0)
        error = level_texel * SSE
        if near_obj and k == levels - 2:
            error = max(error, near_error)
        elif near_obj and k < levels - 2:
            error = max(error, near_error * 2.0 ** (levels - 2 - k))
        cells = {}
        for gi, c in enumerate(cen):
            ij = np.clip(((c - lo) / (hi - lo) * n).astype(int), 0, n - 1)
            idx = ij[:, 0] * n + ij[:, 1]
            for cell in np.unique(idx):
                m = idx == cell
                cells.setdefault(int(cell), []).append(
                    (gi, tri_v[gi][m], tri_uv[gi][m], labels[gi][m]))
        tiles, stats = {}, []
        for cell, parts in sorted(cells.items()):
            ix, iy = divmod(cell, n)
            verts, uvs, atlas = build_cell(parts, images_k, max(1, round(pad * min(scale, 1))))
            uri = f"L{k}/{ix}_{iy}.glb"
            surface = None
            if any(alpha[p[0]] != 255 for p in parts):
                surface = np.concatenate([np.full(3 * len(p[1]), alpha[p[0]]) for p in parts])
            # A level is replaced once its error covers SSE pixels, so this is what one shows.
            slack = 0.0 if k == levels - 1 else simplify_px * error / SSE
            st = export_cell(out / name / uri, verts, uvs, atlas, template, quality, meshopt,
                             surface, slack)
            box, _ = enu_box([verts])
            tiles[(ix, iy)] = {
                "boundingVolume": {"box": box},
                "geometricError": 0.0 if k == levels - 1 else error,
                "refine": "REPLACE",
                "content": {"uri": f"{name}/{uri}"},
            }
            stats.append(st)
        tiles_by_level.append(tiles)
        px = [s["texture"][0] * s["texture"][1] for s in stats]
        report.append({
            "level": k, "grid": n, "texture_scale": scale, "texel_cm": round(level_texel * 100, 2),
            "geometric_error": 0.0 if k == levels - 1 else round(error, 3),
            "tiles": len(stats), "texture_px_max": max(max(s["texture"]) for s in stats),
            "texture_mpx_sum": round(sum(px) / 1e6, 2),
            "texture_mpx_mean": round(sum(px) / len(px) / 1e6, 2),
            "triangles": sum(s["triangles"] for s in stats),
            "bytes_sum": sum(s["bytes"] for s in stats),
            "bytes_max": max(s["bytes"] for s in stats),
        })
        print(json.dumps(report[-1]), flush=True)

    # Link the levels: cell (ix, iy) at level k has children (2ix+a, 2iy+b) at k+1.
    for k in range(levels - 2, -1, -1):
        for (ix, iy), t in tiles_by_level[k].items():
            kids = [tiles_by_level[k + 1][(2 * ix + a, 2 * iy + b)]
                    for a in (0, 1) for b in (0, 1) if (2 * ix + a, 2 * iy + b) in
                    tiles_by_level[k + 1]]
            if kids:
                t["children"] = kids
    root = next(iter(tiles_by_level[0].values()))
    root["transform"] = tile_transform(R, centre)
    _, diag = enu_box([np.asarray(g.vertices) for g in geoms])
    tileset = {
        "asset": {"version": "1.1", "generator": "berlin-lab-pipeline texture_lod"},
        "geometricError": diag,
        "root": root,
    }
    if trees_url:
        # The viewer loads these with the tile (ViewerAdapter.loadCompanions).
        tileset["extras"] = {"companions": [{"url": trees_url, "role": "trees"}]}
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(tileset, indent=1) + "\n", encoding="utf-8")

    build_manifest = {
        "schema": "berlin-lab/build-manifest@1",
        "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "texture_lod (B-054)",
        "input": {"file": obj.name, "sha256": _sha256(obj)},
        "parameters": {"levels": levels, "leaf_scale": leaf_scale, "pad": pad,
                       "jpeg_quality": quality, "sse": SSE, "simplify_px": simplify_px,
                       "offset": list(offset)},
        "near_input": {"file": near_obj.name, "sha256": _sha256(near_obj)} if near_obj else None,
        "source_textures": [list(img.shape[1::-1]) for img in images],
        "texel_cm_full_resolution": round(texel * 100, 2),
        "levels": report,
        "triangles": triangles,
        "seconds": round(time.time() - t0, 1),
        "crs": {"source": "EPSG:25833+7837", "target": "EPSG:4978 via local ENU"},
        "transformation": chain.description,
        "ballpark": chain.ballpark,
        "tools": {"trimesh": trimesh.__version__, "pyproj": pyproj.__version__,
                  "pillow": _pillow_version(), "numpy": np.__version__,
                  "gltf-transform": "see npm lockfile" if meshopt else None},
        "meshopt": meshopt,
        "output": {"tileset": f"{name}.json", "content_dir": name,
                   "bytes": sum(r["bytes_sum"] for r in report)},
        "centre_ecef": [float(x) for x in centre],
    }
    (out / f"build-manifest-{name}.json").write_text(
        json.dumps(build_manifest, indent=2) + "\n", encoding="utf-8")
    return build_manifest


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("obj", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--levels", type=int, default=4, help="quadtree levels (default 4: 1+4+16+64)")
    p.add_argument("--leaf-scale", type=float, default=1.0,
                   help="texture scale of the finest level relative to the source (default 1)")
    p.add_argument("--pad", type=int, default=4, help="margin around each UV island in px")
    p.add_argument("--quality", type=int, default=88, help="JPEG quality")
    p.add_argument("--name", default="tileset", help="tileset file name without .json")
    p.add_argument("--offset", type=float, nargs=3, default=(0.0, 0.0, 0.0),
                   metavar=("E", "N", "H"))
    p.add_argument("--near-obj", type=Path,
                   help="tile with detailed geometry (bl-facades) for the finest level only")
    p.add_argument("--near-error", type=float, default=4.0,
                   help="geometric error in metres that calls up the near level (default 4)")
    p.add_argument("--trees-url",
                   help="tree tileset (bl-tree-lod) to load with this tile, relative URL")
    p.add_argument("--meshopt", action="store_true",
                   help="compress geometry with EXT_meshopt_compression (needs npm ci)")
    p.add_argument("--simplify-px", type=float, default=0.0,
                   help="drop triangles of the coarser levels while the surface moves by less "
                        "than this many pixels (0.5 is not visible; needs --meshopt)")
    p.add_argument("--allow-ballpark", action="store_true",
                   help="tests only: accept the transformation without geoid grid")
    a = p.parse_args(argv)
    m = build(a.obj, a.out, a.levels, a.leaf_scale, a.pad, a.quality, a.meshopt, a.name,
              tuple(a.offset), a.allow_ballpark, a.near_obj, a.near_error,
              a.trees_url, a.simplify_px)
    print(json.dumps({k: m[k] for k in ("texel_cm_full_resolution", "seconds", "output")},
                     indent=2))


if __name__ == "__main__":
    main()
