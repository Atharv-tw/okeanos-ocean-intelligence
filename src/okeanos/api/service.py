"""Model inference service for Okeanos API."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import torch

from okeanos.dataset import NormStats, load_mask, split_years
from okeanos.grid import DEPTHS, LAT, LON, N_DEPTH, N_INPUT, N_LAT, N_LON, RESOLUTION
from okeanos.log import get
from okeanos.models.unet import UNet
from okeanos.train import load_for_inference, resolve_stage

log = get("api.service")

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CHECKPOINT = Path(
    os.environ.get("OKEANOS_CHECKPOINT", REPO_ROOT / "checkpoints_frozen" / "seed42" / "best.pt")
)
DEFAULT_DATA_DIR = Path(os.environ.get("OKEANOS_DATA_DIR", REPO_ROOT / "data" / "processed_b"))


class ModelService:
    """Singleton service wrapping model loading, normalization, disk indexing, and volume caching."""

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
        self.stage: str | None = None
        self.checkpoint_id: str | None = None
        self.training_years: list[int] = []
        self.in_channels: int = N_INPUT
        self._volume_cache: dict[str, tuple[np.ndarray, float]] = {}

        # Load land mask
        try:
            self.mask = load_mask(self.data_dir)
        except Exception:
            log.warning("Land mask not found at %s; using default all-ocean mask", self.data_dir)
            self.mask = np.ones((N_LAT, N_LON), dtype=bool)

        # Load model & norm stats
        self._init_model()

    def _detect_in_channels(self) -> int:
        """Infer channel count from disk datasets if available."""
        if self.data_dir.exists():
            for x_file in sorted(self.data_dir.glob("X_*.npy")):
                try:
                    arr = np.load(x_file, mmap_mode="r")
                    if arr.ndim == 4 and arr.shape[2:] == (N_LAT, N_LON):
                        ch = int(arr.shape[1])
                        log.info("Detected %d input channels from %s", ch, x_file.name)
                        return ch
                except Exception:
                    continue
        return N_INPUT

    def _init_model(self) -> None:
        """Loads checkpoint if available; falls back to dynamically sized initialized UNet."""
        if self.checkpoint_path.exists():
            try:
                log.info("Loading model from checkpoint %s", self.checkpoint_path)
                model, norm, ckpt = load_for_inference(self.checkpoint_path, map_location=self.device)
                self.model = model.to(self.device)
                self.norm = norm
                self.model_loaded = True
                self.in_channels = int(ckpt.get("in_channels", N_INPUT))
                self.model_arch = ckpt.get("config", {}).get("model", {}).get("arch", "UNet")
                config = ckpt.get("config", {})
                self.stage = resolve_stage(
                    config,
                    self.in_channels,
                    int(config.get("data", {}).get("history", 0)),
                )
                self.checkpoint_id = self.checkpoint_path.name
                # SPLITS["train"] is a pair of ISO date strings, not years, so
                # list() of it gave ["2010-01-01", "2019-12-31"] against a
                # schema declaring list[int]. Prefer what the checkpoint says it
                # was actually trained on - a resumed or partial run may not
                # cover the whole split - and fall back to the split's calendar
                # years when the checkpoint predates that field.
                self.training_years = [
                    int(y) for y in (ckpt.get("train_years") or split_years("train"))
                ]
                log.info("Loaded checkpoint at epoch %s (%d in_channels)", ckpt.get("epoch"), self.in_channels)
                return
            except Exception as exc:
                log.error("Failed to load checkpoint %s (%s); falling back to untrained model", self.checkpoint_path, exc)

        # Infer input channels from disk array (e.g. 5 for Stage A, 7 for Stage B)
        self.in_channels = self._detect_in_channels()
        log.warning(
            "No valid checkpoint found at %s. Initializing untrained UNet with %d channels.",
            self.checkpoint_path, self.in_channels
        )
        self.model = UNet(in_channels=self.in_channels, out_channels=N_DEPTH, base_channels=48, depth=4).to(self.device)
        self.model.eval()
        self.norm = self._default_norm_stats(self.in_channels)
        self.model_loaded = False
        self.stage = None
        self.checkpoint_id = None
        self.training_years = []      # nothing was trained, so claim nothing

    def _default_norm_stats(self, in_channels: int) -> NormStats:
        """Default normalization stats for fallback inference."""
        x_mean = np.zeros(in_channels, dtype=np.float32)
        x_std = np.ones(in_channels, dtype=np.float32)
        y_mean = np.zeros(N_DEPTH, dtype=np.float32)
        y_std = np.ones(N_DEPTH, dtype=np.float32)
        return NormStats(x_mean=x_mean, x_std=x_std, y_mean=y_mean, y_std=y_std)

    def _date_paths(self, date_str: str) -> tuple[Path, Path, int] | None:
        """Resolves a day to its X/Y archive paths and within-year index."""
        try:
            dt = np.datetime64(date_str, "D")
            year = int(str(dt)[:4])
        except Exception:
            return None

        t_path = self.data_dir / f"t_{year}.npy"
        x_path = self.data_dir / f"X_{year}.npy"
        y_path = self.data_dir / f"Y_{year}.npy"
        if not (t_path.exists() and x_path.exists()):
            return None

        try:
            t_arr = np.load(t_path).astype("datetime64[D]")
            matches = np.nonzero(t_arr == dt)[0]
            if matches.size == 0:
                return None
            j = int(matches[0])
            return x_path, y_path, j
        except Exception as exc:
            log.error("Error reading date %s from %s: %s", date_str, x_path, exc)
            return None

    def get_surface_for_date(self, date_str: str) -> np.ndarray | None:
        """Loads the real physical surface input stack X for a given YYYY-MM-DD date from disk."""
        resolved = self._date_paths(date_str)
        if resolved is None:
            return None
        x_path, _, index = resolved
        try:
            return np.asarray(np.load(x_path, mmap_mode="r")[index], dtype=np.float32)
        except Exception as exc:
            log.error("Error reading surface inputs for %s: %s", date_str, exc)
            return None

    def valid_for_date(self, date_str: str) -> np.ndarray:
        """Returns the per-depth ocean/bathymetry mask stored in the target archive."""
        resolved = self._date_paths(date_str)
        if resolved is None:
            raise FileNotFoundError(f"Date {date_str!r} not found on disk in {self.data_dir}")
        _, y_path, index = resolved
        if not y_path.exists():
            raise FileNotFoundError(f"Target archive {y_path} is required for depth validity masking")
        target = np.load(y_path, mmap_mode="r")[index]
        return self.mask[None, :, :] & np.isfinite(target)

    def lat_lon_to_indices(self, lat: float, lon: float) -> tuple[int, int]:
        """Finds nearest grid cell index (i_lat, i_lon) for a coordinate."""
        i_lat = int(round((lat - LAT[0]) / RESOLUTION))
        i_lon = int(round((lon - LON[0]) / RESOLUTION))
        i_lat = max(0, min(N_LAT - 1, i_lat))
        i_lon = max(0, min(N_LON - 1, i_lon))
        return i_lat, i_lon

    @torch.no_grad()
    def predict(self, x_surface: np.ndarray | torch.Tensor) -> tuple[np.ndarray, float]:
        """Runs model inference on surface inputs.

        Args:
            x_surface: (n_input, n_lat, n_lon) raw physical surface observations.

        Returns:
            Tuple of (pred_volume_degC, execution_time_ms).
        """
        t0 = time.perf_counter()
        if isinstance(x_surface, np.ndarray):
            x_tensor = torch.from_numpy(x_surface).float()
        else:
            x_tensor = x_surface.float()

        if x_tensor.ndim == 3:
            x_tensor = x_tensor.unsqueeze(0)

        # Validate channel count
        if x_tensor.shape[1] != self.in_channels:
            raise ValueError(f"Input channel count mismatch: expected {self.in_channels}, got {x_tensor.shape[1]}")

        # Normalise, then fill land with the training mean - in that order.
        # This path previously called normalize_x alone and never filled, so
        # NaN over land propagated through every convolution that touched a
        # coast and the service returned NaN for any realistic field. See
        # NormStats.prepare_x.
        x_norm = self.norm.prepare_x(x_tensor, self.mask[None, :, :]).to(self.device)

        # Forward pass
        self.model.eval()
        out_norm = self.model(x_norm)

        # Denormalize output
        out_degc = self.norm.denormalize_y(out_norm.cpu()).squeeze(0).numpy()

        # Apply land mask: set land cells to NaN
        mask_3d = np.broadcast_to(self.mask[np.newaxis, :, :], out_degc.shape)
        out_degc = np.where(mask_3d, out_degc, np.nan)

        t_ms = (time.perf_counter() - t0) * 1000.0
        return out_degc, t_ms

    def predict_date(self, date_str: str) -> tuple[np.ndarray, float]:
        """Predicts 3D volume for a date on disk using LRU cache."""
        if date_str in self._volume_cache:
            return self._volume_cache[date_str]

        x_surface = self.get_surface_for_date(date_str)
        if x_surface is None:
            raise FileNotFoundError(f"Date {date_str!r} not found on disk in {self.data_dir}")

        vol, t_ms = self.predict(x_surface)
        vol = np.where(self.valid_for_date(date_str), vol, np.nan)
        if len(self._volume_cache) > 20:
            self._volume_cache.clear()
        self._volume_cache[date_str] = (vol, t_ms)
        return vol, t_ms

    def predict_profile(
        self, date_str: str, lat: float, lon: float
    ) -> tuple[bool, list[dict[str, float | None]]]:
        """Extracts vertical profile for a date and lat/lon coordinate."""
        i_lat, i_lon = self.lat_lon_to_indices(lat, lon)
        is_ocean = bool(self.mask[i_lat, i_lon])

        vol, _ = self.predict_date(date_str)
        profile_vals = vol[:, i_lat, i_lon]

        profile = []
        for depth_m, val in zip(DEPTHS, profile_vals, strict=False):
            temp_c = float(val) if (is_ocean and not np.isnan(val)) else None
            profile.append({"depth_m": float(depth_m), "temp_c": temp_c})

        return is_ocean, profile

