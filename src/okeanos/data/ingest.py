"""End-to-end ingest: download a year, build its arrays, free the raw file.

Running download-everything-then-build-everything would need ~82 GB of raw
NetCDF on disk at once. Processing each year as it lands keeps peak usage to one
raw year (~6.3 GB) plus the processed arrays (~0.7 GB/year), and means a run
interrupted on day three does not lose days one and two.

Raw files are deleted after their arrays verify. Pass --keep-raw to retain them
(useful if you expect to re-derive the arrays with different settings, and have
the disk to spare).

Usage
-----
    python -m okeanos.data.ingest --all
    python -m okeanos.data.ingest --split train --keep-raw
    python -m okeanos.data.ingest --all --check
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time

from okeanos.data.build_dataset import build_year, processed_ok
from okeanos.data.download_glorys import (
    KINDS,
    download_year,
    resolve_years,
    year_path,
)
from okeanos.data.download_glorys import (
    check as download_check,
)
from okeanos.grid import SPLITS
from okeanos.log import get, human_bytes, human_time

log = get("ingest")


def drop_raw(year: int) -> int:
    """Delete a year's raw NetCDF. Returns bytes freed."""
    freed = 0
    for kind in KINDS:
        p = year_path(year, kind)
        if p.exists():
            freed += p.stat().st_size
            p.unlink()
    if freed:
        log.info("%d freed %s of raw NetCDF", year, human_bytes(freed))
    return freed


def ingest_year_isolated(year: int, keep_raw: bool = False,
                         overwrite: bool = False) -> bool:
    """Run one year in a child process, so its memory is reclaimed afterwards.

    Measured over four years in one long-lived process: committed memory grew to
    ~5.9 GB against 7.3 GB of physical RAM, free memory touched 0.2 GB, and the
    process was heavily paged out - which slows the download as well as risking
    an OOM. The allocations are inside the download toolbox and are not ours to
    free, so the reliable fix is to let the year end with the process.

    The child re-enters this module with a single --year-list entry, which is
    also why the run stays resumable: it skips whatever is already complete.
    """
    cmd = [sys.executable, "-u", "-m", "okeanos.data.ingest",
           "--year-list", str(year), "--no-isolate"]
    if keep_raw:
        cmd.append("--keep-raw")
    if overwrite:
        cmd.append("--overwrite")

    log.info("%d starting isolated worker", year)
    proc = subprocess.run(cmd, check=False)          # noqa: S603 - fixed argv
    if proc.returncode != 0:
        log.error("%d worker exited %d", year, proc.returncode)
    return processed_ok(year)


def ingest_year(year: int, keep_raw: bool = False, overwrite: bool = False) -> bool:
    if processed_ok(year) and not overwrite:
        log.info("%d already processed - skipping", year)
        if not keep_raw:
            drop_raw(year)
        return True

    if not download_year(year, overwrite=overwrite):
        log.error("%d download failed - not building", year)
        return False

    try:
        built = build_year(year, overwrite=overwrite)
    except Exception as exc:
        log.exception("%d build failed: %s", year, type(exc).__name__)
        return False

    if not built or not processed_ok(year):
        log.error("%d build did not produce valid arrays - keeping raw", year)
        return False

    if not keep_raw:
        drop_raw(year)
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true")
    g.add_argument("--split", choices=list(SPLITS))
    g.add_argument("--years", nargs=2, type=int, metavar=("START", "END"))
    g.add_argument("--year-list", nargs="+", type=int, metavar="YEAR")
    ap.add_argument("--keep-raw", action="store_true",
                    help="do not delete raw NetCDF after building")
    ap.add_argument("--isolate", action=argparse.BooleanOptionalAction, default=True,
                    help="run each year in its own process so memory is "
                         "reclaimed between years (default: on)")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    years = resolve_years(args)

    if args.check:
        download_check(years)
        print("\nprocessed arrays:")
        for y in years:
            print(f"  {y}  {'OK' if processed_ok(y) else '-'}")
        return

    log.info("ingest %d year(s): %s   keep_raw=%s  isolate=%s",
             len(years), ", ".join(str(y) for y in years), args.keep_raw,
             args.isolate)

    started = time.time()
    done, failed = [], []
    for i, y in enumerate(years, 1):
        log.info("=== [%d/%d] year %d ===", i, len(years), y)
        t0 = time.time()
        runner = ingest_year_isolated if args.isolate else ingest_year
        if runner(y, keep_raw=args.keep_raw, overwrite=args.overwrite):
            done.append(y)
            log.info("%d complete in %s", y, human_time(time.time() - t0))
        else:
            failed.append(y)

    log.info("ingest finished: %d/%d years in %s",
             len(done), len(years), human_time(time.time() - started))
    if failed:
        log.error("failed: %s", ", ".join(str(y) for y in failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
