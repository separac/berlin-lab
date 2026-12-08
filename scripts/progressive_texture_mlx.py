"""Progressive texturing of the hybrid block with FLUX.2 Klein + Berlin LoRA (B-063).

Instead of enhancing 105 renders independently (they contradict each other and the bake
becomes a patchwork), the views are processed one after the other in the order of
`bl-hybrid bake --export-progressive`. Each FLUX input is a render of the straight hybrid
geometry showing the texture as baked so far; FLUX's output is written only to texels no
earlier view has written (see progressive.json). A colour gain from the overlap with
already written texels keeps the tone consistent. Resumable: the state is saved after
every view.

Run on the Mac mini (needs only numpy, pillow and mflux):
  uv run --python 3.12 --with mflux python progressive_texture_mlx.py PROG_DIR RENDERS OUT \
      --lora berlin-restorer-200.safetensors --prompt-file prompt.txt
PROG_DIR: export folder (atlas.npz, base.jpg, view_NNN.npz, progressive.json)
RENDERS:  original renders view_NNN.png (background outside the block)
OUT:      inputs/, outputs/, state.npz, progressive.jpg, progressive-log.json
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from detail_enhance_mlx import PROMPT, load, mlx_peak_gb, run


def bilinear(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    x = np.clip(x - 0.5, 0, w - 1.001)
    y = np.clip(y - 0.5, 0, h - 1.001)
    x0, y0 = x.astype(np.int64), y.astype(np.int64)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    a, b = img[y0, x0], img[y0, x0 + 1]
    c, d = img[y0 + 1, x0], img[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def render(texmap: np.ndarray, colour: np.ndarray, background: np.ndarray) -> np.ndarray:
    img = background.copy()
    hit = texmap >= 0
    img[hit] = colour[texmap[hit]]
    return img


def gain_from_overlap(enh: np.ndarray, inp: np.ndarray, texmap: np.ndarray,
                      written: np.ndarray) -> np.ndarray:
    """Per-channel gain that maps FLUX's colours back onto the already written ones."""
    m = texmap >= 0
    m[m] = written[texmap[m]]
    if m.sum() < 5000:
        return np.ones(3, dtype=np.float32)
    g = np.median(inp[m], axis=0) / np.maximum(np.median(enh[m], axis=0), 1e-3)
    return np.clip(g, 0.8, 1.25).astype(np.float32)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("prog", type=Path)
    p.add_argument("renders", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--lora", type=Path)
    p.add_argument("--lora-scale", type=float, default=1.0)
    p.add_argument("--prompt-file", type=Path)
    p.add_argument("--steps", type=int, default=4)
    p.add_argument("--size", type=int, default=1024)
    p.add_argument("--quantize", type=int, default=8)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--limit", type=int, default=0, help="stop after N views (trial)")
    args = p.parse_args()
    args.prompt = args.prompt_file.read_text().strip() if args.prompt_file else PROMPT
    args.base = False

    doc = json.loads((args.prog / "progressive.json").read_text())
    atlas = np.load(args.prog / "atlas.npz")
    ys, xs = atlas["ys"].astype(np.int64), atlas["xs"].astype(np.int64)
    (args.out / "inputs").mkdir(parents=True, exist_ok=True)
    (args.out / "outputs").mkdir(parents=True, exist_ok=True)
    state = args.out / "state.npz"
    if state.exists():
        st = np.load(state)
        colour, written, done = st["colour"], st["written"], list(st["done"])
    else:
        colour = atlas["colour"].astype(np.float32) / 255.0
        written = np.zeros(len(ys), dtype=bool)
        done = []
    log_path = args.out / "progressive-log.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {"views": []}
    log["params"] = {k: str(v) for k, v in vars(args).items()}

    t0 = time.time()
    model = load("flux2", args)
    print(f"model loaded {time.time() - t0:.0f}s", flush=True)
    n = 0
    for entry in doc["order"]:
        name = entry["name"]
        if name in done:
            continue
        if args.limit and n >= args.limit:
            break
        t = time.time()
        d = np.load(args.prog / f"{name}.npz")
        texmap = d["texmap"]
        bg = np.asarray(Image.open(args.renders / f"{name}.png").convert("RGB"),
                        dtype=np.float32) / 255.0
        if bg.shape[:2] != texmap.shape:
            bg = np.asarray(Image.fromarray((bg * 255).astype(np.uint8)).resize(
                texmap.shape[::-1]), dtype=np.float32) / 255.0
        inp = render(texmap, colour, bg)
        src = args.out / "inputs" / f"{name}.png"
        Image.fromarray((inp * 255 + 0.5).astype(np.uint8)).save(src)
        img = run("flux2", model, src, args)
        img.save(str(args.out / "outputs" / f"{name}.png"))
        img = getattr(img, "image", img)  # newer mflux returns a GeneratedImage wrapper
        enh = np.asarray(img.convert("RGB").resize(texmap.shape[::-1], Image.LANCZOS),
                         dtype=np.float32) / 255.0
        g = gain_from_overlap(enh, inp, texmap, written)
        ii = d["write"]
        if len(ii):
            colour[ii] = np.clip(bilinear(enh, d["px"], d["py"]) * g, 0, 1)
            written[ii] = True
        done.append(name)
        n += 1
        np.savez(state, colour=colour, written=written, done=np.array(done))
        log["views"].append({"name": name, "writes": len(ii), "gain": g.round(3).tolist(),
                             "seconds": round(time.time() - t, 1)})
        log["mlx_peak_gb"] = round(mlx_peak_gb(), 2)
        log_path.write_text(json.dumps(log, indent=1))
        print(f"{len(done)}/{len(doc['order'])} {name} writes {len(ii)} gain {g.round(2)} "
              f"{time.time() - t:.0f}s", flush=True)

    base = np.asarray(Image.open(args.prog / "base.jpg").convert("RGB")).copy()
    base[ys, xs] = (colour * 255 + 0.5).astype(np.uint8)
    Image.fromarray(base).save(args.out / "progressive.jpg", quality=93)
    log["written_share"] = round(float(written.mean()), 4)
    log["total_seconds"] = round(time.time() - t0, 1)
    log_path.write_text(json.dumps(log, indent=1))
    print(f"done, written {written.mean():.1%}", flush=True)


if __name__ == "__main__":
    main()
