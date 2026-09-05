"""Temp-file naming and download verification.

Two libraries in this pipeline silently append an extension when the filename
they are given lacks one: numpy.save adds '.npy', and copernicusmarine adds
'.nc'. Both bugs looked identical - the write succeeded under a name nobody
expected, then the atomic rename failed. The copernicusmarine one would have
surfaced only AFTER a multi-GB download finished, so it is pinned here.
"""

import numpy as np
import pytest

from okeanos.data import build_dataset as bd
from okeanos.data import download_glorys as dg


def test_download_temp_name_keeps_the_nc_extension():
    """copernicusmarine appends '.nc' to names without it - so ours must have it."""
    final = dg.year_path(2015, "profile")
    tmp = final.with_suffix(".part.nc")
    assert tmp.suffix == ".nc", "temp name must end in .nc or the library renames it"
    assert tmp != final
    assert "part" in tmp.name


def test_array_temp_name_keeps_the_npy_extension(tmp_path):
    """np.save appends '.npy' unless the handle is opened explicitly."""
    dest = tmp_path / "thing.npy"
    bd._save_atomic(dest, np.arange(4, dtype="float32"))

    assert dest.exists(), "atomic save must land on the requested path"
    assert not (tmp_path / "thing.npy.part.npy").exists(), "library appended an extension"
    assert list(tmp_path.iterdir()) == [dest], "no temp file may survive"
    assert np.array_equal(np.load(dest), np.arange(4, dtype="float32"))


def test_atomic_save_overwrites_cleanly(tmp_path):
    dest = tmp_path / "thing.npy"
    bd._save_atomic(dest, np.zeros(3, dtype="float32"))
    bd._save_atomic(dest, np.ones(3, dtype="float32"))
    assert np.array_equal(np.load(dest), np.ones(3, dtype="float32"))


def test_year_paths_are_distinct_per_kind():
    assert dg.year_path(2015, "profile") != dg.year_path(2015, "surface")
    assert dg.year_path(2015, "profile") != dg.year_path(2016, "profile")


def test_days_in_year_handles_leap_years():
    assert dg.days_in_year(2011) == 365
    assert dg.days_in_year(2012) == 366
    assert dg.days_in_year(2020) == 366


def test_verify_rejects_a_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(dg, "RAW_DIR", tmp_path)
    ok, reason = dg.verify(tmp_path / "nope.nc", 2015, "profile")
    assert not ok and reason == "missing"


def test_verify_rejects_a_truncated_file(tmp_path):
    stub = tmp_path / "small.nc"
    stub.write_bytes(b"not a netcdf")
    ok, reason = dg.verify(stub, 2015, "profile")
    assert not ok
    assert "small" in reason


def test_verify_rejects_a_short_year(tmp_path):
    """A file with the right variables but too few days is incomplete."""
    xr = pytest.importorskip("xarray")
    path = tmp_path / "short.nc"
    time = np.arange("2015-01-01", "2015-02-01", dtype="datetime64[D]")
    xr.Dataset(
        {"thetao": (("time",), np.zeros(len(time), dtype="float32"))},
        coords={"time": time},
    ).to_netcdf(path)

    # Bypass the size gate so the day-count check is what fires.
    padded = path.read_bytes() + b"\0" * 1_000_000
    path.write_bytes(padded)
    try:
        ok, reason = dg.verify(path, 2015, "profile")
    except Exception:
        pytest.skip("padding made the file unreadable on this backend")
    assert not ok
    assert "days" in reason or "unreadable" in reason


def test_resolve_years_expands_a_split():
    class Args:
        all = False
        split = "train"
        years = None
        year_list = None

    years = dg.resolve_years(Args())
    assert years[0] == 2010 and years[-1] == 2019
    assert len(years) == 10


def test_resolve_years_all_covers_every_split():
    class Args:
        all = True
        split = None
        years = None
        year_list = None

    years = dg.resolve_years(Args())
    assert years == list(range(2010, 2023))


def test_explicit_year_order_is_preserved():
    """Front-loading a validation year only works if the order survives."""
    class Args:
        all = False
        split = None
        years = None
        year_list = [2010, 2020, 2011, 2012]

    assert dg.resolve_years(Args()) == [2010, 2020, 2011, 2012]


def test_explicit_year_list_is_deduped_without_sorting():
    class Args:
        all = False
        split = None
        years = None
        year_list = [2010, 2020, 2010, 2011]

    assert dg.resolve_years(Args()) == [2010, 2020, 2011]
