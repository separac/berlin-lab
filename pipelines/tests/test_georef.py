import math

import pytest
from pyproj import Transformer

from berlin_lab_pipeline.georef import (
    BallparkTransformationError,
    PassPoint,
    build_chain,
    compare,
    gate,
)


def _meridian_arc(lat_deg: float) -> float:
    """GRS80 meridian arc length (Helmert series), independent of PROJ."""
    a, f = 6378137.0, 1 / 298.257222101
    n = f / (2 - f)
    phi = math.radians(lat_deg)
    A = a / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
    return A * (
        phi
        - (3 * n / 2 - 9 * n**3 / 16) * math.sin(2 * phi)
        + (15 * n**2 / 16 - 15 * n**4 / 32) * math.sin(4 * phi)
        - (35 * n**3 / 48) * math.sin(6 * phi)
        + (315 * n**4 / 512) * math.sin(8 * phi)
    )


def test_utm33_central_meridian_matches_independent_formula():
    t = Transformer.from_crs("EPSG:4258", "EPSG:25833", always_xy=True)
    e, n = t.transform(15.0, 52.5)
    assert abs(e - 500000.0) < 1e-6
    assert abs(n - 0.9996 * _meridian_arc(52.5)) < 0.001


def _grid_available() -> bool:
    try:
        build_chain()
        return True
    except BallparkTransformationError:
        return False


def test_refuses_ballpark_without_grid():
    if _grid_available():
        pytest.skip("GCG2016 grid installed; nothing to refuse")
    with pytest.raises(BallparkTransformationError, match="de_bkg_gcg2016"):
        build_chain()
    assert build_chain(allow_ballpark=True).ballpark


@pytest.mark.skipif(not _grid_available(), reason="needs GCG2016 grid (pyproj sync)")
def test_geoid_separation_in_berlin_is_about_40_m():
    from berlin_lab_pipeline.georef import geoid_separation

    sep = geoid_separation(build_chain())
    assert 38.0 < sep < 42.0


def test_passpoint_stats_and_gate():
    pts = []
    for i in range(5):
        pts.append(PassPoint(f"p{i}", "mesh", 391000 + i, 5819000, 50.0))
        pts.append(PassPoint(f"p{i}", "lod2", 391000 + i + 0.3, 5819000 + 0.4, 50.2))
    r = compare(pts, "mesh", "lod2")
    assert r["n"] == 5
    assert r["horizontal_median_m"] == pytest.approx(0.5)
    assert r["vertical_abs_median_m"] == pytest.approx(0.2)
    assert gate(r)
    assert not gate(compare(pts[:8], "mesh", "lod2"))  # only 4 points
