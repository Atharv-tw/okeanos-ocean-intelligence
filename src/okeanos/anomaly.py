"""Predicting departure from climatology instead of absolute temperature.

The network currently spends capacity re-learning the seasonal cycle and the
mean stratification, both of which we already have in closed form: the
climatology baseline scores 0.951 degC below-surface knowing nothing but the
day of year and the cell. Handing that to the model for free and asking only
for the departure changes the learning problem rather than regularising it,
which is why it is worth a run where more dropout is not.

Three things have to be true or the comparison is worthless.

**The climatology comes from the training split only.** It is fitted on
2010-2019 and applied unchanged to 2020-21. Fitting it over whatever years are
on disk would put validation information into the target, and the model would
look excellent for a reason that has nothing to do with skill. `fit_climatology`
takes the years explicitly and refuses to guess.

**Scoring happens in absolute space.** The model emits an anomaly; the
climatology is added back before any metric is computed. Without that, an
anomaly run's RMSE is against a different quantity from every other row in
`reports/` and the 2x2 compares nothing.

**The climatology is not stored, it is fingerprinted.** A full daily
climatology is 367 x 15 x 101 x 241 float32 - 535 MB - which has no business
inside a checkpoint. It is a deterministic function of the training years and
the archive, so it is recomputed at load time and checked against a hash
recorded at train time. That is the `norm_stats.npz` lesson: a cached artefact
that carries no provenance gets silently reused against data it never saw.

One confound is *not* controlled, and should be stated rather than hidden.
Anomaly variance is largest in the thermocline and small at the surface and at
depth, so switching the target re-weights the levels on its own - on top of the
explicit `depth_weighting` already in the config. A thermocline gain here is
attributable to the pair, not to the target change alone.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from okeanos.baselines.climatology import _doy
from okeanos.log import get

log = get("anomaly")


def fit_climatology(data_dir: Path, years: list[int], window: int = 5) -> np.ndarray:
    """Day-of-year climatology over `years`, as (367, 15, 101, 241) float32.

    Accumulated one year at a time rather than concatenating: the full ten-year
    target is 5.3 GB against 7.3 GB of RAM. The accumulator is two arrays of
    535 MB plus one year in flight.

    **Never subsample by striding.** The first version took every fourth day
    with `Y[::4]`, copying a pattern used elsewhere for fitting a per-cell mean.
    Every training year here is 365 days, so a per-year stride of 4 lands on the
    *same* days of the year in every year: 92 days-of-year got all 10 samples
    and **274 of 366 got none at all**. Those fell through to `fit`'s gap-filler,
    the flat annual mean. Three quarters of the record was therefore handed a
    target of "absolute minus annual mean" while the rest got a real day-of-year
    anomaly - an inconsistent target, and one that quietly made the anomaly
    experiment measure nothing. It cost 18% and two hours of T4 before the
    sample counts were checked.

    `window` averages +-N days around each day-of-year. At the default 5 that is
    11 days x 10 years = 110 samples per day rather than 10, cutting the
    sampling noise in the prior by about a third. This matters because the
    anomaly is the *target*: noise in the climatology is noise the network
    cannot predict from the surface, so it becomes irreducible error rather than
    a mild inconvenience. Pass 0 for the plain per-day mean that
    `baselines.climatology` uses.
    """

    data_dir = Path(data_dir)
    total = count = None
    n_days = 0
    for y in years:
        yp, tp = data_dir / f"Y_{y}.npy", data_dir / f"t_{y}.npy"
        if not (yp.exists() and tp.exists()):
            continue
        Y = np.load(yp, mmap_mode="r")
        doy = _doy(np.load(tp).astype("datetime64[D]"))
        if total is None:
            total = np.zeros((367, *Y.shape[1:]), dtype="float64")
            count = np.zeros((367, *Y.shape[1:]), dtype="int32")
        for j, d in enumerate(doy):
            block = np.asarray(Y[j], dtype="float32")
            ok = np.isfinite(block)
            # Wrap the window around the year so 1 January is not thinner than
            # 1 July - ((d - 1 + k) % 366) + 1 keeps the index in 1..366.
            for k in range(-window, window + 1):
                dd = ((d - 1 + k) % 366) + 1
                total[dd] += np.where(ok, block, 0.0)
                count[dd] += ok
            n_days += 1
        del Y

    if total is None:
        raise FileNotFoundError(f"no target years of {years} under {data_dir}")

    with np.errstate(invalid="ignore", divide="ignore"):
        clim = np.where(count > 0, total / np.maximum(count, 1), np.nan)
    per_doy = count[1:367, 0].max(axis=(1, 2)) if count.ndim == 4 else None
    if per_doy is not None:
        log.info("climatology: %d years, %d days, window +-%d, "
                 "samples per day-of-year min %d median %d",
                 len(years), n_days, window, int(per_doy.min()),
                 int(np.median(per_doy)))
        if per_doy.min() == 0:
            raise ValueError(
                f"{int((per_doy == 0).sum())} of 366 days-of-year have no "
                "samples; the climatology would fall back to an annual mean "
                "for those and the anomaly target would be inconsistent.")
    return clim.astype("float32")


def fingerprint(clim: np.ndarray, years: list[int]) -> str:
    """Identity of a climatology, so a mismatched one cannot be reused silently."""
    h = hashlib.sha256()
    h.update(repr(sorted(years)).encode())
    h.update(np.ascontiguousarray(np.nan_to_num(clim), dtype="float32").tobytes())
    return h.hexdigest()[:16]


def doy_index(dates: np.ndarray) -> np.ndarray:
    """Day-of-year index into a climatology, for datetime64[D] values."""
    return _doy(np.asarray(dates, dtype="datetime64[D]"))


def apply(field: np.ndarray, clim: np.ndarray, dates: np.ndarray,
          sign: int = -1) -> np.ndarray:
    """Add (`sign=+1`) or remove (`sign=-1`) the climatology, per day.

    `field` is (n_days, 15, lat, lon) and `dates` its datetime64[D] stamps.
    """
    idx = doy_index(dates)
    return (field + sign * clim[idx]).astype("float32")
