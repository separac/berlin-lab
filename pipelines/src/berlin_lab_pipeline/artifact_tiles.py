"""Copy a tileset for hosts that serve only common web types (claude.ai artifacts).

Every GLB content becomes a glTF JSON file named ``.json`` whose binary chunk
(geometry and JPEG textures) is inlined as a base64 data URI, so one tile stays
one file. Tileset JSON files are copied with their content URIs rewritten;
external tilesets referenced by a tileset are followed.

Usage:
  bl-artifact-tiles ~/berlin-lab-data/tiles/tum-3912_58200/lod/tileset.json \\
      --out apps/web/dist-artifact/tiles/tum-3912_58200/lod
"""

from __future__ import annotations

import argparse
import base64
import json
import struct
from pathlib import Path


def glb_to_gltf_json(glb: bytes) -> bytes:
    """GLB bytes -> glTF JSON bytes with the BIN chunk as data URI of buffer 0."""
    magic, version, _length = struct.unpack_from("<III", glb, 0)
    if magic != 0x46546C67 or version != 2:
        raise ValueError("not a glTF 2.0 binary")
    offset, doc, binary = 12, None, b""
    while offset < len(glb):
        chunk_len, chunk_type = struct.unpack_from("<II", glb, offset)
        data = glb[offset + 8:offset + 8 + chunk_len]
        if chunk_type == 0x4E4F534A:  # JSON
            doc = json.loads(data.decode("utf-8"))
        elif chunk_type == 0x004E4942:  # BIN
            binary = data
        offset += 8 + chunk_len
    if doc is None:
        raise ValueError("GLB without JSON chunk")
    buffers = doc.get("buffers", [])
    if buffers and "uri" not in buffers[0]:
        buffers[0]["uri"] = ("data:application/octet-stream;base64,"
                             + base64.b64encode(binary).decode("ascii"))
    return json.dumps(doc, separators=(",", ":")).encode("utf-8")


def _walk(tile: dict):
    yield tile
    for child in tile.get("children") or []:
        yield from _walk(child)


def convert_tileset(src: Path, out: Path, name: str | None = None) -> dict:
    """Convert ``src`` (tileset JSON) into ``out``; content paths keep their layout."""
    src = src.resolve()
    ts = json.loads(src.read_text(encoding="utf-8"))
    files = bytes_out = 0
    for tile in _walk(ts["root"]):
        content = tile.get("content")
        if not content:
            continue
        uri = content["uri"]
        if uri.endswith(".json"):  # external tileset
            sub = convert_tileset(src.parent / uri, out / Path(uri).parent, Path(uri).name)
            files += sub["files"]
            bytes_out += sub["bytes"]
            continue
        if not uri.endswith(".glb"):
            continue
        new_uri = uri[:-4] + ".json"
        dst = out / new_uri
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(glb_to_gltf_json((src.parent / uri).read_bytes()))
        content["uri"] = new_uri
        files += 1
        bytes_out += dst.stat().st_size
    out.mkdir(parents=True, exist_ok=True)
    target = out / (name or src.name)
    target.write_text(json.dumps(ts, separators=(",", ":")) + "\n", encoding="utf-8")
    return {"tileset": str(target), "files": files + 1, "bytes": bytes_out + target.stat().st_size}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("tileset", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    for t in a.tileset:
        print(json.dumps(convert_tileset(t, a.out)))


if __name__ == "__main__":
    main()
