"""Stage B harmonisation: five satellite products onto one 7-channel array.

This is the last piece of Gap 1. `download_satellite.py` fetches the products;
this puts them on `grid.py`'s axes and writes the same `X_<year>.npy` contract
Stage A uses, so `train.py` runs against Stage B unmodified.

    channel   product   native grid                    relation to our nodes
    -------   -------   ----------------------------   ---------------------
    sst       OSTIA     0.05 deg cell centres          node on a cell edge
    sss       SSS       0.125 deg cell centres         node on a cell edge
    sla       DUACS     0.25 deg cell centres          node on a cell corner
    ucur      OSCAR     0.25 deg nodes                 identical
    vcur      OSCAR     0.25 deg nodes                 identical
    uwnd      CCMP      0.25 deg cell centres          node on a cell corner
    vwnd      CCMP      0.25 deg cell centres          node on a cell corner

One rule, not five
------------------
It is tempting to hand-write a rule per product: index OSCAR directly, average
four cells for CCMP and DUACS, average five for OSTIA. Each is correct and the
set of them is a maintenance trap - the next product needs a sixth rule, and
the rules disagree about what a target value *means*.

So there is one rule. **Every source is treated as cells of its own size, our
target is treated as 0.25 deg cells centred on our nodes, and a target value is
the area-weighted mean of the source cells overlapping it.** This is
conservative remapping, it is what the literature does, and it reduces exactly
to each of the hand rules above:

    OSCAR   0.25 deg cells centred on our nodes    -> weight 1 on one cell
    CCMP    half-cell offset in both axes          -> four cells, equal weight
    DUACS   same                                    -> four cells, equal weight
    SSS     0.125 deg, node on an edge              -> four cells, equal weight
    OSTIA   0.05 deg, node on an edge               -> six cells per axis, the
                                                       outermost two at half

It is also the same operation `build_dataset` already applies to GLORYS: a 3 x 3
block mean is conservative remapping when the source divides the target exactly.
The whole pipeline therefore coarsens by one definition, which is the thing a
reviewer can actually check.

Why not interpolation
---------------------
`.interp(method="linear")` gives the *right answer* for CCMP and DUACS, because
a node on a cell corner is exactly the bilinear stencil. It gives the wrong one
for OSTIA and SSS: bilinear reads the four nearest cells and ignores the rest of
the 0.25 deg footprint, so 21 of every 25 OSTIA cells are discarded and whatever
sits below 0.25 deg aliases into the result. That is the same mistake as
decimating GLORYS, which cost 0.065 degC RMS and up to 2.55 degC at fronts
(RESEARCH_LOG.md 2.9).

Land
----
Source land is NaN and simply does not contribute; the weights are renormalised
over the finite cells. A target value is kept only if at least MIN_COVERAGE of
its area is finite in the source, so a coastal value is never one stray ocean
cell standing in for a whole box. The ocean mask itself stays GLORYS's - it is
the target's mask, and the inputs must not be allowed to redefine where the
model is scored.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from okeanos.data.build_dataset import (
    BLOCK_DAYS,
    _save_atomic,
    mask_path,
    t_path,
    y_path,
)
from okeanos.data.download_satellite import year_path
from okeanos.grid import INPUT_VARS, LAT, LON, N_LAT, N_LON, RESOLUTION
from okeanos.log import get, human_bytes

log = get("harmonise")

REPO_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = REPO_ROOT / "data" / "processed_b"

# Which product supplies which channel, and the variable to read from it.
# Channel order is grid.INPUT_VARS and is not negotiable here - train.py, the
# API and the checkpoint's normalisation statistics all assume it.
SOURCES = {
    "sst": ("ostia", "analysed_sst"),
    "sss": ("sss", "sos"),
    # ADT, not SLA, and the difference is not cosmetic. Stage A fed GLORYS
    # zos, an absolute sea surface height. DUACS sla is an anomaly about a
    # 20-year mean, so putting it in the same channel changes what the channel
    # means between stages - and normalisation cannot absorb the difference,
    # because the two differ by the mean dynamic topography, a spatially
    # varying field rather than a constant.
    #
    # Measured on 2016 against GLORYS zos: adt r=0.972, sla r=0.571. As
    # anomalies the two are identical (r=0.720 both), which confirms they carry
    # the same time-varying signal and differ only by the static MDT.
    #
    # The PS permits either - it says "Sea Surface Height (SSH) / Sea Level
    # Anomaly (SLA)". ADT is chosen because it keeps the Stage A and Stage B
    # channel comparable, and because the mean circulation it carries is real
    # information about where the thermocline sits climatologically - which
    # matters for a network that gets no coordinates as input.
    "sla": ("duacs", "adt"),
    "ucur": ("oscar", "u"),
    "vcur": ("oscar", "v"),
    "uwnd": ("ccmp", "uwnd"),
    "vwnd": ("ccmp", "vwnd"),
}

# OSTIA publishes SST in kelvin; GLORYS thetao is degrees Celsius. A 273 degree
# offset in a normalised input channel would not crash anything - it would be
# absorbed by the normalisation and quietly change nothing except the model's
# ability to relate its SST channel to its own 0 m output.
CONVERT = {"sst": lambda a: a - 273.15}

# A target cell needs this fraction of its area finite in the source. The GLORYS
# build uses 5 of 9 = 0.556 for the same purpose; 0.5 is the same intent
# expressed as an area rather than a count.
MIN_COVERAGE = 0.5

# Days a channel may be missing and still be filled by interpolating its
# neighbours in time. Beyond this the year fails rather than inventing a week.
MAX_GAP_DAYS = 3

BUILD_VERSION = 1
STAGE = "B"


def x_path(year: int, out_dir: Path | None = None) -> Path:
    return (out_dir or OUT_DIR) / f"X_{year}.npy"


def _edges(centres: np.ndarray, step: float | None = None) -> np.ndarray:
    """Cell edges from cell centres, assuming a uniform axis."""
    centres = np.asarray(centres, dtype="float64")
    if centres.size < 2:
        raise ValueError("axis needs at least two points to infer a step")
    if step is None:
        diffs = np.diff(centres)
        step = float(np.median(diffs))
        # Tolerance scaled to the coordinate magnitude, not to the step.
        #
        # OSTIA stores longitude as float32. Near 105 degrees the gap between
        # representable float32 values is about 1.3e-5, so a 0.05 degree step
        # cannot be held exactly and consecutive differences wobble by ~4e-6.
        # A flat 1e-6 tolerance is therefore tighter than the file's own
        # precision, and rejected a perfectly regular axis: measured spread on
        # the real 2016 file is 7.6e-6 degrees, under a metre on the ground.
        #
        # A genuinely irregular axis - a stretched or nested grid - misses by
        # orders of magnitude more than this, so the check still bites.
        tol = max(1e-6, 4 * float(np.finfo(np.float32).eps)
                  * float(np.abs(centres).max()))
        spread = float(np.abs(diffs - step).max())
        if spread > tol:
            raise ValueError(
                f"axis is not uniform: step {step:.8f}, worst deviation "
                f"{spread:.2e} exceeds tolerance {tol:.2e}. Conservative "
                "weights assume a regular axis."
            )
    return np.concatenate([centres - step / 2, [centres[-1] + step / 2]])


def axis_weights(src_centres, tgt_centres=None, src_step=None,
                 tgt_step: float = RESOLUTION) -> np.ndarray:
    """Fractional overlap of each target cell with each source cell.

    Returns (n_target, n_source). Row i sums to 1 wherever target cell i is
    fully covered by the source, and to less than 1 at the edge of the source
    domain - which is why the fetchers ask for a cell of margin.

    Separable by construction: latitude and longitude are independent on a
    rectilinear grid, so two small matrices replace one enormous one.
    """
    tgt_centres = LAT if tgt_centres is None else np.asarray(tgt_centres)
    se = _edges(src_centres, src_step)
    te = _edges(tgt_centres, tgt_step)
    lo = np.maximum(te[:-1, None], se[None, :-1])
    hi = np.minimum(te[1:, None], se[None, 1:])
    return np.clip(hi - lo, 0.0, None) / tgt_step


def remap(arr: np.ndarray, w_lat: np.ndarray, w_lon: np.ndarray,
          min_coverage: float = MIN_COVERAGE) -> np.ndarray:
    """Area-weighted mean of `arr` onto the target grid, ignoring NaN.

    `arr` is (..., n_src_lat, n_src_lon). Weights are renormalised over the
    finite source cells, so land does not drag a coastal value toward zero -
    the failure mode of filling NaN with 0 and dividing by the full weight.
    """
    finite = np.isfinite(arr)
    vals = np.where(finite, arr, 0.0).astype("float32")
    num = np.einsum("ij,...jk,lk->...il", w_lat, vals, w_lon, optimize=True)
    den = np.einsum("ij,...jk,lk->...il", w_lat,
                    finite.astype("float32"), w_lon, optimize=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = num / den
    out[den < min_coverage] = np.nan
    return out.astype("float32")


def _fill_time_gaps(arr: np.ndarray, dates: np.ndarray, have: np.ndarray,
                    label: str) -> np.ndarray:
    """Interpolate short runs of missing days; refuse long ones.

    A missing day is not rare - a product can drop a granule - and dropping the
    day instead would desynchronise this channel from the fifteen depth levels
    it has to line up with. Interpolating two days of a daily L4 field is
    defensible; interpolating a week is inventing data, so that fails the year.
    """
    if have.all():
        return arr
    missing = int((~have).sum())
    runs, run = [], 0
    for ok in have:
        if ok:
            if run:
                runs.append(run)
            run = 0
        else:
            run += 1
    if run:
        runs.append(run)
    longest = max(runs)
    if longest > MAX_GAP_DAYS:
        raise RuntimeError(f"{label}: {missing} day(s) missing, longest run "
                           f"{longest} > {MAX_GAP_DAYS}")
    log.warning("%s: %d day(s) missing, longest run %d - interpolating",
                label, missing, longest)
    idx = np.arange(len(dates), dtype="float64")
    flat = arr.reshape(len(dates), -1)
    for col in range(flat.shape[1]):
        column = flat[:, col]
        good = have & np.isfinite(column)
        if good.sum() < 2:
            continue
        column[~have] = np.interp(idx[~have], idx[good], column[good])
    return flat.reshape(arr.shape)


def _load_channel(channel: str, year: int, dates: np.ndarray,
                  raw_dir: Path | None = None, block: int = BLOCK_DAYS):
    """One channel, remapped onto the target grid and aligned to `dates`."""
    import xarray as xr

    product, var = SOURCES[channel]
    path = year_path(product, year) if raw_dir is None \
        else raw_dir / product / f"{product}_{year}.nc"
    if not path.exists():
        raise FileNotFoundError(f"{channel}: {path} not built yet")

    with xr.open_dataset(path) as ds:
        da = ds[var]
        lat_name = "latitude" if "latitude" in da.dims else "lat"
        lon_name = "longitude" if "longitude" in da.dims else "lon"

        # Drop singleton non-spatial axes. The multi-observation SSS product
        # ships `sos` as (time, depth, latitude, longitude) with depth of
        # length 1 - it is a surface field carrying a vestigial depth axis, and
        # the transpose below rejects it otherwise. A depth axis longer than 1
        # is a different situation entirely: it would mean the product has
        # levels and somebody has to choose, so that raises rather than
        # silently taking the first.
        for dim in [d for d in da.dims if d not in ("time", lat_name, lon_name)]:
            if da.sizes[dim] != 1:
                raise RuntimeError(
                    f"{var}: unexpected axis {dim!r} of length {da.sizes[dim]}; "
                    "this reader assumes a single surface field"
                )
            da = da.isel({dim: 0}, drop=True)

        da = da.transpose("time", lat_name, lon_name)

        w_lat = axis_weights(ds[lat_name].values, LAT)
        w_lon = axis_weights(ds[lon_name].values, LON)
        cov_lat, cov_lon = w_lat.sum(axis=1).min(), w_lon.sum(axis=1).min()
        if min(cov_lat, cov_lon) < 0.999:
            log.warning("%s: target cells only %.3f/%.3f covered by the source "
                        "- the fetch window may lack its margin",
                        channel, cov_lat, cov_lon)

        src_dates = ds["time"].values.astype("datetime64[D]")
        where = {d: i for i, d in enumerate(src_dates)}
        take = np.array([where.get(d, -1) for d in dates])
        have = take >= 0

        out = np.full((len(dates), N_LAT, N_LON), np.nan, dtype="float32")
        present = np.nonzero(have)[0]
        for start in range(0, len(present), block):
            sl = present[start:start + block]
            chunk = da.values[take[sl]]
            out[sl] = remap(np.asarray(chunk, dtype="float32"), w_lat, w_lon)

    if channel in CONVERT:
        out = CONVERT[channel](out)
    return _fill_time_gaps(out, dates, have, f"{channel} {year}")


def build_year(year: int, overwrite: bool = False, out_dir: Path | None = None,
               raw_dir: Path | None = None, block: int = BLOCK_DAYS) -> bool:
    """Write one Stage B `X_<year>.npy`, seven channels on the target grid.

    The date axis is taken from the Stage A build rather than from any
    satellite product, so a Stage B input array lines up with the GLORYS target
    it will be trained against, day for day, with no alignment step at load
    time.
    """
    out_dir = out_dir or OUT_DIR
    out = x_path(year, out_dir)
    if out.exists() and not overwrite:
        log.info("%d already built (%s) - skipping", year,
                 human_bytes(out.stat().st_size))
        return True

    tp = t_path(year)
    if not tp.exists():
        log.error("%d: %s is missing - build the GLORYS year first, it "
                  "defines the date axis", year, tp.name)
        return False
    dates = np.load(tp).astype("datetime64[D]")

    out_dir.mkdir(parents=True, exist_ok=True)
    stack = np.empty((len(dates), len(INPUT_VARS), N_LAT, N_LON), dtype="float32")
    for k, channel in enumerate(INPUT_VARS):
        try:
            stack[:, k] = _load_channel(channel, year, dates, raw_dir, block)
        except (FileNotFoundError, RuntimeError) as exc:
            log.error("%d %s: %s", year, channel, exc)
            return False
        finite = np.isfinite(stack[:, k]).mean()
        log.info("%d %-5s from %-6s finite %.3f  mean %+.3f", year, channel,
                 SOURCES[channel][0], finite, float(np.nanmean(stack[:, k])))

    _save_atomic(out, stack)
    _write_stamp(out_dir, year)
    log.info("%d done: %s %s", year, stack.shape, human_bytes(out.stat().st_size))
    return True


def _write_stamp(out_dir: Path, year: int) -> None:
    """Record what produced these arrays, beside them.

    A Stage A and a Stage B `X_2016.npy` differ only in their channel count,
    and a channel count is exactly the thing that gets inferred rather than
    checked. The stamp says which is which without opening an array.
    """
    path = out_dir / "BUILD.json"
    stamp = {}
    if path.exists():
        stamp = json.loads(path.read_text(encoding="utf-8"))
    # Carry the target build's fields forward. Y, t and mask in this directory
    # are hard links to the Stage A build, so they genuinely *are* whatever
    # version that was - and check_build_stamp reads `version`/`regrid`. Writing
    # only our own keys made every Stage B run open with
    #
    #     STALE PROCESSED DATA: ... was built by version None (None)
    #
    # which is false, and is the exact failure that function's docstring warns
    # about: a guard that cries wolf teaches people to ignore it.
    from okeanos.data.build_dataset import build_stamp_path
    src_stamp = build_stamp_path(Path(__file__).resolve().parents[3]
                                 / "data" / "processed")
    if src_stamp.exists():
        stamp.update(json.loads(src_stamp.read_text(encoding="utf-8")))

    stamp.update({
        "stage": STAGE,
        "build_version": BUILD_VERSION,
        "channels": list(INPUT_VARS),
        "sources": {c: SOURCES[c][0] for c in INPUT_VARS},
        "method": "conservative_area_weighted",
        "min_coverage": MIN_COVERAGE,
    })
    stamp.setdefault("years", [])
    if year not in stamp["years"]:
        stamp["years"] = sorted([*stamp["years"], year])
    path.write_text(json.dumps(stamp, indent=2), encoding="utf-8")


def link_targets(year: int, out_dir: Path | None = None) -> None:
    """Make the GLORYS target and mask visible beside the Stage B inputs.

    Stage B changes the input side only - the target, the date axis and the
    ocean mask are the same GLORYS arrays Stage A uses. Hard links rather than
    copies: `Y_<year>.npy` is 660 MB and there is no reason to hold it twice.
    """
    out_dir = out_dir or OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    for src in (y_path(year), t_path(year), mask_path()):
        if not src.exists():
            continue
        dst = out_dir / src.name
        if dst.exists():
            continue
        try:
            dst.hardlink_to(src)
        except OSError:
            import shutil
            shutil.copy2(src, dst)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--years", nargs=2, type=int, metavar=("START", "END"))
    ap.add_argument("--year-list", nargs="+", type=int)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--out-dir", type=Path, default=None)
    args = ap.parse_args()

    if args.year_list:
        years = args.year_list
    elif args.years:
        years = list(range(args.years[0], args.years[1] + 1))
    else:
        ap.error("pass --years START END or --year-list")

    log.info("stage B harmonisation | %d year(s) | channels: %s",
             len(years), ", ".join(INPUT_VARS))
    failed = []
    for year in years:
        if build_year(year, overwrite=args.overwrite, out_dir=args.out_dir):
            link_targets(year, args.out_dir)
        else:
            failed.append(year)
    if failed:
        log.error("failed: %s", ", ".join(str(y) for y in failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
