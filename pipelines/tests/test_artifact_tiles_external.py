import json
import struct

from berlin_lab_pipeline.artifact_tiles import convert_tileset


def _glb() -> bytes:
    doc = json.dumps({"asset": {"version": "2.0"}}).encode()
    doc += b" " * (-len(doc) % 4)
    return struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(doc)) + struct.pack(
        "<II", len(doc), 0x4E4F534A) + doc


def test_external_tilesets_keep_their_folder(tmp_path):
    src = tmp_path / "src"
    for t in ("a", "b"):
        (src / t).mkdir(parents=True)
        (src / t / "c.glb").write_bytes(_glb())
        (src / t / "tileset.json").write_text(json.dumps(
            {"asset": {"version": "1.1"}, "geometricError": 1,
             "root": {"geometricError": 0, "content": {"uri": "c.glb"}}}))
    (src / "root.json").write_text(json.dumps(
        {"asset": {"version": "1.1"}, "geometricError": 1,
         "root": {"geometricError": 1, "children": [
             {"geometricError": 1, "content": {"uri": "a/tileset.json"}},
             {"geometricError": 1, "content": {"uri": "b/tileset.json"}}]}}))
    out = tmp_path / "out"
    convert_tileset(src / "root.json", out)
    assert (out / "a" / "tileset.json").exists() and (out / "b" / "c.json").exists()
    sub = json.loads((out / "a" / "tileset.json").read_text())
    assert sub["root"]["content"]["uri"] == "c.json"
