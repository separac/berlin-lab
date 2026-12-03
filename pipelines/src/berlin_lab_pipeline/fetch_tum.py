"""Download one textured mesh tile of the TUM MovingDrone dataset (B-050).

MovingDrone (Dhaouadi et al., 2026, arXiv:2606.25245) republishes the Berlin
VirtualCityMap photo mesh as OBJ + MTL + JPG per tile. That gives a real
photorealistic Berlin tile without waiting for the Berlin download portal (R-007).
The files stay outside Git; each one is recorded in ``data-manifest.json``.

Usage:
  bl-fetch-tum 3912_58200_-002 --data-dir ~/berlin-lab-data
  # -> ~/berlin-lab-data/raw/mesh/tum/3912_58200_-002/Mesh_3912_58200_-002.obj (+ .mtl, .jpg)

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
    p.add_argument("tile", help="tile id, e.g. 3912_58200_-002")
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--manifest", type=Path, default=manifest.DEFAULT_MANIFEST)
    p.add_argument("--base-url", default=BASE_URL)
    p.add_argument("--force", action="store_true", help="download again even if files exist")
    a = p.parse_args(argv)
    paths = fetch(a.tile, a.data_dir, a.base_url, a.manifest, a.force)
    print(json.dumps({"obj": str(paths[1]), "files": len(paths),
                      "bytes": sum(x.stat().st_size for x in paths)}, indent=2))


if __name__ == "__main__":
    main()
