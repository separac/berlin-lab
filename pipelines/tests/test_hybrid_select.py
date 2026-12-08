import numpy as np

from berlin_lab_pipeline.hybrid import level_seams, select_views


def test_select_views_smooths_towards_neighbours():
    # strip of 4 faces sharing corners; face 2 slightly prefers view 1, the rest view 0
    faces = np.array([[0, 1, 2], [1, 2, 3], [2, 3, 4], [3, 4, 5]])
    score = np.array([[1.0, 0.1], [1.0, 0.2], [0.9, 1.0], [1.0, 0.3]])
    assert select_views(score, faces, iters=0).tolist() == [0, 0, 1, 0]
    assert select_views(score, faces, iters=5, weight=0.5).tolist() == [0, 0, 0, 0]


def test_select_views_keeps_unseen_faces():
    faces = np.array([[0, 1, 2], [3, 4, 5]])
    score = np.array([[0.0, 0.0], [0.2, 0.5]])
    assert select_views(score, faces).tolist()[1] == 1


def test_level_seams_matches_mean():
    sel = np.full((100, 3), 0.4)
    view = np.zeros(100, dtype=int)
    blend = np.full((100, 3), 0.5)
    out = level_seams(sel, view, blend, np.ones(100, bool))
    assert np.allclose(out, 0.5)


def test_progressive_order_claims_faces_once():
    import numpy as np

    from berlin_lab_pipeline.hybrid import progressive_order

    score = np.array([[1.0, 0.2, 0.0], [0.9, 1.0, 0.0], [0.0, 0.1, 0.0], [0.0, 0.0, 0.0]])
    order, pos = progressive_order(score, np.ones(4), share=0.5)
    assert sorted(order) == [0, 1, 2]
    assert order[0] == 0  # claims faces 0 and 1
    assert pos[0] == 0 and pos[1] == 0
    assert pos[2] == order.index(1)
    assert pos[3] == 0  # unseen face
