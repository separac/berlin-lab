from types import SimpleNamespace

import pytest

from berlin_lab_pipeline import facade_sources as sources


def test_bbox_includes_edge_but_not_north_of_block():
    bbox = (13.4185, 52.5360, 13.4215, 52.5383)
    assert sources.in_bbox((13.4185, 52.5360), bbox)
    assert not sources.in_bbox((13.4202, 52.5397), bbox)


def test_preview_preserves_attribution_and_does_not_claim_pose(tmp_path, monkeypatch):
    metadata = {
        "LicenseShortName": {"value": "CC BY-SA 4.0"},
        "LicenseUrl": {"value": "https://example.test/license"},
        "Artist": {"value": "Test author"},
    }
    page = {"pageid": 123, "title": "File:Test.jpg", "imageinfo": [{
        "descriptionurl": "https://example.test/file",
        "url": "https://example.test/original.jpg",
        "thumburl": "https://example.test/preview.jpg",
        "width": 4000, "height": 3000, "extmetadata": metadata,
    }]}
    record = sources.photo_record(page, {"lat": 52.537, "lon": 13.42})
    monkeypatch.setattr(sources.shutil, "disk_usage", lambda _: SimpleNamespace(free=30 * 1024**3))
    monkeypatch.setattr(sources, "read_url", lambda *args: b"\xff\xd8\xffmock")
    sources.download_preview(record, tmp_path)
    assert record["creator_html"] == "Test author"
    assert record["license"] == "CC BY-SA 4.0"
    assert record["geotag_is_camera_pose"] is False
    assert record["review_status"] == "unreviewed"
    assert (tmp_path / "commons-123.jpg").exists()


def test_never_download_without_attribution_or_disk_space(tmp_path, monkeypatch):
    record = {"preview_url": "https://example.test/p.jpg", "license": None, "creator_html": "Author"}
    monkeypatch.setattr(sources, "read_url", lambda *args: pytest.fail("Unexpected download"))
    with pytest.raises(ValueError, match="attribution"):
        sources.download_preview(record, tmp_path)
    record["license"] = "CC BY-SA 4.0"
    monkeypatch.setattr(sources.shutil, "disk_usage", lambda _: SimpleNamespace(free=10 * 1024**3))
    with pytest.raises(ValueError, match="space"):
        sources.download_preview(record, tmp_path)
