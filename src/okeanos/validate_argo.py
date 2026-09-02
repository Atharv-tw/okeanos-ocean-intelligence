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

import numpy as np
import torch
import xarray as xr

from okeanos.baselines.climatology import fit as fit_climatology, predict as predict_climatology
from okeanos.dataset import load_mask
from okeanos.evaluate import evaluate, report, save_curve
from okeanos.grid import DEPTHS, LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, N_DEPTH, N_LAT, N_LON, SPLITS
from okeanos.history import record
from okeanos.paths import REPO_ROOT, results_dir
from okeanos.train import load_for_inference

ARGO_URL = "https://sio-argo.ucsd.edu/RG_Climatology/RG_ArgoClim_Temperature_2019.nc.gz"
# Configurable via environment variable
ARGO_URL = os.environ.get("OKEANOS_ARGO_URL", ARGO_URL)

ARGO_DIR = REPO_ROOT / "data" / "raw" / "argo"
ARGO_FILE = ARGO_DIR / "RG_ArgoClim_Temperature.nc"

DATA_DIR = REPO_ROOT / "data" / "processed"
RESULTS = results_dir()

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
    
    try:
        urllib.request.urlretrieve(url, temp_file, reporthook=_download_progress)
        print("\nDownload complete. Extracting...")
        
        # Extract gz if necessary
        if url.endswith(".gz"):
            import gzip
            import shutil
            with gzip.open(temp_file, "rb") as f_in:
                with open(ARGO_FILE, "wb") as f_out:
                    shutil.copyfileobj(f_in, f_out)
            temp_file.unlink()
        else:
            temp_file.rename(ARGO_FILE)
            
        print(f"ARGO dataset ready at {ARGO_FILE}")
    except Exception as e:
        if temp_file.exists():
            temp_file.unlink()
        raise RuntimeError(f"Failed to download ARGO dataset: {e}")

    return ARGO_FILE

def load_argo(argo_path: Path, eval_years: list[int]) -> np.ndarray:
    """Load ARGO and interpolate onto the project grid."""
    print("Loading ARGO dataset...")
    ds = xr.open_dataset(argo_path)
    
    if "ARGO_TEMPERATURE_ANOMALY" in ds and "ARGO_TEMPERATURE_MEAN" in ds:
        temp = ds["ARGO_TEMPERATURE_ANOMALY"] + ds["ARGO_TEMPERATURE_MEAN"]
    elif "TEMPERATURE" in ds:
        temp = ds["TEMPERATURE"]
    else:
        temp = ds[list(ds.data_vars)[0]]

    # Pressure to Depth conversion (1 db ≈ 1 m)
    if "PRESSURE" in temp.coords:
        temp = temp.rename({"PRESSURE": "DEPTH"})
        
    # Spatial slice to grid bounds
    temp = temp.sel(
        LATITUDE=slice(LAT_MIN, LAT_MAX),
        LONGITUDE=slice(LON_MIN, LON_MAX)
    )

    print("Interpolating ARGO to target grid...")
    from okeanos.grid import LAT, LON, DEPTHS
    temp_interp = temp.interp(
        LATITUDE=LAT,
        LONGITUDE=LON,
        DEPTH=DEPTHS,
        method="linear",
        kwargs={"fill_value": "extrapolate"}
    )
    
    if "TIME" in temp_interp.coords:
        argo_monthly = temp_interp.groupby("TIME.month").mean("TIME").values
    else:
        argo_monthly = np.repeat(temp_interp.values[np.newaxis, ...], 12, axis=0)
        
    ds.close()
    return argo_monthly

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
    """Average daily predictions into monthly climatology."""
    months = times.astype("datetime64[M]").astype(int) % 12 + 1
    monthly = np.full((12, arr.shape[1], arr.shape[2], arr.shape[3]), np.nan, dtype="float32")
    for m in range(1, 13):
        sel = (months == m)
        if sel.any():
            monthly[m-1] = np.nanmean(arr[sel], axis=0)
    return monthly

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-split", default="val", choices=list(SPLITS))
    parser.add_argument("--argo-url", default=ARGO_URL, help="URL to download ARGO dataset")
    args = parser.parse_args()
    
    argo_path = ensure_argo_dataset(args.argo_url)
    
    mask_p = DATA_DIR / "mask.npy"
    mask = np.load(mask_p) if mask_p.exists() else None
    
    def _years(split: str) -> list[int]:
        a, b = SPLITS[split]
        return list(range(int(a[:4]), int(b[:4]) + 1))
        
    train_years = _years("train")
    eval_years = _years(args.eval_split)
    
    def ensure_processed_data(years: list[int]):
        from okeanos.data.build_dataset import processed_ok, build_year
        from okeanos.data.download_glorys import download_year
        for y in years:
            if not processed_ok(y):
                print(f"Data for year {y} missing. Triggering ingest pipeline...")
                if not download_year(y):
                    raise RuntimeError(f"Failed to download raw data for year {y}.")
                if not build_year(y):
                    raise RuntimeError(f"Failed to build processed arrays for year {y}.")

    ensure_processed_data(train_years)
    ensure_processed_data(eval_years)

    Xtr, Ytr, ttr = load_data(train_years)
    Xev, Yev, tev = load_data(eval_years)
    
    if Yev is None or Ytr is None:
        print("Error: Could not load required datasets even after generation.")
        return

    argo_monthly = load_argo(argo_path, eval_years)

    # 1. GLORYS vs ARGO
    print("\n--- Evaluating GLORYS vs ARGO ---")
    glorys_monthly = to_monthly(Yev, tev)
    res_glorys = evaluate(glorys_monthly, argo_monthly, mask)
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

    # 2. Climatology vs ARGO
    print("\n--- Evaluating Climatology vs ARGO ---")
    clim = fit_climatology(Ytr, ttr)
    pred_clim_daily = predict_climatology(clim, tev)
    pred_clim_monthly = to_monthly(pred_clim_daily, tev)
    
    res_clim = evaluate(pred_clim_monthly, argo_monthly, mask)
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

    # 3. U-Net vs ARGO
    print("\n--- Evaluating U-Net vs ARGO ---")
    best_pt = REPO_ROOT / "checkpoints" / "best.pt"
    
    if not best_pt.exists():
        runs = sorted(list(RESULTS.glob("*/best.pt")), key=os.path.getmtime)
        if runs:
            best_pt = runs[-1]
            
    if not best_pt.exists():
        print(f"\nNo checkpoint found. Please train the model first.")
        print(f"Looked in: {REPO_ROOT}/checkpoints/best.pt and {RESULTS}/*/best.pt")
        return

    print(f"Loading checkpoint: {best_pt}")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm, _ = load_for_inference(best_pt, map_location=device)
    model.eval()
    
    batch_size = 16
    preds = []
    
    print("Running U-Net inference on validation split...")
    with torch.no_grad():
        for i in range(0, len(Xev), batch_size):
            batch_x = torch.from_numpy(Xev[i:i+batch_size]).float()
            x_norm = norm.normalize_x(batch_x).to(device)
            out_norm = model(x_norm)
            out_degc = norm.denormalize_y(out_norm.cpu()).numpy()
            preds.append(out_degc)
            
    pred_unet_daily = np.concatenate(preds, axis=0)
    pred_unet_monthly = to_monthly(pred_unet_daily, tev)
    
    res_unet = evaluate(pred_unet_monthly, argo_monthly, mask)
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
    
    save_curve(res_unet, RESULTS / "rmse_by_depth_argo_validation.png",
               baseline=res_clim, title="U-Net vs ARGO")

if __name__ == "__main__":
    main()
