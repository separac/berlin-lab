"""Inspect raw photo-mesh tiles (B-003, E1).

Reads a ZIP archive, a directory or a single OBJ and reports what we need for the
baseline: file sizes, triangles, objects, materials (a proxy for draw calls),
texture sizes, coordinate range, a CRS guess and an estimate of the texture
ground resolution. Nothing is modified.

Usage:
  bl-inspect ~/berlin-lab-data/raw/mesh/*.zip --out benchmarks/baseline.json
"""

from __future__ import annotations

import argparse
import json
import math
import tempfile
import zipfile
from array import array
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
SIDE_TEXT_EXT = {".txt", ".prj", ".xml", ".json", ".wld", ".meta", ".csv"}


@dataclass
class TextureInfo:
    path: str
    bytes: int
    width: int | None
    height: int | None
    mode: str | None


@dataclass
class ObjInfo:
    path: str
    bytes: int
    vertices: int = 0
    texcoords: int = 0
    normals: int = 0
    faces: int = 0
    triangles: int = 0
    objects: int = 0
    groups: int = 0
    materials_used: int = 0
    material_switches: int = 0
    bbox_min: list[float] = field(default_factory=list)
    bbox_max: list[float] = field(default_factory=list)
    surface_area_m2: float = 0.0
    crs_guess: str = ""
    mtllibs: list[str] = field(default_factory=list)
    textures: list[TextureInfo] = field(default_factory=list)
    texture_pixels: int = 0
    texture_cm_per_px_estimate: float | None = None
    warnings: list[str] = field(default_factory=list)


def guess_crs(bmin: list[float], bmax: list[float]) -> str:
    """Rough guess from the coordinate range; B-003 must confirm it from metadata."""
    if not bmin:
        return "unknown (no vertices)"
    x0, y0 = bmin[0], bmin[1]
    x1, y1 = bmax[0], bmax[1]
    if 360_000 <= x0 and x1 <= 420_000 and 5_790_000 <= y0 and y1 <= 5_850_000:
        return "likely EPSG:25833 (ETRS89 / UTM 33N), Berlin range"
    if 33_000_000 <= x0 < 34_000_000:
        return "likely EPSG:25833 with zone prefix 33 in easting (check metadata)"
    if 13.0 <= x0 <= 13.8 and 52.3 <= y0 <= 52.7:
        return "likely geographic lon/lat degrees (EPSG:4326 or 4258)"
    if max(abs(v) for v in bmin + bmax) < 10_000:
        return "local coordinates; look for an offset in side files"
    return "unknown"


def _parse_mtl(path: Path) -> dict[str, list[str]]:
    textures: dict[str, list[str]] = {}
    current = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.strip().split()
        if not parts:
            continue
        if parts[0] == "newmtl":
            current = " ".join(parts[1:])
            textures[current] = []
        elif parts[0].startswith("map_") and current is not None:
            textures[current].append(parts[-1])
    return textures


def _texture_info(path: Path, root: Path) -> TextureInfo:
    width = height = None
    mode = None
    try:
        from PIL import Image

        Image.MAX_IMAGE_PIXELS = None  # photo atlases can be huge; we only read headers
        with Image.open(path) as im:
            width, height = im.size
            mode = im.mode
    except Exception:  # noqa: BLE001 - report, don't fail the whole inspection
        pass
    return TextureInfo(str(path.relative_to(root)), path.stat().st_size, width, height, mode)


def inspect_obj(path: Path, root: Path) -> ObjInfo:
    info = ObjInfo(path=str(path.relative_to(root)), bytes=path.stat().st_size)
    xs, ys, zs = array("d"), array("d"), array("d")
    used_materials: set[str] = set()
    area = 0.0
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                _, x, y, z, *_ = line.split()
                xs.append(float(x))
                ys.append(float(y))
                zs.append(float(z))
            elif line.startswith("vt "):
                info.texcoords += 1
            elif line.startswith("vn "):
                info.normals += 1
            elif line.startswith("f "):
                idx = []
                for tok in line.split()[1:]:
                    i = int(tok.split("/")[0])
                    idx.append(i - 1 if i > 0 else len(xs) + i)
                info.faces += 1
                info.triangles += max(0, len(idx) - 2)
                # Fan triangulation for the area; exact for planar convex polygons.
                ax, ay, az = xs[idx[0]], ys[idx[0]], zs[idx[0]]
                for k in range(1, len(idx) - 1):
                    b, c = idx[k], idx[k + 1]
                    ux, uy, uz = xs[b] - ax, ys[b] - ay, zs[b] - az
                    vx, vy, vz = xs[c] - ax, ys[c] - ay, zs[c] - az
                    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                    area += 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
            elif line.startswith("o "):
                info.objects += 1
            elif line.startswith("g "):
                info.groups += 1
            elif line.startswith("usemtl "):
                used_materials.add(line.split(maxsplit=1)[1].strip())
                info.material_switches += 1
            elif line.startswith("mtllib "):
                info.mtllibs.append(line.split(maxsplit=1)[1].strip())
    info.vertices = len(xs)
    info.materials_used = len(used_materials)
    info.surface_area_m2 = round(area, 3)
    if xs:
        info.bbox_min = [min(xs), min(ys), min(zs)]
        info.bbox_max = [max(xs), max(ys), max(zs)]
    info.crs_guess = guess_crs(info.bbox_min, info.bbox_max)

    seen: set[Path] = set()
    for lib in info.mtllibs:
        mtl = (path.parent / lib).resolve()
        if not mtl.exists():
            info.warnings.append(f"missing mtllib {lib}")
            continue
        for mat, maps in _parse_mtl(mtl).items():
            if mat not in used_materials:
                continue
            for m in maps:
                tex = (mtl.parent / m).resolve()
                if tex in seen:
                    continue
                seen.add(tex)
                if tex.exists():
                    info.textures.append(_texture_info(tex, root))
                else:
                    info.warnings.append(f"missing texture {m}")
    info.texture_pixels = sum((t.width or 0) * (t.height or 0) for t in info.textures)
    if info.texture_pixels and area > 0:
        # Assumes the atlas covers the surface roughly uniformly; an estimate, not a measurement.
        px_per_m2 = info.texture_pixels / area
        info.texture_cm_per_px_estimate = round(100 / math.sqrt(px_per_m2), 2)
    return info


def _side_files(root: Path) -> list[dict]:
    out = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in SIDE_TEXT_EXT:
            entry: dict = {"path": str(p.relative_to(root)), "bytes": p.stat().st_size}
            if p.stat().st_size <= 20_000:
                entry["head"] = p.read_text(encoding="utf-8", errors="replace")[:500]
            out.append(entry)
    return out


def inspect_path(src: Path) -> dict:
    """Inspect one ZIP, directory or OBJ and return a JSON-serialisable report."""
    src = src.expanduser().resolve()
    report: dict = {"source": src.name, "bytes": src.stat().st_size if src.is_file() else None}
    with tempfile.TemporaryDirectory() as tmp:
        if src.suffix.lower() == ".zip":
            with zipfile.ZipFile(src) as zf:
                report["zip_entries"] = len(zf.infolist())
                report["unpacked_bytes"] = sum(i.file_size for i in zf.infolist())
                zf.extractall(tmp)
            root = Path(tmp).resolve()
        elif src.is_dir():
            root = src
        else:
            root = src.parent
        objs = [src] if src.suffix.lower() == ".obj" else sorted(root.rglob("*.obj"))
        report["objs"] = [asdict(inspect_obj(o, root)) for o in objs]
        report["images_total"] = sum(
            1 for p in root.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXT
        )
        report["side_files"] = _side_files(root) if src.suffix.lower() != ".obj" else []
    objs_ = report["objs"]
    report["totals"] = {
        "triangles": sum(o["triangles"] for o in objs_),
        "vertices": sum(o["vertices"] for o in objs_),
        "materials_used": sum(o["materials_used"] for o in objs_),
        "texture_pixels": sum(o["texture_pixels"] for o in objs_),
        "surface_area_m2": round(sum(o["surface_area_m2"] for o in objs_), 3),
    }
    return report


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("inputs", nargs="+", type=Path, help="ZIP files, directories or OBJ files")
    p.add_argument("--out", type=Path, help="write JSON here (default: stdout)")
    a = p.parse_args(argv)
    result = {
        "schema": "berlin-lab/baseline@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "tiles": [inspect_path(i) for i in a.inputs],
    }
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
