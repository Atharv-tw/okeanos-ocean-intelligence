"""Stage B: the real satellite inputs.

Stage A feeds GLORYS surface fields to a model whose target is GLORYS at depth.
That is circular, and the problem statement asks for *satellite* observations, so
Stage A can never be the submitted result. This module fetches what actually
replaces it, keeping GLORYS purely as the training target.

**The PS recommends these products; it does not mandate them.** Its own word
is "recommended", and the regridding clause permits substitution. So a
different product is a choice needing a reason in `docs/PS_COMPLIANCE.md`,
not a violation - but follow the table by default, because where it has been
checked the recommendations are well chosen.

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

from okeanos.grid import LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, RESOLUTION, SPLITS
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

# Extra degrees fetched beyond the domain so the boundary target cells are
# fully covered by source data. Matches download_glorys.EDGE_MARGIN.
EDGE_MARGIN = 0.2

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


def _retry(fn, label: str, attempts: int | None = None):
    """Run `fn` with exponential backoff. Returns its result, or None.

    `attempts` overrides the default for callers making many small requests
    rather than one large one: a PODAAC year is ~365 separate fetches, and
    seven attempts each turns one bad afternoon into hours of backoff.
    """
    attempts = attempts or MAX_ATTEMPTS
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            log.warning("%s attempt %d/%d failed: %s: %s", label, attempt,
                        attempts, type(exc).__name__, str(exc)[:160])
            if attempt == attempts:
                log.error("%s giving up after %d attempts", label, attempts)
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
            # A margin, for the same reason download_glorys carries one. Our
            # target cells are 0.25 deg wide and *centred* on the grid nodes,
            # so the cell at 5.00 spans 4.875 to 5.125. Requesting exactly
            # 5.00-30.00 leaves the boundary row and column with half their
            # area unobserved: harmonisation then computes them from half a
            # footprint, which is a real bias on 2 of 101 rows and 2 of 241
            # columns, and it warns about it rather than failing.
            minimum_longitude=LON_MIN - EDGE_MARGIN,
            maximum_longitude=LON_MAX + EDGE_MARGIN,
            minimum_latitude=LAT_MIN - EDGE_MARGIN,
            maximum_latitude=LAT_MAX + EDGE_MARGIN,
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
# PODAAC via OPeNDAP - OSCAR currents and CCMP winds
# --------------------------------------------------------------------------
# These two differ from the CMEMS three in the way that decides the whole
# design: **PODAAC does no server-side subsetting.** Its granules are global
# daily files of ~32 MB and we need about half a percent of each. Fetching them
# whole is 13 years x 2 products x 32 MB = ~300 GB transferred to keep ~150 MB,
# roughly 64 hours on this connection - longer than the entire GLORYS ingest,
# for two channels.
#
# Both collections expose an OPeNDAP endpoint, and Hyrax applies an index
# constraint before sending anything. Measured 2026-09-02: one OSCAR day falls
# from 31.71 MB to 332 KB. That turns Stage B's PODAAC half into ~5 GB.
#
# Three properties of the endpoint that took an hour to establish, written down
# so they are not rediscovered:
#
# * The response form is `.dap.nc4` with a `dap4.ce` query parameter. DAP2
#   (`.nc`, `.nc4`, `.dods`) returns 400 - these are served DAP4-only.
# * Naming a coordinate array beside the variable it indexes returns **500**.
#   `/u[0][379:479][180:420]` is fine; adding `;/lat[379:479]` is not.
# * ...so the response carries **no coordinates at all**, only the data
#   variables. That is the hazard: an off-by-one in the index arithmetic yields
#   a plausible current field over the wrong ocean and raises nothing. The axes
#   are therefore fetched once per product in their own request, and the index
#   window is computed from them and verified, never hardcoded.
#
# Grids, measured rather than inferred from the stated resolutions:
#
#     OSCAR   lat -89.75 .. 89.75, lon 0 .. 359.75, step 0.25
#             -> 101/101 and 241/241 exact hits on our grid. No interpolation.
#     CCMP    lat -89.875 .. 89.875, lon 0.125 .. 359.875, step 0.25
#             -> 0/101 and 0/241. Cell centres, offset by half a cell.
#
# CCMP repeats the half-cell story of OSTIA, SSS and DUACS, with one pleasant
# consequence: every node of our grid sits exactly on the corner shared by four
# CCMP cells, so bilinear interpolation degenerates to the mean of those four.
# That is exact rather than approximate, and it is the same kind of operation as
# the 3x3 block mean that coarsens GLORYS. One cell of margin is fetched on each
# side so the mean is available along the domain edge.
#
# Regridding itself stays in harmonisation, not here. These fetchers store the
# smallest native-axis box covering the grid, with its axes, so a regridding
# mistake costs a recompute rather than a re-download.

OSCAR_SHORT = "OSCAR_L4_OC_FINAL_V2.0"
OSCAR_VARS = ["u", "v"]

CCMP_SHORT = "CCMP_WINDS_10M6HR_L4_V3.1"
CCMP_VARS = ["uwnd", "vwnd"]

# One cell of margin so the four-point mean exists at the domain edge. OSCAR
# lands on our nodes exactly and needs none, but asking for it costs two rows
# and keeps a single code path.
FETCH_MARGIN = RESOLUTION

# Latency dominates here: each granule is its own request of a few hundred KB,
# so the link sits idle between round trips. A small pool fills that gap. Kept
# low deliberately - PODAAC is a shared service and this is not a race.
DAP_WORKERS = 4
DAP_ATTEMPTS = 4

_SESSION = None


def _earthdata_session():
    """An authenticated requests session, made once and reused.

    Credentials come from the machine's netrc via earthaccess. They are never
    read, written or logged here.
    """
    global _SESSION
    if _SESSION is None:
        try:
            import earthaccess
        except ImportError:
            raise SystemExit("pip install earthaccess; then set up ~/.netrc "
                             "for urs.earthdata.nasa.gov") from None
        earthaccess.login(strategy="netrc")
        _SESSION = earthaccess.get_requests_https_session()
    return _SESSION


def _opendap_link(granule) -> str | None:
    """The OPeNDAP endpoint a granule's own metadata advertises.

    Read from the granule rather than built from a hardcoded concept id, so a
    collection republished under a new id keeps working.
    """
    for url in granule["umm"].get("RelatedUrls", []):
        if url.get("Subtype") == "OPENDAP DATA":
            return url["URL"]
    return None


def _dap_fetch(url: str, ce: str, timeout: int = 300):
    """One constrained DAP4 request, as an xarray Dataset held in memory."""
    import io

    import xarray as xr
    session = _earthdata_session()
    r = session.get(url + ".dap.nc4", params={"dap4.ce": ce}, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"OPeNDAP {r.status_code} for {ce[:60]}: "
                           f"{r.text[:120]}")
    return xr.open_dataset(io.BytesIO(r.content), engine="h5netcdf")


def _dmr_dims(url: str) -> dict[str, list[str]]:
    """Each variable's dimension order, read from the granule's DMR.

    **Do not assume (time, lat, lon).** OSCAR stores its currents as
    (time, longitude, latitude) and CCMP stores its winds as
    (time, latitude, longitude). Our domain window is 103 x 243, so indexing
    the wrong way round returns an array of exactly the expected shape holding
    a different part of the world - it correlated at r = -0.05 against GLORYS
    surface currents for the same day, which is how it was caught. Shape proves
    nothing here; only the declared order does.
    """
    import re as _re
    session = _earthdata_session()
    r = session.get(url + ".dmr", timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"DMR {r.status_code} for {url[-60:]}")
    out: dict[str, list[str]] = {}
    for m in _re.finditer(r"<Float\d+ name=\"(\w+)\">(.*?)</Float", r.text, _re.S):
        dims = _re.findall(r"<Dim name=\"/(\w+)\"", m.group(2))
        if dims:
            out[m.group(1)] = dims
    return out


def _ce_for(names: list[str], spans: list[str]) -> str:
    """DAP4 constraint with one index span per dimension, already in order.

    An empty span means the whole of that dimension. Both products carry a
    small time dimension per granule - 1 for OSCAR, 4 for CCMP - and we want
    all of it.
    """
    idx = "".join(f"[{s}]" for s in spans)
    return ";".join(f"/{v}{idx}" for v in names)


def _window(axis, lo: float, hi: float, label: str) -> tuple[int, int]:
    """Inclusive index range of `axis` covering [lo, hi]. Verified, not assumed.

    The data response carries no coordinates, so this arithmetic is the only
    thing between us and a correctly shaped array of the wrong ocean. It raises
    rather than clipping: a domain that does not fit inside the product is a
    fact worth stopping for.
    """
    import numpy as np
    axis = np.asarray(axis)
    if axis[0] > axis[-1]:
        raise RuntimeError(f"{label}: axis descends; this code assumes ascending")
    if axis[0] > lo or axis[-1] < hi:
        raise RuntimeError(f"{label}: domain {lo}..{hi} is not inside "
                           f"{axis[0]}..{axis[-1]}")
    i0 = int(np.searchsorted(axis, lo, side="left"))
    i1 = int(np.searchsorted(axis, hi, side="right")) - 1
    if i1 < i0:
        raise RuntimeError(f"{label}: empty window for {lo}..{hi}")
    return i0, i1


def _dim_names(order: list[str], product: str) -> tuple[str, str]:
    """Which of a variable's dimensions are latitude and longitude.

    Matched by name rather than by position, because position is precisely
    what differs between the two products. The shape assertion after each fetch
    is the backstop if a future product names them something else entirely.
    """
    lat_dim = next((d for d in order if d.lower().startswith("lat")), None)
    lon_dim = next((d for d in order if d.lower().startswith("lon")), None)
    if lat_dim is None or lon_dim is None:
        raise RuntimeError(f"{product}: cannot identify lat/lon among {order}")
    return lat_dim, lon_dim


def _podaac_axes(granule, lat_name: str, lon_name: str):
    """Fetch a product's coordinate axes once, in their own request."""
    url = _opendap_link(granule)
    if url is None:
        raise RuntimeError("granule advertises no OPeNDAP endpoint")
    with _dap_fetch(url, f"/{lat_name};/{lon_name}") as ds:
        return ds[lat_name].values.copy(), ds[lon_name].values.copy()


def _granule_date(granule) -> str:
    """The date a granule covers, read from its filename.

    Only the last path segment is searched. The full OPeNDAP URL contains the
    collection's concept id - `C2098858642-POCLOUD` - whose ten consecutive
    digits match an eight-digit date pattern before the real one does, and
    every granule of the collection then reports the same nonsense date.
    """
    import re as _re
    name = (_opendap_link(granule) or "").rsplit("/", 1)[-1]
    m = _re.search(r"(\d{4})(\d{2})(\d{2})", name)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


def _granules_for_year(short_name: str, year: int) -> list:
    """Every granule of a product for one year, ordered by date."""
    import earthaccess
    _earthdata_session()
    found = earthaccess.search_data(
        short_name=short_name,
        temporal=(f"{year}-01-01", f"{year}-12-31T23:59:59"),
    )
    dated = [g for g in found if _opendap_link(g) and _granule_date(g)]
    return sorted(dated, key=_granule_date)


def _fetch_days(granules, ce: str, reduce_day, label: str):
    """Fetch every granule concurrently, reducing each to one day of arrays.

    A day that cannot be fetched becomes None rather than an exception, so one
    bad granule leaves a hole instead of losing the year.
    """
    from concurrent.futures import ThreadPoolExecutor

    def one(pair):
        idx, g = pair

        def go():
            with _dap_fetch(_opendap_link(g), ce) as ds:
                return reduce_day(ds)

        return idx, _retry(go, f"{label} {_granule_date(g)}",
                           attempts=DAP_ATTEMPTS)

    out: list = [None] * len(granules)
    done = 0
    with ThreadPoolExecutor(max_workers=DAP_WORKERS) as pool:
        for idx, arrays in pool.map(one, enumerate(granules)):
            out[idx] = arrays
            done += 1
            if done % 30 == 0 or done == len(granules):
                log.info("%s %d/%d days", label, done, len(granules))
    return [_granule_date(g) for g in granules], out


def _write_year(product: str, year: int, dates, days, lat, lon,
                names: list[str]) -> Path | None:
    """Assemble the fetched days into one atomic per-year netCDF."""
    import numpy as np
    import xarray as xr

    good = [i for i, d in enumerate(days) if d is not None]
    if not good:
        log.error("%s %d: every granule failed", product, year)
        return None
    if len(good) < len(days):
        log.warning("%s %d: %d day(s) missing and dropped",
                    product, year, len(days) - len(good))

    ds = xr.Dataset(
        {name: (("time", "lat", "lon"),
                np.stack([days[i][name] for i in good]).astype("float32"))
         for name in names},
        coords={"time": np.array([dates[i] for i in good], dtype="datetime64[D]"),
                "lat": lat, "lon": lon},
    )
    ds.attrs["source_product"] = product
    ds.attrs["note"] = ("native product axes, spatially subset via OPeNDAP; "
                        "regridding happens in harmonisation")

    final = year_path(product, year)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_suffix(".part.nc")
    tmp.unlink(missing_ok=True)
    ds.to_netcdf(tmp)
    ds.close()
    ok, why = verify(tmp, names[0])
    if not ok:
        log.error("%s %d failed verification: %s", product, year, why)
        tmp.unlink(missing_ok=True)
        return None
    tmp.replace(final)
    log.info("%s %d done: %s, %d days", product, year,
             human_bytes(final.stat().st_size), len(good))
    return final


def _fetch_podaac(product: str, short_name: str, fetch_vars: list[str],
                  store_vars: list[str], lat_name: str, lon_name: str,
                  year: int, overwrite: bool, reduce_day) -> Path | None:
    final = year_path(product, year)
    ok, reason = verify(final, store_vars[0])
    if ok and not overwrite:
        log.info("%s %d already complete (%s) - skipping", product, year,
                 human_bytes(final.stat().st_size))
        return final
    if final.exists():
        log.warning("%s %d invalid (%s) - refetching", product, year, reason)
        final.unlink()

    granules = _retry(lambda: _granules_for_year(short_name, year),
                      f"{product} {year} search")
    if not granules:
        log.error("%s %d: no granules found", product, year)
        return None

    axes = _retry(lambda: _podaac_axes(granules[0], lat_name, lon_name),
                  f"{product} {year} axes")
    if axes is None:
        return None
    lat, lon = axes

    i0, i1 = _window(lat, LAT_MIN - FETCH_MARGIN, LAT_MAX + FETCH_MARGIN,
                     f"{product} lat")
    j0, j1 = _window(lon, LON_MIN - FETCH_MARGIN, LON_MAX + FETCH_MARGIN,
                     f"{product} lon")

    # The dimension order is read, never assumed - see _dmr_dims.
    dims = _retry(lambda: _dmr_dims(_opendap_link(granules[0])),
                  f"{product} {year} dmr")
    if dims is None:
        return None
    order = dims.get(fetch_vars[0])
    if not order:
        log.error("%s %d: %s absent from the DMR", product, year, fetch_vars[0])
        return None
    lat_dim, lon_dim = _dim_names(order, product)
    spans = []
    for dim in order:
        if dim == lat_dim:
            spans.append(f"{i0}:{i1}")
        elif dim == lon_dim:
            spans.append(f"{j0}:{j1}")
        else:
            spans.append("")
    transpose = order.index(lat_dim) > order.index(lon_dim)

    log.info("%s %d: %d granules, dims %s%s, window lat[%d:%d] lon[%d:%d] "
             "= %d x %d of %d x %d", product, year, len(granules),
             "/".join(order), " (lon before lat - transposing)" if transpose else "",
             i0, i1, j0, j1, i1 - i0 + 1, j1 - j0 + 1, len(lat), len(lon))

    n_lat, n_lon = i1 - i0 + 1, j1 - j0 + 1

    def reduce_checked(ds):
        import numpy as np
        if transpose:
            ds = ds.transpose(..., lat_dim, lon_dim)
        out = reduce_day(ds)
        for name, arr in out.items():
            if np.shape(arr) != (n_lat, n_lon):
                raise RuntimeError(f"{name} came back {np.shape(arr)}, "
                                   f"expected {(n_lat, n_lon)}")
        return out

    t0 = time.time()
    dates, days = _fetch_days(granules, _ce_for(fetch_vars, spans),
                              reduce_checked, f"{product} {year}")
    log.info("%s %d fetched in %s", product, year,
             human_time(time.time() - t0))
    return _write_year(product, year, dates, days,
                       lat[i0:i1 + 1], lon[j0:j1 + 1], store_vars)


def fetch_oscar(year: int, overwrite: bool = False) -> Path | None:
    """Surface currents - the PS product, and the only input already on our grid.

    OSCAR is node-registered on the quarter degree exactly as GLORYS is, so its
    subset drops onto the target grid by integer indexing with no interpolation
    at all. It is the only one of the five satellite inputs for which that is
    true, which also makes it the natural place to check the harmoniser: if
    OSCAR comes out shifted, the bug is in the code and not in a regridding
    choice.
    """
    def reduce_day(ds):
        return {v: ds[v].values.squeeze(axis=0) for v in OSCAR_VARS}

    return _fetch_podaac("oscar", OSCAR_SHORT, OSCAR_VARS, OSCAR_VARS,
                         "lat", "lon", year, overwrite, reduce_day)


def fetch_ccmp(year: int, overwrite: bool = False) -> Path | None:
    """Surface winds - 6-hourly natively, averaged to daily here.

    Averaging at fetch time is deliberate: daily is the contract everywhere in
    this project, and the harmoniser should not have to know each product's
    native cadence.

    But averaging the *vectors* discards something real. Wind stress goes
    roughly as the square of speed, so a day that blows hard in two directions
    has a small mean vector and a large mean stress - and it is the stress that
    mixes the upper ocean, which is the whole reason winds are an input. The
    daily mean speed is therefore computed from the four 6-hourly steps before
    they are averaged and stored beside the components as `wspd`. It costs
    nothing extra to download and cannot be recovered later.
    """
    import numpy as np

    def reduce_day(ds):
        u, v = ds["uwnd"].values, ds["vwnd"].values
        return {"uwnd": np.nanmean(u, axis=0),
                "vwnd": np.nanmean(v, axis=0),
                "wspd": np.nanmean(np.hypot(u, v), axis=0)}

    return _fetch_podaac("ccmp", CCMP_SHORT, CCMP_VARS,
                         CCMP_VARS + ["wspd"], "latitude", "longitude",
                         year, overwrite, reduce_day)


# --------------------------------------------------------------------------
FETCHERS = {"ostia": fetch_ostia, "sss": fetch_sss, "duacs": fetch_duacs,
            "oscar": fetch_oscar, "ccmp": fetch_ccmp}
EXPECT_VAR = {"ostia": "analysed_sst", "sss": "sos", "duacs": "sla",
              "oscar": "u", "ccmp": "uwnd"}

# All five Stage B channels are now fetchable. What remains for Stage B is the
# harmonisation step that puts them on the grid and writes a 7-channel
# X_<year>.npy - not another downloader.
PENDING: dict[str, tuple[str, str, str]] = {}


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
