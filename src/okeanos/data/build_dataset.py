"""Turn raw GLORYS NetCDF into cached arrays on the fixed target grid.

Produces, per year, in data/processed/:
    X_<year>.npy    (n_days, n_channels, 101, 241)  float32  surface inputs
    Y_<year>.npy    (n_days, 15,         101, 241)  float32  temperature by depth
    t_<year>.npy    (n_days,)                       datetime64[D]

and once, in data/processed/:
    mask.npy        (101, 241)  bool   True = ocean, False = land

The land mask matters more than it looks. If the loss is not masked, the model
spends capacity predicting land and every metric is quietly wrong.

Usage
-----
    python -m okeanos.data.build_dataset --years 2010 2012
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from okeanos.grid import DEPTHS, LAT, LON, N_DEPTH, N_LAT, N_LON

REPO_ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = REPO_ROOT / "data" / "raw" / "glorys"
OUT_DIR = REPO_ROOT / "data" / "processed"

# Stage A: surface inputs taken from GLORYS itself (no winds available).
# Stage B replaces these with real satellite products and adds uwnd/vwnd.
STAGE_A_CHANNELS = ["sst", "sss", "sla", "ucur", "vcur"]

# GLORYS variable -> our channel name
SURFACE_FROM_GLORYS = {
    "thetao": "sst",   # shallowest level
    "so": "sss",
    "zos": "sla",
    "uo": "ucur",
    "vo": "vcur",
}


def _open(path: Path):
    try:
        import xarray as xr
    except ImportError:
        raise SystemExit("xarray is required:  pip install xarray netcdf4 dask")
    return xr.open_dataset(path)


def _regrid(da):
    """Interpolate a GLORYS field (1/12 deg) onto the 0.25 deg target grid."""
    lat_name = "latitude" if "latitude" in da.dims else "lat"
    lon_name = "longitude" if "longitude" in da.dims else "lon"
    return da.interp({lat_name: LAT, lon_name: LON}, method="linear")


def build_year(year: int, overwrite: bool = False) -> bool:
    # The downloader splits each year into a full-column file (thetao) and a
    # surface-only file (so, zos, uo, vo). See download_glorys for why.
    prof = RAW_DIR / f"glorys_{year}_profile.nc"
    surf = RAW_DIR / f"glorys_{year}_surface.nc"
    missing = [p.name for p in (prof, surf) if not p.exists()]
    if missing:
        print(f"  {year}  raw file(s) missing: {', '.join(missing)}"
              f" - run download_glorys first")
        return False

    x_out = OUT_DIR / f"X_{year}.npy"
    if x_out.exists() and not overwrite:
        print(f"  {year}  already processed - skipping")
        return True

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dp = _open(prof)
    dsu = _open(surf)
    depth_name = "depth" if "depth" in dp.dims else "deptht"

    # --- target: temperature at the 15 requested depths ----------------------
    thetao = _regrid(dp["thetao"])
    tgt = thetao.sel({depth_name: DEPTHS}, method="nearest")
    Y = tgt.transpose("time", depth_name, ...).values.astype("float32")

    # --- inputs: SST from the profile file, the rest from the surface file ---
    channels = []
    for gv, _name in SURFACE_FROM_GLORYS.items():
        da = dp[gv] if gv in dp else dsu[gv]
        if depth_name in da.dims:
            da = da.isel({depth_name: 0})     # shallowest level ~0.494 m
        channels.append(_regrid(da).values.astype("float32"))
    X = np.stack(channels, axis=1)            # (time, channel, lat, lon)

    times = dp["time"].values.astype("datetime64[D]")
    assert len(times) == X.shape[0] == Y.shape[0], "profile/surface time mismatch"

    # --- land mask, derived once from the surface target ---------------------
    mask_path = OUT_DIR / "mask.npy"
    if not mask_path.exists():
        mask = np.isfinite(Y[0, 0])
        np.save(mask_path, mask)
        ocean = int(mask.sum())
        print(f"        land mask written: {ocean:,} ocean cells of {mask.size:,}"
              f" ({100 * ocean / mask.size:.1f}%)")

    assert Y.shape[1:] == (N_DEPTH, N_LAT, N_LON), f"bad target shape {Y.shape}"
    assert X.shape[2:] == (N_LAT, N_LON), f"bad input shape {X.shape}"

    np.save(x_out, X)
    np.save(OUT_DIR / f"Y_{year}.npy", Y)
    np.save(OUT_DIR / f"t_{year}.npy", times)
    dp.close()
    dsu.close()

    print(f"  {year}  X{X.shape}  Y{Y.shape}  "
          f"({(X.nbytes + Y.nbytes) / 1e6:,.0f} MB)")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--years", nargs=2, type=int, metavar=("START", "END"))
    ap.add_argument("--year-list", nargs="+", type=int, metavar="YEAR")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    if args.year_list:
        years = sorted(set(args.year_list))
    elif args.years:
        years = list(range(args.years[0], args.years[1] + 1))
    else:
        years = [2010, 2011, 2012]

    print(f"channels (Stage A): {', '.join(STAGE_A_CHANNELS)}")
    print(f"depths: {N_DEPTH} levels, {DEPTHS[0]:.0f}-{DEPTHS[-1]:.0f} m")
    print(f"out: {OUT_DIR}\n")

    ok = 0
    for y in years:
        ok += bool(build_year(y, overwrite=args.overwrite))
    print(f"\n{ok} year(s) ready")


if __name__ == "__main__":
    main()
