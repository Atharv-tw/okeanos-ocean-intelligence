"""Stage B harmonisation: the arithmetic that decides every input value.

Every failure mode here is silent. A wrong stencil, a Kelvin offset, a
misaligned date axis and a renormalisation bug all produce a full array of
plausible floats. So these tests check the numbers, not the shapes.
"""

import json
from pathlib import Path

import numpy as np
import pytest

from okeanos.data import harmonise as hm
from okeanos.grid import INPUT_VARS, LAT, LON, N_LAT, N_LON

# The real axes, as measured against the live products on 2026-09-02.
OSCAR_LAT = np.arange(4.75, 30.2501, 0.25)
OSCAR_LON = np.arange(44.75, 105.2501, 0.25)
CCMP_LAT = np.arange(4.875, 30.3751, 0.25)
CCMP_LON = np.arange(44.875, 105.3751, 0.25)
SSS_LAT = np.arange(4.8125, 30.3126, 0.125)
OSTIA_LAT = np.arange(4.875, 30.3001, 0.05)


# --------------------------------------------------------------------------
# One rule, five stencils
# --------------------------------------------------------------------------

def test_every_target_cell_is_fully_covered():
    """Row sums of exactly 1 are what makes this conservative rather than ad hoc."""
    for axis in (OSCAR_LAT, CCMP_LAT, SSS_LAT, OSTIA_LAT):
        w = hm.axis_weights(axis, LAT)
        assert np.allclose(w.sum(axis=1), 1.0), "target cells not fully covered"


def test_oscar_reduces_to_direct_indexing():
    """OSCAR is node-registered exactly as GLORYS is - one cell, weight one.

    If this ever stops holding, the fetch window has shifted and nothing else
    in the pipeline will notice.
    """
    w = hm.axis_weights(OSCAR_LAT, LAT)
    assert (w > 0).sum(axis=1).max() == 1
    assert np.allclose(w[w > 0], 1.0)


@pytest.mark.parametrize("axis", [CCMP_LAT, SSS_LAT])
def test_half_cell_offset_reduces_to_the_two_point_mean(axis):
    """A node on a cell edge splits its area evenly between two cells.

    Across both axes that is the four-point mean, which is also what bilinear
    interpolation gives - so for CCMP, DUACS and SSS the conservative rule and
    the obvious one agree, and neither is a compromise.
    """
    w = hm.axis_weights(axis, LAT)
    assert (w > 0).sum(axis=1).max() == 2
    assert np.allclose(w[w > 0], 0.5)


def test_ostia_uses_its_whole_footprint_not_four_corners():
    """0.05 deg into 0.25 deg is 36 source cells per node, not 4.

    This is the case where interpolation would be wrong rather than merely
    different: bilinear reads the four nearest cells and discards the other 21
    per axis-pair, aliasing everything below 0.25 deg. Same mistake as
    decimating GLORYS, which cost 0.065 degC RMS.
    """
    w = hm.axis_weights(OSTIA_LAT, LAT)
    assert (w > 0).sum(axis=1).max() == 6
    assert sorted(np.unique(np.round(w[w > 0], 6))) == [0.1, 0.2]


def test_weights_refuse_a_non_uniform_axis():
    with pytest.raises(ValueError):
        hm.axis_weights(np.array([0.0, 0.25, 0.9, 1.0]), LAT[:2])


# --------------------------------------------------------------------------
# remap
# --------------------------------------------------------------------------

def _grid(lat, lon, fn):
    return fn(lat[:, None], lon[None, :]).astype("float32")


def test_a_constant_field_survives_remapping():
    w_lat = hm.axis_weights(OSTIA_LAT, LAT)
    w_lon = hm.axis_weights(np.arange(44.875, 105.3001, 0.05), LON)
    src = np.full((len(OSTIA_LAT), w_lon.shape[1]), 7.5, dtype="float32")
    out = hm.remap(src, w_lat, w_lon)
    assert out.shape == (N_LAT, N_LON)
    assert np.allclose(out, 7.5, atol=1e-4)


def test_a_linear_field_is_reproduced_exactly():
    """The area mean of a linear field over a cell is its value at the centre.

    So a conservative remap of a plane must land on the plane. This is the
    check that catches an off-by-half-a-cell in the edge arithmetic, which a
    constant field cannot see.
    """
    lon_src = np.arange(44.875, 105.3001, 0.05)
    w_lat = hm.axis_weights(OSTIA_LAT, LAT)
    w_lon = hm.axis_weights(lon_src, LON)
    src = _grid(OSTIA_LAT, lon_src, lambda a, o: 3.0 * a - 2.0 * o + 1.0)
    out = hm.remap(src, w_lat, w_lon)
    want = _grid(LAT, LON, lambda a, o: 3.0 * a - 2.0 * o + 1.0)
    assert np.allclose(out, want, atol=1e-3)


def test_oscar_style_remap_is_the_identity():
    w_lat = hm.axis_weights(OSCAR_LAT, LAT)
    w_lon = hm.axis_weights(OSCAR_LON, LON)
    rng = np.random.default_rng(0)
    src = rng.normal(size=(len(OSCAR_LAT), len(OSCAR_LON))).astype("float32")
    out = hm.remap(src, w_lat, w_lon)
    assert np.allclose(out, src[1:-1, 1:-1], atol=1e-5)


def test_land_is_ignored_rather_than_counted_as_zero():
    """Filling NaN with 0 and dividing by the full weight drags coasts to zero.

    Here three of four contributing cells are land; the answer must be the
    value of the fourth, not a quarter of it.
    """
    w_lat = hm.axis_weights(CCMP_LAT, LAT)
    w_lon = hm.axis_weights(CCMP_LON, LON)
    src = np.full((len(CCMP_LAT), len(CCMP_LON)), np.nan, dtype="float32")
    src[1, 1] = 4.0
    out = hm.remap(src, w_lat, w_lon, min_coverage=0.2)
    assert np.isclose(out[0, 0], 4.0), out[0, 0]


def test_a_cell_with_too_little_coverage_becomes_nan():
    w_lat = hm.axis_weights(CCMP_LAT, LAT)
    w_lon = hm.axis_weights(CCMP_LON, LON)
    src = np.full((len(CCMP_LAT), len(CCMP_LON)), np.nan, dtype="float32")
    src[1, 1] = 4.0
    out = hm.remap(src, w_lat, w_lon, min_coverage=0.5)
    assert np.isnan(out[0, 0])


# --------------------------------------------------------------------------
# time
# --------------------------------------------------------------------------

def _dates(n=10):
    return np.datetime64("2016-01-01", "D") + np.arange(n)


def test_short_gaps_are_interpolated():
    dates = _dates(10)
    have = np.ones(10, dtype=bool)
    have[4:6] = False
    arr = np.zeros((10, 2, 2), dtype="float32")
    for i in range(10):
        arr[i] = float(i)
    arr[4:6] = np.nan
    out = hm._fill_time_gaps(arr, dates, have, "probe")
    assert np.allclose(out[:, 0, 0], np.arange(10, dtype="float32"), atol=1e-5)


def test_a_long_gap_fails_the_year_rather_than_inventing_data():
    dates = _dates(12)
    have = np.ones(12, dtype=bool)
    have[3:9] = False
    arr = np.zeros((12, 1, 1), dtype="float32")
    with pytest.raises(RuntimeError, match="longest run"):
        hm._fill_time_gaps(arr, dates, have, "probe")


# --------------------------------------------------------------------------
# the whole year
# --------------------------------------------------------------------------

PRODUCT_AXES = {
    "ostia": (OSTIA_LAT, np.arange(44.875, 105.3001, 0.05)),
    "sss": (SSS_LAT, np.arange(44.8125, 105.3126, 0.125)),
    "duacs": (CCMP_LAT, CCMP_LON),
    "oscar": (OSCAR_LAT, OSCAR_LON),
    "ccmp": (CCMP_LAT, CCMP_LON),
}


def _write_products(raw, year, dates, drop=None):
    """Synthetic per-product files on each product's real axes."""
    import xarray as xr

    per_product: dict[str, dict] = {}
    for channel, (product, var) in hm.SOURCES.items():
        per_product.setdefault(product, {})[var] = channel

    for product, variables in per_product.items():
        lat, lon = PRODUCT_AXES[product]
        keep = [d for d in dates if not (drop and product in drop and d in drop[product])]
        data = {}
        for var, channel in variables.items():
            base = float(INPUT_VARS.index(channel))
            field = base + 0.01 * lat[:, None] + 0.001 * lon[None, :]
            block = np.repeat(field[None], len(keep), axis=0).astype("float32")
            if channel == "sst":
                block = block + 273.15
            data[var] = (("time", "lat", "lon"), block)
        ds = xr.Dataset(data, coords={"time": np.array(keep), "lat": lat, "lon": lon})
        path = raw / product / f"{product}_{year}.nc"
        path.parent.mkdir(parents=True, exist_ok=True)
        ds.to_netcdf(path)


def test_a_synthetic_year_builds_the_seven_channel_contract(tmp_path, monkeypatch):
    """The integration test, over synthetic files on the products' real axes.

    Mirrors the GLORYS build test: no network, no real data, but the same code
    path that will run against the archive.
    """
    year = 2016
    dates = _dates(8)
    raw, out = tmp_path / "raw", tmp_path / "out"
    _write_products(raw, year, dates)

    tp = tmp_path / f"t_{year}.npy"
    np.save(tp, dates)
    monkeypatch.setattr(hm, "t_path", lambda y: tp)

    assert hm.build_year(year, out_dir=out, raw_dir=raw, block=4)

    X = np.load(out / f"X_{year}.npy")
    assert X.shape == (len(dates), len(INPUT_VARS), N_LAT, N_LON)
    assert X.dtype == np.float32
    assert np.isfinite(X).all()

    # each channel carries its own index as a base value, so a transposed or
    # reordered channel would show up as the wrong plane
    for k, channel in enumerate(INPUT_VARS):
        want = k + 0.01 * LAT[0] + 0.001 * LON[0]
        assert np.isclose(X[0, k, 0, 0], want, atol=1e-2), channel


def test_ostia_kelvin_is_converted(tmp_path, monkeypatch):
    """273.15 in a normalised channel would be absorbed and change nothing visible."""
    year = 2016
    dates = _dates(4)
    raw, out = tmp_path / "raw", tmp_path / "out"
    _write_products(raw, year, dates)
    tp = tmp_path / f"t_{year}.npy"
    np.save(tp, dates)
    monkeypatch.setattr(hm, "t_path", lambda y: tp)

    hm.build_year(year, out_dir=out, raw_dir=raw)
    X = np.load(out / f"X_{year}.npy")
    sst = X[:, INPUT_VARS.index("sst")]
    assert sst.max() < 100, "SST still looks like kelvin"


def test_the_stamp_says_which_stage_produced_the_arrays(tmp_path, monkeypatch):
    """A Stage A and a Stage B array differ only in channel count."""
    year = 2016
    dates = _dates(4)
    raw, out = tmp_path / "raw", tmp_path / "out"
    _write_products(raw, year, dates)
    tp = tmp_path / f"t_{year}.npy"
    np.save(tp, dates)
    monkeypatch.setattr(hm, "t_path", lambda y: tp)

    hm.build_year(year, out_dir=out, raw_dir=raw)
    stamp = json.loads((out / "BUILD.json").read_text(encoding="utf-8"))
    assert stamp["stage"] == "B"
    assert stamp["channels"] == list(INPUT_VARS)
    assert stamp["sources"]["uwnd"] == "ccmp"
    assert year in stamp["years"]


def test_a_missing_product_fails_the_year_loudly(tmp_path, monkeypatch):
    year = 2016
    dates = _dates(4)
    raw, out = tmp_path / "raw", tmp_path / "out"
    _write_products(raw, year, dates)
    (raw / "ccmp" / f"ccmp_{year}.nc").unlink()
    tp = tmp_path / f"t_{year}.npy"
    np.save(tp, dates)
    monkeypatch.setattr(hm, "t_path", lambda y: tp)

    assert hm.build_year(year, out_dir=out, raw_dir=raw) is False
    assert not hm.x_path(year, out).exists()


def test_channel_order_is_the_grid_contract():
    """train.py, the API and every checkpoint's norm stats assume this order."""
    assert list(hm.SOURCES) == list(INPUT_VARS)


def test_a_float32_axis_is_not_mistaken_for_an_irregular_one():
    """OSTIA stores longitude as float32, and that is not a grid defect.

    Near 105 degrees the gap between representable float32 values is ~1.3e-5,
    so a 0.05 degree step cannot be held exactly and consecutive differences
    wobble by ~4e-6. A flat 1e-6 tolerance rejected the real 2016 file on its
    first contact with actual data, calling a perfectly regular axis irregular.
    """
    exact = np.arange(44.875, 105.3001, 0.05)
    noisy = exact.astype(np.float32).astype(np.float64)
    assert np.abs(np.diff(noisy) - 0.05).max() > 1e-6, "float32 noise too small to test"
    w = hm.axis_weights(noisy, LON)
    assert np.allclose(w.sum(axis=1), 1.0, atol=1e-4)


def test_a_genuinely_irregular_axis_still_raises():
    """The relaxed tolerance must not swallow a stretched or nested grid."""
    bad = np.concatenate([np.arange(45.0, 60.0, 0.05), np.arange(60.0, 105.5, 0.10)])
    with pytest.raises(ValueError, match="not uniform"):
        hm.axis_weights(bad, LON)


def test_stage_b_stamp_satisfies_the_build_checker(tmp_path, monkeypatch):
    """A Stage B directory must not report itself as stale.

    The Stage B stamp records `stage` and `build_version`; check_build_stamp
    reads `version` and `regrid`. Writing only our own keys made every Stage B
    run open with

        STALE PROCESSED DATA: ... was built by version None (None)

    which is false - Y, t and mask there are hard links to the Stage A build and
    are exactly the version it claims. A guard that cries wolf is worse than no
    guard, which is what that function's own docstring says.
    """
    from okeanos.data.build_dataset import BUILD_METHOD, BUILD_VERSION, check_build_stamp

    out = tmp_path / "processed_b"
    out.mkdir()
    (out / "BUILD.json").write_text(json.dumps({
        "version": BUILD_VERSION, "regrid": BUILD_METHOD,
        "stage": "B", "build_version": hm.BUILD_VERSION,
    }), encoding="utf-8")
    assert check_build_stamp(out) is None


def test_a_stamp_missing_the_target_version_is_still_caught():
    """The relaxation must not blind the check to a genuinely old build."""
    import tempfile

    from okeanos.data.build_dataset import check_build_stamp
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "BUILD.json").write_text(json.dumps({"version": 1,
                                                  "regrid": "decimate"}),
                                      encoding="utf-8")
        assert check_build_stamp(p) is not None
