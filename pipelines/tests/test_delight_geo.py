import numpy as np
import pytest

from berlin_lab_pipeline.delight_geo import (
    brighten_shadows,
    neutralise,
    sun_vector_enu,
    texel_geometry,
)


def test_sun_vector_matches_solarcore_convention():
    np.testing.assert_allclose(sun_vector_enu(90, 0), [1, 0, 0], atol=1e-12)
    h = np.sqrt(0.5)
    np.testing.assert_allclose(sun_vector_enu(180, 45), [0, -h, h], atol=1e-12)


def test_texel_geometry_interpolates_positions_over_a_quad():
    # A 10 m x 10 m ground quad mapped onto the whole 8x8 texture.
    v = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], float)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    n = np.array([[0, 0, 1], [0, 0, 1]], float)
    t = texel_geometry(v, f, uv, (8, 8), n)
    assert len(t.pos) >= 56  # nearly all 64 texels covered
    # Texel column x maps to east, row y (top = v 1) maps to north decreasing.
    i = np.flatnonzero((t.xs == 0) & (t.ys == 7))[0]
    np.testing.assert_allclose(t.pos[i], [0.625, 0.625, 0], atol=0.7)
    assert np.all(t.nrm[:, 2] == 1)


def test_brighten_shadows_lifts_shadow_to_lit_level_and_keeps_lit():
    img = np.full((40, 40, 3), 0.8, np.float32)
    mask = np.zeros((40, 40), np.float32)
    mask[:, 20:] = 1
    img[:, 20:] = 0.8 * 0.6  # shadow: same material, darker (gain below max_gain)
    valid = np.ones_like(mask)
    out, gain = brighten_shadows(img, valid, mask, sigma=6)
    assert gain[0] > 1.5
    assert abs(out[20, 35, 0] - 0.8) < 0.08
    assert abs(out[20, 5, 0] - 0.8) < 1e-3


def test_strong_blue_shadows_come_out_neutral():
    # Grey wall, lit only by blue sky in the right half: red needs far more than max_gain.
    lin = np.full((96, 100, 3), 0.5, np.float32)
    mask = np.zeros((96, 100), np.float32)
    mask[:, 50:] = 1
    lin[:, 50:] = 0.5 * np.array([0.08, 0.12, 0.3])
    img = lin ** (1 / 2.2)
    for sigma in (5, 14):  # full size and coarser grid
        out, _ = brighten_shadows(img, np.ones_like(mask), mask, sigma, max_gain=4.0)
        shade = out[48, 80]
        assert shade.max() - shade.min() < 0.03
        assert (shade > img[48, 80]).all()
        np.testing.assert_allclose(out[48, 5], img[48, 5], atol=1e-3)


def test_unseen_shade_loses_its_blue_but_stays_dark():
    lit = np.array([0.5, 0.5, 0.5], np.float32)
    gain = np.array([6.0, 5.0, 2.0], np.float32)
    lin = np.empty((30, 90, 3), np.float32)
    lin[:, :30] = lit / gain  # shade in a colonnade that the ray cast took for sunlit
    lin[:, 30:60] = lit  # sunlit wall
    lin[:, 60:] = [0.01, 0.05, 0.4]  # blue tarpaulin
    out = lin.copy()
    neutralise(out, lit, gain, np.ones((30, 90), np.float32))
    shade = out[15, 10]
    assert shade.max() / shade.min() < 1.15
    luma = [0.2126, 0.7152, 0.0722]
    np.testing.assert_allclose(shade @ luma, lin[15, 10] @ luma, rtol=1e-3)
    np.testing.assert_allclose(out[15, 45], lit, rtol=0.02)
    np.testing.assert_allclose(out[15, 80], lin[15, 80], rtol=0.02)


def test_fit_sun_recovers_direction_on_a_wall_and_ground():
    pytest.importorskip("embreex")
    from berlin_lab_pipeline.delight_geo import ShadowCaster, fit_sun

    # Ground 40x40 m plus a 10 m high wall along x = 0 facing east.
    ground = np.array([[-20, -20, 0], [20, -20, 0], [20, 20, 0], [-20, 20, 0]], float)
    wall = np.array([[0, -10, 0], [0, 10, 0], [0, 10, 10], [0, -10, 10]], float)
    v = np.vstack([ground, wall])
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
    caster = ShadowCaster(v, f)
    rng = np.random.default_rng(1)
    xy = rng.uniform(-19, 19, (20000, 2))
    pos = np.column_stack([xy, np.zeros(20000)])
    nrm = np.tile([0, 0, 1.0], (20000, 1))
    truth = caster.shadowed(pos, nrm, sun_vector_enu(270, 40))  # sun in the west
    rgb = np.where(truth[:, None], 0.15, 0.6) * np.ones((1, 3))
    fit = fit_sun(caster, pos, nrm, rgb, samples=20000)
    assert abs(fit["azimuth"] - 270) <= 15
    assert abs(fit["elevation"] - 40) <= 6
