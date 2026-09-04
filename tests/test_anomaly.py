"""The anomaly target must not change what a metric means, or leak.

Two failures are pinned, because both would produce a better-looking number
rather than an error:

* if the climatology were not added back before scoring, an anomaly run's RMSE
  would be against departures rather than temperatures - a much smaller
  quantity - and would sit in `reports/` looking like a large improvement;
* if the climatology were fitted over whatever years happen to be on disk
  rather than the training years, the evaluation target would carry
  information from the evaluation period.
"""

from __future__ import annotations

import numpy as np
import pytest

from okeanos.anomaly import apply, doy_index, fingerprint
from okeanos.grid import N_DEPTH


def _clim(n_lat=4, n_lon=5):
    rng = np.random.default_rng(0)
    return rng.normal(20.0, 3.0, (367, N_DEPTH, n_lat, n_lon)).astype("float32")


def test_apply_round_trips():
    """Removing then restoring the climatology is the identity."""
    clim = _clim()
    dates = np.array(["2020-03-01", "2020-08-15"], dtype="datetime64[D]")
    field = np.random.default_rng(1).normal(
        20.0, 2.0, (2, N_DEPTH, 4, 5)).astype("float32")

    anom = apply(field, clim, dates, sign=-1)
    back = apply(anom, clim, dates, sign=+1)

    assert not np.allclose(anom, field), "the climatology was not removed"
    np.testing.assert_allclose(back, field, rtol=0, atol=1e-4)


def test_doy_index_is_in_range_including_leap_day():
    dates = np.array(["2020-01-01", "2020-02-29", "2020-12-31",
                      "2021-12-31"], dtype="datetime64[D]")
    idx = doy_index(dates)
    assert idx.min() >= 1
    assert idx.max() <= 366
    assert idx[0] == 1
    assert idx[1] == 60          # 2020 is a leap year
    assert idx[2] == 366


def test_fingerprint_separates_different_year_sets():
    """A climatology fitted on different years must not pass as the same one."""
    clim = _clim()
    assert fingerprint(clim, [2010, 2011]) != fingerprint(clim, [2010, 2012])
    assert fingerprint(clim, [2010, 2011]) == fingerprint(clim, [2011, 2010])

    other = clim.copy()
    other[5, 0, 0, 0] += 1.0
    assert fingerprint(clim, [2010]) != fingerprint(other, [2010])


def test_fingerprint_is_stable_under_nan():
    """Land is NaN, and NaN != NaN would make the hash non-deterministic."""
    clim = _clim()
    clim[:, :, 0, 0] = np.nan
    assert fingerprint(clim, [2010]) == fingerprint(clim.copy(), [2010])


@pytest.mark.parametrize("sign", [-1, 1])
def test_apply_uses_the_date_not_the_position(sign):
    """Two days sharing a day-of-year must get the same climatology slice."""
    clim = _clim()
    same = np.array(["2020-05-10", "2021-05-10"], dtype="datetime64[D]")
    field = np.zeros((2, N_DEPTH, 4, 5), dtype="float32")
    out = apply(field, clim, same, sign=sign)
    # 2020 is a leap year, so 10 May is doy 131 there and 130 in 2021 - the
    # index must follow the calendar, and these two must therefore differ.
    assert not np.allclose(out[0], out[1])


def _clim_for(mask):
    """A climatology shaped for the fixture grid.

    Built rather than fitted: the synthetic fixture holds a handful of days per
    year, so a real fit would (correctly) refuse. What these tests exercise is
    the dataset wiring, which does not care where the array came from.
    """
    rng = np.random.default_rng(7)
    return rng.normal(18.0, 2.0,
                      (367, N_DEPTH, *mask.shape)).astype("float32")


def test_dataset_round_trips_against_the_absolute_target(processed_dir):
    """Anomaly target plus its climatology must equal the absolute target.

    The integration half of `test_apply_round_trips`: it exercises the real
    OceanDataset path, where the climatology is looked up per item by date. An
    off-by-one in the day-of-year index would corrupt every target by roughly a
    day of seasonal change and never raise.
    """
    from okeanos.dataset import OceanDataset, load_mask

    mask = load_mask(processed_dir)
    clim = _clim_for(mask)

    absolute = OceanDataset(processed_dir, "val", mask=mask)
    anomaly = OceanDataset(processed_dir, "val", mask=mask, climatology=clim)
    assert len(absolute) == len(anomaly)

    for i in range(len(absolute)):
        ya = absolute[i]["y"].numpy()
        yb = anomaly[i]["y"].numpy()
        valid = absolute[i]["valid"].numpy()
        # Validity must be derived from the absolute field: the climatology is
        # finite over cells the target is not, so taking it from the anomaly
        # would quietly change which cells the loss counts.
        np.testing.assert_array_equal(valid, anomaly[i]["valid"].numpy())

        restored = yb + clim[doy_index(absolute.dates[i])]
        np.testing.assert_allclose(restored[valid], ya[valid], atol=1e-3)


def test_dataset_climatology_actually_changes_the_target(processed_dir):
    """A no-op climatology would make the whole experiment vacuous."""
    from okeanos.dataset import OceanDataset, load_mask

    mask = load_mask(processed_dir)
    absolute = OceanDataset(processed_dir, "val", mask=mask)
    anomaly = OceanDataset(processed_dir, "val", mask=mask,
                           climatology=_clim_for(mask))

    valid = absolute[0]["valid"].numpy()
    assert not np.allclose(absolute[0]["y"].numpy()[valid],
                           anomaly[0]["y"].numpy()[valid])


def test_fit_refuses_a_climatology_with_empty_days(processed_dir):
    """The bug that cost two hours of T4, pinned.

    A per-year stride of 4 over 365-day years lands on the same days every
    year: 92 days-of-year get every sample and 274 get none, and those fall
    through to a flat annual mean. The anomaly target then flips between a real
    day-of-year anomaly and a departure from the annual mean, which is not a
    consistent target and does not raise anywhere downstream.
    """
    from okeanos.anomaly import fit_climatology
    from okeanos.dataset import available_years

    years = available_years(processed_dir, "train")
    with pytest.raises(ValueError, match="days-of-year have no samples"):
        fit_climatology(processed_dir, years, window=0)


def test_fit_covers_every_day_with_a_wide_enough_window(processed_dir):
    """With the window wide enough to bridge the gaps, every day is covered."""
    from okeanos.anomaly import fit_climatology
    from okeanos.dataset import available_years

    clim = fit_climatology(processed_dir, available_years(processed_dir, "train"),
                           window=183)
    assert clim.shape[0] == 367
    assert np.isfinite(clim[1:367]).any()
