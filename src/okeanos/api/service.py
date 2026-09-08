"""Model inference service for Okeanos API."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import torch

from okeanos import paths
from okeanos.api.cache import PredictionCache, compute_fingerprint
from okeanos.api.fields import FieldsReader
from okeanos.dataset import NormStats, load_mask, split_years
from okeanos.grid import DEPTHS, LAT, LON, N_DEPTH, N_INPUT, N_LAT, N_LON, RESOLUTION
from okeanos.log import get
from okeanos.models.unet import UNet
from okeanos.train import load_for_inference

log = get("api.service")

REPO_ROOT = Path(__file__).resolve().parents[3]
# Both honour OKEANOS_CHECKPOINT / OKEANOS_DATA_DIR, read on every call so a
# container or a test can redirect them without editing source.
DEFAULT_CHECKPOINT = paths.checkpoint_path()
DEFAULT_DATA_DIR = paths.data_dir()
DEFAULT_CACHE_DIR = REPO_ROOT / "data" / "cache"


class ModelService:
    """Singleton service wrapping model loading, normalization, disk indexing, and volume caching."""

    def __init__(
        self,
        checkpoint_path: Path | str | None = None,
        data_dir: Path | str | None = None,
        device: str | None = None,
    ) -> None:
        self.data_dir = Path(data_dir or paths.data_dir())
        self.device = torch.device(
            device or ("cuda" if torch.cuda.is_available() else "cpu")
        )
        self.checkpoint_path = Path(checkpoint_path or paths.checkpoint_path())
        self.model_loaded = False
        self.model_arch = "UNet"
        self.checkpoint_id: str | None = None
        self.training_years: list[int] = []
        self.in_channels: int = N_INPUT
        self._volume_cache: dict[str, tuple[np.ndarray, float]] = {}

        # Initialize memory-mapped fields reader and prediction cache
        self.fields_reader = FieldsReader(data_dir=self.data_dir)
        cache_dir = self.data_dir.parent / "cache" if self.data_dir.name.startswith("processed") else DEFAULT_CACHE_DIR
        self.prediction_cache = PredictionCache(cache_dir=cache_dir)
        self.fingerprint = compute_fingerprint(self.checkpoint_path, self.data_dir)

        # The surface ocean mask, and the per-level mask that also excludes cells
        # below the sea floor. `mask` alone is 2-D: broadcasting it over all 15
        # depths returns temperatures for the 2,916 cells at 1000 m where GLORYS
        # has no water (DECISIONS.md 6.12). `valid.npy` is that correction. It is
        # static - the np.isfinite(Y) pattern is identical across days and years -
        # so it is one 357 KB file rather than one per year.
        #
        # A missing mask used to degrade to an all-ocean array, which reports
        # is_ocean for the Deccan plateau and fires exactly when data_dir is
        # misconfigured. Let it raise.
        self.mask = load_mask(self.data_dir)
        valid_path = self.data_dir / "valid.npy"
        if valid_path.exists():
            self.valid = np.load(valid_path)
        else:
            log.warning(
                "%s not found; falling back to the surface mask, so levels below the "
                "sea floor will return numbers. Build it with scripts/build_cache.py.",
                valid_path,
            )
            self.valid = np.broadcast_to(self.mask[np.newaxis, :, :], (N_DEPTH, N_LAT, N_LON))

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

        # No usable checkpoint. An untrained network paired with identity
        # normalisation returns raw activations labelled as degrees Celsius -
        # plausible small numbers, no error anywhere - and /health would still
        # report healthy. Refuse to start unless someone asked for it explicitly.
        if os.environ.get("OKEANOS_ALLOW_UNTRAINED") != "1":
            raise RuntimeError(
                f"No usable checkpoint at {self.checkpoint_path}. Refusing to serve an "
                "untrained model, which returns fabricated temperatures with no error. "
                "Point OKEANOS_CHECKPOINT at a real checkpoint, or set "
                "OKEANOS_ALLOW_UNTRAINED=1 if you genuinely want an untrained network."
            )

        # Infer input channels from disk array (e.g. 5 for Stage A, 7 for Stage B)
        self.in_channels = self._detect_in_channels()
        log.warning(
            "OKEANOS_ALLOW_UNTRAINED=1: serving an UNTRAINED UNet with %d channels from %s. "
            "Every number it returns is meaningless.",
            self._detect_in_channels(), self.checkpoint_path
        )
        self.model = UNet(in_channels=self.in_channels, out_channels=N_DEPTH, base_channels=48, depth=4).to(self.device)
        self.model.eval()
        self.norm = self._default_norm_stats(self.in_channels)
        self.model_loaded = False
        self.checkpoint_id = None
        self.training_years = []      # nothing was trained, so claim nothing

    def _default_norm_stats(self, in_channels: int) -> NormStats:
        """Default normalization stats for fallback inference."""
        x_mean = np.zeros(in_channels, dtype=np.float32)
        x_std = np.ones(in_channels, dtype=np.float32)
        y_mean = np.zeros(N_DEPTH, dtype=np.float32)
        y_std = np.ones(N_DEPTH, dtype=np.float32)
        return NormStats(x_mean=x_mean, x_std=x_std, y_mean=y_mean, y_std=y_std)

    def get_surface_for_date(self, date_str: str) -> np.ndarray | None:
        """Loads the real physical surface input stack X for a given YYYY-MM-DD date from disk using FieldsReader."""
        arr = self.fields_reader.get_surface(date_str)
        if arr is None and not self.model_loaded:
            # Generate synthetic fallback data for local UI development
            seed = sum(ord(c) for c in date_str)
            np.random.seed(seed)
            # Create smooth pseudo-realistic dummy fields
            base = np.linspace(-1, 1, N_LAT)[:, None] + np.linspace(-1, 1, N_LON)[None, :]
            dummy = np.zeros((self.in_channels, N_LAT, N_LON), dtype=np.float32)
            for c in range(self.in_channels):
                dummy[c] = base + np.random.randn(N_LAT, N_LON) * 0.1
            # Mask out the land
            dummy = np.where(self.mask, dummy, np.nan)
            return dummy
        return arr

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
            x_tensor = torch.from_numpy(np.array(x_surface, copy=True)).float()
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

        # Land AND below the sea floor -> NaN. See self.valid above.
        out_degc = np.where(self.valid, out_degc, np.nan)

        t_ms = (time.perf_counter() - t0) * 1000.0
        return out_degc, t_ms

    def predict_date(self, date_str: str) -> tuple[np.ndarray, float]:
        """Predicts 3D volume for a date on disk using prediction cache and RAM LRU cache."""
        if date_str in self._volume_cache:
            return self._volume_cache[date_str]

        # Check prediction cache on disk (float16 with fingerprint check)
        t0 = time.perf_counter()
        cached_vol = self.prediction_cache.get(date_str, expected_fingerprint=self.fingerprint)
        if cached_vol is not None:
            t_ms = (time.perf_counter() - t0) * 1000.0
            if len(self._volume_cache) > 20:
                self._volume_cache.clear()
            self._volume_cache[date_str] = (cached_vol, t_ms)
            return cached_vol, t_ms

        x_surface = self.get_surface_for_date(date_str)
        if x_surface is None:
            raise FileNotFoundError(f"Date {date_str!r} not found on disk in {self.data_dir}")

        vol, t_ms = self.predict(x_surface)
        self.prediction_cache.put(date_str, vol, fingerprint=self.fingerprint)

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

