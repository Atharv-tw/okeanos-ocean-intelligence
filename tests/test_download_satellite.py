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


def test_nothing_is_left_pending():
    """PENDING announced what Stage B could not yet do. It is now empty.

    Both PODAAC products landed once the OPeNDAP route replaced bulk granule
    download, so the remaining Stage B work is harmonisation, not fetching.
    The dict stays rather than being deleted: the next unfetchable product
    should be announced the same way instead of silently missing.
    """
    assert ds.PENDING == {}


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
    assert set(ds.FETCHERS) == {"ostia", "sss", "duacs", "oscar", "ccmp"}
    assert not hasattr(ds, "OISST_URL")
    assert not hasattr(ds, "fetch_oisst")


# --------------------------------------------------------------------------
# PODAAC / OPeNDAP: the parts where a mistake returns plausible numbers
# --------------------------------------------------------------------------

OSCAR_LAT = -89.75 + 0.25 * np.arange(719)
OSCAR_LON = 0.25 * np.arange(1440)
CCMP_LAT = -89.875 + 0.25 * np.arange(720)
CCMP_LON = 0.125 + 0.25 * np.arange(1440)


def test_oscar_is_the_one_satellite_product_on_our_grid():
    """OSCAR is node-registered exactly as GLORYS is - 101/101 and 241/241.

    It is the only Stage B input needing no interpolation, which makes it the
    natural place to catch a harmonisation bug: if OSCAR comes out shifted, the
    fault is in the code rather than in a regridding choice.
    """
    assert _exact_indices(OSCAR_LAT, LAT) is not None
    assert _exact_indices(OSCAR_LON, LON) is not None


def test_ccmp_is_offset_by_exactly_half_a_cell():
    """Same half-cell story as OSTIA, SSS and DUACS - with a useful corollary.

    Each of our nodes sits on the corner shared by four CCMP cells, so bilinear
    interpolation degenerates to the mean of those four. That is exact, not
    approximate.
    """
    assert _exact_indices(CCMP_LAT, LAT) is None
    assert _exact_indices(CCMP_LON, LON) is None
    assert abs((CCMP_LAT[0] - (-90.0)) - 0.125) < 1e-9


def test_window_covers_the_domain_with_margin():
    i0, i1 = ds._window(OSCAR_LAT, 5.0 - 0.25, 30.0 + 0.25, "lat")
    j0, j1 = ds._window(OSCAR_LON, 45.0 - 0.25, 105.0 + 0.25, "lon")
    assert OSCAR_LAT[i0] <= 4.75 and OSCAR_LAT[i1] >= 30.25
    assert OSCAR_LON[j0] <= 44.75 and OSCAR_LON[j1] >= 105.25
    # the interior is exactly our grid, with one cell of margin each side
    assert i1 - i0 + 1 == len(LAT) + 2
    assert j1 - j0 + 1 == len(LON) + 2


def test_window_raises_rather_than_clipping_outside_the_product():
    """Silently clipping would return the wrong ocean at full expected shape."""
    with pytest.raises(RuntimeError):
        ds._window(OSCAR_LAT, -100.0, 30.0, "lat")
    with pytest.raises(RuntimeError):
        ds._window(OSCAR_LAT[::-1], 5.0, 30.0, "lat")


def test_dimension_order_is_read_not_assumed():
    """The trap that cost this module its first correct-looking result.

    OSCAR stores currents as (time, longitude, latitude); CCMP stores winds as
    (time, latitude, longitude). Our window is 103 x 243, so indexing the wrong
    way round yields an array of exactly the right shape covering a different
    part of the world. It scored r = -0.05 against GLORYS surface currents for
    the same day, where the corrected version scores +0.84.
    """
    assert ds._dim_names(["time", "longitude", "latitude"], "oscar") == (
        "latitude", "longitude")
    assert ds._dim_names(["time", "latitude", "longitude"], "ccmp") == (
        "latitude", "longitude")
    with pytest.raises(RuntimeError):
        ds._dim_names(["time", "x", "y"], "nonsense")


def test_constraint_puts_the_spans_in_declared_order():
    """A constraint is built from the DMR order, never from a fixed template."""
    oscar = ds._ce_for(["u", "v"], ["", "179:421", "378:480"])
    assert oscar == "/u[][179:421][378:480];/v[][179:421][378:480]"
    ccmp = ds._ce_for(["uwnd"], ["", "379:480", "179:420"])
    assert ccmp == "/uwnd[][379:480][179:420]"


def test_granule_date_ignores_the_concept_id():
    """The URL carries ten consecutive digits before the date does.

    `C2098858642-POCLOUD` matches an eight-digit date pattern, so a naive
    search over the whole URL gave every granule of the collection the same
    nonsense date and no day could be found.
    """
    url = ("https://opendap.earthdata.nasa.gov/collections/C2098858642-POCLOUD"
           "/granules/oscar_currents_final_20160615")
    granule = {"umm": {"RelatedUrls": [{"Subtype": "OPENDAP DATA", "URL": url}]}}
    assert ds._granule_date(granule) == "2016-06-15"
