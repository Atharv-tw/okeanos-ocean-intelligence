"""Builds offline precomputed float16 prediction cache using existing ML inference logic."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader
from tqdm import tqdm

from okeanos.api.cache import PredictionCache, compute_fingerprint
from okeanos.dataset import NormStats, OceanDataset, load_mask, split_years
from okeanos.grid import N_DEPTH, N_INPUT, N_LAT, N_LON, SPLITS
from okeanos.log import get
from okeanos.models.unet import UNet
from okeanos.train import load_for_inference

log = get("scripts.build_cache")

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CHECKPOINT = REPO_ROOT / "checkpoints" / "best.pt"
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "processed"
DEFAULT_CACHE_DIR = REPO_ROOT / "data" / "cache"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Precompute 3D ocean temperature volume predictions into float16 cache."
    )
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT, help="Path to model checkpoint")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="Path to processed data directory")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR, help="Path to prediction cache directory")
    parser.add_argument("--split", choices=["train", "val", "test", "all"], default="val", help="Data split to precompute")
    parser.add_argument("--years", type=int, nargs="+", help="Specific years to precompute (overrides --split)")
    parser.add_argument("--device", type=str, default="cuda" if torch.cuda.is_available() else "cpu", help="PyTorch device")
    parser.add_argument("--batch-size", type=int, default=4, help="Inference batch size")
    parser.add_argument("--force", action="store_true", help="Rebuild cache even if fingerprint is valid")
    return parser.parse_args()


def get_target_years(args: argparse.Namespace) -> list[int]:
    """Determines target years from arguments or split definitions."""
    if args.years:
        return sorted(args.years)

    if args.split == "all":
        years = set()
        for s in SPLITS:
            years.update(split_years(s))
        return sorted(years)

    return sorted(split_years(args.split))


def main() -> int:
    args = parse_args()
    device = torch.device(args.device)

    log.info("Starting prediction cache build (Device: %s)", device)
    log.info("Data directory: %s | Cache directory: %s", args.data_dir, args.cache_dir)

    if not args.data_dir.exists():
        log.error("Data directory %s does not exist", args.data_dir)
        return 1

    # Load land mask
    try:
        mask = load_mask(args.data_dir)
    except Exception:
        log.warning("Land mask not found at %s; using default all-ocean mask", args.data_dir)
        mask = np.ones((N_LAT, N_LON), dtype=bool)

    # Compute expected fingerprint
    fingerprint = compute_fingerprint(args.checkpoint, args.data_dir)
    cache = PredictionCache(args.cache_dir)

    if not args.force and cache.is_valid(fingerprint):
        log.info("Existing cache at %s is valid for fingerprint %s", args.cache_dir, fingerprint)

    # Load model and normalization stats
    in_channels = N_INPUT
    if args.checkpoint.exists():
        log.info("Loading model checkpoint from %s", args.checkpoint)
        model, norm, ckpt = load_for_inference(args.checkpoint, map_location=device)
        in_channels = int(ckpt.get("in_channels", N_INPUT))
    else:
        # Detect channels from data files if checkpoint missing
        for x_file in sorted(args.data_dir.glob("X_*.npy")):
            try:
                arr = np.load(x_file, mmap_mode="r")
                if arr.ndim == 4 and arr.shape[2:] == (N_LAT, N_LON):
                    in_channels = int(arr.shape[1])
                    break
            except Exception:
                continue
        log.warning("Checkpoint %s not found. Using untrained UNet (%d in_channels)", args.checkpoint, in_channels)
        model = UNet(in_channels=in_channels, out_channels=N_DEPTH, base_channels=48, depth=4)
        model.eval()
        norm = NormStats(
            x_mean=np.zeros(in_channels, dtype=np.float32),
            x_std=np.ones(in_channels, dtype=np.float32),
            y_mean=np.zeros(N_DEPTH, dtype=np.float32),
            y_std=np.ones(N_DEPTH, dtype=np.float32),
        )

    model = model.to(device)
    model.eval()

    # Determine target splits to process
    splits_to_process = ["train", "val", "test"] if args.split == "all" else [args.split]
    target_years = set(args.years) if args.years else None

    saved_count = 0
    with torch.no_grad():
        for split_name in splits_to_process:
            try:
                dataset = OceanDataset(data_dir=args.data_dir, split=split_name, mask=mask)
            except FileNotFoundError as exc:
                log.warning("Skipping split %s: %s", split_name, exc)
                continue

            loader = DataLoader(dataset, batch_size=args.batch_size, shuffle=False)
            for batch in tqdm(loader, desc=f"Building Prediction Cache ({split_name})"):
                dates = batch["date"].numpy().astype("datetime64[D]")

                # Filter by requested target_years if specified
                if target_years:
                    valid_mask = [int(str(d)[:4]) in target_years for d in dates]
                    if not any(valid_mask):
                        continue

                x_raw = batch["x"]  # shape (B, C, H, W)
                x_norm = norm.prepare_x(x_raw, mask[None, :, :]).to(device)

                out_norm = model(x_norm)
                out_degc_batch = norm.denormalize_y(out_norm.cpu()).numpy()

                # Process each sample in batch
                for i, date_dt in enumerate(dates):
                    date_str = str(date_dt)
                    out_degc = out_degc_batch[i]

                    # Apply land mask: set land cells to NaN
                    mask_3d = np.broadcast_to(mask[np.newaxis, :, :], out_degc.shape)
                    out_degc = np.where(mask_3d, out_degc, np.nan)

                    # Store in float16 cache
                    cache.put(date_str=date_str, volume_degc=out_degc, fingerprint=fingerprint)
                    saved_count += 1

    log.info("Successfully built prediction cache: %d volumes saved in %s", saved_count, args.cache_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
