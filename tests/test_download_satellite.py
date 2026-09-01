"""Stage B downloader: paths, resolution assumptions and verification.

Stage A cannot be submitted - it is GLORYS predicting GLORYS - so this module is
critical path, not polish. These tests pin the assumptions that were wrong when
first written, so they cannot quietly regress.
"""

import numpy as np
import pytest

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


# Real first-axis values, read from the live datasets on 2026-09-01. An earlier
# version of these tests built synthetic axes with np.linspace(5.0, 30.0, 101) -
# which is our own grid - and then asserted that it aligned with our grid. It
# passed, and it tested nothing. Fabricating the input you mean to verify is the
# same failure as a check that cannot fail.
LIVE_FIRST_LAT = {"ostia": 5.0250, "duacs": 5.1250, "sss": 5.0625}
LIVE_STEP = {"ostia": 0.05, "duacs": 0.25, "sss": 0.125}


@pytest.mark.parametrize("product", ["ostia", "duacs", "sss"])
def test_no_stage_b_product_aligns_with_the_target_grid(product):
    """Every satellite input needs interpolation, and for one shared reason.

    These are L4 products on the pixel-centre convention: a cell spanning
    5.00-5.05 is labelled 5.025. GLORYS is on grid nodes, grid.py was derived
    from GLORYS, so our axes are 5.00, 5.25, ... Each product is therefore
    offset by half of its own cell.

    DUACS is the instructive case: 0.25 deg, the same step as our grid, and it
    still lands between our points. Matching resolution is not matching grid,
    and the exact-indexing fast path that makes the GLORYS ingest cheap does not
    apply to Stage B at all.
    """
    step, first = LIVE_STEP[product], LIVE_FIRST_LAT[product]
    lat = first + step * np.arange(int(round(25.0 / step)))
    lon = (45.0 + (first - 5.0)) + step * np.arange(int(round(60.0 / step)))

    assert _exact_indices(lat, LAT) is None
    assert _exact_indices(lon, LON) is None
    # and the offset really is half a cell, not an arbitrary mismatch
    assert abs((first - LAT[0]) - step / 2) < 1e-9


def test_glorys_by_contrast_does_align():
    """The one source that indexes exactly, which is why Stage A was cheap."""
    src = 5.0 + (0.25 / 3) * np.arange(301)
    idx = _exact_indices(src, LAT)
    assert idx is not None
    assert np.unique(np.diff(idx)).tolist() == [3]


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
