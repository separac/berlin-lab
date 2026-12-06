#!/usr/bin/env bash
# Berlin restorer (B-060) on the Mac mini: photos -> aligned pairs -> LoRA -> enhanced views.
#
# Stages (run one at a time or all in order):
#   setup | bank | align | pairs | train | holdout | evaluate | views
#
# Environment (defaults match Caspar's Mac mini layout):
#   WORK   working folder            (~/Documents/test/berlin-restorer)
#   OBJ    de-shadowed tile OBJ       (bl-delight-geo output of Mesh_3912_58200_-002)
#   VIEWS  folder with views/ and views.json from bl-detail views (B-057)
#   CROP   block in UTM33             ("391265 5820120 391385 5820235")
#
# Raw data, weights and outputs stay in $WORK (never in git).
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${WORK:-$HOME/Documents/test/berlin-restorer}"
VIEWS="${VIEWS:-$HOME/Documents/test/berlin-lab-detail}"
CROP="${CROP:-391265 5820120 391385 5820235}"
OBJ="${OBJ:?set OBJ to the de-shadowed tile OBJ}"
VENV="$WORK/.venv"
PY="$VENV/bin/python"
MFLUX="uv run --python 3.12 --with mflux"

stage="${1:?stage: setup|bank|align|pairs|train|holdout|evaluate|views}"
mkdir -p "$WORK"
cd "$WORK"

case "$stage" in
setup)
  uv venv --python 3.12 "$VENV"
  uv pip install --python "$PY" -e "$REPO/pipelines[restorer]" torch kornia lpips
  ;;
bank)
  "$VENV/bin/bl-restorer" bank "$OBJ" --crop $CROP --out "$WORK/bank" --step 8
  ;;
align)
  # LightGlue + DINOv2 retrieval when torch works, SIFT + GPS otherwise.
  if "$PY" -c "import kornia, torch" 2>/dev/null; then
    "$VENV/bin/bl-restorer" align "$OBJ" --bank "$WORK/bank" --photos "$WORK/photos" \
      --out "$WORK/align" --matcher lightglue --retrieval dinov2 --candidates 24
  else
    "$VENV/bin/bl-restorer" align "$OBJ" --bank "$WORK/bank" --photos "$WORK/photos" \
      --out "$WORK/align" --candidates 24
  fi
  ;;
pairs)
  "$VENV/bin/bl-restorer" pairs "$OBJ" --align "$WORK/align" --photos "$WORK/photos" \
    --out "$WORK/pairs" --size 1024 --holdout 20
  ;;
train)
  # Config: $WORK/train.json, based on mflux's own example for flux2-klein-base-4b edit
  # training (data = $WORK/pairs/train, *_in.png / *_out.png / *_in.txt).
  $MFLUX mflux-train --config "$WORK/train.json" 2>&1 | tee "$WORK/train.log"
  ;;
holdout)
  LORA="${LORA:?set LORA to the trained .safetensors}"
  for v in flux2 flux2-berlin; do
    extra=()
    [ "$v" = flux2-berlin ] && extra=(--lora "$LORA" --prompt-file "$WORK/pairs/prompt.txt")
    $MFLUX python "$REPO/scripts/detail_enhance_mlx.py" flux2 "$WORK/pairs/holdout" \
      "$WORK/holdout-$v" --glob "*_in.png" ${extra[@]+"${extra[@]}"}
  done
  ;;
evaluate)
  "$VENV/bin/bl-restorer" evaluate --holdout "$WORK/pairs/holdout" \
    --variant flux2="$WORK/holdout-flux2" --variant flux2-berlin="$WORK/holdout-flux2-berlin" \
    --out "$WORK/evaluate.json"
  ;;
views)
  LORA="${LORA:?set LORA to the trained .safetensors}"
  $MFLUX python "$REPO/scripts/detail_enhance_mlx.py" flux2 "$VIEWS/views" \
    "$WORK/out-flux2-berlin" --lora "$LORA" --prompt-file "$WORK/pairs/prompt.txt" 2>&1 \
    | tee "$WORK/views.log"
  ;;
*)
  echo "unknown stage $stage" >&2
  exit 2
  ;;
esac
