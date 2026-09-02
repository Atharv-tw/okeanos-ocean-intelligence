"""Stage B: the real satellite inputs.

Stage A feeds GLORYS surface fields to a model whose target is GLORYS at depth.
That is circular, and the problem statement asks for *satellite* observations, so
Stage A can never be the submitted result. This module fetches what actually
replaces it, keeping GLORYS purely as the training target.

**The products are named by the PS, not chosen by us.** The 1 September 2026
revision replaced "select the openly available product" with a fixed table.
Anything not in it is a deviation, and gets written down in
`docs/PS_COMPLIANCE.md` rather than taken as a default.

    channel      product                                    source       account
    ----------   ----------------------------------------   ----------   -------------
    sst          OSTIA, 0.05 deg daily                      CMEMS        Copernicus (have)
    sss          SMOS/SMAP multi-obs, 0.125 deg daily       CMEMS        Copernicus (have)
    sla          DUACS C3S two-satellite, 0.25 deg daily    CMEMS        Copernicus (have)
    ucur, vcur   OSCAR L4 OC FINAL v2.0, 0.25 deg daily     PODAAC       NASA Earthdata
    uwnd, vwnd   CCMP v3.1, 0.25 deg 6-hourly               PODAAC       NASA Earthdata

Three of the five come from Copernicus Marine, which already works here, so most
of Stage B can be fetched before the remaining login exists.

Two decisions worth knowing about
---------------------------------
**Winds: CCMP, not ASCAT-C.** The PS lists both and either complies. CCMP is L4,
gridded, 0.25 deg, 6-hourly - daily-average it and it lands on our grid. ASCAT-C
L2 Coastal is swath data with real gaps, and gridding it to daily 0.25 deg is a
project in itself. CCMP does assimilate a model background, so it is not purely
observational; the write-up must not let "satellite winds" imply otherwise.

**ERA5 is gone.** It was the planned wind source and a reanalysis being used to
satisfy a satellite-observation requirement - the largest deviation this project
would have had to defend. The revision removed the need entirely, along with the
ECMWF CDS account. Do not reintroduce it.

Grids, checked against the live datasets rather than inferred from their stated
resolutions:

    product   step       first lat   aligns with our grid?
    -------   --------   ---------   ---------------------
    OSTIA     0.05 deg   5.0250      no
    DUACS     0.25 deg   5.1250      no
    SSS       0.125 deg  5.0625      no

**None of them align, and it is one cause rather than three.** These are L4
satellite products and they use the pixel-centre convention: a cell spanning
5.00-5.05 is labelled 5.025. GLORYS uses grid nodes, and `grid.py` was derived
from GLORYS, so our axes sit on 5.00, 5.25, ... Every satellite product is
therefore offset by exactly half of its own cell, and no amount of matching
resolution fixes it - DUACS is 0.25 deg, the same as our grid, and still lands
between our points.

Two consequences for the harmonisation step:

* `build_dataset._exact_indices` returns None for all three. The integer-indexing
  fast path that makes the GLORYS ingest cheap **does not apply to Stage B at
  all**, and interpolation is required rather than optional.
* Interpolation is what exhausted memory on the first GLORYS attempt, when
  `.interp()` materialised a year at once. Stage B harmonisation must block in
  time the way `build_dataset` already does. Budget for that before writing it.

Do not "fix" this by moving the target grid onto cell centres. The 101 x 241
node grid is fixed by the problem statement's domain, pinned by tests, quoted in
the deck, and shared with thirteen years of already-built GLORYS arrays.

A NOAA OISST downloader used to live here, kept first as a fallback and then as
a cross-check on the regridding. Both justifications were weak. OSTIA was
confirmed present in the catalogue, so the fallback guarded nothing; and the
cross-check is better done against GLORYS surface temperature, which is already
on disk for thirteen years on the exact target grid - channel 0 of every
X_<year>.npy. Working code is not a reason to carry code.

Usage
-----
    python -m okeanos.data.download_satellite --product ostia --years 2010 2011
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

# Matches download_glorys: seven attempts with the delay capped, which spans a
# ~25 minute outage. See the note there - a 35 minute Copernicus auth outage
# defeated the previous five-attempt policy and cost two years of a pass.
MAX_ATTEMPTS = 7
BACKOFF_BASE = 20.0
BACKOFF_CAP = 600.0

# --- CMEMS DUACS -----------------------------------------------------------
# Resolved from the PS's own DOI (10.48670/moi-00145) on 2026-09-01, which
# points at SEALEVEL_GLO_PHY_CLIMATE_L4_MY_008_057 - not the 008_047 product
# this module originally used.
#
# The distinction matters and an earlier comment here got it wrong. 008_047 is
# "allsat": every altimeter available at each moment, so higher effective
# resolution but a constellation that changes through the record, and its
# multi-year stream publishes only 0.125 deg. 008_057 is the C3S climate
# variant - a deliberately stable two-satellite constellation, built for
# temporal homogeneity, published at 0.25 deg daily.
#
# For a model learning from a decade, homogeneity beats peak resolution: a
# record whose effective resolution improves as satellites are added has a
# trend in it that is instrumental rather than oceanographic.
#
# Its 0.25 deg is the same *step* as our grid but not the same *points*: DUACS
# is cell-centred at 5.125, 5.375, ... where we sit on 5.00, 5.25. Matching the
# resolution and matching the grid are different things, and this is the case
# where confusing them is easiest.
DUACS_DATASET = "c3s_obs-sl_glo_phy-ssh_my_twosat-l4-duacs-0.25deg_P1D"
# ugos/vgos are still fetched, but they are NOT the currents channels any more -
# the PS names OSCAR for those. They stay because they cost almost nothing on top
# of sla/adt and give an independent cross-check on OSCAR once it lands.
DUACS_VARS = ["sla", "adt", "ugos", "vgos"]

# --- CMEMS OSTIA -----------------------------------------------------------
# The PS product for SST, confirmed from its DOI (10.48670/moi-00168 ->
# SST_GLO_SST_L4_REP_OBSERVATIONS_010_011) on 2026-09-01. 0.05 deg, so exactly
# every fifth cell of our grid.
OSTIA_DATASET = "METOFFICE-GLO-SST-L4-REP-OBS-SST"
OSTIA_VARS = ["analysed_sst"]

# --- CMEMS multi-observation sea surface salinity --------------------------
# 10.48670/moi-00051 -> MULTIOBS_GLO_PHY_S_SURFACE_MYNRT_015_013. The daily
# multi-year stream; the sibling L4 products under 015_015 are weekly, which is
# what made this look harder than it is.
SSS_DATASET = "cmems_obs-mob_glo_phy-sss_my_multi_P1D"
SSS_VARS = ["sos"]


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
            delay = min(BACKOFF_BASE * (2 ** (attempt - 1)), BACKOFF_CAP)
            delay += random.uniform(0, 5)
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
# CMEMS DUACS - reuses the Copernicus credentials the GLORYS ingest already has
# --------------------------------------------------------------------------
def _fetch_cmems(product: str, dataset: str, variables: list[str],
                 expect: str, year: int, overwrite: bool = False) -> Path | None:
    """One year of a Copernicus Marine product, atomically and with retries.

    Three of the five Stage B channels come from CMEMS, so this is the shape
    that matters. It is the same contract as download_glorys: land on a temp
    path, verify, rename - an interrupted run must never leave a file a later
    run mistakes for complete.
    """
    final = year_path(product, year)
    ok, reason = verify(final, expect)
    if ok and not overwrite:
        log.info("%s %d already complete (%s) - skipping",
                 product, year, human_bytes(final.stat().st_size))
        return final
    if final.exists():
        log.warning("%s %d invalid (%s) - refetching", product, year, reason)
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
        log.info("%s %d requesting %s", product, year, ", ".join(variables))
        t0 = time.time()
        cm.subset(
            dataset_id=dataset,
            variables=variables,
            minimum_longitude=LON_MIN, maximum_longitude=LON_MAX,
            minimum_latitude=LAT_MIN, maximum_latitude=LAT_MAX,
            start_datetime=f"{year}-01-01T00:00:00",
            end_datetime=f"{year}-12-31T23:59:59",
            output_filename=tmp.name, output_directory=str(tmp.parent),
            overwrite=True,
        )
        good, why = verify(tmp, expect)
        if not good:
            raise RuntimeError(f"downloaded file failed verification: {why}")
        tmp.replace(final)
        log.info("%s %d done: %s in %s", product, year,
                 human_bytes(final.stat().st_size), human_time(time.time() - t0))
        return final

    result = _retry(_go, f"{product} {year}")
    if result is None:
        tmp.unlink(missing_ok=True)
    return result


def fetch_duacs(year: int, overwrite: bool = False) -> Path | None:
    """Sea level anomaly - the PS product for SSH, and already proven here."""
    return _fetch_cmems("duacs", DUACS_DATASET, DUACS_VARS, "sla",
                        year, overwrite)


def fetch_sss(year: int, overwrite: bool = False) -> Path | None:
    """Sea surface salinity - the PS product, and the one that sets the epoch.

    Salinity is why the record starts in 2010: SMOS launched in 2009 and SMAP
    in 2015, so no earlier year can have a complete satellite input stack no
    matter how far SST reaches back.
    """
    return _fetch_cmems("sss", SSS_DATASET, SSS_VARS, "sos", year, overwrite)


def fetch_ostia(year: int, overwrite: bool = False) -> Path | None:
    """Sea surface temperature - the product the PS recommends.

    0.05 deg, so this fetches twenty-five times the cells of a 0.25 deg product
    for the same domain. They do not subsample onto our grid - OSTIA is
    cell-centred and we are on nodes - so harmonisation interpolates.
    """
    return _fetch_cmems("ostia", OSTIA_DATASET, OSTIA_VARS, "analysed_sst",
                        year, overwrite)




# --------------------------------------------------------------------------
FETCHERS = {"ostia": fetch_ostia, "sss": fetch_sss, "duacs": fetch_duacs}
EXPECT_VAR = {"ostia": "analysed_sst", "sss": "sos", "duacs": "sla"}

# Not yet implemented. Everything left needs the one account we still lack.
PENDING = {
    "oscar": ("NASA Earthdata", "https://urs.earthdata.nasa.gov",
              "OSCAR L4 OC FINAL v2.0 currents, 0.25 deg native"),
    "ccmp": ("NASA Earthdata", "https://urs.earthdata.nasa.gov",
             "CCMP v3.1 winds, 0.25 deg 6-hourly; daily-average on ingest"),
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
        print(f"  {name:6s} NOT IMPLEMENTED - needs {account} ({url})")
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
