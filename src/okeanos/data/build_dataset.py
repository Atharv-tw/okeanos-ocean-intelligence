"""Turn raw GLORYS NetCDF into cached arrays on the fixed target grid.

Produces, per year, in data/processed/:
    X_<year>.npy    (n_days, 5,  101, 241)  float32  surface inputs
    Y_<year>.npy    (n_days, 15, 101, 241)  float32  temperature by depth
    t_<year>.npy    (n_days,)               datetime64[D]

and once:
    mask.npy        (101, 241)  bool   True = ocean, False = land

The land mask matters more than it looks. If the loss is not masked, the model
spends capacity predicting land and every metric is quietly wrong.

Usage
-----
    python -m okeanos.data.build_dataset --split train
"""

from __future__ import annotations

import argparse
import calendar
from pathlib import Path

import numpy as np

from okeanos.grid import DEPTHS, LAT, LON, N_DEPTH, N_LAT, N_LON, SPLITS
from okeanos.log import get, human_bytes

log = get("build")

REPO_ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = REPO_ROOT / "data" / "raw" / "glorys"
OUT_DIR = REPO_ROOT / "data" / "processed"

# Stage A: surface inputs taken from GLORYS itself (no winds available).
# Stage B replaces these with real satellite products and adds uwnd/vwnd.
STAGE_A_CHANNELS = ["sst", "sss", "sla", "ucur", "vcur"]

# GLORYS variable -> our channel name, in fixed channel order.
SURFACE_FROM_GLORYS = {
    "thetao": "sst",   # shallowest level
    "so": "sss",
    "zos": "sla",
    "uo": "ucur",
    "vo": "vcur",
}
N_CHANNELS = len(SURFACE_FROM_GLORYS)

# Days processed per pass. One block of thetao at source resolution is
# block x 15 x 301 x 721 float32: ~391 MB at 30 days, against 4.75 GB for a
# whole year. Interpolation needs working space on top of that, so 30 keeps the
# peak comfortably inside the ~1.5 GB free while a download is running. Lower it
# if the build is ever run alongside something heavier.
BLOCK_DAYS = 30

# Coarsening 1/12 deg -> 0.25 deg averages a 3 x 3 source block per target cell.
REGRID_RADIUS = 1
# ...and a target cell is ocean only if a majority of that block is. Measured on
# a real day: this rule and the old centre-point rule disagree on 30 cells of
# 24,341 (0.12%), so the ocean mask is effectively unchanged while every value
# is now backed by a majority of its own area rather than a single point.
MIN_BLOCK_COVERAGE = 5


def x_path(year: int) -> Path:
    return OUT_DIR / f"X_{year}.npy"


def y_path(year: int) -> Path:
    return OUT_DIR / f"Y_{year}.npy"


def t_path(year: int) -> Path:
    return OUT_DIR / f"t_{year}.npy"


def mask_path() -> Path:
    return OUT_DIR / "mask.npy"


def build_stamp_path(data_dir: Path | None = None) -> Path:
    return (Path(data_dir) if data_dir else OUT_DIR) / "BUILD.json"


# Bumped whenever a change makes previously built arrays incomparable with new
# ones. Arrays carry no record of how they were made, and this project has
# already been bitten once by a cached artefact with no provenance - a
# norm_stats.npz built from a single year survived until ten had landed.
BUILD_VERSION = 2
BUILD_METHOD = "block_mean_3x3"


def write_build_stamp() -> None:
    import json
    with build_stamp_path().open("w", encoding="utf-8") as fh:
        json.dump({"version": BUILD_VERSION, "regrid": BUILD_METHOD,
                   "radius": REGRID_RADIUS,
                   "min_block_coverage": MIN_BLOCK_COVERAGE}, fh, indent=2)


def check_build_stamp(data_dir: Path | None = None) -> str | None:
    """None if the arrays on disk were built by this code, else why not.

    Version 1 decimated - it took the middle cell of each 3 x 3 block. Version 2
    averages. The two differ by 0.065 degC RMS, which is small enough to look
    like noise in a results table and large enough to make numbers from the two
    incomparable. Nothing in the array files themselves records which they are.

    Takes the directory being read rather than assuming the repository's own
    data/processed. Training on Kaggle passes --data-dir at a mounted dataset,
    and a guard that checks the wrong directory reports "no BUILD.json" for
    arrays that are perfectly current - a false alarm that teaches people to
    ignore it, which is worse than having no guard.
    """
    import json
    p = build_stamp_path(data_dir)
    if not p.exists():
        return (f"{p.parent} has no BUILD.json, so it predates build "
                f"version {BUILD_VERSION} ({BUILD_METHOD}) and was almost "
                "certainly built by decimation. Re-run the ingest.")
    with p.open(encoding="utf-8") as fh:
        got = json.load(fh)
    if int(got.get("version", 0)) != BUILD_VERSION:
        return (f"{p.parent} was built by version {got.get('version')} "
                f"({got.get('regrid')}); this code is version {BUILD_VERSION} "
                f"({BUILD_METHOD}). Re-run the ingest.")
    return None


def processed_ok(year: int) -> bool:
    """True if this year's arrays exist with the right shapes."""
    paths = [x_path(year), y_path(year), t_path(year)]
    if not all(p.exists() for p in paths):
        return False
    try:
        X = np.load(x_path(year), mmap_mode="r")
        Y = np.load(y_path(year), mmap_mode="r")
        t = np.load(t_path(year), mmap_mode="r")
    except Exception:
        return False
    days = 366 if calendar.isleap(year) else 365
    return (
        X.shape == (days, N_CHANNELS, N_LAT, N_LON)
        and Y.shape == (days, N_DEPTH, N_LAT, N_LON)
        and t.shape == (days,)
    )


def _open(path: Path):
    try:
        import xarray as xr
    except ImportError:
        raise SystemExit("xarray is required:  pip install -r requirements.txt") from None
    return xr.open_dataset(path)


def _exact_indices(src, target, tol=1e-6):
    """Indices of `target` within `src`, or None if they do not coincide.

    GLORYS is 1/12 deg on a grid whose points land exactly on our 0.25 deg
    targets (0.25 / (1/12) = 3), so every target latitude and longitude is a
    source point. Verified against the real files: max|src[::3] - target| = 0.
    """
    src = np.asarray(src)
    target = np.asarray(target)
    if src.size < target.size:
        return None
    idx = np.abs(src[None, :] - target[:, None]).argmin(axis=1)
    if np.abs(src[idx] - target).max() > tol:
        return None
    return idx


def _block_mean(arr, lat_idx, lon_idx):
    """Average each (2r+1) x (2r+1) source block onto one target point.

    Gathers at the block offsets rather than convolving the whole field: nine
    reads of a target-sized array instead of nine copies of a source-sized one.
    On a 30-day block that is the difference between ~250 MB and several GB, and
    memory is the constraint this module exists to respect.

    Land is NaN and simply does not contribute. A target cell needs
    MIN_BLOCK_COVERAGE of its nine source points to be finite, so a value is
    always the mean of a majority of its own area and never one stray ocean
    point beside a coast.
    """
    r = REGRID_RADIUS
    ny, nx = arr.shape[-2], arr.shape[-1]
    shape = arr.shape[:-2] + (lat_idx.size, lon_idx.size)
    total = np.zeros(shape, dtype="float32")
    count = np.zeros(shape, dtype="uint8")

    for di in range(-r, r + 1):
        li = lat_idx + di
        in_lat = (li >= 0) & (li < ny)
        for dj in range(-r, r + 1):
            lj = lon_idx + dj
            in_lon = (lj >= 0) & (lj < nx)
            block = arr[..., np.clip(li, 0, ny - 1), :][..., :, np.clip(lj, 0, nx - 1)]
            ok = np.isfinite(block) & in_lat[:, None] & in_lon[None, :]
            total += np.where(ok, block, np.float32(0.0))
            count += ok

    with np.errstate(invalid="ignore", divide="ignore"):
        out = total / count
    out[count < MIN_BLOCK_COVERAGE] = np.nan
    return out


def _regrid(da):
    """Put a GLORYS field onto the 0.25 deg target grid, by block averaging.

    GLORYS is 1/12 deg and the target is 0.25 deg, so three source cells span
    one target cell on each axis. This used to take the middle one - fast, and
    the reason a build went from exhausting memory to fifteen seconds - but
    decimation discards eight of every nine cells and aliases whatever sits
    below the target scale. Measured against a 3 x 3 mean on real data: 0.065
    degC RMS difference overall, and up to 2.55 degC at fronts, where the
    middle cell is least representative of its neighbourhood. Averaging is the
    honest coarsening. See RESEARCH_LOG.md 2.9.

    It is also nearly free in variance terms - the block mean retains 0.9987 of
    the decimated field's variance - so this is a correctness fix and not a way
    of making the target easier to predict.

    Products whose grid does not align fall back to interpolation. Every Stage B
    source is in that category: they are cell-centred where GLORYS is
    node-registered, so none of them index exactly.
    """
    lat_name = "latitude" if "latitude" in da.dims else "lat"
    lon_name = "longitude" if "longitude" in da.dims else "lon"

    lat_idx = _exact_indices(da[lat_name].values, LAT)
    lon_idx = _exact_indices(da[lon_name].values, LON)
    if lat_idx is None or lon_idx is None:
        return da.interp({lat_name: LAT, lon_name: LON}, method="linear")

    import xarray as xr

    others = [d for d in da.dims if d not in (lat_name, lon_name)]
    da = da.transpose(*others, lat_name, lon_name)
    out = _block_mean(np.asarray(da.values, dtype="float32"), lat_idx, lon_idx)

    coords = {d: da.coords[d] for d in others if d in da.coords}
    coords[lat_name] = LAT
    coords[lon_name] = LON
    return xr.DataArray(out, dims=(*others, lat_name, lon_name), coords=coords)


def _save_atomic(path: Path, arr: np.ndarray) -> None:
    """Write via a temp file so an interrupted run leaves no half array.

    np.save appends '.npy' to any path that lacks it, so the temp file is
    written through an open handle - passing the '.part' path directly would
    silently produce 'x.npy.part.npy' and the rename below would fail.
    """
    tmp = path.with_suffix(".npy.part")
    with tmp.open("wb") as fh:
        np.save(fh, arr)
    tmp.replace(path)


def build_year(year: int, overwrite: bool = False, block: int = BLOCK_DAYS) -> bool:
    """Build one year's arrays, processing time in blocks.

    A whole year cannot be held in memory. After depth selection the source
    array is 365 x 15 x 301 x 721 float32 ~= 4.7 GB, and xarray's .interp()
    materialises it, so a naive build needs more RAM than this class of machine
    has. Instead the year is processed `block` days at a time and written
    straight into a memory-mapped .npy, so peak RAM stays proportional to the
    block rather than the year.
    """
    prof = RAW_DIR / f"glorys_{year}_profile.nc"
    surf = RAW_DIR / f"glorys_{year}_surface.nc"
    missing = [p.name for p in (prof, surf) if not p.exists()]
    if missing:
        log.error("%d raw file(s) missing: %s - run the downloader first",
                  year, ", ".join(missing))
        return False

    if processed_ok(year) and not overwrite:
        log.info("%d already processed - skipping", year)
        return True

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    days = 366 if calendar.isleap(year) else 365

    x_tmp = x_path(year).with_suffix(".part.npy")
    y_tmp = y_path(year).with_suffix(".part.npy")
    for p in (x_tmp, y_tmp):
        p.unlink(missing_ok=True)

    try:
        with _open(prof) as dp, _open(surf) as dsu:
            depth_name = "depth" if "depth" in dp.dims else "deptht"
            n = dp.sizes["time"]
            if n != days:
                log.error("%d raw file has %d days, expected %d", year, n, days)
                return False

            times = dp["time"].values.astype("datetime64[D]")

            # Preallocate on disk; each block is written in place.
            Y = np.lib.format.open_memmap(
                y_tmp, mode="w+", dtype="float32",
                shape=(n, N_DEPTH, N_LAT, N_LON))
            X = np.lib.format.open_memmap(
                x_tmp, mode="w+", dtype="float32",
                shape=(n, N_CHANNELS, N_LAT, N_LON))

            for start in range(0, n, block):
                sl = slice(start, min(start + block, n))

                # Select depths BEFORE regridding. GLORYS ships 36 levels in
                # 0-1100 m and we keep 15, so interpolating first would do 2.4x
                # the work and throw most of it away.
                tgt = dp["thetao"].isel(time=sl).sel(
                    {depth_name: DEPTHS}, method="nearest")
                Y[sl] = _regrid(tgt).transpose(
                    "time", depth_name, ...).values.astype("float32")

                for ci, gv in enumerate(SURFACE_FROM_GLORYS):
                    src = dp if gv in dp.data_vars else dsu
                    da = src[gv].isel(time=sl)
                    if depth_name in da.dims:
                        da = da.isel({depth_name: 0})   # shallowest ~0.494 m
                    X[sl, ci] = _regrid(da).values.astype("float32")

                if start % (block * 4) == 0:
                    log.info("%d  %3d/%d days", year, sl.stop, n)

            # --- land mask, derived once from the surface target -------------
            if not mask_path().exists():
                mask = np.isfinite(np.asarray(Y[0, 0]))
                _save_atomic(mask_path(), mask)
                ocean = int(mask.sum())
                log.info("land mask written: %d ocean cells of %d (%.1f%%)",
                         ocean, mask.size, 100 * ocean / mask.size)
            write_build_stamp()

            nbytes = X.nbytes + Y.nbytes
            Y.flush()
            X.flush()
            del Y, X                       # release the mappings before renaming
    except Exception:
        for p in (x_tmp, y_tmp):
            p.unlink(missing_ok=True)
        raise

    _save_atomic(t_path(year), times)
    y_tmp.replace(y_path(year))
    x_tmp.replace(x_path(year))   # last: its presence signals a complete year

    if not processed_ok(year):
        log.error("%d built arrays failed validation", year)
        return False

    log.info("%d built (%s)", year, human_bytes(nbytes))
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true")
    g.add_argument("--split", choices=list(SPLITS))
    g.add_argument("--years", nargs=2, type=int, metavar=("START", "END"))
    g.add_argument("--year-list", nargs="+", type=int, metavar="YEAR")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    from okeanos.data.download_glorys import resolve_years
    years = resolve_years(args)

    log.info("building %d year(s); channels: %s",
             len(years), ", ".join(STAGE_A_CHANNELS))

    ok = sum(build_year(y, overwrite=args.overwrite) for y in years)
    log.info("%d/%d year(s) ready", ok, len(years))


if __name__ == "__main__":
    main()
