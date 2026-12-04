"""LoD2 CityGML -> 3D Tiles (B-028, B-018).

Reads the Berlin LoD2 building models (CityGML 1.0 or 2.0, EPSG:25833 +
DHHN2016, one file per square kilometre from the ATOM service) and writes one
glTF/GLB tile through the same georeferencing chain as ``bl-convert`` (D-023),
so photomesh and LoD2 share one coordinate path (D-006).

Every boundary surface (roof, wall, ground) is triangulated in its own plane
with earcut, holes included. Surfaces are grouped into one glTF primitive per
surface type, each with its own flat colour, so the viewer can tell them
apart. Closure surfaces are virtual (they close a building at a part boundary)
and are left out unless ``--closure`` is given.

Usage:
  bl-convert-lod2 LoD2_33_391_5820_1_BE.xml --out ~/berlin-lab-data/tiles/lod2
  bl-convert-lod2 a.xml b.xml --out out/ --bbox 391242 5820013 391627 5820398 --margin 150
"""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from berlin_lab_pipeline.convert_obj import write_tile
from berlin_lab_pipeline.georef import build_chain

SURFACE_KINDS = ("RoofSurface", "WallSurface", "GroundSurface", "ClosureSurface")

# Flat colours (linear RGBA) per surface type: brick-red roofs, light walls.
COLOURS = {
    "RoofSurface": (0.55, 0.20, 0.15, 1.0),
    "WallSurface": (0.80, 0.78, 0.74, 1.0),
    "GroundSurface": (0.35, 0.35, 0.35, 1.0),
    "ClosureSurface": (0.60, 0.70, 0.80, 1.0),
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@dataclass
class Building:
    id: str
    # (surface kind, [exterior ring, *interior rings]) with rings as (N, 3) arrays
    surfaces: list[tuple[str, list[np.ndarray]]] = field(default_factory=list)

    def points(self) -> np.ndarray:
        return np.vstack([r for _, rings in self.surfaces for r in rings])


def _ring(el: ET.Element) -> np.ndarray | None:
    """Coordinates of a gml:LinearRing (posList or pos), closing point removed."""
    for child in el.iter():
        name = _local(child.tag)
        if name == "posList" and child.text:
            dim = int(child.get("srsDimension", "3"))
            v = np.array(child.text.split(), dtype=np.float64).reshape(-1, dim)
            break
    else:
        pos = [c.text.split() for c in el.iter() if _local(c.tag) == "pos" and c.text]
        if not pos:
            return None
        v = np.array(pos, dtype=np.float64)
    if v.shape[1] != 3:
        return None
    if len(v) > 1 and np.allclose(v[0], v[-1]):
        v = v[:-1]
    return v if len(v) >= 3 else None


def _polygons(surface: ET.Element) -> list[list[np.ndarray]]:
    polys = []
    for poly in surface.iter():
        if _local(poly.tag) != "Polygon":
            continue
        rings = []
        for part in poly:
            kind = _local(part.tag)
            if kind not in ("exterior", "interior"):
                continue
            for lr in part:
                if _local(lr.tag) == "LinearRing":
                    r = _ring(lr)
                    if r is not None:
                        rings.append((kind, r))
        ext = [r for k, r in rings if k == "exterior"]
        if ext:
            polys.append([ext[0], *[r for k, r in rings if k == "interior"]])
    return polys


def parse_citygml(path: Path) -> list[Building]:
    """All buildings with their boundary surfaces; building parts are merged into the building."""
    buildings: list[Building] = []
    depth = 0
    for event, el in ET.iterparse(path, events=("start", "end")):
        name = _local(el.tag)
        if name != "Building":
            continue
        if event == "start":
            depth += 1
            continue
        depth -= 1
        if depth:
            continue  # nested Building (should not happen in CityGML), handled by the outer one
        gml_id = next((v for k, v in el.attrib.items() if _local(k) == "id"), "")
        b = Building(gml_id)
        for surf in el.iter():
            kind = _local(surf.tag)
            if kind in SURFACE_KINDS:
                for rings in _polygons(surf):
                    b.surfaces.append((kind, rings))
        if b.surfaces:
            buildings.append(b)
        el.clear()
    return buildings


def newell_normal(ring: np.ndarray) -> np.ndarray:
    """Unit normal of a (possibly non-convex) planar ring, right-hand rule."""
    nxt = np.roll(ring, -1, axis=0)
    n = np.array([
        np.sum((ring[:, 1] - nxt[:, 1]) * (ring[:, 2] + nxt[:, 2])),
        np.sum((ring[:, 2] - nxt[:, 2]) * (ring[:, 0] + nxt[:, 0])),
        np.sum((ring[:, 0] - nxt[:, 0]) * (ring[:, 1] + nxt[:, 1])),
    ])
    length = np.linalg.norm(n)
    return n / length if length > 0 else n


def triangulate(rings: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Vertices (N, 3) and faces (M, 3) of a planar polygon with holes, wound like the exterior."""
    import mapbox_earcut as earcut

    ext = rings[0]
    n = newell_normal(ext)
    if not n.any():
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
    # 2D basis in the polygon plane with (u, v, n) right-handed, so earcut's CCW = outward normal.
    helper = np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(helper, n)
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    verts = np.vstack(rings)
    origin = ext[0]
    pts2 = np.column_stack([(verts - origin) @ u, (verts - origin) @ v])
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    idx = np.asarray(earcut.triangulate_float64(pts2, ends), dtype=np.int64).reshape(-1, 3)
    if len(idx):
        # Keep the winding consistent with the surface normal (earcut does not promise an order).
        a, b, c = verts[idx[:, 0]], verts[idx[:, 1]], verts[idx[:, 2]]
        flip = np.einsum("ij,j->i", np.cross(b - a, c - a), n) < 0
        idx[flip] = idx[flip][:, [0, 2, 1]]
    return verts, idx


def in_bbox(b: Building, bbox: tuple[float, float, float, float] | None, margin: float) -> bool:
    if bbox is None:
        return True
    p = b.points()
    cx, cy = (p[:, 0].min() + p[:, 0].max()) / 2, (p[:, 1].min() + p[:, 1].max()) / 2
    x0, y0, x1, y1 = bbox
    return x0 - margin <= cx <= x1 + margin and y0 - margin <= cy <= y1 + margin


def build_meshes(buildings: list[Building], closure: bool = False) -> dict[str, tuple]:
    """(vertices, faces, normals) per surface kind; vertices are not shared between polygons."""
    parts: dict[str, list] = {k: [] for k in SURFACE_KINDS}
    # Flat shading: every polygon has its own vertices and carries its plane normal.
    for b in buildings:
        for kind, rings in b.surfaces:
            if kind == "ClosureSurface" and not closure:
                continue
            v, f = triangulate(rings)
            if len(f):
                parts[kind].append((v, f, np.repeat(newell_normal(rings[0])[None], len(v), 0)))
    meshes = {}
    for kind, items in parts.items():
        if not items:
            continue
        offs = np.cumsum([0] + [len(v) for v, _, _ in items[:-1]])
        meshes[kind] = (np.vstack([v for v, _, _ in items]),
                        np.vstack([f + o for (_, f, _), o in zip(items, offs, strict=True)]),
                        np.vstack([n for _, _, n in items]))
    return meshes


def to_scene(meshes: dict[str, tuple]):
    import trimesh
    from trimesh.visual.material import PBRMaterial

    scene = trimesh.Scene()
    for kind, (v, f, n) in meshes.items():
        mat = PBRMaterial(name=kind, baseColorFactor=COLOURS[kind], metallicFactor=0.0,
                          roughnessFactor=1.0, doubleSided=True)
        mesh = trimesh.Trimesh(vertices=v, faces=f, vertex_normals=n, process=False,
                               visual=trimesh.visual.TextureVisuals(material=mat))
        scene.add_geometry(mesh, geom_name=kind)
    return scene


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def convert(gmls: list[Path], out: Path, bbox=None, margin: float = 0.0, closure: bool = False,
            meshopt: bool = False, allow_ballpark: bool = False) -> dict:
    import mapbox_earcut
    import pyproj
    import trimesh

    chain = build_chain(allow_ballpark=allow_ballpark)
    all_buildings = [b for g in gmls for b in parse_citygml(g)]
    buildings = [b for b in all_buildings if in_bbox(b, bbox, margin)]
    if not buildings:
        raise SystemExit("no buildings inside the bounding box")
    meshes = build_meshes(buildings, closure)
    scene = to_scene(meshes)
    tile = write_tile(scene, out, chain, meshopt=meshopt, generator="convert_citygml",
                      normals=True)

    build = {
        "schema": "berlin-lab/build-manifest@1",
        "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "convert_citygml (B-028)",
        "input": [{"file": g.name, "sha256": _sha256(g)} for g in gmls],
        "bbox": list(bbox) if bbox else None,
        "margin_m": margin,
        "closure_surfaces": closure,
        "buildings": {"in_file": len(all_buildings), "converted": len(buildings)},
        "triangles_by_kind": {k: int(len(m[1])) for k, m in meshes.items()},
        "crs": {"source": "EPSG:25833+7837", "target": "EPSG:4978 via local ENU"},
        "transformation": chain.description,
        "ballpark": chain.ballpark,
        "tools": {"trimesh": trimesh.__version__, "pyproj": pyproj.__version__,
                  "mapbox_earcut": getattr(mapbox_earcut, "__version__", None),
                  "gltf-transform": tile["gltf_transform"], "proj": pyproj.proj_version_str,
                  "numpy": np.__version__},
        "meshopt": meshopt,
        "output": tile["output"],
        "centre_ecef": tile["centre_ecef"],
        "source_bounds": tile["source_bounds"],
    }
    (out / "build-manifest.json").write_text(json.dumps(build, indent=2) + "\n", encoding="utf-8")
    return build


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("gml", type=Path, nargs="+", help="one or more CityGML files")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--bbox", type=float, nargs=4, metavar=("E0", "N0", "E1", "N1"),
                   help="keep buildings whose centre lies inside (EPSG:25833)")
    p.add_argument("--margin", type=float, default=0.0,
                   help="grow the bbox by this many metres (neighbours that cast shadows inward)")
    p.add_argument("--closure", action="store_true", help="also export closure surfaces")
    p.add_argument("--meshopt", action="store_true",
                   help="compress geometry with EXT_meshopt_compression (needs npm ci)")
    p.add_argument("--allow-ballpark", action="store_true",
                   help="tests only: accept the transformation without geoid grid")
    a = p.parse_args(argv)
    result = convert(a.gml, a.out, tuple(a.bbox) if a.bbox else None, a.margin, a.closure,
                     a.meshopt, a.allow_ballpark)
    print(json.dumps({"buildings": result["buildings"], **result["output"]}, indent=2))
    if result["ballpark"]:
        print("WARNING: converted WITHOUT geoid grid; heights are off by about 40 m.")


if __name__ == "__main__":
    main()
