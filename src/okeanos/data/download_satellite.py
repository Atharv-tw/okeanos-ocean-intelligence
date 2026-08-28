"""Stage B: the real satellite inputs.

Stage A feeds GLORYS surface fields to a model whose target is GLORYS at depth.
That is circular, and the problem statement asks for *satellite* observations, so
Stage A can never be the submitted result. This module fetches what actually
replaces it, keeping GLORYS purely as the training target.

    channel   product                                        account
    -------   --------------------------------------------   -------------------
    sst       NOAA OISST v2.1, 0.25 deg daily (native)       none - open HTTP
    sla       CMEMS DUACS 008_047, 0.125 deg                 Copernicus (have it)
    ucur      same DUACS product, variable ugos              "
    vcur      same DUACS product, variable vgos              "
    uwnd      ERA5 single-levels, 10m_u_component_of_wind    ECMWF CDS
    vwnd      ERA5 single-levels, 10m_v_component_of_wind    ECMWF CDS
    sss       SMAP/SMOS L3 sea surface salinity              NASA Earthdata

Two products need no new account, and between them supply four of the seven
channels, so most of Stage B can be fetched before the remaining logins exist.

Resolutions, verified against the live catalogue rather than assumed:

* OISST is natively 0.25 deg - an exact match for the target grid.
* DUACS is 0.125 deg. Planning notes said 0.25 deg; CMEMS has since upgraded the
  product, and the 0.25 deg datasets no longer exist. 0.25 / 0.125 = 2 exactly,
  so target points still coincide with source points and build_dataset's
  exact-indexing path applies - subsampling every second cell rather than
  every third as for GLORYS.
* ERA5 is 0.25 deg but runs north-to-south and needs its latitude axis flipped.
* SMAP is coarser and is the one product that genuinely requires interpolation.

Usage
-----
    python -m okeanos.data.download_satellite --product oisst --years 2010 2011
    python -m okeanos.data.download_satellite --product duacs --years 2010 2011
    python -m okeanos.data.download_satellite --check --years 2010 2022
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

from okeanos.grid import LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, SPLITS
from okeanos.log import get, human_bytes, human_time

log = get("download.satellite")

REPO_ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = REPO_ROOT / "data" / "raw"

MAX_ATTEMPTS = 5
BACKOFF_BASE = 20.0

# --- NOAA OISST v2.1 -------------------------------------------------------
# One file per year, global, 0.25 deg daily. Small enough (~1 GB/yr global) that
# fetching the year and subsetting locally beats a per-day request storm.
OISST_URL = ("https://downloads.psl.noaa.gov/Datasets/noaa.oisst.v2.highres/"
             "sst.day.mean.{year}.nc")

# --- CMEMS DUACS -----------------------------------------------------------
# Confirmed present in the live catalogue on 2026-08-29. The product no longer
# publishes a 0.25 deg dataset; 0.125 deg subsamples exactly onto our grid.
DUACS_DATASET = "cmems_obs-sl_glo_phy-ssh_my_allsat-l4-duacs-0.125deg_P1D"
DUACS_VARS = ["sla", "adt", "ugos", "vgos"]


def product_dir(product: str) -> Path:
    return RAW_DIR / product


def year_path(product: str, year: int) -> Path:
    return product_dir(product) / f"{product}_{year}.nc"


def _retry(fn, label: str):
    """Run `fn` with exponential backoff. Returns its result, or None."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return fn()
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            log.warning("%s attempt %d/%d failed: %s: %s", label, attempt,
                        MAX_ATTEMPTS, type(exc).__name__, str(exc)[:160])
            if attempt == MAX_ATTEMPTS:
                log.error("%s giving up after %d attempts", label, MAX_ATTEMPTS)
                return None
            delay = BACKOFF_BASE * (2 ** (attempt - 1)) + random.uniform(0, 5)
            log.info("retrying in %s", human_time(delay))
            time.sleep(delay)
    return None


def verify(path: Path, expect_var: str | None = None) -> tuple[bool, str]:
    if not path.exists():
        return False, "missing"
    if path.stat().st_size < 100_000:
        return False, f"suspiciously small ({human_bytes(path.stat().st_size)})"
    try:
        import xarray as xr
        with xr.open_dataset(path) as ds:
            if expect_var and expect_var not in ds.data_vars:
                return False, f"missing variable {expect_var}"
            if "time" not in ds.dims or ds.sizes["time"] < 300:
                return False, f"only {ds.sizes.get('time', 0)} time steps"
    except Exception as exc:
        return False, f"unreadable: {type(exc).__name__}"
    return True, "ok"


# --------------------------------------------------------------------------
# OISST - open HTTP, no credentials
# --------------------------------------------------------------------------
def fetch_oisst(year: int, overwrite: bool = False) -> Path | None:
    final = year_path("oisst", year)
    ok, reason = verify(final, "sst")
    if ok and not overwrite:
        log.info("oisst %d already complete (%s) - skipping",
                 year, human_bytes(final.stat().st_size))
        return final
    if final.exists():
        log.warning("oisst %d invalid (%s) - refetching", year, reason)
        final.unlink()

    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_suffix(".part.nc")
    url = OISST_URL.format(year=year)

    def _go():
        import urllib.request
        tmp.unlink(missing_ok=True)
        log.info("oisst %d fetching %s", year, url)
        t0 = time.time()
        with urllib.request.urlopen(url, timeout=120) as r, tmp.open("wb") as fh:
            while chunk := r.read(1 << 20):
                fh.write(chunk)
        good, why = verify(tmp, "sst")
        if not good:
            raise RuntimeError(f"downloaded file failed verification: {why}")
        tmp.replace(final)
        log.info("oisst %d done: %s in %s", year,
                 human_bytes(final.stat().st_size), human_time(time.time() - t0))
        return final

    result = _retry(_go, f"oisst {year}")
    if result is None:
        tmp.unlink(missing_ok=True)
    return result


# --------------------------------------------------------------------------
# CMEMS DUACS - reuses the Copernicus credentials the GLORYS ingest already has
# --------------------------------------------------------------------------
def fetch_duacs(year: int, overwrite: bool = False) -> Path | None:
    final = year_path("duacs", year)
    ok, reason = verify(final, "sla")
    if ok and not overwrite:
        log.info("duacs %d already complete (%s) - skipping",
                 year, human_bytes(final.stat().st_size))
        return final
    if final.exists():
        log.warning("duacs %d invalid (%s) - refetching", year, reason)
        final.unlink()

    final.parent.mkdir(parents=True, exist_ok=True)
    # Must end in .nc: copernicusmarine appends the extension otherwise, and the
    # rename below would then fail after the download had already completed.
    tmp = final.with_suffix(".part.nc")

    def _go():
        try:
            import copernicusmarine as cm
        except ImportError:
            raise SystemExit("pip install copernicusmarine; then "
                             "copernicusmarine login") from None
        tmp.unlink(missing_ok=True)
        log.info("duacs %d requesting %s", year, ", ".join(DUACS_VARS))
        t0 = time.time()
        cm.subset(
            dataset_id=DUACS_DATASET,
            variables=DUACS_VARS,
            minimum_longitude=LON_MIN, maximum_longitude=LON_MAX,
            minimum_latitude=LAT_MIN, maximum_latitude=LAT_MAX,
            start_datetime=f"{year}-01-01T00:00:00",
            end_datetime=f"{year}-12-31T23:59:59",
            output_filename=tmp.name, output_directory=str(tmp.parent),
            overwrite=True,
        )
        good, why = verify(tmp, "sla")
        if not good:
            raise RuntimeError(f"downloaded file failed verification: {why}")
        tmp.replace(final)
        log.info("duacs %d done: %s in %s", year,
                 human_bytes(final.stat().st_size), human_time(time.time() - t0))
        return final

    result = _retry(_go, f"duacs {year}")
    if result is None:
        tmp.unlink(missing_ok=True)
    return result


# --------------------------------------------------------------------------
FETCHERS = {"oisst": fetch_oisst, "duacs": fetch_duacs}
EXPECT_VAR = {"oisst": "sst", "duacs": "sla"}

# Not yet implemented: both need an account that does not exist yet.
PENDING = {
    "era5": ("ECMWF CDS", "https://cds.climate.copernicus.eu",
             "10m u/v wind components; remember to accept the dataset licence"),
    "smap": ("NASA Earthdata", "https://urs.earthdata.nasa.gov",
             "sea surface salinity; the only product needing real regridding"),
}


def resolve_years(args) -> list[int]:
    if args.all:
        lo = int(SPLITS["train"][0][:4])
        hi = max(int(v[1][:4]) for v in SPLITS.values())
        return list(range(lo, hi + 1))
    if args.years:
        return list(range(args.years[0], args.years[1] + 1))
    return [2010]


def check(years: list[int]) -> None:
    print(f"raw dir: {RAW_DIR}\n")
    for product in FETCHERS:
        total, done = 0.0, 0
        cells = []
        for y in years:
            p = year_path(product, y)
            good, _ = verify(p, EXPECT_VAR[product])
            if p.exists():
                total += p.stat().st_size
            done += good
            cells.append(f"{y}:{'ok' if good else '-'}")
        print(f"  {product:6s} {done}/{len(years)}  {human_bytes(total):>10}   "
              + " ".join(cells))
    print()
    for name, (account, url, note) in PENDING.items():
        print(f"  {name:6s} NOT IMPLEMENTED - needs a {account} account ({url})")
        print(f"         {note}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--product", choices=sorted(FETCHERS), help="what to fetch")
    ap.add_argument("--years", nargs=2, type=int, metavar=("START", "END"))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    years = resolve_years(args)
    if args.check or not args.product:
        check(years)
        if not args.product:
            print("pass --product to fetch something")
        return

    fetch = FETCHERS[args.product]
    log.info("%s | %d year(s): %s", args.product, len(years),
             ", ".join(str(y) for y in years))
    started = time.time()
    failed = [y for y in years if fetch(y, overwrite=args.overwrite) is None]
    log.info("%s finished: %d/%d in %s", args.product, len(years) - len(failed),
             len(years), human_time(time.time() - started))
    if failed:
        log.error("failed: %s", ", ".join(str(y) for y in failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
