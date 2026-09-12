"""INCOIS gridded ARGO: the in-situ product the problem statement names.

SIH26066 lists its in-situ dataset as "Gridded ARGO, INCOIS Live Access Server
(LAS)". INCOIS serves the same analysis through ERDDAP, which takes a subset
query, so the domain arrives as one ~31 MB NetCDF rather than a global file:

    dataset  incois_argo_mnt_VAM - "INCOIS ARGO Monthly data Variational
             Analysis Methodology"
    grid     1 deg, cell centres on the half degree (5.5..29.5, 45.5..104.5)
    time     monthly, stamped mid-month, 2004-01 onward
    depth    metres - 5, 10, 20, 30, 50, 75, 100, ... in our window

This project validated against Roemmich-Gilson first (`load_argo_series` in
`okeanos.validate_argo`). Three things make this the better reference, not
only the compliant one:

* **Depth is already in metres, and every level of grid.DEPTHS below 0 m is one
  of its levels.** RG is on pressure, so its path runs TEOS-10 and then
  interpolates - the step `TRACK_E_ARGO.md` flagged as the likeliest to fail
  silently. Here it is an exact selection, and a missing level raises.
* **The record is absolute temperature through the present.** RG's base file
  stops in 2018 and later months are rebuilt as anomaly plus base mean.
* **The grid is RG's**, so the comparison protocol - block-mean our output onto
  the 1 deg cells, month against matching month - carries over unchanged.

**It fills the ocean in, and says where.** A variational analysis returns a
value in every cell, observed or not: 740 cells a month in our window against
Roemmich-Gilson's 592, the difference being the Persian Gulf, the Andaman Sea,
the shelves - places floats do not reach. Scored everywhere, INCOIS sits
1.51 degC from GLORYS at 5 m where RG sits 0.44, and the worst cells are the
Persian Gulf at 4-5 degC. That is extrapolation, not observation, and the PS
asks for *independent observations*. The product ships its own normalised
analysis error, `TERR` - 0 where floats determine the value, 1 where only the
first guess does - and it separates the two populations without reference to
GLORYS: median 0.33 on cells both products map, 0.73 on cells only INCOIS
fills. `MAX_REL_ERROR` masks at 0.5, the relaxed of the two thresholds (0.3,
0.5) that DIVA defaults to and SeaDataNet/EMODnet publish climatologies masked
at, for this exact reason. It was fixed from that convention before any model
was scored against INCOIS. With it applied the 5 m agreement is r = 0.914.

Two more things in the file are not what its metadata says, both found by
reading the real download rather than trusting the header:

* **Undeclared fill.** `_FillValue` is -9999 and decodes cleanly, but 1,596
  values in the record have magnitudes of 1e10 to 1e33 - uninitialised floats
  from the gridding, 133 of them inside the ocean mask. Masking only the
  declared fill leaves them in, and one of them turns an RMSE into 1e28.
* **Temperatures the ocean does not reach.** 78 values of 35-44 degC, most in
  open water - the Gulf of Aden, the Laccadive Sea - where nothing near 40 degC
  has been observed. The training target peaks at 35.6 degC in this domain
  (Persian Gulf, summer). PHYSICAL_RANGE comes from that and was fixed before
  any score was computed; what it removes is counted, not hidden.

    .venv/Scripts/python.exe -m okeanos.argo_incois          # fetch if missing
"""

from __future__ import annotations

import argparse
import random
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import xarray as xr

from okeanos.grid import DEPTHS, LAT_MAX, LAT_MIN, LON_MAX, LON_MIN
from okeanos.log import get
from okeanos.paths import REPO_ROOT

log = get("argo_incois")

ERDDAP = "https://erddap.incois.gov.in/erddap/griddap"
DATASET = "incois_argo_mnt_VAM"
SOURCE = ("INCOIS gridded ARGO (incois_argo_mnt_VAM, erddap.incois.gov.in), "
          "1 deg monthly variational analysis")

INCOIS_FILE = REPO_ROOT / "data" / "raw" / "argo" / f"{DATASET}.nc"

# Deepest level fetched. grid.DEPTHS stops at 1000 m; the product goes to 2000.
DEPTH_MAX = 1000.0

# Anything this large is not a temperature in any unit, so it is fill the
# header does not declare. Well clear of the physical range on both sides.
FILL_MAGNITUDE = 100.0

# Sea water freezes near -2 degC at these salinities; the target's own maximum
# over the domain is 35.6 degC. Fixed from physics and the target, never from a
# score - choosing it by which bound flatters the network would make ARGO a
# tuning set.
PHYSICAL_RANGE = (-2.5, 36.0)

# DIVA's default relative-error thresholds, L1 strict and L2 relaxed. The
# headline masks at L2; L1 and no mask are reported beside it as sensitivity,
# so the choice is visible rather than load-bearing.
REL_ERROR_L1 = 0.3
REL_ERROR_L2 = 0.5
MAX_REL_ERROR = REL_ERROR_L2

VARIABLES = ("TEMP", "TERR")
DIMS = ("time", "ZAX", "latitude", "longitude")


def _cell_centres(lo: float, hi: float) -> tuple[float, float]:
    """First and last 1 deg cell centre whose cell lies inside [lo, hi]."""
    return lo + 0.5, hi - 0.5


def subset_url(first: str = "2004-01-15T00:00:00Z", last: str = "last",
               depth_max: float = DEPTH_MAX) -> str:
    """ERDDAP griddap query for TEMP and TERR over our domain, as NetCDF.

    Axes are addressed by value, in the dataset's own order (time, ZAX,
    latitude, longitude), and the brackets are percent-encoded - a bare `[` in
    a query string is rejected by some servers and silently re-encoded by
    others.
    """
    la0, la1 = _cell_centres(LAT_MIN, LAT_MAX)
    lo0, lo1 = _cell_centres(LON_MIN, LON_MAX)
    parts = [f"({first}):1:({last})", f"(5.0):1:({depth_max})",
             f"({la0}):1:({la1})", f"({lo0}):1:({lo1})"]
    box = "".join(f"[{p}]" for p in parts)
    query = ",".join(v + box for v in VARIABLES)
    return f"{ERDDAP}/{DATASET}.nc?" + urllib.parse.quote(query, safe="():,-.")


def _verify(path: Path) -> None:
    """Raise unless `path` opens and holds TEMP and TERR on the four axes."""
    with xr.open_dataset(path) as ds:
        for v in VARIABLES:
            if v not in ds:
                raise ValueError(f"{path.name} has no {v} variable")
            missing = set(DIMS) - set(ds[v].dims)
            if missing:
                raise ValueError(f"{path.name} {v} lacks axes {sorted(missing)}")
        if ds.sizes["time"] == 0:
            raise ValueError(f"{path.name} holds no months")


def _fetch(url: str, dest) -> None:
    with urllib.request.urlopen(url, timeout=300) as resp:   # noqa: S310 - fixed host
        while True:
            block = resp.read(1 << 20)
            if not block:
                break
            dest.write(block)


def download(out: Path = INCOIS_FILE, url: str | None = None, attempts: int = 4,
             overwrite: bool = False, fetch=_fetch) -> Path:
    """Fetch the domain subset atomically. Skips a verified existing file.

    The temp path keeps the `.nc` extension (`x.part.nc`) - libraries that
    append extensions have broken an atomic rename here twice. `fetch` is
    injectable so tests never touch the network.
    """
    out = Path(out)
    if out.exists() and not overwrite:
        try:
            _verify(out)
            return out
        except Exception as exc:                         # noqa: BLE001 - re-fetched
            # A cache of a remote product, so a stale one is replaced rather
            # than trusted: the first version of this fetched TEMP without TERR.
            log.warning("existing %s fails verification (%s); re-fetching", out.name, exc)

    url = url or subset_url()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".part.nc")
    for attempt in range(1, attempts + 1):
        try:
            with tmp.open("wb") as fh:
                fetch(url, fh)
            _verify(tmp)
            tmp.replace(out)
            log.info("INCOIS ARGO -> %s (%.1f MB)", out, out.stat().st_size / 2**20)
            return out
        except Exception as exc:                         # noqa: BLE001 - retried
            tmp.unlink(missing_ok=True)
            if attempt == attempts:
                raise RuntimeError(
                    f"INCOIS ARGO download failed after {attempts} attempts: "
                    f"{exc}") from exc
            wait = 2 ** attempt + random.uniform(0, 1)
            log.warning("attempt %d failed (%s); retrying in %.1fs", attempt, exc, wait)
            time.sleep(wait)
    raise AssertionError("unreachable")


def clean(values: np.ndarray) -> tuple[np.ndarray, dict]:
    """Mask undeclared fill and non-physical temperatures. Returns (values, counts).

    Declared fill has already become NaN when xarray decoded `_FillValue`; this
    catches what the header does not declare.
    """
    v = np.array(values, dtype="float32", copy=True)
    finite = np.isfinite(v)
    fill = finite & (np.abs(v) >= FILL_MAGNITUDE)
    lo, hi = PHYSICAL_RANGE
    nonphysical = finite & ~fill & ((v < lo) | (v > hi))
    v[fill | nonphysical] = np.nan
    return v, {"undeclared_fill": int(fill.sum()),
               "non_physical": int(nonphysical.sum()),
               "kept": int(np.isfinite(v).sum())}


def _ordered(da: xr.DataArray) -> xr.DataArray:
    """Axes in DIMS order by name, coordinates ascending, cut to the domain."""
    if set(da.dims) != set(DIMS):
        raise ValueError(f"{da.name} has axes {da.dims}, expected {DIMS}")
    da = da.transpose(*DIMS).sortby("latitude").sortby("longitude")
    return da.sel(latitude=slice(LAT_MIN, LAT_MAX), longitude=slice(LON_MIN, LON_MAX))


def load_incois_series(path: Path = INCOIS_FILE, stats: dict | None = None,
                       max_rel_error: float | None = MAX_REL_ERROR):
    """INCOIS ARGO on its native 1 deg grid, keyed by calendar month.

    Same contract as `validate_argo.load_argo_series`: returns
    (keys datetime64[M], temp (n_months, N_DEPTH, n_lat, n_lon) float32, lat,
    lon), with temp on grid.DEPTHS. The 0 m level is NaN: the product starts at
    5 m, and extrapolating upward would be inventing an observation.

    A value is kept only where the analysis's own relative error is at most
    `max_rel_error` - see the module docstring. A missing or out-of-range error
    counts as unsupported. Pass None for the unmasked field, which is only for
    showing what the mask changes.

    Axes are put in order **by name**. The DDS says (time, ZAX, latitude,
    longitude), but a variable's dimension order is exactly the thing that
    returned the wrong ocean for OSCAR while every axis checked out. Pass a dict
    as `stats` to receive the cleaning counts.
    """
    with xr.open_dataset(path) as ds:
        t = _ordered(ds["TEMP"])
        e = _ordered(ds["TERR"]) if "TERR" in ds else None
        if e is None and max_rel_error is not None:
            raise ValueError(
                f"{Path(path).name} has no TERR, so unsupported cells cannot be "
                "masked. Re-fetch with: python -m okeanos.argo_incois --overwrite")

        zax = t["ZAX"].values.astype("float64")
        missing = [float(d) for d in DEPTHS[DEPTHS > 0]
                   if not np.isclose(zax, d).any()]
        if missing:
            raise ValueError(
                f"INCOIS levels {zax.tolist()} lack grid.DEPTHS {missing}; "
                "refusing to interpolate onto them")

        keys = t["time"].values.astype("datetime64[M]")
        if len(np.unique(keys)) != len(keys):
            raise ValueError("INCOIS record holds the same month twice")
        order = np.argsort(keys)
        raw = t.values[order]
        rel = e.values[order] if e is not None else None
        lat = t["latitude"].values.astype("float64")
        lon = t["longitude"].values.astype("float64")
    keys = keys[order]

    values, counts = clean(raw)
    counts["unsupported"] = 0
    if max_rel_error is not None:
        supported = np.isfinite(rel) & (rel >= 0.0) & (rel <= max_rel_error)
        drop = np.isfinite(values) & ~supported
        counts["unsupported"] = int(drop.sum())
        values[drop] = np.nan
        counts["kept"] = int(np.isfinite(values).sum())

    out = np.full((len(keys), len(DEPTHS), len(lat), len(lon)), np.nan, dtype="float32")
    for k, d in enumerate(DEPTHS):
        if d > 0:
            out[:, k] = values[:, int(np.argmin(np.abs(zax - d)))]

    log.info("INCOIS ARGO: %s..%s, %d months, %dx%d; removed %d undeclared fill, "
             "%d non-physical, %d above relative error %s", keys[0], keys[-1],
             len(keys), len(lat), len(lon), counts["undeclared_fill"],
             counts["non_physical"], counts["unsupported"], max_rel_error)
    if stats is not None:
        stats.update(counts)
        stats.update({"dataset": DATASET, "first_month": str(keys[0]),
                      "last_month": str(keys[-1]),
                      "physical_range": list(PHYSICAL_RANGE),
                      "max_rel_error": max_rel_error})
    return keys, out, lat, lon


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=INCOIS_FILE)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    path = download(args.out, overwrite=args.overwrite)
    keys, temp, lat, lon = load_incois_series(path)
    print(f"{path}\n  {keys[0]}..{keys[-1]}  {len(keys)} months  "
          f"{len(lat)}x{len(lon)} cells  {np.isfinite(temp).mean():.1%} finite")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
