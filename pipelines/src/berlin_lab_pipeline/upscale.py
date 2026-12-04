"""AI upscaling of the finest texture level (B-055, E-AI-6).

Test whether a super-resolution model makes the close-up photo textures look
crisper than the source. Input is a tileset from ``bl-texture-lod``: its leaf
tiles already carry small atlases cut 1:1 from the full-resolution photos. Each
leaf atlas goes through Real-ESRGAN (``realesr-general-x4v3``, the small
SRVGGNetCompact model, 1.2 M parameters), is scaled back to ``--factor`` (2 by
default) and written into a copy of the leaf GLB. UVs are normalised, so the
geometry stays untouched; coarser levels are reused from the input tileset.

AI changes the data (CLAUDE.md rule 4): the result is a separate tileset whose
manifest names model and checksum, and the viewer labels it as AI variant.

No PyTorch needed: the .pth weights are read with a restricted unpickler, the
network is written as an ONNX graph and runs in ONNX Runtime (CPU anywhere,
CoreML on the Mac with ``--provider coreml``).

Usage:
  curl -LO https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth
  bl-texture-upscale ~/berlin-lab-data/tiles/tum-3912_58200/lod/tileset.json \\
      --weights realesr-general-x4v3.pth --name tileset-ai
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import pickle
import time
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

MODEL = "realesr-general-x4v3 (Real-ESRGAN, SRVGGNetCompact)"


# --- weights -----------------------------------------------------------------

class _Storage:
    def __init__(self, data: bytes, dtype):
        self.array = np.frombuffer(data, dtype=dtype)


def load_pth(path: Path) -> dict[str, np.ndarray]:
    """Tensors of a PyTorch zip checkpoint as numpy arrays, without importing torch.

    Only the classes needed to rebuild tensors are allowed (restricted unpickler).
    """
    dtypes = {"FloatStorage": np.float32, "HalfStorage": np.float16,
              "LongStorage": np.int64, "IntStorage": np.int32}
    with zipfile.ZipFile(path) as z:
        prefix = z.namelist()[0].split("/")[0]

        def rebuild(storage, offset, size, stride, *_):
            n = int(np.prod(size)) if size else 1
            arr = storage.array[offset:offset + max(n, 1)] if n else storage.array[:0]
            if not size:
                return arr.reshape(())
            itemsize = arr.itemsize
            return np.lib.stride_tricks.as_strided(
                storage.array[offset:], shape=tuple(size),
                strides=tuple(s * itemsize for s in stride)).copy()

        class Unpickler(pickle.Unpickler):
            def find_class(self, module, name):
                if module == "torch._utils" and name == "_rebuild_tensor_v2":
                    return rebuild
                if module == "collections" and name == "OrderedDict":
                    import collections
                    return collections.OrderedDict
                if module == "torch" and name in dtypes:
                    return name
                raise pickle.UnpicklingError(f"blocked: {module}.{name}")

            def persistent_load(self, pid):
                _, kind, key, _location, _numel = pid
                return _Storage(z.read(f"{prefix}/data/{key}"), dtypes[kind])

        obj = Unpickler(io.BytesIO(z.read(f"{prefix}/data.pkl"))).load()
    for key in ("params_ema", "params", "state_dict"):
        if isinstance(obj, dict) and key in obj:
            obj = obj[key]
    return {k: np.asarray(v, dtype=np.float32) for k, v in obj.items()}


# --- network -----------------------------------------------------------------

def srvgg_onnx(weights: dict[str, np.ndarray]) -> bytes:
    """SRVGGNetCompact as ONNX: conv + PReLU chain, pixel shuffle, plus upsampled input."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    idx = sorted({int(k.split(".")[1]) for k in weights if k.startswith("body.")})
    nodes, inits = [], []
    x = "input"
    scale = None
    for i in idx:
        w = weights.get(f"body.{i}.weight")
        if w is None:
            continue
        name = f"b{i}"
        if w.ndim == 4:  # conv
            inits += [numpy_helper.from_array(w, f"{name}_w"),
                      numpy_helper.from_array(weights[f"body.{i}.bias"], f"{name}_b")]
            nodes.append(helper.make_node("Conv", [x, f"{name}_w", f"{name}_b"], [name],
                                          pads=[1, 1, 1, 1]))
            out_ch = w.shape[0]
        else:  # PReLU, one slope per channel
            inits.append(numpy_helper.from_array(w.reshape(-1, 1, 1), f"{name}_a"))
            nodes.append(helper.make_node("PRelu", [x, f"{name}_a"], [name]))
        x = name
    scale = int(round(np.sqrt(out_ch / 3)))
    nodes.append(helper.make_node("DepthToSpace", [x], ["shuffled"], blocksize=scale, mode="CRD"))
    inits.append(numpy_helper.from_array(np.array([1, 1, scale, scale], np.float32), "scales"))
    nodes.append(helper.make_node("Resize", ["input", "", "scales"], ["base"], mode="nearest"))
    nodes.append(helper.make_node("Add", ["shuffled", "base"], ["output"]))
    graph = helper.make_graph(
        nodes, "srvgg",
        [helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 3, None, None])],
        [helper.make_tensor_value_info("output", TensorProto.FLOAT, [1, 3, None, None])],
        inits)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 8
    onnx.checker.check_model(model)
    return model.SerializeToString()


class Upscaler:
    def __init__(self, weights: Path, provider: str = "cpu", tile: int = 256, overlap: int = 16):
        import onnxruntime as ort

        self.model_bytes = srvgg_onnx(load_pth(weights))
        providers = {"cpu": ["CPUExecutionProvider"],
                     "coreml": ["CoreMLExecutionProvider", "CPUExecutionProvider"]}[provider]
        self.session = ort.InferenceSession(self.model_bytes, providers=providers)
        self.tile, self.overlap = tile, overlap
        self.scale = 4

    def __call__(self, img: np.ndarray) -> np.ndarray:
        """HxWx3 uint8 -> (sH)x(sW)x3 uint8, in overlapping tiles to bound memory."""
        h, w = img.shape[:2]
        s, t, o = self.scale, self.tile, self.overlap
        x = img.astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        out = np.zeros((3, h * s, w * s), np.float32)
        for y0 in range(0, h, t):
            for x0 in range(0, w, t):
                y1, x1 = min(y0 + t, h), min(x0 + t, w)
                ya, xa = max(y0 - o, 0), max(x0 - o, 0)
                yb, xb = min(y1 + o, h), min(x1 + o, w)
                r = self.session.run(None, {"input": x[:, :, ya:yb, xa:xb]})[0][0]
                out[:, (y0) * s:(y1) * s, (x0) * s:(x1) * s] = \
                    r[:, (y0 - ya) * s:(y1 - ya) * s, (x0 - xa) * s:(x1 - xa) * s]
        return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8).transpose(1, 2, 0)


# --- tileset -----------------------------------------------------------------

def _leaves(tile: dict):
    kids = tile.get("children") or []
    if not kids:
        yield tile
    for k in kids:
        yield from _leaves(k)


def upscale_tileset(tileset_path: Path, weights: Path, name: str = "tileset-ai",
                    factor: int = 2, quality: int = 88, provider: str = "cpu",
                    limit: int | None = None, meshopt: bool = False) -> dict:
    import trimesh
    from PIL import Image

    from berlin_lab_pipeline.convert_obj import meshopt_compress
    from berlin_lab_pipeline.mesh_to_splats import decode_content

    t0 = time.time()
    tileset_path = tileset_path.resolve()
    base = tileset_path.parent
    ts = json.loads(tileset_path.read_text(encoding="utf-8"))
    up = Upscaler(weights, provider)
    leaves = list(_leaves(ts["root"]))
    if limit is not None:
        leaves = leaves[:limit]
    stats, mpx_in = [], 0.0
    for i, leaf in enumerate(leaves):
        src = base / leaf["content"]["uri"]
        scene = trimesh.load(decode_content(src), file_type="glb", process=False)
        (geom,) = scene.geometry.values()
        mat = geom.visual.material
        img = np.asarray(mat.baseColorTexture.convert("RGB"))
        t1 = time.time()
        big = up(img)
        if factor != 4:
            big = np.asarray(Image.fromarray(big).resize(
                (img.shape[1] * factor, img.shape[0] * factor), Image.Resampling.LANCZOS))
        buf = io.BytesIO()
        Image.fromarray(big).save(buf, format="JPEG", quality=quality)
        buf.seek(0)
        new_img = Image.open(buf)
        new_img.load()
        mat.baseColorTexture = new_img
        uri = leaf["content"]["uri"].replace(Path(leaf["content"]["uri"]).parts[0], name, 1)
        dst = base / uri
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(scene.export(file_type="glb", include_normals=False))
        if meshopt:
            meshopt_compress(dst)
        leaf["content"]["uri"] = uri
        mpx_in += img.shape[0] * img.shape[1] / 1e6
        stats.append({"tile": uri, "texture": [big.shape[1], big.shape[0]],
                      "seconds": round(time.time() - t1, 1), "bytes": dst.stat().st_size})
        print(json.dumps(stats[-1]), f"{i + 1}/{len(leaves)}", flush=True)
    ts["asset"]["generator"] = "berlin-lab-pipeline texture_upscale"
    ts["asset"]["extras"] = {"ai": {"model": MODEL, "step": "B-055"}}
    (base / f"{name}.json").write_text(json.dumps(ts, indent=1) + "\n", encoding="utf-8")
    import onnxruntime

    seconds = time.time() - t0
    manifest = {
        "schema": "berlin-lab/build-manifest@1",
        "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "step": "texture_upscale (B-055)",
        "ai_modified": True,
        "input": {"file": tileset_path.name,
                  "sha256": hashlib.sha256(tileset_path.read_bytes()).hexdigest()},
        "model": {"name": MODEL, "file": weights.name,
                  "sha256": hashlib.sha256(weights.read_bytes()).hexdigest()},
        "parameters": {"factor": factor, "jpeg_quality": quality, "provider": provider,
                       "tile": up.tile, "overlap": up.overlap, "limit": limit},
        "tools": {"onnxruntime": onnxruntime.__version__, "numpy": np.__version__},
        "leaves": len(stats),
        "megapixels_in": round(mpx_in, 1),
        "seconds": round(seconds, 1),
        "megapixels_per_second": round(mpx_in / max(seconds, 1e-6), 3),
        "bytes": sum(s["bytes"] for s in stats),
        "tiles": stats,
    }
    (base / f"build-manifest-{name}.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                                      encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("tileset", type=Path, help="tileset.json from bl-texture-lod")
    p.add_argument("--weights", type=Path, required=True, help="realesr-general-x4v3.pth")
    p.add_argument("--name", default="tileset-ai")
    p.add_argument("--factor", type=int, default=2, choices=(2, 3, 4),
                   help="final texture enlargement of the leaves (model runs x4)")
    p.add_argument("--quality", type=int, default=88)
    p.add_argument("--provider", choices=("cpu", "coreml"), default="cpu")
    p.add_argument("--limit", type=int, default=None, help="only the first N leaves (tests)")
    p.add_argument("--meshopt", action="store_true")
    a = p.parse_args(argv)
    m = upscale_tileset(a.tileset, a.weights, a.name, a.factor, a.quality, a.provider, a.limit,
                        a.meshopt)
    print(json.dumps({k: m[k] for k in ("leaves", "megapixels_in", "seconds",
                                        "megapixels_per_second", "bytes")}, indent=2))


if __name__ == "__main__":
    main()
