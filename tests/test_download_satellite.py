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
    for product in ("ostia", "duacs"):
        tmp = ds.year_path(product, 2015).with_suffix(".part.nc")
        assert tmp.suffix == ".nc"
        assert "part" in tmp.name


def test_products_have_distinct_paths():
    assert ds.year_path("ostia", 2015) != ds.year_path("duacs", 2015)
    assert ds.year_path("ostia", 2015) != ds.year_path("ostia", 2016)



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


def test_only_recommended_products_are_implemented():
    """A NOAA OISST fetcher lived here and was deleted.

    It was kept first as insurance against OSTIA being unavailable, then as a
    cross-check on the regridding. Resolving the DOI showed OSTIA is present, so
    the insurance guarded nothing; and the cross-check is better done against
    GLORYS surface temperature, already on disk on the exact target grid. Code
    that works is not thereby code worth keeping.
    """
    assert set(ds.FETCHERS) == {"ostia", "sss", "duacs"}
    assert not hasattr(ds, "OISST_URL")
    assert not hasattr(ds, "fetch_oisst")


def test_sss_does_not_align_to_the_target_grid():
    """The one product that genuinely needs interpolation.

    0.125 deg divides 0.25 deg exactly, so the stated resolution suggests the
    exact-indexing path applies. It does not: the SSS axes are cell-centred at
    a half-cell offset (5.0625, 5.1875, ...) where ours are on the quarter
    degree. Verified against the live dataset rather than inferred.
    """
    sss_lat = 5.0625 + 0.125 * np.arange(200)
    sss_lon = 45.0625 + 0.125 * np.arange(480)
    assert _exact_indices(sss_lat, LAT) is None
    assert _exact_indices(sss_lon, LON) is None


def test_resolve_years_all_spans_every_split():
    class Args:
        all = True
        years = None

    assert ds.resolve_years(Args()) == list(range(2010, 2023))
