"""Download one textured mesh tile of the TUM MovingDrone dataset (B-050).

MovingDrone (Dhaouadi et al., 2026, arXiv:2606.25245) republishes the Berlin
VirtualCityMap photo mesh as OBJ + MTL + JPG per tile. That gives a real
photorealistic Berlin tile without waiting for the Berlin download portal (R-007).
The files stay outside Git; each one is recorded in ``data-manifest.json``.

Usage:
  bl-fetch-tum 3912_58200_-002 --data-dir ~/berlin-lab-data
  # -> ~/berlin-lab-data/raw/mesh/tum/3912_58200_-002/Mesh_3912_58200_-002.obj (+ .mtl, .jpg)
  bl-fetch-tum --list benchmarks/tum-coverage.json      # inventory of all mirrored tiles (B-068)
  bl-fetch-tum --area 0 --data-dir ~/berlin-lab-data    # every tile of the largest connected area
  bl-fetch-tum --bbox 390858 5819629 392779 5820398 --data-dir ~/berlin-lab-data

Tile ids follow the explorer at
https://webshare.cvg.cit.tum.de/g/papers/Dhaouadi/MovingDrone/explorer.html#mesh/<id>
3912_58200_-002 is Museumsinsel / Berlin-Mitte.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

from berlin_lab_pipeline import manifest

BASE_URL = "https://cvg.cit.tum.de/webshare/g/papers/Dhaouadi/MovingDrone/mesh/"
TILE_RE = re.compile(r"^\d{4}_\d{5}_-?\d{3}$")
LISTING_RE = re.compile(r'href="(\d{4}_\d{5}_-?\d{3})/"')
# Tile grid of the mirror in EPSG:25833: lower left corner of tile (0, 0) and edge length.
# Tile ids name the lower left corner in 100 m units, rounded down
# (3912_58200 -> 391242.4 / 5820013.6).
ORIGIN = (390858.4, 5819629.6)
STEP = 384.0
META = {
    "source": "mesh",
    "publisher": "TUM/ETH MovingDrone (Berlin VirtualCityMap mesh, virtualcitySYSTEMS)",
    "crs": "EPSG:25833",
    "vertical": "unknown, check with bl-inspect and pass points (D-023)",
    "license": "dl-de/by-2-0 according to the MovingDrone paper, appendix B.5",
}


def textures_from_mtl(text: str) -> list[str]:
    """Texture file names referenced by map_Kd lines, in order, without duplicates."""
    names: list[str] = []
    for line in text.splitlines():
        parts = line.strip().split(maxsplit=1)
        if len(parts) == 2 and parts[0] == "map_Kd" and parts[1] not in names:
            names.append(parts[1])
    return names


def parse_listing(html: str) -> list[str]:
    """Tile ids from the Apache directory listing of the mesh folder (``?raw=1``)."""
    return sorted(set(LISTING_RE.findall(html)))


def list_tiles(base_url: str = BASE_URL) -> list[str]:
    with urllib.request.urlopen(base_url + "?raw=1", timeout=120) as resp:
        return parse_listing(resp.read().decode("utf-8", "replace"))


def grid_index(tile: str) -> tuple[int, int]:
    """Column and row of a tile in the 384 m grid."""
    e, n = int(tile[:4]) * 100, int(tile[5:10]) * 100
    return round((e - ORIGIN[0]) / STEP), round((n - ORIGIN[1]) / STEP)


def tile_bounds(tile: str) -> tuple[float, float, float, float]:
    """(E0, N0, E1, N1) of a tile in EPSG:25833."""
    i, j = grid_index(tile)
    e0, n0 = ORIGIN[0] + i * STEP, ORIGIN[1] + j * STEP
    return round(e0, 1), round(n0, 1), round(e0 + STEP, 1), round(n0 + STEP, 1)


def areas(tiles: list[str]) -> list[list[str]]:
    """Connected groups of tiles (8-neighbourhood in the grid), largest first."""
    by_idx = {grid_index(t): t for t in tiles}
    seen: set[tuple[int, int]] = set()
    groups = []
    for start in sorted(by_idx):
        if start in seen:
            continue
        seen.add(start)
        stack, group = [start], []
        while stack:
            i, j = stack.pop()
            group.append(by_idx[(i, j)])
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    nb = (i + di, j + dj)
                    if nb in by_idx and nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        groups.append(sorted(group))
    return sorted(groups, key=lambda g: (-len(g), g[0]))


def coverage(tiles: list[str]) -> dict:
    """Inventory of the mirror: tiles, area and connected areas with their bounds."""
    km2 = STEP * STEP / 1e6
    out = []
    for g in areas(tiles):
        b = [tile_bounds(t) for t in g]
        out.append({"tiles": len(g), "km2": round(len(g) * km2, 1),
                    "bbox": [min(x[0] for x in b), min(x[1] for x in b),
                             max(x[2] for x in b), max(x[3] for x in b)],
                    "ids": g})
    return {"source": BASE_URL, "crs": "EPSG:25833", "origin": list(ORIGIN), "step_m": STEP,
            "tiles": len(tiles), "km2": round(len(tiles) * km2, 1), "areas": out}


def in_bbox(tiles: list[str], bbox: list[float]) -> list[str]:
    """Tiles that overlap the box (E0, N0, E1, N1)."""
    e0, n0, e1, n1 = bbox
    out = []
    for t in tiles:
        b = tile_bounds(t)
        if b[0] < e1 and b[2] > e0 and b[1] < n1 and b[3] > n0:
            out.append(t)
    return out


def _download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=60) as resp, tmp.open("wb") as fh:
        while block := resp.read(1 << 20):
            fh.write(block)
    tmp.replace(dest)


def fetch(tile: str, data_dir: Path, base_url: str = BASE_URL,
          manifest_path: Path = manifest.DEFAULT_MANIFEST, force: bool = False) -> list[Path]:
    if not TILE_RE.match(tile):
        raise SystemExit(f"not a MovingDrone tile id: {tile!r} (expected e.g. 3912_58200_-002)")
    data_dir = data_dir.expanduser().resolve()
    out = data_dir / "raw" / "mesh" / "tum" / tile
    out.mkdir(parents=True, exist_ok=True)
    url = f"{base_url}{tile}/"
    stem = f"Mesh_{tile}"

    files = [f"{stem}.mtl", f"{stem}.obj"]
    mtl = out / files[0]
    if force or not mtl.exists():
        _download(url + mtl.name, mtl)
    files += textures_from_mtl(mtl.read_text(encoding="utf-8"))

    paths = []
    for name in files:
        if "/" in name or "\\" in name or name.startswith("."):
            raise SystemExit(f"refusing texture path from MTL: {name!r}")
        dest = out / name
        if force or not dest.exists():
            print(f"download {name}", file=sys.stderr)
            _download(url + name, dest)
        manifest.add(dest, data_dir, manifest_path, {**META, "url": url + name,
                                                     "coverage": f"MovingDrone tile {tile}"})
        paths.append(dest)
    return paths


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("tile", nargs="*", help="tile ids, e.g. 3912_58200_-002")
    p.add_argument("--data-dir", type=Path)
    p.add_argument("--list", type=Path, metavar="JSON", help="write the inventory of all tiles")
    p.add_argument("--area", type=int, help="fetch every tile of connected area N (0 = largest)")
    p.add_argument("--bbox", type=float, nargs=4, metavar=("E0", "N0", "E1", "N1"),
                   help="fetch every tile overlapping this box (EPSG:25833)")
    p.add_argument("--manifest", type=Path, default=manifest.DEFAULT_MANIFEST)
    p.add_argument("--base-url", default=BASE_URL)
    p.add_argument("--force", action="store_true", help="download again even if files exist")
    a = p.parse_args(argv)
    tiles = list(a.tile)
    if a.list or a.area is not None or a.bbox:
        listed = list_tiles(a.base_url)
        if a.list:
            a.list.write_text(json.dumps(coverage(listed), indent=1) + "\n", encoding="utf-8")
            print(f"{len(listed)} tiles -> {a.list}", file=sys.stderr)
        if a.area is not None:
            tiles += areas(listed)[a.area]
        if a.bbox:
            tiles += in_bbox(listed, a.bbox)
    if not tiles:
        return
    if a.data_dir is None:
        p.error("--data-dir is required to download tiles")
    total = 0
    for n, tile in enumerate(dict.fromkeys(tiles), 1):
        paths = fetch(tile, a.data_dir, a.base_url, a.manifest, a.force)
        size = sum(x.stat().st_size for x in paths)
        total += size
        print(json.dumps({"tile": tile, "n": n, "obj": str(paths[1]), "files": len(paths),
                          "bytes": size}))
    print(json.dumps({"tiles": len(dict.fromkeys(tiles)), "bytes": total}))


if __name__ == "__main__":
    main()
