"""bl-water on a made-up canal: 20 m wide, quay 2 m above the water, one bridge."""

import numpy as np

from berlin_lab_pipeline import water as w

BBOX = [390858.4, 5819629.6, 390958.4, 5819729.6]
CENTRE = np.array([390900.0, 5819680.0, 0.0])
RING = [[390800, 5819670], [391000, 5819670], [391000, 5819690], [390800, 5819690],
        [390800, 5819670]]
FEATURE = {"geometry": {"type": "Polygon", "coordinates": [RING]}, "properties": {"gewname": "K"}}


def scene():
    rng = np.random.default_rng(1)
    xy = rng.uniform(BBOX[:2], BBOX[2:], (120_000, 2))
    wet = (xy[:, 1] > 5819670) & (xy[:, 1] < 5819690)
    bridge = (xy[:, 0] > 390900) & (xy[:, 0] < 390910)
    z = np.where(wet, 30.0, 32.0)
    z[bridge & wet] = 34.0
    cls = np.where(bridge & wet, 17, 2)
    p = np.column_stack([xy, z]) - CENTRE
    return {"x": p[:, 0], "y": p[:, 1], "z": p[:, 2], "cls": cls}


def area():
    polys, extra = w.survey(w.clip_polygons([FEATURE], BBOX), scene(), CENTRE, BBOX)
    doc = {"clip": BBOX, "polygons": polys}
    return doc, extra


def test_level_and_quay_come_from_the_laser():
    doc, _ = area()
    (p,) = doc["polygons"]
    assert p["level"] == 30.0
    np.testing.assert_allclose(p["shore"][0]["top"], 32.0, atol=0.05)


def test_sheet_goes_and_bridge_stays():
    doc, extra = area()
    x, y = np.meshgrid(np.arange(BBOX[0], BBOX[2], 5.0), np.arange(BBOX[1], BBOX[3], 5.0))
    lo = np.column_stack([x.ravel(), y.ravel()])

    def sheet(lo, z):
        a, b, c, d = (np.column_stack([lo + o, np.full(len(lo), z)])
                      for o in ([0, 0], [5, 0], [5, 5], [0, 5]))
        return np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])

    # Like the photomesh: one sheet at quay height across everything, plus the bridge deck.
    on = (lo[:, 0] >= 390902) & (lo[:, 0] <= 390905) & (lo[:, 1] > 5819669) & (lo[:, 1] < 5819685)
    tri = np.concatenate([sheet(lo, 32.0), sheet(lo[on], 34.0)])
    grid = extra["grid"]
    mask = grid.polygon(doc["polygons"][0]["rings"])
    level = np.where(mask, 30.0, np.nan)
    left, uv, gone = w.take_out(tri, np.zeros((*tri.shape[:2], 2)), doc, extra["decks"], grid,
                                mask, level)
    mid = left.mean(axis=1)
    wet = (mid[:, 1] > 5819670.6) & (mid[:, 1] < 5819689.4)
    assert len(uv) == len(left)
    assert not (wet & (mid[:, 2] < 33)).any()
    assert (wet & (mid[:, 2] > 33)).any()
    assert abs(gone - 2000) < 60


def test_surfaces_face_the_viewer_and_stop_at_the_box():
    doc, _ = area()
    box = (BBOX[0], BBOX[1], BBOX[0] + 50, BBOX[3])
    wet, quay, uv = w.surfaces(doc, box)
    n = np.cross(wet[:, 1] - wet[:, 0], wet[:, 2] - wet[:, 0])
    assert (n[:, 2] > 0).all() and abs(n[:, 2].sum() / 2 - 1000) < 1
    m = np.cross(quay[:, 1] - quay[:, 0], quay[:, 2] - quay[:, 0])
    steep = np.abs(m[:, 2]) < 1e-6
    south = quay[:, :, 1].mean(axis=1) < 5819680
    assert (m[steep & south, 1] > 0).all() and (m[steep & ~south, 1] < 0).all()
    assert (m[~steep, 2] > 0).all()
    # No wall where the outline only ends at the edge of the area.
    assert (np.abs(m[steep, 0]) < 0.5 * np.abs(m[steep, 1])).all()
    assert uv[..., 0].min() > 0.5  # right half of water.jpg is stone


def test_quay_reaches_up_to_the_mesh():
    doc, _ = area()
    s = doc["polygons"][0]["shore"][0]
    q = np.asarray(s["points"]) + w.outward(np.asarray(s["points"])) * 0.4
    w.meet_mesh(doc, np.repeat(np.column_stack([q, np.full(len(q), 33.5)])[:, None], 3, axis=1))
    np.testing.assert_allclose(s["top"], 33.5)
