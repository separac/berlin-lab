"""Batch run of the standard pipeline over several photomesh tiles (B-064).

Per tile: fetch (TUM mirror) -> geometric delighting -> texture levels. With --facades
(B-079) two steps come in between: crowns out of the mesh (bl-tree-clean, needs the
trees.json of bl-tree-lod) and walls rebuilt from measured windows (bl-facades). Every step is
skipped when its output exists, so the run can be resumed. Times, sizes and the fitted
capture sun per tile go to <out>/batch.json. A root tileset references the per-tile
tilesets as external tilesets.

  python scripts/batch_tiles.py --data-dir ~/berlin-lab-data --out ~/berlin-lab-data/tiles/mitte \
      3908_58196_-002 3912_58196_-002 ...
"""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np


def run(cmd: list[str], log: Path) -> float:
    t = time.time()
    with log.open("a") as fh:
        fh.write("$ " + " ".join(cmd) + "\n")
        fh.flush()
        subprocess.run(cmd, check=True, stdout=fh, stderr=subprocess.STDOUT)
    return round(time.time() - t, 1)


def ecef_volume(root: dict) -> dict:
    """Bounding sphere in ECEF of a tile root (box in its local frame plus transform)."""
    box = np.array(root["boundingVolume"]["box"], dtype=float)
    m = np.array(root.get("transform", np.eye(4).reshape(-1)), dtype=float).reshape(4, 4).T
    c = m @ np.append(box[:3], 1.0)
    half = box[3:].reshape(3, 3)
    r = float(np.linalg.norm(m[:3, :3] @ half.sum(axis=0)))
    r = max(r, float(np.sqrt((np.linalg.norm(m[:3, :3] @ half.T, axis=0) ** 2).sum())))
    return {"sphere": [*c[:3].tolist(), r]}


def dir_bytes(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def build_facades(a, tile: str, obj: Path, delit: Path, tdir: Path, st: dict, log: Path) -> None:
    """tileset-facades.json next to tileset-delit.json; finished steps are skipped."""
    if (tdir / "tileset-facades.json").exists():
        return
    mesh = a.data_dir / "raw" / "mesh"
    clean, walls = (mesh / d / tile for d in ("tum-clean", "tum-facades"))
    gml = [str(g) for g in a.gml]
    if not (clean / "tree-clean-manifest.json").exists():
        st["tree_clean_s"] = run(["bl-tree-clean", str(delit), "--trees",
                                  str(a.trees / "trees.json"), "--gml", *gml,
                                  "--out", str(clean)], log)
    if not (walls / "facades-manifest.json").exists():
        st["facades_s"] = run(["bl-facades", str(obj), "--delit", str(clean / obj.name),
                               "--gml", *gml, "--out", str(walls)], log)
    if a.water:
        # Last, because it cuts both meshes: river at its measured level, quay walls.
        wet = mesh / "tum-water" / tile
        for part, src in (("far", clean), ("near", walls)):
            if not (wet / part / "water-manifest.json").exists():
                st[f"water_{part}_s"] = run(["bl-water", "tile", str(src / obj.name), "--water",
                                             str(a.water), "--out", str(wet / part)], log)
        clean, walls_obj = wet / "far", wet / "near" / obj.name
    else:
        walls_obj = walls / obj.name
    st["facades_lod_s"] = run(["bl-texture-lod", str(clean / obj.name),
                               "--near-obj", str(walls_obj), "--out", str(tdir),
                               "--name", "tileset-facades", "--meshopt",
                               "--levels", str(a.levels), "--quality", str(a.quality),
                               "--leaf-scale", str(a.facade_scale), "--simplify-px", "0.5"], log)
    m = json.loads((walls / "facades-manifest.json").read_text())
    st["facades"] = {k: m[k] for k in ("walls_scanned", "walls_rebuilt", "windows")}


def root_tileset(a, name: str) -> None:
    """Root tileset: per-tile tilesets as external children."""
    children = []
    for tile in a.tiles:
        ts = a.out / tile / f"{name}.json"
        if not ts.exists():
            continue
        doc = json.loads(ts.read_text())
        root = doc["root"]
        children.append({
            "boundingVolume": ecef_volume(root),
            "geometricError": doc.get("geometricError", root.get("geometricError", 100)),
            "content": {"uri": f"{tile}/{name}.json"}})
    if not children:
        return
    ge = max(c["geometricError"] for c in children) * 2
    cs = np.array([c["boundingVolume"]["sphere"] for c in children])
    centre = cs[:, :3].mean(axis=0)
    radius = float(np.max(np.linalg.norm(cs[:, :3] - centre, axis=1) + cs[:, 3]))
    root_doc = {"asset": {"version": "1.1", "generator": "berlin-lab batch_tiles"},
                "geometricError": ge,
                "root": {"boundingVolume": {"sphere": [*centre.tolist(), radius]},
                         "geometricError": ge, "refine": "ADD", "children": children}}
    if name == "tileset-facades":
        # The crowns are gone from these tiles; the viewer loads the modelled trees with them.
        url = os.path.relpath(a.trees / "tileset.json", a.out)
        root_doc["extras"] = {"companions": [{"url": url, "role": "trees"}]}
    (a.out / f"{name}.json").write_text(json.dumps(root_doc, indent=1))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("tiles", nargs="+")
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--levels", type=int, default=3)
    p.add_argument("--leaf-scale", type=float, default=0.5)
    p.add_argument("--facade-scale", type=float, default=0.6,
                   help="like --leaf-scale for the facade tiles (1.0 doubles the GPU memory)")
    p.add_argument("--quality", type=int, default=88, help="JPEG quality of texture levels")
    p.add_argument("--facades", action="store_true",
                   help="also write tileset-facades.json (needs --trees and --gml)")
    p.add_argument("--trees", type=Path, help="bl-tree-lod output directory for the same area")
    p.add_argument("--gml", type=Path, nargs="+", help="LoD2 CityGML files of the area")
    p.add_argument("--water", type=Path, help="output of 'bl-water area' (with --facades)")
    a = p.parse_args()
    if a.facades and not (a.trees and a.gml):
        p.error("--facades needs --trees and --gml")
    a.out.mkdir(parents=True, exist_ok=True)
    log = a.out / "batch.log"
    state_path = a.out / "batch.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"tiles": {}}
    state["parameters"] = {"levels": a.levels, "leaf_scale": a.leaf_scale, "quality": a.quality}

    for tile in a.tiles:
        st = state["tiles"].setdefault(tile, {})
        raw = a.data_dir / "raw" / "mesh" / "tum" / tile
        obj = raw / f"Mesh_{tile}.obj"
        delit_dir = a.data_dir / "raw" / "mesh" / "tum-delit" / tile
        delit = delit_dir / f"Mesh_{tile}.obj"
        tdir = a.out / tile
        tileset = tdir / "tileset-delit.json"
        if tileset.exists():
            if a.facades and delit.exists():
                build_facades(a, tile, obj, delit, tdir, st, log)
                state_path.write_text(json.dumps(state, indent=1))
            continue
        if not delit.exists():
            if not obj.exists():
                st["fetch_s"] = run(["bl-fetch-tum", tile, "--data-dir", str(a.data_dir)], log)
            st["raw_bytes"] = dir_bytes(raw)
            st["delight_s"] = run(["bl-delight-geo", str(obj), "--out", str(delit_dir)], log)
            rep = delit_dir / "delight-manifest.json"
            if rep.exists():
                d = json.loads(rep.read_text())
                st["sun_at_capture"] = (d.get("result") or d).get("sun_at_capture") or d.get("sun")
        st["texture_lod_s"] = run(["bl-texture-lod", str(delit), "--out", str(tdir),
                                   "--name", "tileset-delit", "--meshopt",
                                   "--levels", str(a.levels),
                                   "--leaf-scale", str(a.leaf_scale),
                                   "--quality", str(a.quality)], log)
        st["tile_bytes"] = dir_bytes(tdir)
        if a.facades:
            build_facades(a, tile, obj, delit, tdir, st, log)
        state_path.write_text(json.dumps(state, indent=1))
        print(tile, st, flush=True)

    root_tileset(a, "tileset-delit")
    if a.facades:
        root_tileset(a, "tileset-facades")
    state["totals"] = {k: round(sum(t.get(k, 0) for t in state["tiles"].values()), 1)
                       for k in ("fetch_s", "delight_s", "texture_lod_s", "raw_bytes", "tile_bytes")}
    state_path.write_text(json.dumps(state, indent=1))
    print(json.dumps(state["totals"]))


if __name__ == "__main__":
    main()
