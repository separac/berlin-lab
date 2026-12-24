import numpy as np
import pytest

from berlin_lab_pipeline import sun_scene as ss


@pytest.fixture(scope="module")
def chain():
    from berlin_lab_pipeline.georef import build_chain

    try:
        return build_chain()
    except Exception as e:  # geoid grid not available offline
        pytest.skip(str(e))


def test_frame_is_upright_and_metric(chain):
    m = ss.enu_frame(chain, 391500.0, 5820000.0, 35.0)
    r = m[:3, :3]
    assert np.allclose(r.T @ r, np.eye(3), atol=1e-9) and np.linalg.det(r) == pytest.approx(1)
    p = ss.to_local(chain, m, [391500.0, 391600.0], [5820000.0] * 2, [35.0, 45.0])
    assert np.allclose(p[0], 0, atol=1e-6)
    # 100 m along the UTM grid is 100 m east, turned by the meridian convergence of 1.3 degrees.
    assert p[1, 0] == pytest.approx(99.97, abs=0.1) and abs(p[1, 1]) == pytest.approx(2.2, abs=0.3)
    assert p[1, 2] == pytest.approx(10, abs=0.05)


def test_tree_rows_carry_base_top_and_season(chain):
    m = ss.enu_frame(chain, 391500.0, 5820000.0, 35.0)
    trees = [{"x": 391500.0, "y": 5820010.0, "ground": 36.0, "height": 12.0, "crown_base": 3.0,
              "crown_radius": 4.0, "conifer": False},
             {"x": 391510.0, "y": 5820000.0, "ground": 35.0, "height": 10.0, "crown_radius": 2.0,
              "conifer": True}]
    d = ss.tree_document(trees, chain, m, {})
    rows = [dict(zip(d["columns"], r, strict=True)) for r in d["trees"]]
    got = [rows[0][k] for k in ("ground", "crown_base", "top")]
    assert got == pytest.approx([1, 4, 13], abs=0.05)
    assert rows[1]["crown_base"] == pytest.approx(3.5, abs=0.05)
    assert [r["deciduous"] for r in rows] == [1, 0]
