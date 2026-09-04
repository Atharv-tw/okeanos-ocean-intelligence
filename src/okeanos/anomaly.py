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

from okeanos.baselines.climatology import _doy, fit
from okeanos.log import get

log = get("anomaly")


def fit_climatology(data_dir: Path, years: list[int], stride: int = 4) -> np.ndarray:
    """Day-of-year climatology over `years`, as (367, 15, 101, 241) float32.

    `stride` subsamples days: the fit is a per-cell day-of-year mean, and 913
    days pin it as well as 3,652 do at a quarter of the peak memory. The full
    target for ten years is 5.3 GB against 7.3 GB of RAM.
    """
    data_dir = Path(data_dir)
    Ys, ts = [], []
    for y in years:
        yp, tp = data_dir / f"Y_{y}.npy", data_dir / f"t_{y}.npy"
        if not (yp.exists() and tp.exists()):
            continue
        Ys.append(np.asarray(np.load(yp, mmap_mode="r")[::stride], dtype="float32"))
        ts.append(np.load(tp)[::stride])
    if not Ys:
        raise FileNotFoundError(f"no target years of {years} under {data_dir}")
    Y = np.concatenate(Ys)
    t = np.concatenate(ts)
    del Ys, ts
    log.info("climatology from %d years, %d days (stride %d)",
             len(years), len(Y), stride)
    return fit(Y, t).astype("float32")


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
