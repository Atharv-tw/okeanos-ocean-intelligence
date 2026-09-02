"""Test-session setup.

Keeps test output out of logs/okeanos.log. Without this, a test run writes
"2011 built ..." lines into the same file a live multi-day ingest is writing to,
which makes the run log untrustworthy exactly when you need it to diagnose a
failure.

Also provides the synthetic processed-data factory the model, dataset and
training tests all run against. The real arrays do not exist until a 13-year
download finishes, and even then a single year is 5.9 GB - far too much to put
in a test. Everything here is written to a tmp tree and deleted on teardown; a
leaked fixture has already cost this repo 15 GB of TEMP once.
Results are redirected too. The suite exercises the real training loop, which
records every scored run to results/history.jsonl - so without this a synthetic
`unet` row scored on eight fake days would land between the real baseline
records, in a gitignored file where `git status` never shows it. That happened
once. OKEANOS_RESULTS_DIR must be set before okeanos is imported, because the
modules resolve their results path at import time, so it is done here at module
scope rather than in a fixture.
"""

import calendar
import logging
import os
import shutil
import tempfile

import numpy as np
import pytest

_RESULTS_TMP = tempfile.mkdtemp(prefix="okeanos-test-results-")
os.environ["OKEANOS_RESULTS_DIR"] = _RESULTS_TMP

from okeanos import log as okeanos_log  # noqa: E402
from okeanos.grid import DEPTHS, N_DEPTH, N_LAT, N_LON  # noqa: E402

# Days written per synthetic year. One day of X+Y is ~1.9 MB, so eight days a
# year across four years is ~62 MB - enough to exercise blocking and batching,
# small enough that the suite stays quick and the teardown cheap.
DAYS_PER_YEAR = 8
N_STAGE_A = 5

# A land band along the southern edge, matching the real mask's structure.
LAND_ROWS = slice(0, 12)


@pytest.fixture(scope="session", autouse=True)
def _isolated_results():
    """Delete the redirected results tree on teardown.

    A leaked fixture has already cost this repo 15 GB of TEMP once; this one is
    tiny, but the habit is the point.
    """
    yield
    shutil.rmtree(_RESULTS_TMP, ignore_errors=True)


@pytest.fixture(scope="session", autouse=True)
def _quiet_logging():
    """Configure okeanos logging to console only, at WARNING."""
    okeanos_log.setup(to_file=False, level=logging.WARNING)
    logger = logging.getLogger("okeanos")
    for handler in list(logger.handlers):
        if isinstance(handler, logging.FileHandler):
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(logging.WARNING)
    yield


def write_synthetic_year(out_dir, year, days=DAYS_PER_YEAR, n_input=N_STAGE_A, seed=0):
    """Write X_/Y_/t_ for one year with a learnable surface-to-depth relation.

    The target is a deterministic, smooth function of the inputs, so a model
    that cannot drive the loss towards zero on a single batch of it has a bug in
    the training loop rather than a hard problem to solve.
    """
    rng = np.random.default_rng(seed + year)
    out_dir.mkdir(parents=True, exist_ok=True)

    start = np.datetime64(f"{year}-01-01", "D")
    t = np.arange(start, start + days, dtype="datetime64[D]")
    assert len(t) == days
    assert days <= (366 if calendar.isleap(year) else 365)

    lat = np.linspace(0.0, 1.0, N_LAT)[None, :, None]
    lon = np.linspace(0.0, 1.0, N_LON)[None, None, :]
    phase = np.arange(days, dtype="float32")[:, None, None]

    # A per-year offset stands in for interannual variability. Without it every
    # year is identical and "statistics came from the train split only" is
    # untestable, because train and val statistics would coincide by accident.
    sst = (28.0 + 0.5 * (year - 2010)
           + 2.0 * np.sin(3 * lat + 0.1 * phase) + 1.5 * np.cos(2 * lon))
    X = np.empty((days, n_input, N_LAT, N_LON), dtype="float32")
    X[:, 0] = sst
    for c in range(1, n_input):
        X[:, c] = (0.4 * c * np.cos((c + 1) * lat) + 0.3 * np.sin((c + 2) * lon)
                   + 0.05 * rng.standard_normal((days, N_LAT, N_LON)))

    # Temperature falls off with depth from the surface field, so every level is
    # a recoverable function of the inputs.
    decay = np.exp(-DEPTHS / 400.0).astype("float32")[None, :, None, None]
    Y = (4.0 + (sst[:, None] - 4.0) * decay).astype("float32")
    Y += 0.1 * X[:, 1][:, None] * decay

    # Land: NaN everywhere at the surface, and progressively deeper levels are
    # NaN over a widening band, mimicking bathymetry cutting off deep levels.
    X[:, :, LAND_ROWS, :] = np.nan
    Y[:, :, LAND_ROWS, :] = np.nan
    for d in range(N_DEPTH):
        extra = LAND_ROWS.stop + d  # deeper levels reach further north
        Y[:, d, LAND_ROWS.stop:extra, :] = np.nan

    for name, arr in (("X", X), ("Y", Y), ("t", t)):
        path = out_dir / f"{name}_{year}.npy"
        with path.open("wb") as fh:      # np.save appends .npy to bare strings
            np.save(fh, arr)
    return t


def write_synthetic_mask(out_dir):
    mask = np.ones((N_LAT, N_LON), dtype=bool)
    mask[LAND_ROWS] = False
    with (out_dir / "mask.npy").open("wb") as fh:
        np.save(fh, mask)
    return mask


@pytest.fixture(scope="session")
def processed_dir(tmp_path_factory):
    """A processed/ directory holding two train years, one val, one test.

    Session-scoped because writing it is the slow part; every test that mutates
    nothing can share it. Removed on teardown - pytest keeps old tmp roots
    around, so a fixture that does not clean up quietly fills the disk.
    """
    root = tmp_path_factory.mktemp("processed")
    for year in (2010, 2011, 2020, 2022):
        write_synthetic_year(root, year)
    write_synthetic_mask(root)
    try:
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)
