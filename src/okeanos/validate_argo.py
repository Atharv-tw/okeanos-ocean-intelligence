"""Track E: Validation against independent ARGO observations.

Downloads the Roemmich-Gilson Gridded ARGO Climatology dataset if missing,
loads it, and validates GLORYS, Climatology, and the U-Net model against it.
"""

from __future__ import annotations

import argparse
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
from okeanos.paths import REPO_ROOT, results_dir
from okeanos.train import load_for_inference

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

def load_argo(argo_path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load ARGO dataset, convert pressure to depth using TEOS-10, and return its native spatial grid."""
    print("Loading ARGO dataset...")
    # decode_times=False is required, not optional. RG stamps TIME as
    # "months since 2004-01-01", and a month is not a fixed duration, so CF
    # decoding refuses it outright:
    #     unable to decode time units 'months since ...' with the default calendar
    # The axis is turned into calendar months by hand below.
    ds = xr.open_dataset(argo_path, decode_times=False)

    temp_var = None
    for var in ds.data_vars:
        if "TEMP" in var.upper():
            temp_var = var
            break
    if not temp_var:
        raise ValueError(f"Could not find a temperature variable in {argo_path}. Available: {list(ds.data_vars)}")

    temp = ds[temp_var]
    if "ARGO_TEMPERATURE_ANOMALY" in ds.data_vars and "ARGO_TEMPERATURE_MEAN" in ds.data_vars:
        temp = ds["ARGO_TEMPERATURE_ANOMALY"] + ds["ARGO_TEMPERATURE_MEAN"]

    coords = list(temp.coords.keys())
    lat_var = next((c for c in coords if "LAT" in c.upper()), None)
    lon_var = next((c for c in coords if "LON" in c.upper()), None)
    pres_var = next((c for c in coords if "PRES" in c.upper() or "DEPTH" in c.upper()), None)
    time_var = next((c for c in coords if "TIME" in c.upper()), None)

    if not (lat_var and lon_var and pres_var):
        raise ValueError(f"Missing essential coordinates in {argo_path}. Found: {coords}")

    if "PRES" in pres_var.upper():
        print("Converting pressure to depth via TEOS-10 (gsw)...")
        p = ds[pres_var].values
        lat = ds[lat_var].values
        p_2d, lat_2d = np.meshgrid(p, lat, indexing='ij')

        depth_m = -gsw.z_from_p(p_2d, lat_2d)
        mean_depth_m = np.nanmean(depth_m, axis=1)

        temp = temp.rename({pres_var: "DEPTH"})
        temp = temp.assign_coords(DEPTH=mean_depth_m)

        print(f"[Sanity Check] p={p[0]:.1f} dbar -> depth={mean_depth_m[0]:.1f} m")
        print(f"[Sanity Check] p={p[-1]:.1f} dbar -> depth={mean_depth_m[-1]:.1f} m")
    else:
        temp = temp.rename({pres_var: "DEPTH"})

    temp = temp.sel(**{lat_var: slice(LAT_MIN, LAT_MAX), lon_var: slice(LON_MIN, LON_MAX)})

    argo_lat = temp[lat_var].values
    argo_lon = temp[lon_var].values

    temp = temp.interp(DEPTH=DEPTHS, method="linear")

    if time_var:
        # TIME is a float count of months from 2004-01, mid-month (0.5, 1.5,
        # ...), so the calendar month is floor(t) mod 12. `.month` accessor
        # cannot be used: nothing was decoded into datetimes.
        months = (np.floor(temp[time_var].values).astype(int) % 12) + 1
        temp = temp.assign_coords(month=(time_var, months))
        argo_monthly = temp.groupby("month").mean(time_var).values
    else:
        argo_monthly = np.repeat(temp.values[np.newaxis, ...], 12, axis=0)

    ds.close()
    return argo_monthly, argo_lat, argo_lon

def load_data(years: list[int]):
    """Concatenate Y and X across years."""
    Xs, Ys, ts = [], [], []
    for y in years:
        yp = DATA_DIR / f"Y_{y}.npy"
        xp = DATA_DIR / f"X_{y}.npy"
        tp = DATA_DIR / f"t_{y}.npy"
        if yp.exists() and xp.exists() and tp.exists():
            Ys.append(np.load(yp))
            Xs.append(np.load(xp, mmap_mode="r"))
            ts.append(np.load(tp))

    if not Ys:
        return None, None, None
    return np.concatenate(Xs), np.concatenate(Ys), np.concatenate(ts)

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

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-split", default="val", choices=["train", "val"])
    parser.add_argument("--argo-url", default=ARGO_URL, help="URL to download ARGO dataset")
    args = parser.parse_args()

    argo_path = ensure_argo_dataset(args.argo_url)

    def _years(split: str) -> list[int]:
        a, b = SPLITS[split]
        return list(range(int(a[:4]), int(b[:4]) + 1))

    train_years = _years("train")
    eval_years = _years(args.eval_split)

    Xtr, Ytr, ttr = load_data(train_years)
    Xev, Yev, tev = load_data(eval_years)

    if Yev is None or Ytr is None:
        missing_split = "train" if Ytr is None else args.eval_split
        raise RuntimeError(
            f"Validation data missing for split '{missing_split}'.\n"
            f"Please run the preprocessing pipeline first:\n"
            f"    python -m okeanos.data.build_dataset --split {missing_split}"
        )

    argo_monthly, argo_lat, argo_lon = load_argo(argo_path)

    mask_p = DATA_DIR / "mask.npy"
    if mask_p.exists():
        raw_mask = np.load(mask_p).astype(np.float32)
        raw_mask_4d = raw_mask[np.newaxis, np.newaxis, :, :]
        argo_mask_4d = aggregate_to_argo(raw_mask_4d, argo_lat, argo_lon)
        mask = (argo_mask_4d[0, 0] > 0.5)
    else:
        mask = None

    REPORTS.mkdir(parents=True, exist_ok=True)

    # 1. GLORYS vs ARGO
    print("\n--- Evaluating GLORYS vs ARGO ---")
    glorys_monthly = to_monthly(Yev, tev)
    glorys_argo_grid = aggregate_to_argo(glorys_monthly, argo_lat, argo_lon)

    res_glorys = evaluate(glorys_argo_grid, argo_monthly, mask)
    print(report(res_glorys, name=f"GLORYS vs ARGO [{args.eval_split}]"))

    record({
        "model": "glorys_vs_argo",
        "train_years": train_years,
        "eval_split": args.eval_split,
        "eval_years": eval_years,
        "rmse_mean_sub": res_glorys.get("rmse_mean_sub", float("nan")),
        "corr_mean_sub": res_glorys.get("corr_mean_sub", float("nan")),
        "rmse_thermocline": res_glorys.get("rmse_thermocline", float("nan")),
        "corr_thermocline": res_glorys.get("corr_thermocline", float("nan")),
    })
    save_curve(res_glorys, REPORTS / "rmse_by_depth_glorys_argo.png", title="GLORYS vs ARGO")

    # 2. Climatology vs ARGO
    print("\n--- Evaluating Climatology vs ARGO ---")
    clim = fit_climatology(Ytr, ttr)
    pred_clim_daily = predict_climatology(clim, tev)
    pred_clim_monthly = to_monthly(pred_clim_daily, tev)
    clim_argo_grid = aggregate_to_argo(pred_clim_monthly, argo_lat, argo_lon)

    res_clim = evaluate(clim_argo_grid, argo_monthly, mask)
    print(report(res_clim, name=f"Climatology vs ARGO [{args.eval_split}]"))

    record({
        "model": "climatology_vs_argo",
        "train_years": train_years,
        "eval_split": args.eval_split,
        "eval_years": eval_years,
        "rmse_mean_sub": res_clim.get("rmse_mean_sub", float("nan")),
        "corr_mean_sub": res_clim.get("corr_mean_sub", float("nan")),
        "rmse_thermocline": res_clim.get("rmse_thermocline", float("nan")),
        "corr_thermocline": res_clim.get("corr_thermocline", float("nan")),
    })
    save_curve(res_clim, REPORTS / "rmse_by_depth_climatology_argo.png", title="Climatology vs ARGO")

    # 3. U-Net vs ARGO
    print("\n--- Evaluating U-Net vs ARGO ---")
    best_pt = REPO_ROOT / "checkpoints" / "best.pt"

    if not best_pt.exists():
        runs = sorted(RESULTS.glob("*/best.pt"), key=os.path.getmtime)
        if runs:
            best_pt = runs[-1]

    if not best_pt.exists():
        print("\nNo checkpoint found. Please train the model first.")
        print(f"Looked in: {REPO_ROOT}/checkpoints/best.pt and {RESULTS}/*/best.pt")
        return

    print(f"Loading checkpoint: {best_pt}")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm, _ = load_for_inference(best_pt, map_location=device)
    # map_location controls where the *tensors* are read to, not where the
    # module lives, so the weights stayed on CPU while the inputs were
    # moved to CUDA - `Input type (torch.cuda.FloatTensor) and weight type
    # (torch.FloatTensor) should be the same`. Only reachable with a GPU
    # present, which is why it survived to here.
    model = model.to(device).eval()
    model.eval()

    batch_size = 16
    preds = []

    print("Running U-Net inference on validation split...")
    with torch.no_grad():
        for i in range(0, len(Xev), batch_size):
            # Normalise, then fill land - in that order. An earlier fix here
            # filled with nan_to_num *before* normalising, which puts 0 degC
            # into land and normalises it to a large negative outlier, where
            # training showed the model the channel mean. See
            # NormStats.prepare_x.
            batch_x = np.asarray(Xev[i:i + batch_size], dtype="float32")
            x_norm = norm.prepare_x(batch_x).to(device)
            x_norm = torch.as_tensor(x_norm).to(device)
            out_norm = model(x_norm)
            out_degc = norm.denormalize_y(out_norm.cpu()).numpy()
            preds.append(out_degc)

    pred_unet_daily = np.concatenate(preds, axis=0)
    pred_unet_monthly = to_monthly(pred_unet_daily, tev)
    unet_argo_grid = aggregate_to_argo(pred_unet_monthly, argo_lat, argo_lon)

    res_unet = evaluate(unet_argo_grid, argo_monthly, mask)
    print(report(res_unet, name=f"U-Net vs ARGO [{args.eval_split}]", baseline=res_clim))

    record({
        "model": "unet_vs_argo",
        "train_years": train_years,
        "eval_split": args.eval_split,
        "eval_years": eval_years,
        "rmse_mean_sub": res_unet.get("rmse_mean_sub", float("nan")),
        "corr_mean_sub": res_unet.get("corr_mean_sub", float("nan")),
        "rmse_thermocline": res_unet.get("rmse_thermocline", float("nan")),
        "corr_thermocline": res_unet.get("corr_thermocline", float("nan")),
    })

    save_curve(res_unet, REPORTS / "rmse_by_depth_unet_argo.png",
               baseline=res_clim, title="U-Net vs ARGO")

if __name__ == "__main__":
    main()
