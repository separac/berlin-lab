#!/usr/bin/env bash
# Local experiment. Usage: BL_SOURCE=/path/to/berlin-restorer BL_PYTHON=/path/to/python bash scripts/build_quality_pilot.sh
set -euo pipefail
cd "$(dirname "$0")/.."
D="${BL_SOURCE:?set BL_SOURCE to the existing data workspace}"
PY="${BL_PYTHON:-python3}"
export PYTHONPATH="$PWD/pipelines/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
export BL_PROJ="${BL_PROJ:-$D/tools/proj}"
P="$PWD/data/quality/pilot"
T="$PWD/data/tiles/quality"
O="$D/data/raw/mesh/tum-delit/3912_58200_-002/Mesh_3912_58200_-002.obj"
L="$D/data/raw/lod2/LoD2_33_391_5820_1_BE.xml"
TREE="$D/data/tiles/innenstadt-trees/row_5820014"
mkdir -p "$P/v2" "$T"
with_proj() {
  "$PY" -c 'import importlib, os, sys, pyproj; pyproj.datadir.append_data_dir(os.environ["BL_PROJ"]); importlib.import_module("berlin_lab_pipeline."+sys.argv[1]).main(sys.argv[2:])' "$@"
}
for kind in raw delit; do
  src=tum
  if [[ "$kind" == delit ]]; then src=tum-delit; fi
  if [[ ! -f "$T/$kind/tileset.json" ]]; then
    with_proj texture_lod "$D/data/raw/mesh/$src/3912_58200_-002/$(basename "$O")" \
      --out "$T/$kind" --levels 4 --leaf-scale 1 --quality 96 --pad 8 --meshopt
  fi
done
"$PY" -m berlin_lab_pipeline.quality_pilot --obj "$O" --bank "$D/bank/bank.json" \
  --align "$D/align/align.jsonl" --meta "$D/photos/meta.jsonl" --out "$P" --lod2 "$L" \
  --trees "$TREE/trees.json"
"$PY" -m berlin_lab_pipeline.hybrid shell "$O" --views "$P/reference" --lod2 "$L" \
  --canopy "$P" --out "$P/v2" --preserve-buildings --min-piece 1 --fill-res .6
for kind in clean photo; do
  V="$P/reference"; extra=()
  if [[ "$kind" == photo ]]; then V="$P/photo"; extra=(--real-photos --select); fi
  "$PY" -m berlin_lab_pipeline.hybrid bake "$O" --views "$V" --shell "$P/v2/hybrid-shell.npz" \
    --canopy "$P" --out "$P/v2/$kind-mesh" --texel .06 --max-size 4096 ${extra[@]+"${extra[@]}"}
  with_proj convert_obj "$P/v2/$kind-mesh/$(basename "$O")" --out "$T/$kind-v2" --meshopt
  "$PY" -m berlin_lab_pipeline.hybrid clip "$T/$kind-v2/tileset.json" --views "$V" \
    --companion trees=../trees/tileset.json
  "$PY" -c 'import json,sys; from pathlib import Path; p=Path(sys.argv[1]); d=json.loads(p.read_text()); d["extras"]["companions"][0]["clipToPatch"]=True; p.write_text(json.dumps(d,indent=2))' "$T/$kind-v2/tileset.json"
  if [[ "$kind" == photo ]]; then
    "$PY" -c 'import json,sys; from pathlib import Path; m=json.loads(Path(sys.argv[1]).read_text()); Path(sys.argv[2]).write_text(json.dumps({"note":"Pilot; photos projected and colour-adjusted, original licenses remain applicable.", "sources":m["photo_sources"]},indent=2,ensure_ascii=False))' "$P/v2/$kind-mesh/build-manifest-hybrid.json" "$T/$kind-v2/photo-sources.json"
  fi
done
[[ -e "$T/trees" ]] || ln -s "$TREE/tiles/391242_5820014/near" "$T/trees"
[[ -e "$T/production" ]] || ln -s "$D/data/tiles/innenstadt-ktx2/3912_58200_-002" "$T/production"
[[ -e apps/web/public/tiles ]] || ln -s "$PWD/data/tiles" apps/web/public/tiles
