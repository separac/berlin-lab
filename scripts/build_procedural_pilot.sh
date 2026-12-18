#!/usr/bin/env bash
# Local experiment, reuses existing data and writes only the selected block.
set -euo pipefail
cd "$(dirname "$0")/.."
D="${BL_SOURCE:?set BL_SOURCE to the existing data workspace}"
PY="${BL_PYTHON:-python3}"
export PYTHONPATH="$PWD/pipelines/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
export BL_PROJ="${BL_PROJ:-$D/tools/proj}"
T="$PWD/data/tiles/procedural-pilot"
L="$D/data/raw/lod2"
TREE="$D/data/tiles/innenstadt-trees"
R="$D/data/raw/mesh"
ID=3926_58218_-002
with_proj() {
  "$PY" -c 'import importlib, os, sys, pyproj; pyproj.datadir.append_data_dir(os.environ["BL_PROJ"]); mod=importlib.import_module("berlin_lab_pipeline."+sys.argv[1]); sys.argv=sys.argv[1:]; mod.main()' "$@"
}
with_proj procedural_city "$L/LoD2_33_392_5821_1_BE.xml" "$L/LoD2_33_392_5822_1_BE.xml" \
  --polygon 392748 5821903 392857 5822055 392925 5822013 392845 5821856 \
  --trees "$TREE/row_5821550/trees.json" "$TREE/row_5821934/trees.json" \
  --roof-obj "$R/tum-delit/$ID/Mesh_$ID.obj" --out "$T" --meshopt
if [[ ! -f "$T/original/tileset.json" ]]; then
  with_proj convert_obj "$R/tum/$ID/Mesh_$ID.obj" --out "$T/original" --max-texture 4096
fi
[[ -e apps/web/public/tiles ]] || ln -s "$PWD/data/tiles" apps/web/public/tiles
with_proj photomesh_trees --obj "$R/tum/$ID/Mesh_$ID.obj" \
  --gml "$L/LoD2_33_392_5821_1_BE.xml" "$L/LoD2_33_392_5822_1_BE.xml" \
  --polygon 392748 5821903 392857 5822055 392925 5822013 392845 5821856 \
  --trees "$TREE/row_5821550/trees.json" "$TREE/row_5821934/trees.json" --out "$T/preserved"
"$PY" -m berlin_lab_pipeline.audit_block_heights --obj "$R/tum/$ID/Mesh_$ID.obj" \
  --gml "$L/LoD2_33_392_5821_1_BE.xml" "$L/LoD2_33_392_5822_1_BE.xml" \
  --polygon 392748 5821903 392857 5822055 392925 5822013 392845 5821856 \
  --out "$T/height-audit.json"
