"""AI enhancement of rendered block views on the Mac mini (B-057, step 2 of bl-detail).

Runs MLX models through mflux on Apple Silicon. Each input view_NNN.png gets an
output with the same name in the output folder, which ``bl-detail bake
--enhanced`` reads (other sizes are fine, cameras are scaled).

Models:
  seedvr2  SeedVR2 3B, one-step diffusion restoration/upscaling, no prompt;
           faithful to the input, adds fine detail.
  flux2    FLUX.2 Klein 4B edit (4 steps, 8 bit) with a fixed prompt; more
           generative, may move or invent details.

  flux2 + --lora  the same with the Berlin restorer LoRA (B-060, scripts/restorer_mac.sh).

Usage (no install needed besides uv):
  uv run --python 3.12 --with mflux python detail_enhance_mlx.py seedvr2 views/ out-seedvr2/
  uv run --python 3.12 --with mflux python detail_enhance_mlx.py flux2 views/ out-flux2/ --limit 4

A log with seconds per image and peak memory goes to <out>/enhance-log.json.
"""

from __future__ import annotations

import argparse
import json
import platform
import resource
import time
from importlib.metadata import version
from pathlib import Path

PROMPT = (
    "Turn this blurry 3D city render into a sharp, high-resolution aerial photograph of the "
    "same place. Keep exactly the same buildings, geometry, camera angle, layout and colours. "
    "Add crisp, realistic architectural detail: stone and plaster texture, window frames and "
    "glass, cornices, columns, roof tiles and sheet metal, paving stones, leaves. No new "
    "objects, no text, no people."
)


def peak_gb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9  # bytes on macOS


def mlx_peak_gb() -> float:
    """Peak of MLX (Metal) memory; ru_maxrss misses GPU allocations."""
    import mlx.core as mx

    return mx.get_peak_memory() / 1e9


def load(model: str, args: argparse.Namespace):
    from mflux.models.common.config import ModelConfig

    if model == "seedvr2":
        from mflux.models.seedvr2 import SeedVR2

        cfg = ModelConfig.seedvr2_7b() if args.big else ModelConfig.seedvr2_3b()
        return SeedVR2(model_config=cfg)
    from mflux.models.flux2.variants import Flux2KleinEdit

    cfg = ModelConfig.flux2_klein_base_4b() if args.base else ModelConfig.flux2_klein_4b()
    kw = {"model_config": cfg, "quantize": args.quantize}
    if args.lora:  # B-060: Berlin restorer LoRA trained with mflux-train
        kw |= {"lora_paths": [str(args.lora)], "lora_scales": [args.lora_scale]}
    try:
        return Flux2KleinEdit(**kw)
    except TypeError:
        if args.lora:
            raise
        return Flux2KleinEdit(model_config=cfg)


def run(model_name: str, model, src: Path, args: argparse.Namespace):
    if model_name == "seedvr2":
        return model.generate_image(seed=args.seed, image_path=str(src),
                                    resolution=args.resolution, softness=args.softness)
    kw = {"seed": args.seed, "prompt": args.prompt, "image_paths": [str(src)],
          "num_inference_steps": args.steps}
    from PIL import Image

    w, h = Image.open(src).size  # keep the input's aspect ratio (holdout photos are not square)
    s = args.size / max(w, h)
    width, height = round(w * s / 16) * 16, round(h * s / 16) * 16
    try:
        return model.generate_image(**kw, width=width, height=height)
    except TypeError:
        return model.generate_image(**kw)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("model", choices=["seedvr2", "flux2"])
    p.add_argument("views", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--limit", type=int, default=0, help="only the first N views (trial)")
    p.add_argument("--only", nargs="*", help="view names, e.g. view_024 view_051")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--resolution", default="2048", help="seedvr2: short side or 2x")
    p.add_argument("--softness", type=float, default=0.3, help="seedvr2: 0 faithful .. 1 soft")
    p.add_argument("--big", action="store_true", help="seedvr2: 7B instead of 3B")
    p.add_argument("--steps", type=int, default=4, help="flux2")
    p.add_argument("--size", type=int, default=1024, help="flux2 output size")
    p.add_argument("--quantize", type=int, default=8, help="flux2")
    p.add_argument("--prompt", default=PROMPT)
    p.add_argument("--prompt-file", type=Path, help="flux2: read the prompt from a file")
    p.add_argument("--lora", type=Path, help="flux2: LoRA weights (.safetensors), B-060")
    p.add_argument("--lora-scale", type=float, default=1.0)
    p.add_argument("--base", action="store_true",
                   help="flux2: undistilled Klein base 4B (use about 24 steps)")
    p.add_argument("--glob", default="view_*.png", help="input file pattern")
    args = p.parse_args()
    if args.resolution.isdigit():
        args.resolution = int(args.resolution)

    if args.prompt_file:
        args.prompt = args.prompt_file.read_text().strip()
    files = sorted(f for f in args.views.glob(args.glob) if "_depth" not in f.name)
    if args.only:
        files = [f for f in files if f.stem in set(args.only)]
    if args.limit:
        files = files[: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    model = load(args.model, args)
    log = {"model": args.model, "mflux": version("mflux"), "machine": platform.platform(),
           "params": {k: v for k, v in vars(args).items() if k not in ("views", "out")},
           "load_seconds": round(time.time() - t0, 1), "images": []}
    for f in files:
        dst = args.out / f.name
        if dst.exists():
            continue
        t = time.time()
        img = run(args.model, model, f, args)
        img.save(str(dst))
        log["images"].append({"name": f.stem, "seconds": round(time.time() - t, 1)})
        log["peak_gb"] = round(peak_gb(), 2)
        log["mlx_peak_gb"] = round(mlx_peak_gb(), 2)
        (args.out / "enhance-log.json").write_text(json.dumps(log, indent=1, default=str))
        print(f"{f.stem} {time.time() - t:.1f}s mlx peak {mlx_peak_gb():.1f} GB", flush=True)
    log["total_seconds"] = round(time.time() - t0, 1)
    (args.out / "enhance-log.json").write_text(json.dumps(log, indent=1, default=str))


if __name__ == "__main__":
    main()
