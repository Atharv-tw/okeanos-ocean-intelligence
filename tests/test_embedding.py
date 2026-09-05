"""The embedding analysis: does the latent carry recognisable ocean structure?

The arithmetic here decides whether we can claim the embedding means anything,
so it is checked against profiles whose answers are known by hand rather than
against the model's own output.
"""

import numpy as np
import pytest

from okeanos.embedding import _basin_masks, _pca, analyse, isotherm_depth
from okeanos.grid import DEPTHS, N_DEPTH, N_LAT, N_LON


def test_isotherm_depth_interpolates_between_levels():
    """Taking the nearest level would quantise D20 onto our 15 depths.

    That is the whole variability we want to correlate against: between 125 m
    and 150 m there is nothing else, so a nearest-level D20 would be a step
    function and its correlation with anything would be an artefact of the
    depth grid.
    """
    # 21 degC at 125 m, 19 degC at 150 m - the crossing is exactly halfway
    prof = np.array([[30, 29, 28, 27, 26, 25, 24, 22, 21, 19.0,
                      16, 14, 12, 10, 8]])
    assert np.isclose(isotherm_depth(prof, DEPTHS)[0], 137.5)


def test_isotherm_depth_lands_on_a_level_when_the_value_is_exact():
    prof = np.array([[30, 29, 28, 27, 26, 25, 24, 22, 20.0, 18,
                      16, 14, 12, 10, 8]])
    assert np.isclose(isotherm_depth(prof, DEPTHS)[0], 125.0)


def test_isotherm_depth_is_nan_when_the_column_never_crosses():
    """Warmer than 20 degC all the way down, and colder all the way up.

    Both are real in this basin - a shallow warm column in the Bay of Bengal,
    and land - and both must be NaN rather than a plausible depth.
    """
    assert np.isnan(isotherm_depth(np.full((1, N_DEPTH), 25.0), DEPTHS)[0])
    assert np.isnan(isotherm_depth(np.full((1, N_DEPTH), 10.0), DEPTHS)[0])


def test_isotherm_depth_handles_a_field_not_just_a_column():
    prof = np.zeros((3, 4, N_DEPTH))
    prof[...] = np.linspace(30, 5, N_DEPTH)
    out = isotherm_depth(prof, DEPTHS)
    assert out.shape == (3, 4)
    assert np.all(np.isfinite(out))


def test_pca_recovers_a_known_leading_direction():
    rng = np.random.default_rng(0)
    t = rng.normal(size=200)
    mat = np.column_stack([3 * t, 3 * t + 0.01 * rng.normal(size=200),
                           0.01 * rng.normal(size=200)])
    scores, var, _ = _pca(mat, k=3)
    assert var[0] > 0.98
    assert abs(np.corrcoef(scores[:, 0], t)[0, 1]) > 0.99


def test_basin_split_puts_the_arabian_sea_west():
    arabian, bengal = _basin_masks(16)
    assert arabian.sum() + bengal.sum() == 16
    assert arabian[0] and not arabian[-1], "west should be Arabian, east Bengal"


def test_analyse_finds_a_seasonal_cycle_that_was_planted():
    """A latent built to encode day-of-year must score a high seasonal r2.

    If this does not fire, the seasonal statistic cannot detect structure that
    is definitely there, and a low score on the real model would mean nothing.
    """
    n = 366
    t = np.datetime64("2020-01-01", "D") + np.arange(n)
    doy = np.arange(1, n + 1)
    z = np.zeros((n, 4, 7, 16), dtype="float32")
    z[:, 0] = np.cos(2 * np.pi * doy / 365.25)[:, None, None]
    z[:, 1] = np.sin(2 * np.pi * doy / 365.25)[:, None, None]

    Y = np.full((n, N_DEPTH, N_LAT, N_LON), 25.0, dtype="float32")
    Y[:, 8:] = 15.0                      # crossing between 100 m and 125 m
    mask = np.ones((N_LAT, N_LON), dtype=bool)

    res, scores, basin_d20, _ = analyse(z, Y, t, mask, "planted")
    assert res["pc_seasonal_r2"][0] > 0.95
    assert res["embedding_channels"] == 4
    assert res["floats_per_day"] == 4 * 7 * 16
    assert np.all(np.isfinite(basin_d20))


def test_analyse_reports_no_season_when_there_is_none():
    """The complement: random latents must not score a seasonal cycle.

    A statistic that fires on noise would let us claim the embedding learned
    the monsoon when it learned nothing.
    """
    n = 366
    t = np.datetime64("2020-01-01", "D") + np.arange(n)
    rng = np.random.default_rng(0)
    z = rng.normal(size=(n, 4, 7, 16)).astype("float32")
    Y = np.full((n, N_DEPTH, N_LAT, N_LON), 25.0, dtype="float32")
    Y[:, 8:] = 15.0
    mask = np.ones((N_LAT, N_LON), dtype=bool)

    res, *_ = analyse(z, Y, t, mask, "noise")
    assert res["pc_seasonal_r2"][0] < 0.15


@pytest.mark.parametrize("channels", [8, 32])
def test_analyse_survives_a_realistic_shape(channels):
    n = 40
    t = np.datetime64("2020-01-01", "D") + np.arange(n)
    rng = np.random.default_rng(1)
    z = rng.normal(size=(n, channels, 7, 16)).astype("float32")
    Y = np.full((n, N_DEPTH, N_LAT, N_LON), 22.0, dtype="float32")
    Y[:, 10:] = 12.0
    mask = np.zeros((N_LAT, N_LON), dtype=bool)
    mask[10:90, 10:200] = True
    res, *_ = analyse(z, Y, t, mask, f"shape{channels}")
    assert res["embedding_channels"] == channels
    assert np.isfinite(res["basin_d20_mean_m"])
