import numpy as np

from berlin_lab_pipeline.sunhours import crown_mesh, ground_model, leaf_transmission


def test_leaf_transmission_by_season():
    assert leaf_transmission(7, conifer=False) < leaf_transmission(1, conifer=False)
    assert leaf_transmission(1, conifer=True) == leaf_transmission(7, conifer=True)


def test_crown_mesh_is_closed_and_owned():
    trees = [
        {
            "x": 0.0,
            "y": 0.0,
            "ground": 30.0,
            "height": 12.0,
            "crown_base": 4.0,
            "crown_radius": 3.0,
        },
        {
            "x": 10.0,
            "y": 0.0,
            "ground": 30.0,
            "height": 1.0,
            "crown_base": 0.8,
            "crown_radius": 1.0,
        },
    ]
    v, f, owner = crown_mesh(trees)
    assert set(owner) == {0}  # the second crown is too flat and skipped
    assert v[:, 2].min() >= 34.0 - 1e-6 and v[:, 2].max() <= 42.0 + 1e-6
    assert np.abs(v[:, 0]).max() <= 3.0 + 1e-6
    assert f.max() < len(v)


def test_ground_model_interpolates_and_extends():
    pts = np.array([[0, 0, 30.0], [100, 0, 32.0], [0, 100, 30.0], [100, 100, 32.0]])
    gx, gy = np.meshgrid([50.0, 200.0], [50.0])
    z = ground_model(pts, gx, gy)
    assert abs(z[0, 0] - 31.0) < 0.2
    assert 30.0 <= z[0, 1] <= 32.0
