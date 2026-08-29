"""Model inference service for Okeanos API."""

from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import torch

from okeanos.dataset import NormStats, load_mask
from okeanos.grid import DEPTHS, LAT, LON, N_DEPTH, N_INPUT, N_LAT, N_LON, RESOLUTION
from okeanos.log import get
from okeanos.models.unet import UNet
from okeanos.train import load_for_inference

log = get("api.service")

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CHECKPOINT = REPO_ROOT / "checkpoints" / "best.pt"
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "processed"


class ModelService:
    """Singleton service wrapping model loading, normalization, and inference."""

    def __init__(
        self,
        checkpoint_path: Path | str | None = None,
        data_dir: Path | str | None = None,
        device: str | None = None,
    ) -> None:
        self.data_dir = Path(data_dir or DEFAULT_DATA_DIR)
        self.device = torch.device(
            device or ("cuda" if torch.cuda.is_available() else "cpu")
        )
        self.checkpoint_path = Path(checkpoint_path or DEFAULT_CHECKPOINT)
        self.model_loaded = False
        self.model_arch = "UNet"
        
        # Load land mask
        try:
            self.mask = load_mask(self.data_dir)
        except Exception:
            log.warning("Land mask not found at %s; generating default all-ocean mask", self.data_dir)
            self.mask = np.ones((N_LAT, N_LON), dtype=bool)

        # Load model & norm stats
        self._init_model()

    def _init_model(self) -> None:
        """Loads checkpoint if available; falls back to initialized model."""
        if self.checkpoint_path.exists():
            try:
                log.info("Loading model from checkpoint %s", self.checkpoint_path)
                model, norm, ckpt = load_for_inference(self.checkpoint_path, map_location=self.device)
                self.model = model.to(self.device)
                self.norm = norm
                self.model_loaded = True
                self.model_arch = ckpt.get("config", {}).get("model", {}).get("arch", "UNet")
                log.info("Successfully loaded checkpoint at epoch %s", ckpt.get("epoch"))
                return
            except Exception as exc:
                log.error("Failed to load checkpoint %s (%s); falling back to untrained model", self.checkpoint_path, exc)

        log.warning("No valid checkpoint found at %s. Initializing untrained UNet for testing.", self.checkpoint_path)
        self.model = UNet(in_channels=N_INPUT, out_channels=N_DEPTH, base_channels=48, depth=4).to(self.device)
        self.model.eval()
        self.norm = self._default_norm_stats()
        self.model_loaded = False

    def _default_norm_stats(self) -> NormStats:
        """Synthetic normalization stats when no trained checkpoint is available."""
        x_mean = np.zeros(N_INPUT, dtype=np.float32)
        x_std = np.ones(N_INPUT, dtype=np.float32)
        y_mean = np.zeros(N_DEPTH, dtype=np.float32)
        y_std = np.ones(N_DEPTH, dtype=np.float32)
        return NormStats(x_mean=x_mean, x_std=x_std, y_mean=y_mean, y_std=y_std)

    def lat_lon_to_indices(self, lat: float, lon: float) -> Tuple[int, int]:
        """Finds the nearest grid cell index (i_lat, i_lon) for a lat/lon coordinate."""
        i_lat = int(round((lat - LAT[0]) / RESOLUTION))
        i_lon = int(round((lon - LON[0]) / RESOLUTION))
        i_lat = max(0, min(N_LAT - 1, i_lat))
        i_lon = max(0, min(N_LON - 1, i_lon))
        return i_lat, i_lon

    @torch.no_grad()
    def predict(self, x_surface: np.ndarray | torch.Tensor) -> Tuple[np.ndarray, float]:
        """Runs model inference on surface inputs.

        Args:
            x_surface: (n_input, n_lat, n_lon) raw physical surface observations.

        Returns:
            Tuple of (pred_volume_in_degC, execution_time_ms)
            where pred_volume_in_degC is (15, 101, 241) float32 with NaN over land.
        """
        t0 = time.perf_counter()
        if isinstance(x_surface, np.ndarray):
            x_tensor = torch.from_numpy(x_surface).float()
        else:
            x_tensor = x_surface.float()

        if x_tensor.ndim == 3:
            x_tensor = x_tensor.unsqueeze(0)  # (1, n_input, n_lat, n_lon)

        # Normalize input
        x_norm = self.norm.normalize_x(x_tensor).to(self.device)

        # Forward pass
        self.model.eval()
        out_norm = self.model(x_norm)

        # Denormalize output
        out_degc = self.norm.denormalize_y(out_norm.cpu()).squeeze(0).numpy()  # (15, 101, 241)

        # Apply land mask: set land cells to NaN
        mask_3d = np.broadcast_to(self.mask[np.newaxis, :, :], out_degc.shape)
        out_degc = np.where(mask_3d, out_degc, np.nan)

        t_ms = (time.perf_counter() - t0) * 1000.0
        return out_degc, t_ms

    def predict_point(
        self, lat: float, lon: float, x_surface: Optional[np.ndarray] = None
    ) -> Tuple[bool, list[dict[str, float | None]]]:
        """Extracts vertical temperature profile at a specific lat/lon coordinate."""
        i_lat, i_lon = self.lat_lon_to_indices(lat, lon)
        is_ocean = bool(self.mask[i_lat, i_lon])

        if x_surface is None:
            # Mock or default zero physical input stack
            x_surface = np.zeros((N_INPUT, N_LAT, N_LON), dtype=np.float32)

        pred_volume, _ = self.predict(x_surface)
        profile_vals = pred_volume[:, i_lat, i_lon]

        profile = []
        for depth_m, val in zip(DEPTHS, profile_vals):
            temp_c = float(val) if (is_ocean and not np.isnan(val)) else None
            profile.append({"depth_m": float(depth_m), "temp_c": temp_c})

        return is_ocean, profile
