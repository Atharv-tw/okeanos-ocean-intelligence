"""Download GLORYS12V1 subsets for the OceanEmbed domain.

GLORYS12V1 carries BOTH the subsurface temperature we predict and the surface
fields, so one source bootstraps inputs and targets (Stage A) while the real
satellite inputs are fetched separately (Stage B). Stage A is scaffolding: it is
scientifically circular and must never be submitted as a final result.

Two requests per year, not one
------------------------------
Only ``thetao`` needs the full water column - it is the target. The other four
are Stage-A *surface* inputs, so fetching them at every depth level is waste.
Measured on a 3-day probe over the full domain:

    combined   145 field-slices/day   189 MB / 399 s   ->  23.0 GB/year
    split       40 field-slices/day    52 MB / 101 s   ->   6.3 GB/year

Robustness
----------
This runs unattended for days, so:
  * every request is retried with exponential backoff;
  * downloads land on a temp path and are renamed only after they validate,
    so an interrupted run never leaves a half file that looks complete;
  * a year already on disk is verified (variables present, day count right)
    and skipped, making the whole job resumable.

Usage
-----
    python -m okeanos.data.download_glorys --split train
    python -m okeanos.data.download_glorys --year-list 2010 2020
    python -m okeanos.data.download_glorys --all --check
"""

from __future__ import annotations

import argparse
import calendar
import random
import sys
import time
from pathlib import Path

from okeanos.grid import LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, SPLITS
from okeanos.log import get, human_bytes, human_time

log = get("download")

DATASET_ID = "cmems_mod_glo_phy_my_0.083deg_P1D-m"
PRODUCT_ID = "GLOBAL_MULTIYEAR_PHY_001_030"

PROFILE_VARS = ["thetao"]                  # full column, 0-1100 m
SURFACE_VARS = ["so", "zos", "uo", "vo"]   # top level only

MAX_DEPTH = 1100.0   # past 1000 m so the deepest target level is bracketed
SURFACE_DEPTH = 1.0  # GLORYS' shallowest level sits at ~0.494 m

# Coarsening averages a 3 x 3 source block per target cell, so the cells on the
# domain boundary need a source row and column outside it or their blocks get
# clipped and their averages become one-sided. One 1/12 deg cell would do; 0.2
# deg is comfortably more and costs a few hundred cells per day. Same reasoning
# as MAX_DEPTH above: bracket the edge rather than extrapolate at it.
EDGE_MARGIN = 0.2

KINDS = {
    "profile": (PROFILE_VARS, MAX_DEPTH),
    "surface": (SURFACE_VARS, SURFACE_DEPTH),
}

# Sized against a real outage rather than a guess. On 2026-09-02 the Copernicus
# authentication service was unreachable for roughly 35 minutes; five attempts
# with a 30 s doubling base span about 7.5 minutes of waiting, so two years were
# abandoned that a slightly more patient policy would have ridden out. Seven
# attempts with the delay capped at 10 minutes spans ~25 minutes of waiting and
# covers an outage of that length, while the cap stops the last gaps growing to
# hours.
#
# The cost of over-waiting is small - this job is unattended and resumable - and
# the cost of under-waiting is a wasted pass over the whole archive.
MAX_ATTEMPTS = 7
BACKOFF_BASE = 30.0   # seconds; doubled each attempt, plus jitter
BACKOFF_CAP = 600.0

REPO_ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = REPO_ROOT / "data" / "raw" / "glorys"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _require_toolbox():
    try:
        import copernicusmarine
    except ImportError:
        sys.exit(
            "copernicusmarine is not installed.\n"
            "    pip install -r requirements.txt\n"
            "    copernicusmarine login"
        )
    return copernicusmarine


def year_path(year: int, kind: str) -> Path:
    return RAW_DIR / f"glorys_{year}_{kind}.nc"


def days_in_year(year: int) -> int:
    return 366 if calendar.isleap(year) else 365


def verify(path: Path, year: int, kind: str) -> tuple[bool, str]:
    """Check a downloaded file is complete and holds what we asked for.

    Returns (ok, reason). A file that fails here is treated as absent.
    """
    if not path.exists():
        return False, "missing"
    if path.stat().st_size < 1_000_000:
        return False, f"suspiciously small ({human_bytes(path.stat().st_size)})"
    try:
        import xarray as xr
        with xr.open_dataset(path) as ds:
            wanted = set(KINDS[kind][0])
            missing = wanted - set(ds.data_vars)
            if missing:
                return False, f"missing variables: {', '.join(sorted(missing))}"
            n = ds.sizes.get("time", 0)
            if n != days_in_year(year):
                return False, f"{n} days, expected {days_in_year(year)}"
    except Exception as exc:                      # corrupt / truncated NetCDF
        return False, f"unreadable: {type(exc).__name__}"
    return True, "ok"


def _subset(cm, year: int, kind: str, dest: Path) -> None:
    """One request, written to `dest`. Raises on failure."""
    variables, max_depth = KINDS[kind]
    cm.subset(
        dataset_id=DATASET_ID,
        variables=variables,
        minimum_longitude=LON_MIN - EDGE_MARGIN,
        maximum_longitude=LON_MAX + EDGE_MARGIN,
        minimum_latitude=LAT_MIN - EDGE_MARGIN,
        maximum_latitude=LAT_MAX + EDGE_MARGIN,
        start_datetime=f"{year}-01-01T00:00:00",
        end_datetime=f"{year}-12-31T23:59:59",
        minimum_depth=0.0,
        maximum_depth=max_depth,
        output_filename=dest.name,
        output_directory=str(dest.parent),
        overwrite=True,
    )


def fetch(year: int, kind: str, overwrite: bool = False) -> Path | None:
    """Download one (year, kind), with retries. Returns the path, or None."""
    final = year_path(year, kind)

    if not overwrite:
        ok, reason = verify(final, year, kind)
        if ok:
            log.info("%d %-7s already complete (%s) - skipping",
                     year, kind, human_bytes(final.stat().st_size))
            return final
        if final.exists():
            log.warning("%d %-7s on disk but invalid (%s) - refetching",
                        year, kind, reason)
            final.unlink()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    # Land on a temp name so an interrupted run cannot leave a file that a
    # later run would mistake for complete.
    #
    # The temp name must still END in '.nc': copernicusmarine appends '.nc' to
    # any output_filename lacking it, so '<name>.nc.part' would be written as
    # '<name>.nc.part.nc' and the rename below would fail - after the download
    # had already completed. '.part.nc' keeps the extension it wants.
    tmp = final.with_suffix(".part.nc")
    cm = _require_toolbox()

    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.time()
        try:
            log.info("%d %-7s requesting %s (attempt %d/%d)",
                     year, kind, ", ".join(KINDS[kind][0]), attempt, MAX_ATTEMPTS)
            tmp.unlink(missing_ok=True)
            _subset(cm, year, kind, tmp)

            ok, reason = verify(tmp, year, kind)
            if not ok:
                raise RuntimeError(f"downloaded file failed verification: {reason}")

            tmp.replace(final)
            log.info("%d %-7s done: %s in %s", year, kind,
                     human_bytes(final.stat().st_size),
                     human_time(time.time() - started))
            return final

        except KeyboardInterrupt:
            tmp.unlink(missing_ok=True)
            raise
        except Exception as exc:
            log.warning("%d %-7s attempt %d failed: %s: %s",
                        year, kind, attempt, type(exc).__name__, str(exc)[:160])
            tmp.unlink(missing_ok=True)
            if attempt == MAX_ATTEMPTS:
                log.error("%d %-7s giving up after %d attempts",
                          year, kind, MAX_ATTEMPTS)
                return None
            delay = min(BACKOFF_BASE * (2 ** (attempt - 1)), BACKOFF_CAP)
            delay += random.uniform(0, 10)
            log.info("retrying in %s", human_time(delay))
            time.sleep(delay)
    return None


def download_year(year: int, overwrite: bool = False) -> bool:
    """Fetch both subsets for one year. True only if both succeeded."""
    return all(fetch(year, kind, overwrite) is not None for kind in KINDS)


def year_complete(year: int) -> bool:
    return all(verify(year_path(year, k), year, k)[0] for k in KINDS)


# --------------------------------------------------------------------------- #
# reporting
# --------------------------------------------------------------------------- #

def check(years) -> None:
    print(f"raw dir: {RAW_DIR}\n")
    total = 0.0
    complete = 0
    for y in years:
        cells = []
        for kind in KINDS:
            p = year_path(y, kind)
            ok, reason = verify(p, y, kind)
            if p.exists():
                total += p.stat().st_size
            cells.append(f"{kind}:{'ok' if ok else reason}")
        done = all(verify(year_path(y, k), y, k)[0] for k in KINDS)
        complete += done
        print(f"  {y}  {'OK ' if done else '   '} " + "  ".join(cells))
    years = list(years)
    years = list(years)
    print(f"\n  raw on disk: {human_bytes(total)}   "
          f"raw present: {complete}/{len(years)}")

    # Raw files are deleted once their arrays are built, so "no raw" usually
    # means finished rather than not started. Judging progress from raw alone
    # reported "0/13 complete, ~44 h remaining" for a fully ingested archive.
    from okeanos.data.build_dataset import processed_ok

    outstanding = [y for y in years if not processed_ok(y)]
    print(f"  processed:   {len(years) - len(outstanding)}/{len(years)}")
    if outstanding:
        print(f"  outstanding: {', '.join(str(y) for y in outstanding)}")
        print(f"  estimated:   ~{len(outstanding) * 6.3:.0f} GB, "
              f"~{len(outstanding) * 1.2:.0f} h at measured throughput")
    else:
        print("  nothing outstanding - archive complete")


def resolve_years(args) -> list[int]:
    if args.all:
        lo = int(SPLITS["train"][0][:4])
        hi = max(int(v[1][:4]) for v in SPLITS.values())
        return list(range(lo, hi + 1))
    if args.split:
        a, b = SPLITS[args.split]
        return list(range(int(a[:4]), int(b[:4]) + 1))
    if args.year_list:
        # Preserve the given order - it is how you front-load a validation year
        # so a scoreable baseline exists before the whole span finishes. Dedupe
        # without sorting.
        seen: set[int] = set()
        return [y for y in args.year_list if not (y in seen or seen.add(y))]
    if args.years:
        return list(range(args.years[0], args.years[1] + 1))
    return [2010]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true",
                   help="every year across all splits (2010-2022)")
    g.add_argument("--split", choices=list(SPLITS), help="one split's years")
    g.add_argument("--years", nargs=2, type=int, metavar=("START", "END"))
    g.add_argument("--year-list", nargs="+", type=int, metavar="YEAR")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--check", action="store_true",
                    help="report what is on disk, download nothing")
    args = ap.parse_args()

    years = resolve_years(args)

    if args.check:
        check(years)
        return

    log.info("GLORYS12V1 | %.0f-%.0fN %.0f-%.0fE | years %s",
             LAT_MIN, LAT_MAX, LON_MIN, LON_MAX,
             ", ".join(str(y) for y in years))

    started = time.time()
    ok, failed = 0, []
    for i, y in enumerate(years, 1):
        log.info("--- year %d of %d: %d ---", i, len(years), y)
        if download_year(y, overwrite=args.overwrite):
            ok += 1
        else:
            failed.append(y)

    log.info("finished: %d/%d years in %s", ok, len(years),
             human_time(time.time() - started))
    if failed:
        log.error("failed years: %s", ", ".join(str(y) for y in failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
