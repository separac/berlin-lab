#!/usr/bin/env python3
"""Thin out the geometry of the coarse texture levels (B-066, phones).

`bl-texture-lod` keeps the full photomesh geometry at every level, so the coarse
overview of 10 tiles already holds 2.5 million triangles. Phones (iOS Safari)
drop the tab at that memory. This step copies a batch output (root
`tileset-delit.json` plus `<tile>/tileset-delit/L<k>/*.glb`) and simplifies the
coarse levels with glTF Transform (weld, meshoptimizer simplify, meshopt
compression). A ratio of 1 only welds: the OBJ import gives every face its own
vertices, so welding alone shrinks a level by more than half. Levels without a
ratio are copied unchanged.

Usage:
  python3 scripts/simplify_levels.py ~/berlin-lab-data/tiles/mitte \
      --out ~/berlin-lab-data/tiles/mitte-mobile --ratio 0=0.25:0.002 --ratio 1=0.5:0.001 --ratio 2=1:0
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


def gltf_transform(repo: Path, *args: str) -> None:
    subprocess.run(["npx", "gltf-transform", *args], cwd=repo, check=True, capture_output=True)


def triangles(glb: Path) -> int:
    import struct

    d = glb.read_bytes()
    n = struct.unpack_from("<I", d, 12)[0]
    doc = json.loads(d[20:20 + n])
    return sum(a["count"] for a in doc["accessors"] if a.get("type") == "SCALAR") // 3


def simplify(repo: Path, src: Path, dst: Path, ratio: float, error: float) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        a, b, c = (str(Path(tmp) / f"{x}.glb") for x in "abc")
        gltf_transform(repo, "dequantize", str(src), a)  # also decodes meshopt
        gltf_transform(repo, "weld", a, b)
        if ratio < 1:
            gltf_transform(repo, "simplify", b, c, "--ratio", str(ratio), "--error", str(error))
        else:
            c = b  # weld only: the OBJ import gives every face its own vertices
        gltf_transform(repo, "meshopt", c, str(dst))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("src", type=Path, help="batch output with tileset-delit.json")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--name", default="tileset-delit")
    p.add_argument("--ratio", action="append", default=[],
                   help="LEVEL=RATIO:ERROR, e.g. 0=0.25:0.002 (error relative to the mesh extent)")
    a = p.parse_args()
    repo = Path(__file__).resolve().parents[1]
    plan = {}
    for r in a.ratio:
        level, rest = r.split("=")
        ratio, error = rest.split(":")
        plan[int(level)] = (float(ratio), float(error))

    t0 = time.time()
    stats: dict[str, dict[str, int]] = {}
    a.out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(a.src / f"{a.name}.json", a.out / f"{a.name}.json")
    for tile_json in sorted(a.src.glob(f"*/{a.name}.json")):
        tile = tile_json.parent.name
        (a.out / tile).mkdir(exist_ok=True)
        shutil.copy2(tile_json, a.out / tile / tile_json.name)
        for glb in sorted((tile_json.parent / a.name).glob("L*/*.glb")):
            level = int(glb.parent.name[1:])
            dst = a.out / tile / a.name / glb.parent.name / glb.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            s = stats.setdefault(f"L{level}", {"files": 0, "bytes_in": 0, "bytes_out": 0,
                                               "tris_in": 0, "tris_out": 0})
            if not dst.exists():
                if level in plan:
                    simplify(repo, glb, dst, *plan[level])
                else:
                    shutil.copy2(glb, dst)
            s["files"] += 1
            s["bytes_in"] += glb.stat().st_size
            s["bytes_out"] += dst.stat().st_size
            s["tris_in"] += triangles(glb)
            s["tris_out"] += triangles(dst)
        print(tile, f"{time.time() - t0:.0f}s", flush=True)
    manifest = {
        "step": "simplify_levels",
        "source": str(a.src),
        "plan": {f"L{k}": {"ratio": v[0], "error": v[1]} for k, v in plan.items()},
        "tool": "gltf-transform dequantize, weld, simplify, meshopt",
        "levels": stats,
        "seconds": round(time.time() - t0, 1),
    }
    (a.out / "simplify-manifest.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest["levels"], indent=1))


if __name__ == "__main__":
    main()
