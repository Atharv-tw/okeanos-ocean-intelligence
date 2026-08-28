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

# Two requests per year, not one.
#
# Only thetao needs the full water column - it is the prediction target. The
# other four are Stage-A *surface* inputs, so pulling them at every depth level
# is pure waste. Measured on a 3-day probe: one combined request fetches 145
# field-slices per day (63 MB/day, 23 GB/year); splitting it fetches 40
# (3.6x less). That is the difference between a 40-hour download and an 11-hour
# one for three years.
PROFILE_VARS = ["thetao"]                  # full column, 0-1100 m
SURFACE_VARS = ["so", "zos", "uo", "vo"]   # top level only

MAX_DEPTH = 1100.0   # past 1000 m so the deepest target level is bracketed
SURFACE_DEPTH = 1.0  # GLORYS' shallowest level sits at ~0.494 m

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


def year_path(year: int, kind: str = "profile") -> Path:
    return RAW_DIR / f"glorys_{year}_{kind}.nc"


def _fetch(cm, year: int, kind: str, variables: list[str], max_depth: float) -> Path:
    out = year_path(year, kind)
    out.parent.mkdir(parents=True, exist_ok=True)
    cm.subset(
        dataset_id=DATASET_ID,
        variables=variables,
        minimum_longitude=LON_MIN,
        maximum_longitude=LON_MAX,
        minimum_latitude=LAT_MIN,
        maximum_latitude=LAT_MAX,
        start_datetime=f"{year}-01-01T00:00:00",
        end_datetime=f"{year}-12-31T23:59:59",
        minimum_depth=0.0,
        maximum_depth=max_depth,
        output_filename=out.name,
        output_directory=str(out.parent),
        overwrite=True,
    )
    return out


def download_year(year: int, overwrite: bool = False) -> list[Path]:
    """Fetch one calendar year as two server-side subsets. Returns file paths."""
    cm = _require_toolbox()
    jobs = [
        ("profile", PROFILE_VARS, MAX_DEPTH),
        ("surface", SURFACE_VARS, SURFACE_DEPTH),
    ]
    paths = []
    for kind, variables, max_depth in jobs:
        out = year_path(year, kind)
        if out.exists() and not overwrite:
            print(f"  {year} {kind:7s} already present "
                  f"({out.stat().st_size / 1e6:,.0f} MB) - skipping", flush=True)
            paths.append(out)
            continue
        print(f"  {year} {kind:7s} requesting {', '.join(variables)} ...", flush=True)
        out = _fetch(cm, year, kind, variables, max_depth)
        print(f"  {year} {kind:7s} done ({out.stat().st_size / 1e6:,.0f} MB)", flush=True)
        paths.append(out)
    return paths


def check(years) -> None:
    """Report which years are on disk without downloading anything."""
    print(f"raw dir: {RAW_DIR}")
    total = 0.0
    complete = 0
    for y in years:
        sizes = []
        for kind in ("profile", "surface"):
            p = year_path(y, kind)
            sizes.append(p.stat().st_size / 1e6 if p.exists() else None)
        got = [s for s in sizes if s is not None]
        total += sum(got)
        complete += len(got) == 2
        cells = "  ".join(f"{k}:{'-' if s is None else format(s, ',.0f') + ' MB'}"
                          for k, s in zip(("profile", "surface"), sizes))
        print(f"  {y}  {cells}")
    print(f"\n  on disk: {total:,.0f} MB   complete years: {complete}/{len(list(years))}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--years", nargs=2, type=int, metavar=("START", "END"),
        help="inclusive year range, e.g. --years 2010 2012",
    )
    ap.add_argument(
        "--year-list", nargs="+", type=int, metavar="YEAR",
        help="explicit years, e.g. --year-list 2010 2020 (train and val need not be contiguous)",
    )
    ap.add_argument("--overwrite", action="store_true", help="re-download existing files")
    ap.add_argument("--check", action="store_true", help="report what is on disk, download nothing")
    args = ap.parse_args()

    if args.year_list:
        years = sorted(set(args.year_list))
    elif args.years:
        years = list(range(args.years[0], args.years[1] + 1))
    else:
        years = [2010, 2011, 2012]

    if args.check:
        check(years)
        return

    print(f"GLORYS12V1 subset  |  {LAT_MIN}-{LAT_MAX}N  {LON_MIN}-{LON_MAX}E")
    print(f"  profile: {', '.join(PROFILE_VARS)}  (0-{MAX_DEPTH:.0f} m)")
    print(f"  surface: {', '.join(SURFACE_VARS)}  (0-{SURFACE_DEPTH:.0f} m)")
    print(f"  years:   {', '.join(str(y) for y in years)}")
    print(f"  target:  {RAW_DIR}\n")

    for y in years:
        try:
            download_year(y, overwrite=args.overwrite)
        except Exception as exc:  # keep going; one bad year should not stop the run
            print(f"  {y}  FAILED: {exc}", file=sys.stderr)

    print("\nnext: python -m okeanos.data.build_dataset")


if __name__ == "__main__":
    main()
