"""Download the GLORYS12V1 subset for the OceanEmbed domain.

GLORYS12V1 carries BOTH the subsurface temperature we are trying to predict and
surface fields (SST, salinity, SSH, currents). That makes it a Stage-A bootstrap:
one download gives inputs *and* targets, so the whole pipeline can be built and
debugged in days instead of waiting on four separate satellite products.

    Stage A (this script)  model-derived inputs -> model-derived targets.
                           Scaffolding only. Scientifically circular, because
                           the PS requires *satellite* inputs. Never submit it
                           as a final result.
    Stage B                real satellite inputs (OISST, DUACS, SMAP, ERA5),
                           GLORYS kept only as the training target.

Product: GLOBAL_MULTIYEAR_PHY_001_030 (GLORYS12V1), 1/12 deg, 50 depth levels,
daily, 1993 -> present.

Prerequisites
-------------
    pip install copernicusmarine
    copernicusmarine login        # free account, credentials cached to disk

Usage
-----
    python -m okeanos.data.download_glorys --years 2010 2012
    python -m okeanos.data.download_glorys --years 2010 2022 --check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from okeanos.grid import LAT_MAX, LAT_MIN, LON_MAX, LON_MIN

DATASET_ID = "cmems_mod_glo_phy_my_0.083deg_P1D-m"
PRODUCT_ID = "GLOBAL_MULTIYEAR_PHY_001_030"

# thetao is the target; the rest are the Stage-A surface inputs.
VARIABLES = ["thetao", "so", "zos", "uo", "vo"]

MAX_DEPTH = 1100.0  # a little past 1000 m so the deepest target level is bracketed

REPO_ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = REPO_ROOT / "data" / "raw" / "glorys"


def _require_toolbox():
    try:
        import copernicusmarine  # noqa: F401
    except ImportError:
        sys.exit(
            "copernicusmarine is not installed.\n"
            "    pip install copernicusmarine\n"
            "    copernicusmarine login"
        )
    return __import__("copernicusmarine")


def year_path(year: int) -> Path:
    return RAW_DIR / f"glorys_{year}.nc"


def download_year(year: int, overwrite: bool = False) -> Path:
    """Fetch one calendar year, subset server-side. Returns the file path."""
    cm = _require_toolbox()
    out = year_path(year)
    if out.exists() and not overwrite:
        size_mb = out.stat().st_size / 1e6
        print(f"  {year}  already present ({size_mb:,.0f} MB) - skipping")
        return out

    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"  {year}  requesting subset ...", flush=True)

    cm.subset(
        dataset_id=DATASET_ID,
        variables=VARIABLES,
        minimum_longitude=LON_MIN,
        maximum_longitude=LON_MAX,
        minimum_latitude=LAT_MIN,
        maximum_latitude=LAT_MAX,
        start_datetime=f"{year}-01-01T00:00:00",
        end_datetime=f"{year}-12-31T23:59:59",
        minimum_depth=0.0,
        maximum_depth=MAX_DEPTH,
        output_filename=out.name,
        output_directory=str(out.parent),
        overwrite=True,
    )
    print(f"  {year}  done -> {out} ({out.stat().st_size / 1e6:,.0f} MB)")
    return out


def check(years: range) -> None:
    """Report which years are on disk without downloading anything."""
    print(f"raw dir: {RAW_DIR}")
    total = 0.0
    missing = []
    for y in years:
        p = year_path(y)
        if p.exists():
            mb = p.stat().st_size / 1e6
            total += mb
            print(f"  {y}  {mb:>9,.0f} MB")
        else:
            missing.append(y)
            print(f"  {y}  {'-':>9}")
    print(f"\n  on disk: {total:,.0f} MB across {len(list(years)) - len(missing)} year(s)")
    if missing:
        print(f"  missing: {', '.join(str(y) for y in missing)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--years", nargs=2, type=int, metavar=("START", "END"), default=[2010, 2012],
        help="inclusive year range (default: 2010 2012)",
    )
    ap.add_argument("--overwrite", action="store_true", help="re-download existing files")
    ap.add_argument("--check", action="store_true", help="report what is on disk, download nothing")
    args = ap.parse_args()

    years = range(args.years[0], args.years[1] + 1)

    if args.check:
        check(years)
        return

    print(f"GLORYS12V1 subset  |  {LAT_MIN}-{LAT_MAX}N  {LON_MIN}-{LON_MAX}E  |  0-{MAX_DEPTH:.0f} m")
    print(f"variables: {', '.join(VARIABLES)}")
    print(f"target:    {RAW_DIR}\n")

    for y in years:
        try:
            download_year(y, overwrite=args.overwrite)
        except Exception as exc:  # keep going; one bad year should not stop the run
            print(f"  {y}  FAILED: {exc}", file=sys.stderr)

    print("\nnext: python -m okeanos.data.build_dataset")


if __name__ == "__main__":
    main()
