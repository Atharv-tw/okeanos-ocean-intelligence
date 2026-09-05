"""Climatology is the floor every model must clear, so it has to be right.

If the baseline is accidentally strong (leaking the evaluation year) or
accidentally weak (broken day-of-year alignment), every later claim about the
model beating it is meaningless.
"""

import numpy as np

from okeanos.baselines import climatology
from okeanos.grid import N_DEPTH


def _times(year: int, days: int) -> np.ndarray:
    return np.arange(f"{year}-01-01", dtype="datetime64[D]")[:days] + np.arange(days)


def test_day_of_year_starts_at_one():
    t = np.array(["2010-01-01", "2010-12-31"], dtype="datetime64[D]")
    assert list(climatology._doy(t)) == [1, 365]


def test_day_of_year_handles_leap_years():
    t = np.array(["2012-12-31"], dtype="datetime64[D]")
    assert climatology._doy(t)[0] == 366


def test_climatology_of_constant_field_recovers_the_constant():
    days = 40
    times = np.arange("2010-01-01", "2010-02-10", dtype="datetime64[D]")[:days]
    Y = np.full((days, N_DEPTH, 4, 5), 12.5, dtype="float32")

    clim = climatology.fit(Y, times)
    pred = climatology.predict(clim, times)

    assert pred.shape == Y.shape
    assert np.allclose(pred, 12.5)


def test_climatology_averages_the_same_calendar_day_across_years():
    """Jan 1 appears in both years with values 10 and 20 -> climatology 15."""
    times = np.array(["2010-01-01", "2011-01-01"], dtype="datetime64[D]")
    Y = np.stack([
        np.full((N_DEPTH, 3, 3), 10.0, dtype="float32"),
        np.full((N_DEPTH, 3, 3), 20.0, dtype="float32"),
    ])
    clim = climatology.fit(Y, times)
    assert np.allclose(clim[1], 15.0)


def test_prediction_depends_only_on_day_of_year_not_year():
    """A 2020 date must map to the same climatological field as a 2010 date."""
    times = np.arange("2010-01-01", "2010-01-11", dtype="datetime64[D]")
    Y = np.random.default_rng(0).normal(
        size=(10, N_DEPTH, 3, 3)).astype("float32")
    clim = climatology.fit(Y, times)

    same_doy_other_year = np.array(["2020-01-05"], dtype="datetime64[D]")
    a = climatology.predict(clim, same_doy_other_year)
    b = climatology.predict(clim, np.array(["2010-01-05"], dtype="datetime64[D]"))
    assert np.allclose(a, b)


def test_unobserved_days_fall_back_to_the_overall_mean():
    """Only January is observed; a July day must still return a finite field."""
    times = np.arange("2010-01-01", "2010-02-01", dtype="datetime64[D]")
    Y = np.full((31, N_DEPTH, 2, 2), 7.0, dtype="float32")
    clim = climatology.fit(Y, times)
    july = climatology.predict(clim, np.array(["2010-07-15"], dtype="datetime64[D]"))
    assert np.isfinite(july).all()
    assert np.allclose(july, 7.0)
