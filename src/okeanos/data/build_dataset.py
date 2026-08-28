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


def x_path(year: int) -> Path:
    return OUT_DIR / f"X_{year}.npy"


def y_path(year: int) -> Path:
    return OUT_DIR / f"Y_{year}.npy"


def t_path(year: int) -> Path:
    return OUT_DIR / f"t_{year}.npy"


def mask_path() -> Path:
    return OUT_DIR / "mask.npy"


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


def _regrid(da):
    """Interpolate a GLORYS field (1/12 deg) onto the 0.25 deg target grid."""
    lat_name = "latitude" if "latitude" in da.dims else "lat"
    lon_name = "longitude" if "longitude" in da.dims else "lon"
    return da.interp({lat_name: LAT, lon_name: LON}, method="linear")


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


def build_year(year: int, overwrite: bool = False) -> bool:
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

    with _open(prof) as dp, _open(surf) as dsu:
        depth_name = "depth" if "depth" in dp.dims else "deptht"

        # --- target: temperature at the 15 requested depths ------------------
        # Select depths BEFORE regridding. GLORYS ships 36 levels in 0-1100 m
        # and we keep 15, so interpolating first would do 2.4x the work and
        # throw most of it away.
        tgt = dp["thetao"].sel({depth_name: DEPTHS}, method="nearest")
        tgt = _regrid(tgt)
        Y = tgt.transpose("time", depth_name, ...).values.astype("float32")

        # --- inputs: SST from the profile file, the rest from the surface ----
        channels = []
        for gv in SURFACE_FROM_GLORYS:
            da = dp[gv] if gv in dp.data_vars else dsu[gv]
            if depth_name in da.dims:
                da = da.isel({depth_name: 0})     # shallowest level ~0.494 m
            channels.append(_regrid(da).values.astype("float32"))
        X = np.stack(channels, axis=1)            # (time, channel, lat, lon)

        times = dp["time"].values.astype("datetime64[D]")

    days = 366 if calendar.isleap(year) else 365
    if not (len(times) == X.shape[0] == Y.shape[0] == days):
        log.error("%d day-count mismatch: t=%d X=%d Y=%d, expected %d",
                  year, len(times), X.shape[0], Y.shape[0], days)
        return False
    if Y.shape[1:] != (N_DEPTH, N_LAT, N_LON):
        log.error("%d bad target shape %s", year, Y.shape)
        return False
    if X.shape[1:] != (N_CHANNELS, N_LAT, N_LON):
        log.error("%d bad input shape %s", year, X.shape)
        return False

    # --- land mask, derived once from the surface target ---------------------
    if not mask_path().exists():
        mask = np.isfinite(Y[0, 0])
        _save_atomic(mask_path(), mask)
        ocean = int(mask.sum())
        log.info("land mask written: %d ocean cells of %d (%.1f%%)",
                 ocean, mask.size, 100 * ocean / mask.size)

    _save_atomic(y_path(year), Y)
    _save_atomic(t_path(year), times)
    _save_atomic(x_path(year), X)   # last: its presence signals a complete year

    log.info("%d built X%s Y%s (%s)", year, X.shape, Y.shape,
             human_bytes(X.nbytes + Y.nbytes))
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
