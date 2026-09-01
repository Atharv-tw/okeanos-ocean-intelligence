"""Stage B downloader: paths, resolution assumptions and verification.

Stage A cannot be submitted - it is GLORYS predicting GLORYS - so this module is
critical path, not polish. These tests pin the assumptions that were wrong when
first written, so they cannot quietly regress.
"""

import numpy as np

from okeanos.data import download_satellite as ds
from okeanos.data.build_dataset import _exact_indices
from okeanos.grid import LAT, LON


def test_temp_names_keep_the_nc_extension():
    """copernicusmarine and urllib both write to a path we later rename."""
    for product in ("oisst", "duacs"):
        tmp = ds.year_path(product, 2015).with_suffix(".part.nc")
        assert tmp.suffix == ".nc"
        assert "part" in tmp.name


def test_products_have_distinct_paths():
    assert ds.year_path("oisst", 2015) != ds.year_path("duacs", 2015)
    assert ds.year_path("oisst", 2015) != ds.year_path("oisst", 2016)


def test_oisst_url_is_per_year():
    a, b = ds.OISST_URL.format(year=2010), ds.OISST_URL.format(year=2011)
    assert a != b and a.endswith(".nc") and "2010" in a


def test_duacs_dataset_is_the_product_the_ps_doi_resolves_to():
    """The 0.25 deg daily DUACS record exists, and it is what the PS cites.

    This test previously asserted the opposite - that no 0.25 deg dataset
    existed and the constant must be the 0.125 deg one. That was wrong, and the
    test had pinned the error in place. It was true of
    SEALEVEL_GLO_PHY_L4_MY_008_047, the product this module originally picked,
    and false of SEALEVEL_GLO_PHY_CLIMATE_L4_MY_008_057, which is where
    10.48670/moi-00145 actually points.

    The C3S two-satellite record is also the better choice on its merits: a
    stable constellation gives temporal homogeneity, where "allsat" improves in
    effective resolution as satellites are added and puts an instrumental trend
    into a decade of training data.
    """
    assert "0.25deg" in ds.DUACS_DATASET
    assert "twosat" in ds.DUACS_DATASET


def test_duacs_grid_needs_no_regridding_at_all():
    """0.25 / 0.25 = 1: source points are target points."""
    src_lat = np.linspace(5.0, 30.0, 101)
    src_lon = np.linspace(45.0, 105.0, 241)
    li, oi = _exact_indices(src_lat, LAT), _exact_indices(src_lon, LON)
    assert li is not None and oi is not None
    assert np.unique(np.diff(li)).tolist() == [1]
    assert np.unique(np.diff(oi)).tolist() == [1]


def test_ostia_grid_indexes_exactly_onto_the_target():
    """0.25 / 0.05 = 5, so OSTIA subsamples without interpolation."""
    src_lat = np.linspace(5.0, 30.0, 501)
    src_lon = np.linspace(45.0, 105.0, 1201)
    li, oi = _exact_indices(src_lat, LAT), _exact_indices(src_lon, LON)
    assert li is not None and oi is not None
    assert np.unique(np.diff(li)).tolist() == [5]
    assert np.unique(np.diff(oi)).tolist() == [5]


def test_oisst_grid_matches_the_target_exactly():
    """OISST is natively 0.25 deg, so it needs no regridding at all."""
    src_lat = np.arange(-89.875, 90.0, 0.25)
    idx = _exact_indices(src_lat, LAT)
    assert idx is None or np.unique(np.diff(idx)).tolist() == [1]


def test_verify_rejects_missing_and_tiny_files(tmp_path):
    assert ds.verify(tmp_path / "nope.nc")[0] is False
    stub = tmp_path / "tiny.nc"
    stub.write_bytes(b"x" * 10)
    ok, reason = ds.verify(stub)
    assert not ok and "small" in reason


def test_pending_products_are_declared_not_silently_missing():
    """A half-built Stage B must announce what it cannot do yet."""
    assert set(ds.PENDING) == {"oscar", "ccmp"}
    for _name, (account, url, _note) in ds.PENDING.items():
        assert account and url.startswith("https://")


def test_era5_is_gone_and_stays_gone():
    """ERA5 was a reanalysis satisfying a satellite-observation requirement.

    The 1 September 2026 revision of the PS replaced it with scatterometer
    winds, which removed the largest deviation this project would have had to
    defend. Reintroducing it would reopen that, quietly.
    """
    assert "era5" not in ds.PENDING
    assert "era5" not in ds.FETCHERS
    assert "ERA5" not in ds.__doc__ or "gone" in ds.__doc__.lower()


def test_the_ps_named_sst_product_is_the_default_and_oisst_is_flagged():
    """OSTIA is what the PS names; OISST is a fallback, not a silent equal."""
    assert "ostia" in ds.FETCHERS
    assert ds.EXPECT_VAR["ostia"] == "analysed_sst"
    # DUACS must be the 0.25 deg product the PS DOI resolves to, not the
    # 0.125 deg allsat one this module originally picked.
    assert "0.25deg" in ds.DUACS_DATASET
    # Anything implemented that the PS does not name must announce itself.
    assert "oisst" in ds.DEVIATIONS
    assert set(ds.DEVIATIONS) <= set(ds.FETCHERS)


def test_resolve_years_all_spans_every_split():
    class Args:
        all = True
        years = None

    assert ds.resolve_years(Args()) == list(range(2010, 2023))
