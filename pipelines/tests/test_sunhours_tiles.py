import numpy as np

from berlin_lab_pipeline.sunhours_tiles import (
    NO_DATA,
    SIZE,
    halve,
    pack,
    parent,
    tiles_in,
    to_bytes,
    unpack,
)


def test_tiles_sit_on_a_fixed_raster():
    assert tiles_in((390, 380, 760, 770), 384) == [(1, 0), (1, 1), (1, 2)][:3]
    # neighbouring runs share the raster, whatever box they start from
    assert set(tiles_in((400, 400, 500, 500), 384)) <= set(tiles_in((0, 0, 900, 900), 384))


def test_pack_keeps_every_month_and_puts_north_on_top():
    img = np.arange(12 * 4 * 4).reshape(12, 4, 4).astype(np.uint8)
    out = pack(img)
    assert out.shape == (16, 4, 3)
    assert np.array_equal(unpack(out), img)
    assert out[0, 0, 0] == img[0, 3, 0]  # January, north-west corner


def test_hours_never_collide_with_no_data():
    assert to_bytes(np.array([0.0, 8.0, 17.0, 30.0])).tolist() == [0, 120, 254, 254]


def test_halving_ignores_cells_without_data():
    img = np.full((12, 2, 4), NO_DATA, np.uint8)
    img[:, :, 0] = 100
    out = halve(img)
    assert out.shape == (12, 1, 2)
    assert out[0].tolist() == [[100, NO_DATA]]


def test_parent_places_children_by_offset():
    tile = np.full((12, SIZE, SIZE), 90, np.uint8)
    out = parent({(1, 0): tile})
    assert (out[:, : SIZE // 2, SIZE // 2 :] == 90).all()
    assert (out[:, SIZE // 2 :] == NO_DATA).all() and (out[:, :, : SIZE // 2] == NO_DATA).all()
