import numpy as np

from berlin_lab_pipeline.photomesh_trees import in_polygon, near_polygon


def test_protects_building_footprints_and_close_facades():
    footprint = np.array(
        [[392800, 5821950], [392810, 5821950], [392810, 5821960], [392800, 5821960]]
    )
    points = np.array(
        [[392805, 5821955], [392810.4, 5821955], [392811.2, 5821955], [392825, 5821955]]
    )
    assert in_polygon(points, footprint).tolist() == [True, False, False, False]
    assert near_polygon(points, footprint, 0.7).tolist() == [True, True, False, False]
