"""INCOIS gridded ARGO must be read as what it is, not as what its header says.

Every failure pinned here was found in the real download, and each would have
produced a plausible number rather than an error:

* uninitialised floats of magnitude 1e10-1e33 that `_FillValue` does not
  declare, which turn an RMSE into 1e28 - or, in a single cell, bias it quietly;
* 35-44 degC values in open water, which no part of this ocean reaches;
* a value in every cell, including the ones no float reaches, which the
  product's own relative error marks and which, left in, made INCOIS disagree
  with GLORYS at r = 0.58 at 5 m;
* and the general one this project keeps relearning: a variable's axis order
  is not guaranteed, so the loader reads axes by name.
"""

from __future__ import annotations

import numpy as np
import pytest
import xarray as xr

from okeanos import argo_incois as ai
from okeanos.grid import DEPTHS, N_DEPTH

ZAX = np.array([5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500,
                600, 700, 800, 900, 1000], dtype="float64")
LAT = np.array([7.5, 6.5, 5.5])            # descending on purpose
LON = np.array([45.5, 46.5, 47.5, 48.5])
TIME = np.array(["2020-01-15", "2020-02-15", "2020-03-15"], dtype="datetime64[ns]")


def expected(depth, lat, lon):
    """A field that differs along every axis, so a crossed axis cannot pass."""
    return 28.0 - depth / 100.0 + 0.1 * lat + 0.01 * lon


def write_product(path, *, zax=ZAX, time=TIME, terr=True, inject=True):
    """An ERDDAP-shaped file, written with its axes in a non-canonical order."""
    t, z, la, lo = np.meshgrid(np.arange(len(time)), zax, LAT, LON, indexing="ij")
    temp = expected(z, la, lo).astype("float32")
    err = np.zeros_like(temp)
    if inject:
        temp[0, 0, 0, 0] = np.nan          # declared fill, written as -9999
        temp[0, 1, 0, 0] = 1e30            # undeclared fill
        temp[1, 0, 1, 1] = 40.0            # warmer than this ocean gets
        err[2, 2, 2, 2] = 0.8              # a cell the floats do not determine
    dims = ("time", "ZAX", "latitude", "longitude")
    coords = {"time": time, "ZAX": zax, "latitude": LAT, "longitude": LON}
    data = {"TEMP": (dims, temp)}
    if terr:
        data["TERR"] = (dims, err)
    ds = xr.Dataset(data, coords=coords)
    # The loader must not rely on the order the DDS happens to state.
    ds = ds.transpose("latitude", "time", "longitude", "ZAX")
    ds.to_netcdf(path, encoding={"TEMP": {"_FillValue": np.float32(-9999.0)}})
    return path


def level(d):
    return int(np.argmin(np.abs(DEPTHS - d)))


def test_axes_by_name_levels_by_value(tmp_path):
    # Unmasked: month 2 holds the injected unsupported cell, and this test is
    # about where values land, not which are trusted.
    keys, temp, lat, lon = ai.load_incois_series(write_product(tmp_path / "a.nc"),
                                                 max_rel_error=None)

    assert temp.shape == (3, N_DEPTH, 3, 4)
    assert list(keys.astype(str)) == ["2020-01", "2020-02", "2020-03"]
    np.testing.assert_array_equal(lat, [5.5, 6.5, 7.5])     # sorted ascending
    np.testing.assert_array_equal(lon, LON)

    # Month 2, away from every injected value: each of our depths must be the
    # product's value at exactly that depth, at exactly that cell.
    for d in DEPTHS[1:]:
        for i, la in enumerate(lat):
            for j, lo in enumerate(lon):
                assert temp[2, level(d), i, j] == pytest.approx(
                    expected(d, la, lo), abs=1e-4), f"wrong value at {d} m"


def test_zero_metres_is_left_empty(tmp_path):
    """The product starts at 5 m. Filling 0 m would be inventing an observation."""
    _, temp, _, _ = ai.load_incois_series(write_product(tmp_path / "a.nc"))
    assert np.isnan(temp[:, 0]).all()


def test_fills_and_impossible_values_are_removed_and_counted(tmp_path):
    stats: dict = {}
    _, temp, lat, _ = ai.load_incois_series(write_product(tmp_path / "a.nc"), stats=stats)
    top = int(np.where(lat == 7.5)[0][0])     # LAT was written descending

    assert np.isnan(temp[0, level(5), top, 0]), "declared fill survived"
    assert np.isnan(temp[0, level(10), top, 0]), "undeclared 1e30 fill survived"
    assert np.isnan(temp[1, level(5), 1, 1]), "40 degC survived"
    assert stats["undeclared_fill"] == 1
    assert stats["non_physical"] == 1
    assert np.nanmax(temp) < ai.PHYSICAL_RANGE[1]


def test_unsupported_cells_are_masked_by_the_products_own_error(tmp_path):
    path = write_product(tmp_path / "a.nc")
    stats: dict = {}
    _, masked, lat, _ = ai.load_incois_series(path, stats=stats)
    _, unmasked, _, _ = ai.load_incois_series(path, max_rel_error=None)
    bottom = int(np.where(lat == 5.5)[0][0])  # LAT index 2 as written

    assert np.isnan(masked[2, level(20), bottom, 2])
    assert np.isfinite(unmasked[2, level(20), bottom, 2])
    assert stats["unsupported"] == 1
    assert stats["max_rel_error"] == ai.MAX_REL_ERROR


def test_masking_without_an_error_field_is_refused(tmp_path):
    """Scoring every cell because the error field is missing is the r = 0.58 case."""
    path = write_product(tmp_path / "a.nc", terr=False)
    with pytest.raises(ValueError, match="no TERR"):
        ai.load_incois_series(path)
    ai.load_incois_series(path, max_rel_error=None)           # explicit opt-out works


def test_a_missing_level_is_refused_rather_than_interpolated(tmp_path):
    path = write_product(tmp_path / "a.nc", zax=ZAX[ZAX != 125])
    with pytest.raises(ValueError, match="125"):
        ai.load_incois_series(path)


def test_a_repeated_month_is_refused(tmp_path):
    time = np.array(["2020-01-15", "2020-01-20", "2020-02-15"], dtype="datetime64[ns]")
    with pytest.raises(ValueError, match="same month twice"):
        ai.load_incois_series(write_product(tmp_path / "a.nc", time=time))


def test_clean_is_pure_and_counts():
    v = np.array([20.0, np.nan, 1e30, -1e28, 40.0, -3.0, 35.9], dtype="float32")
    out, counts = ai.clean(v)
    assert np.isnan(v[1]) and v[2] == np.float32(1e30), "input was modified"
    assert np.isfinite(out).tolist() == [True, False, False, False, False, False, True]
    assert counts == {"undeclared_fill": 2, "non_physical": 2, "kept": 2}


def test_subset_url_asks_for_our_window_and_both_variables():
    url = ai.subset_url()
    assert ai.DATASET in url
    assert "TEMP%5B" in url and "TERR%5B" in url and "[" not in url
    assert "(5.5):1:(29.5)" in url and "(45.5):1:(104.5)" in url
    assert "(1000.0)" in url


def _fetch_from(path):
    data = path.read_bytes()

    def fetch(url, dest):
        dest.write(data)
    return fetch


def test_download_is_atomic_and_retries(tmp_path, monkeypatch):
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)
    good = write_product(tmp_path / "src.nc")
    ok = _fetch_from(good)
    calls = []

    def flaky(url, dest):
        calls.append(url)
        if len(calls) == 1:
            dest.write(b"partial")
            raise OSError("connection reset")
        ok(url, dest)

    out = ai.download(tmp_path / "out" / "p.nc", url="http://example", fetch=flaky)
    assert out.exists() and len(calls) == 2
    assert not list(out.parent.glob("*.part.nc")), "a temp file was left behind"


def test_download_rejects_an_error_page(tmp_path, monkeypatch):
    """ERDDAP answers some failures with a page of text, not a status code."""
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)

    def html(url, dest):
        dest.write(b"<html><body>Error: Your query produced no matching results.</body></html>")

    out = tmp_path / "p.nc"
    with pytest.raises(RuntimeError, match="failed after 2 attempts"):
        ai.download(out, url="http://example", attempts=2, fetch=html)
    assert not out.exists()
    assert not list(tmp_path.glob("*.part.nc"))


def test_a_stale_cache_is_replaced_not_trusted(tmp_path):
    """The first fetch here took TEMP without TERR. It must not be reused."""
    out = write_product(tmp_path / "p.nc", terr=False)
    fresh = write_product(tmp_path / "fresh.nc")
    ai.download(out, url="http://example", fetch=_fetch_from(fresh))
    with xr.open_dataset(out) as ds:
        assert "TERR" in ds
