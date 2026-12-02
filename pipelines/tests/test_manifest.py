import json

from berlin_lab_pipeline.manifest import add, verify


def test_add_and_verify(tmp_path):
    data = tmp_path / "data"
    (data / "raw").mkdir(parents=True)
    f = data / "raw" / "lod2.zip"
    f.write_bytes(b"abc")
    man = tmp_path / "data-manifest.json"
    e = add(f, data, man, {"source": "lod2", "crs": "EPSG:25833", "vertical": "DHHN2016",
                           "license": "dl-de-zero-2.0", "url": None})
    assert e["sha256"] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert "url" not in e
    stored = json.loads(man.read_text())
    assert list(stored["files"]) == ["raw/lod2.zip"]
    assert verify(data, man) == []
    f.write_bytes(b"abd")
    assert verify(data, man) == ["checksum differs: raw/lod2.zip"]
    f.unlink()
    assert verify(data, man) == ["missing: raw/lod2.zip"]
