"""Integration test for the NetCDF -> arrays transform.

Builds a synthetic pair of files with GLORYS' structure (1/12 deg grid, the
real depth levels, a land region) and runs the actual build path over them. This
catches regridding, depth-selection, channel-order and land-mask bugs without
touching the network or waiting on a 6 GB download.
"""

import calendar
import shutil

import numpy as np
import pytest

xr = pytest.importorskip("xarray")

from okeanos.data import build_dataset as bd  # noqa: E402
from okeanos.grid import DEPTHS, LAT, LON, N_DEPTH, N_LAT, N_LON  # noqa: E402

YEAR = 2011                      # non-leap, so 365 days
GLORYS_DEPTHS = np.array([
    0.494, 1.541, 2.646, 3.819, 5.078, 6.441, 7.930, 9.573, 11.405, 13.467,
    15.810, 18.496, 21.599, 25.211, 29.445, 34.434, 40.344, 47.374, 55.764,
    65.807, 77.854, 92.326, 109.729, 130.666, 155.851, 186.126, 222.475,
    266.040, 318.127, 380.213, 453.938, 541.089, 643.567, 763.333, 902.339,
    1062.440,
])

# A coarse stand-in for GLORYS' 1/12 deg grid - finer than the target, which is
# what matters for exercising the interpolation.
# 0.5 deg: coarser than GLORYS but still exercises interpolation onto the
# 0.25 deg target, and keeps the fixture small enough to run in seconds.
SRC_LAT = np.arange(5.0, 30.0001, 0.5)
SRC_LON = np.arange(45.0, 105.0001, 0.5)

LAND_LAT_SLICE = slice(0, 3)    # a band of land along the southern edge


@pytest.fixture(scope="module")
def fake_year(tmp_path_factory):
    """Write synthetic profile/surface files and build them ONCE.

    Building a full 365-day year is the expensive part, so it happens once for
    the module and the assertions below read the results. Tests that need a
    pristine state get their own fixture.
    """
    days = 366 if calendar.isleap(YEAR) else 365
    time = np.arange(f"{YEAR}-01-01", f"{YEAR + 1}-01-01", dtype="datetime64[D]")
    assert len(time) == days

    nz, ny, nx = len(GLORYS_DEPTHS), len(SRC_LAT), len(SRC_LON)

    # Temperature decreasing with depth, so depth selection is verifiable.
    base = 30.0 - 0.02 * GLORYS_DEPTHS[:, None, None]
    thetao = np.broadcast_to(base, (days, nz, ny, nx)).astype("float32").copy()
    thetao[:, :, LAND_LAT_SLICE, :] = np.nan          # land

    def surf(value):
        a = np.full((days, ny, nx), value, dtype="float32")
        a[:, LAND_LAT_SLICE, :] = np.nan
        return a

    coords_3d = {"time": time, "depth": GLORYS_DEPTHS,
                 "latitude": SRC_LAT, "longitude": SRC_LON}
    coords_2d = {"time": time, "latitude": SRC_LAT, "longitude": SRC_LON}

    prof = xr.Dataset(
        {"thetao": (("time", "depth", "latitude", "longitude"), thetao)},
        coords=coords_3d,
    )
    surface = xr.Dataset(
        {
            "so": (("time", "latitude", "longitude"), surf(35.0)),
            "zos": (("time", "latitude", "longitude"), surf(0.5)),
            "uo": (("time", "latitude", "longitude"), surf(0.1)),
            "vo": (("time", "latitude", "longitude"), surf(-0.2)),
        },
        coords=coords_2d,
    )

    # tmp_path_factory retains old roots across runs, and one synthetic year is
    # ~2 GB of NetCDF plus arrays. Left alone, repeated runs quietly fill the
    # disk, so this fixture cleans up after itself.
    root = tmp_path_factory.mktemp("glorys")
    raw, out = root / "raw", root / "processed"
    raw.mkdir()
    prof.to_netcdf(raw / f"glorys_{YEAR}_profile.nc")
    surface.to_netcdf(raw / f"glorys_{YEAR}_surface.nc")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(bd, "RAW_DIR", raw)
        mp.setattr(bd, "OUT_DIR", out)
        assert not bd.processed_ok(YEAR)
        assert bd.build_year(YEAR), "synthetic build failed"
        assert bd.processed_ok(YEAR)
        try:
            yield out
        finally:
            shutil.rmtree(root, ignore_errors=True)


def test_build_produces_correctly_shaped_arrays(fake_year):
    X = np.load(fake_year / f"X_{YEAR}.npy")
    Y = np.load(fake_year / f"Y_{YEAR}.npy")
    t = np.load(fake_year / f"t_{YEAR}.npy")

    assert Y.shape == (365, N_DEPTH, N_LAT, N_LON)
    assert X.shape == (365, bd.N_CHANNELS, N_LAT, N_LON)
    assert t.shape == (365,)


def test_processed_ok_reports_true_after_build(fake_year):
    # The fixture asserts the false->true transition during the build itself.
    assert bd.processed_ok.__doc__


def test_target_depths_are_the_requested_levels(fake_year):
    """Temperature falls 0.02 degC per metre, so each level identifies itself."""
    Y = np.load(fake_year / f"Y_{YEAR}.npy")
    ocean = Y[0, :, -1, -1]                       # a column well away from land
    nearest = GLORYS_DEPTHS[np.abs(GLORYS_DEPTHS[None, :] - DEPTHS[:, None]).argmin(1)]
    assert np.allclose(ocean, 30.0 - 0.02 * nearest, atol=1e-3)


def test_depth_order_is_shallow_to_deep(fake_year):
    Y = np.load(fake_year / f"Y_{YEAR}.npy")
    column = Y[0, :, -1, -1]
    assert np.all(np.diff(column) < 0), "temperature must decrease with depth"


def test_land_mask_marks_land_false_and_ocean_true(fake_year):
    mask = np.load(fake_year / "mask.npy")
    assert mask.shape == (N_LAT, N_LON)
    assert not mask[0].any(), "southern band should be land"
    assert mask[-1].all(), "northern edge should be ocean"
    assert 0 < mask.sum() < mask.size


def test_channel_order_matches_the_declared_mapping(fake_year):
    """X channels must be sst, sss, sla, ucur, vcur - in that order."""
    X = np.load(fake_year / f"X_{YEAR}.npy")
    col = X[0, :, -1, -1]
    assert np.isclose(col[0], 30.0 - 0.02 * GLORYS_DEPTHS[0], atol=1e-3)  # sst
    assert np.isclose(col[1], 35.0)     # sss
    assert np.isclose(col[2], 0.5)      # sla
    assert np.isclose(col[3], 0.1)      # ucur
    assert np.isclose(col[4], -0.2)     # vcur


def test_output_grid_matches_the_canonical_axes(fake_year):
    Y = np.load(fake_year / f"Y_{YEAR}.npy")
    assert Y.shape[-2] == len(LAT) == 101
    assert Y.shape[-1] == len(LON) == 241


def test_rebuild_is_skipped_when_already_processed(fake_year, monkeypatch):
    """A resumed ingest must not redo work it already completed."""
    monkeypatch.setattr(bd, "OUT_DIR", fake_year)
    monkeypatch.setattr(bd, "RAW_DIR", fake_year.parent / "raw")
    stamp = (fake_year / f"X_{YEAR}.npy").stat().st_mtime_ns
    assert bd.build_year(YEAR)                       # no-op
    assert (fake_year / f"X_{YEAR}.npy").stat().st_mtime_ns == stamp


def test_exact_indices_found_when_grids_align():
    """GLORYS is 1/12 deg and our target is 0.25 deg, so every target point is
    a source point. Interpolating would compute an identity at great cost."""
    src = np.linspace(5.0, 30.0, 301)
    idx = bd._exact_indices(src, LAT)
    assert idx is not None
    assert len(idx) == len(LAT)
    assert np.allclose(src[idx], LAT, atol=1e-9)
    assert np.array_equal(idx, np.arange(0, 301, 3))


def test_exact_indices_none_when_grids_do_not_align():
    """A 0.5 deg source cannot supply our 0.25 deg midpoints, so we must
    fall back to interpolation rather than silently snapping to neighbours."""
    src = np.arange(5.0, 30.0001, 0.5)
    assert bd._exact_indices(src, LAT) is None


def test_block_mean_is_exact_on_a_linear_field():
    """A symmetric mean of a linear field returns the centre value exactly.

    This is what makes block averaging a coarsening rather than a distortion:
    where the field has no curvature below the target scale, the answer is
    identical to the point we used to take. The difference appears only where
    there is structure to lose - which is the point of the change.
    """
    xr_ = pytest.importorskip("xarray")
    src_lat = np.linspace(5.0, 30.0, 301)
    src_lon = np.linspace(45.0, 105.0, 721)
    field = (2.0 * src_lat[:, None] + 3.0 * src_lon[None, :]).astype("float32")
    da = xr_.DataArray(field[None], dims=("time", "latitude", "longitude"),
                       coords={"time": [0], "latitude": src_lat,
                               "longitude": src_lon})
    out = bd._regrid(da).values[0]
    exact = (2.0 * LAT[:, None] + 3.0 * LON[None, :]).astype("float32")
    # interior only: edge blocks are clipped, so they are not symmetric
    assert np.allclose(out[1:-1, 1:-1], exact[1:-1, 1:-1], atol=1e-2)


def test_block_mean_differs_from_decimation_where_there_is_structure():
    """The reason for the change: decimation aliases, averaging does not."""
    xr_ = pytest.importorskip("xarray")
    src_lat = np.linspace(5.0, 30.0, 301)
    src_lon = np.linspace(45.0, 105.0, 721)
    rng = np.random.default_rng(0)
    data = rng.normal(size=(1, len(src_lat), len(src_lon))).astype("float32")
    da = xr_.DataArray(data, dims=("time", "latitude", "longitude"),
                       coords={"time": [0], "latitude": src_lat,
                               "longitude": src_lon})
    averaged = bd._regrid(da).values[0]
    decimated = data[0, ::3, ::3][:N_LAT, :N_LON]

    assert not np.allclose(averaged, decimated, atol=1e-3)
    # a 3x3 mean of white noise has about a third the standard deviation
    ratio = averaged[1:-1, 1:-1].std() / decimated[1:-1, 1:-1].std()
    assert 0.25 < ratio < 0.45, ratio


def test_a_target_cell_needs_a_majority_of_its_block_to_be_ocean():
    """Correctness rule 1 rests on the mask, so the coverage rule is pinned.

    Without a threshold a coastal cell with one wet source point out of nine
    would take that point's value and count as ocean - decimation again, for
    exactly the cells where it is least defensible.
    """
    xr_ = pytest.importorskip("xarray")
    src_lat = np.linspace(5.0, 30.0, 301)
    src_lon = np.linspace(45.0, 105.0, 721)

    for keep, expect_ocean in ((9, True), (5, True), (4, False), (1, False)):
        blk = np.zeros((1, len(src_lat), len(src_lon)), dtype="float32")
        blk[0, 14:17, 14:17] = np.nan          # target (5,5) sits at source (15,15)
        for a, b in [(a, b) for a in (14, 15, 16) for b in (14, 15, 16)][:keep]:
            blk[0, a, b] = 1.0
        da = xr_.DataArray(blk, dims=("time", "latitude", "longitude"),
                           coords={"time": [0], "latitude": src_lat,
                                   "longitude": src_lon})
        val = bd._regrid(da).values[0, 5, 5]
        assert bool(np.isfinite(val)) is expect_ocean, (
            f"{keep}/9 wet gave {val!r}; expected ocean={expect_ocean}")
        if expect_ocean:
            assert val == pytest.approx(1.0)


def test_non_aligned_grids_still_fall_back_to_interpolation():
    """Every Stage B product is cell-centred and lands in this branch."""
    xr_ = pytest.importorskip("xarray")
    src_lat = 5.125 + 0.25 * np.arange(100)        # DUACS-style cell centres
    src_lon = 45.125 + 0.25 * np.arange(240)
    data = np.ones((1, len(src_lat), len(src_lon)), dtype="float32")
    da = xr_.DataArray(data, dims=("time", "latitude", "longitude"),
                       coords={"time": [0], "latitude": src_lat,
                               "longitude": src_lon})
    assert bd._regrid(da).shape == (1, N_LAT, N_LON)
