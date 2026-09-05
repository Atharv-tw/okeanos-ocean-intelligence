"""Track E: validation against independent ARGO observations. Gap 2.

Downloads the Roemmich-Gilson gridded ARGO product if missing and scores three
things against it: GLORYS (the training target), day-of-year climatology (the
floor), and the network. Held-out years of the training target are not
independent observations, which is why this exists.

**Contemporaneous, month against matching month.** This module used to collapse
both sides to a 12-month climatology before comparing. The base RG file covers
2004-2018 and the validation split is 2020-21, so that scored our specific
years against a mean from a different period: anything carrying an interannual
signal was penalised for having one, and day-of-year climatology came out ahead
of the reanalysis, 0.540 against 0.825. That is an artefact of the mismatch,
not a statement about the reanalysis, and the figures it wrote sat in
`reports/` looking like results. `scripts/argo_extend.py` carries the record to
2021 and `load_argo_series` folds it in; if the two sources share no months
this now raises rather than falling back.

    .venv/Scripts/python.exe -m okeanos.validate_argo

Writes `reports/rmse_by_depth_<model>_argo.png` and `results/argo_<model>.npz`,
the latter so `okeanos.report` can redraw the overlaid curve without re-running
any of this.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

import gsw
import numpy as np
import torch
import xarray as xr

from okeanos.baselines.climatology import fit as fit_climatology
from okeanos.baselines.climatology import predict as predict_climatology
from okeanos.evaluate import evaluate, report, save_curve
from okeanos.grid import DEPTHS, LAT, LAT_MAX, LAT_MIN, LON, LON_MAX, LON_MIN, SPLITS
from okeanos.history import record
from okeanos.log import get
from okeanos.paths import REPO_ROOT, results_dir
from okeanos.train import load_for_inference

log = get("validate_argo")

# Verified live 2026-09-03: 200, 695 MB. The path is /RG/, not
# /RG_Climatology/ - that is the name of the landing *page*
# (RG_Climatology.html), and the files sit in a sibling directory. The
# original constant 404ed on every attempt, so this had never run.
ARGO_URL = "https://sio-argo.ucsd.edu/RG/RG_ArgoClim_Temperature_2019.nc.gz"
ARGO_URL = os.environ.get("OKEANOS_ARGO_URL", ARGO_URL)

ARGO_DIR = REPO_ROOT / "data" / "raw" / "argo"
ARGO_FILE = ARGO_DIR / "RG_ArgoClim_Temperature.nc"

DATA_DIR = REPO_ROOT / "data" / "processed"
RESULTS = results_dir()
REPORTS = REPO_ROOT / "reports"

def _download_progress(count, block_size, total_size):
    """Simple download progress hook."""
    if total_size > 0:
        percent = min(100, int(count * block_size * 100 / total_size))
        sys.stdout.write(f"\rDownloading ARGO... {percent}%")
        sys.stdout.flush()

def ensure_argo_dataset(url: str) -> Path:
    """Download ARGO dataset if not present."""
    ARGO_DIR.mkdir(parents=True, exist_ok=True)

    if ARGO_FILE.exists():
        print(f"ARGO dataset found at {ARGO_FILE}")
        return ARGO_FILE

    print(f"ARGO dataset not found. Downloading from {url}...")
    temp_file = ARGO_FILE.with_suffix(".nc.gz.tmp")

    import time
    for attempt in range(1, 4):
        try:
            urllib.request.urlretrieve(url, temp_file, reporthook=_download_progress)
            print("\nDownload complete. Extracting...")
            if url.endswith(".gz"):
                import gzip
                import shutil
                with gzip.open(temp_file, "rb") as f_in, ARGO_FILE.open("wb") as f_out:
                    shutil.copyfileobj(f_in, f_out)
                temp_file.unlink()
            else:
                temp_file.rename(ARGO_FILE)
            print(f"ARGO dataset ready at {ARGO_FILE}")
            return ARGO_FILE
        except Exception as e:
            print(f"\nAttempt {attempt} failed: {e}")
            if temp_file.exists():
                temp_file.unlink()
            if attempt < 3:
                time.sleep(2 ** attempt)
    raise RuntimeError("Failed to download ARGO dataset after 3 attempts.")


ARGO_EXTENDED = ARGO_DIR / "RG_extended.npz"


def _reduce_like(temp: np.ndarray, alat: np.ndarray, alon: np.ndarray) -> np.ndarray:
    """Put an update month on the same window and depth axis as the base file.

    The monthly updates are (time, pressure, lat, lon) on RG's *global* grid,
    while the base file has already been cut to our domain and interpolated
    onto grid.DEPTHS. The two have to be made to agree before they can be
    concatenated.
    """
    with xr.open_dataset(ARGO_FILE, decode_times=False) as base:
        full_lat = base["LATITUDE"].values
        full_lon = base["LONGITUDE"].values
        pres = base["PRESSURE"].values

    p2, lat2 = np.meshgrid(pres, full_lat, indexing="ij")
    depth = np.nanmean(-gsw.z_from_p(p2, lat2), axis=1)

    da = xr.DataArray(
        temp, dims=("TIME", "DEPTH", "LATITUDE", "LONGITUDE"),
        coords={"TIME": np.arange(temp.shape[0]), "DEPTH": depth,
                "LATITUDE": full_lat, "LONGITUDE": full_lon},
    )
    da = da.sel(LATITUDE=slice(LAT_MIN, LAT_MAX), LONGITUDE=slice(LON_MIN, LON_MAX))
    if not (np.allclose(da["LATITUDE"].values, alat)
            and np.allclose(da["LONGITUDE"].values, alon)):
        raise ValueError("update grid does not align with the base ARGO window")
    return da.interp(DEPTH=DEPTHS, method="linear").values.astype("float32")


def load_argo_series(argo_path: Path = ARGO_FILE):
    """ARGO on its native 1 degree grid, keyed by calendar month.

    The same handling as `load_argo` - anomaly plus mean, pressure converted to
    depth with TEOS-10, interpolated onto grid.DEPTHS - but the year is kept
    rather than collapsed into a 12-month climatology. That distinction is the
    whole of Gap 2: the base file covers 2004-2018 and the validation split is
    2020-21, so a climatology-against-climatology comparison scores our
    specific years against a mean from a different period.

    `RG_extended.npz` (scripts/argo_extend.py) carries the record to 2021 and
    is folded in when present. Without it there is nothing contemporaneous to
    compare the validation split against.

    Returns (keys, temp, lat, lon) with keys as numpy datetime64[M].
    """
    ds = xr.open_dataset(argo_path, decode_times=False)
    temp = ds["ARGO_TEMPERATURE_ANOMALY"] + ds["ARGO_TEMPERATURE_MEAN"]

    p = ds["PRESSURE"].values
    lat = ds["LATITUDE"].values
    p2, lat2 = np.meshgrid(p, lat, indexing="ij")
    depth = -gsw.z_from_p(p2, lat2)
    temp = temp.rename({"PRESSURE": "DEPTH"}).assign_coords(
        DEPTH=np.nanmean(depth, axis=1))

    temp = temp.sel(LATITUDE=slice(LAT_MIN, LAT_MAX),
                    LONGITUDE=slice(LON_MIN, LON_MAX))
    alat = temp["LATITUDE"].values.copy()
    alon = temp["LONGITUDE"].values.copy()
    temp = temp.interp(DEPTH=DEPTHS, method="linear")

    months = np.floor(ds["TIME"].values).astype(int)
    keys = np.datetime64("2004-01", "M") + months
    arr = temp.transpose("TIME", "DEPTH", "LATITUDE", "LONGITUDE").values.astype("float32")
    ds.close()

    if ARGO_EXTENDED.exists():
        with np.load(ARGO_EXTENDED) as z:
            ekeys = z["keys"].astype("datetime64[M]")
            etemp = _reduce_like(z["temp"], alat, alon)
        new = ~np.isin(ekeys, keys)
        keys = np.concatenate([keys, ekeys[new]])
        arr = np.concatenate([arr, etemp[new]])
        order = np.argsort(keys)
        keys, arr = keys[order], arr[order]
        log.info("ARGO: +%d months from the updates", int(new.sum()))

    return keys, arr, alat, alon


def to_monthly(arr: np.ndarray, times: np.ndarray) -> np.ndarray:
    """Average daily fields into a 12-month climatology.

    Kept for the climatology-vs-climatology comparison, which is a different
    question from contemporaneous validation - see to_year_months.
    """
    months = times.astype("datetime64[M]").astype(int) % 12 + 1
    monthly = np.full((12, arr.shape[1], arr.shape[2], arr.shape[3]), np.nan, dtype="float32")
    for m in range(1, 13):
        sel = (months == m)
        if sel.any():
            monthly[m-1] = np.nanmean(arr[sel], axis=0)
    return monthly


def to_year_months(arr: np.ndarray, times: np.ndarray):
    """Average daily fields into *calendar* months, keeping the year.

    This is what a contemporaneous comparison needs, and collapsing to a
    12-month climatology instead is what made the first run uninterpretable:
    the RG file covers 2004-2018 while the validation split is 2020-21, so a
    climatology-against-climatology comparison scored our specific years
    against a fifteen-year mean from a different period. Anything carrying an
    interannual signal was penalised for having one, and day-of-year
    climatology beat the reanalysis - 0.540 against 0.825 - which is not a
    statement about the reanalysis.

    Returns (keys, stacked) where keys are numpy datetime64[M].
    """
    ym = times.astype("datetime64[M]")
    keys = np.unique(ym)
    out = np.full((len(keys), *arr.shape[1:]), np.nan, dtype="float32")
    for i, k in enumerate(keys):
        sel = ym == k
        if sel.any():
            out[i] = np.nanmean(arr[sel], axis=0)
    return keys, out


def match_months(keys_a, arr_a, keys_b, arr_b):
    """Restrict two month-keyed stacks to the months they share.

    Returns (keys, a, b). An empty result is a fact worth surfacing loudly
    rather than a reason to fall back on climatology.
    """
    common = np.intersect1d(keys_a, keys_b)
    ia = np.searchsorted(keys_a, common)
    ib = np.searchsorted(keys_b, common)
    return common, arr_a[ia], arr_b[ib]

def aggregate_to_argo(pred_monthly: np.ndarray, argo_lat: np.ndarray, argo_lon: np.ndarray) -> np.ndarray:
    """Downsample (block-mean) 0.25 deg predictions to ARGO's sparse grid.

    This avoids inventing spatial resolution that the ARGO floats don't have.
    """
    out = np.full(
        (pred_monthly.shape[0], pred_monthly.shape[1], len(argo_lat), len(argo_lon)),
        np.nan, dtype=np.float32
    )

    dlat = np.abs(np.diff(argo_lat)).mean() if len(argo_lat) > 1 else 1.0
    dlon = np.abs(np.diff(argo_lon)).mean() if len(argo_lon) > 1 else 1.0

    for i, a_lat in enumerate(argo_lat):
        lat_mask = np.abs(LAT - a_lat) <= (dlat / 2.0)
        if not lat_mask.any():
            continue
        for j, a_lon in enumerate(argo_lon):
            lon_mask = np.abs(LON - a_lon) <= (dlon / 2.0)
            if not lon_mask.any():
                continue

            block = pred_monthly[:, :, lat_mask, :][:, :, :, lon_mask]

            with np.errstate(invalid='ignore'):
                out[:, :, i, j] = np.nanmean(block, axis=(2, 3))

    return out


def monthly_means(data_dir: Path, years: list[int], loader):
    """Monthly means for `years`, one year at a time.

    Nine years of the target held at once is about 6 GB against 7.3 GB of RAM,
    so each year is reduced to twelve fields before the next is opened. Returns
    (keys, stacked) with keys as datetime64[M].
    """
    keys, blocks = [], []
    for y in years:
        tp = data_dir / f"t_{y}.npy"
        if not tp.exists():
            continue
        t = np.load(tp).astype("datetime64[D]")
        field = loader(y)
        ym = t.astype("datetime64[M]")
        for k in np.unique(ym):
            sel = np.nonzero(ym == k)[0]
            blocks.append(np.nanmean(np.asarray(field[sel], dtype="float32"), axis=0))
            keys.append(k)
        del field
    if not blocks:
        return np.array([], dtype="datetime64[M]"), np.zeros((0,), dtype="float32")
    return np.array(keys), np.stack(blocks)


# Display name -> results stem, for results/argo_<stem>.npz.
ARGO_MODELS = [
    ("GLORYS (target)", "glorys"),
    ("Climatology (floor)", "climatology"),
    ("U-Net (Stage B)", "unet"),
]


def _persist(stem: str, label: str, res: dict, meta: dict) -> None:
    """Write the per-depth arrays so okeanos.report can regenerate the figure.

    history.jsonl carries only the aggregates, so without this the ARGO curve
    could not be redrawn without re-running the whole validation.
    """
    RESULTS.mkdir(parents=True, exist_ok=True)
    np.savez(RESULTS / f"argo_{stem}.npz",
             depths=res["depths"], rmse=res["rmse"],
             bias=res["bias"], corr=res["corr"])
    payload = {"label": label, **meta,
               "rmse_mean_sub": res["rmse_mean_sub"],
               "corr_mean_sub": res["corr_mean_sub"],
               "rmse_thermocline": res["rmse_thermocline"],
               "corr_thermocline": res["corr_thermocline"]}
    (RESULTS / f"argo_{stem}.json").write_text(
        json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def main():
    """Score GLORYS, climatology and the network against the floats.

    Contemporaneous: month against matching month, over the months the two
    sources actually share. Collapsing both sides to a 12-month climatology
    instead - which this function used to do - compared our 2020-21 validation
    years against a 2004-2018 mean, penalised anything carrying an interannual
    signal for having one, and produced the artefact where day-of-year
    climatology beat the reanalysis 0.540 to 0.825.

    Defaults are Stage B, because Stage A is not a result.
    """
    parser = argparse.ArgumentParser(description=main.__doc__.split("\n")[0])
    parser.add_argument("--data-dir", type=Path,
                        default=REPO_ROOT / "data" / "processed_b")
    parser.add_argument("--checkpoint", type=Path,
                        default=REPO_ROOT / "checkpoints_stage_b_t4" / "best.pt")
    parser.add_argument("--eval-split", default="val", choices=["train", "val"])
    parser.add_argument("--argo-url", default=ARGO_URL,
                        help="URL to download the ARGO dataset")
    args = parser.parse_args()

    ensure_argo_dataset(args.argo_url)
    data = args.data_dir

    def _years(split: str) -> list[int]:
        a, b = SPLITS[split]
        return list(range(int(a[:4]), int(b[:4]) + 1))

    train_years = _years("train")
    eval_years = _years(args.eval_split)

    akeys, aarr, alat, alon = load_argo_series()
    log.info("ARGO: %s to %s (%d months)", akeys[0], akeys[-1], len(akeys))

    # The mask is a property of the grid, not of the input stage, so it is read
    # from the Stage A directory where the ingest writes it.
    mask_p = REPO_ROOT / "data" / "processed" / "mask.npy"
    if not mask_p.exists():
        mask_p = data / "mask.npy"
    mask = None
    if mask_p.exists():
        raw = np.load(mask_p).astype("float32")[np.newaxis, np.newaxis]
        mask = aggregate_to_argo(raw, alat, alon)[0, 0] > 0.5

    REPORTS.mkdir(parents=True, exist_ok=True)

    # --- GLORYS, the training target -----------------------------------
    gkeys, garr = monthly_means(
        data, eval_years, lambda y: np.load(data / f"Y_{y}.npy", mmap_mode="r"))
    if not len(gkeys):
        raise RuntimeError(
            f"no processed years for split '{args.eval_split}' under {data}")

    common = np.intersect1d(akeys, gkeys)
    if not len(common):
        raise RuntimeError(
            f"ARGO covers {akeys[0]}..{akeys[-1]} and the {args.eval_split} split "
            f"covers {gkeys[0]}..{gkeys[-1]}; they share no months. Run "
            "scripts/argo_extend.py to carry the record forward - falling back "
            "to a climatology comparison is what produced the retracted result."
        )
    log.info("matched months: %s to %s (%d)", common[0], common[-1], len(common))
    a = aarr[np.searchsorted(akeys, common)]

    meta = {"eval_split": args.eval_split, "eval_years": eval_years,
            "matched_months": int(len(common)),
            "first_month": str(common[0]), "last_month": str(common[-1]),
            "data_dir": str(data)}

    results: dict[str, dict] = {}
    g = aggregate_to_argo(garr[np.searchsorted(gkeys, common)], alat, alon)
    results["GLORYS (target)"] = evaluate(g, a, mask)
    del garr

    # --- climatology, the floor ----------------------------------------
    tr = [y for y in train_years if (data / f"Y_{y}.npy").exists()]
    Ys = [np.load(data / f"Y_{y}.npy", mmap_mode="r") for y in tr]
    ts = [np.load(data / f"t_{y}.npy") for y in tr]
    # Every fourth day: the fit is a per-cell day-of-year mean and 913 days
    # pin it as well as 3,652 do, at a quarter of the peak memory.
    clim = fit_climatology(np.concatenate([np.asarray(y[::4]) for y in Ys]),
                           np.concatenate([t[::4] for t in ts]))
    del Ys, ts
    ckeys, carr = monthly_means(
        data, eval_years,
        lambda y: predict_climatology(clim, np.load(data / f"t_{y}.npy")))
    c = aggregate_to_argo(carr[np.searchsorted(ckeys, common)], alat, alon)
    results["Climatology (floor)"] = evaluate(c, a, mask)
    del carr

    # --- the network ----------------------------------------------------
    ckpt = args.checkpoint
    if not ckpt.exists():
        runs = sorted(RESULTS.glob("*/best.pt"), key=os.path.getmtime)
        if not runs:
            raise RuntimeError(f"no checkpoint at {ckpt} and none under {RESULTS}")
        ckpt = runs[-1]
    log.info("checkpoint: %s", ckpt)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm, _ = load_for_inference(ckpt, map_location=device)
    # map_location controls where the *tensors* are read to, not where the
    # module lives, so without this the weights stay on CPU while the inputs
    # are moved to CUDA.
    model = model.to(device).eval()

    def predict_year(y: int) -> np.ndarray:
        X = np.load(data / f"X_{y}.npy", mmap_mode="r")
        out = []
        with torch.no_grad():
            for i in range(0, len(X), 16):
                # prepare_x, not nan_to_num-then-normalise. Filling before
                # normalising puts raw 0 degC into land, which lands about
                # fourteen standard deviations out for SST, where training
                # showed the model the channel mean.
                raw_x = np.asarray(X[i:i + 16], dtype="float32")
                xn = torch.as_tensor(norm.prepare_x(raw_x)).to(device)
                out.append(norm.denormalize_y(model(xn).cpu()).numpy())
        return np.concatenate(out)

    ukeys, uarr = monthly_means(data, eval_years, predict_year)
    u = aggregate_to_argo(uarr[np.searchsorted(ukeys, common)], alat, alon)
    results["U-Net (Stage B)"] = evaluate(u, a, mask)
    del uarr

    # --- report, persist, record ----------------------------------------
    floor = results["Climatology (floor)"]
    for label, stem in ARGO_MODELS:
        res = results[label]
        base = floor if stem != "climatology" else None
        print(report(res, name=f"{label} vs ARGO", baseline=base))
        save_curve(res, REPORTS / f"rmse_by_depth_{stem}_argo.png",
                   baseline=base, title=f"{label} vs ARGO")
        _persist(stem, label, res, meta)
        record({
            "model": f"{stem}_vs_argo",
            "stage": "B",
            "variant": f"{stem}-vs-argo-contemporaneous",
            "train_years": train_years,
            "eval_split": args.eval_split,
            "eval_years": eval_years,
            "matched_months": int(len(common)),
            "rmse_mean_sub": res["rmse_mean_sub"],
            "corr_mean_sub": res["corr_mean_sub"],
            "rmse_thermocline": res["rmse_thermocline"],
            "corr_thermocline": res["corr_thermocline"],
        })

    print(f"\n{'model':22s} {'below-surface':>14s} {'thermocline':>12s}")
    for label, _ in ARGO_MODELS:
        res = results[label]
        print(f"{label:22s} {res['rmse_mean_sub']:14.3f} "
              f"{res['rmse_thermocline']:12.3f}")
    print(f"\n{len(common)} matched months, {common[0]} to {common[-1]}.")


if __name__ == "__main__":
    main()
