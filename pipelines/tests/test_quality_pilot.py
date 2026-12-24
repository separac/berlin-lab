import pytest

pytest.importorskip("scipy")

from berlin_lab_pipeline.quality_pilot import select_photos  # noqa: E402


def test_photo_selection_filters_old_unlicensed_and_unaligned():
    base = {"ok": True, "inliers": 130, "err": 2.2, "cam": {"pos": [0, 0, 35]}}
    meta = {"date": "2022-01-02", "author": "Photographer", "url": "https://example.com/p",
            "license": "CC BY 4.0"}
    rows = [dict(base, file=f"{i}.jpg") for i in range(5)]
    rows[1]["inliers"] = 20
    rows[2]["err"] = 5
    photos = {row["file"]: dict(meta) for row in rows}
    photos["3.jpg"]["date"] = "1900-01-01"
    photos["4.jpg"]["license"] = "All rights reserved"
    selected = select_photos(rows, photos, 12)
    assert [row["file"] for row, _ in selected] == ["0.jpg"]
