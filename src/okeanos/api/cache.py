"""Prediction cache reader/writer storing float16 volumes and checkpoint fingerprinting."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np

from okeanos.grid import N_DEPTH, N_LAT, N_LON
from okeanos.log import get

log = get("api.cache")

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CACHE_DIR = REPO_ROOT / "data" / "cache"


def compute_fingerprint(checkpoint_path: Path | str | None, data_dir: Path | str | None = None) -> str:
    """Computes a SHA-256 fingerprint hash derived from checkpoint file content and grid metadata."""
    hasher = hashlib.sha256()

    # Bump when the meaning of a cached volume changes, not just its inputs.
    # The fingerprint covered the checkpoint and the grid only, so switching
    # from the 2-D surface mask to the per-level bathymetry mask left every
    # cached volume valid by its own test and silently wrong. Any future change
    # to masking, denormalisation or dtype needs a bump here.
    #   v2: land AND below-sea-floor are NaN (was: land only)
    hasher.update(b"okeanos-cache-v2")

    # Domain shape metadata
    grid_meta = f"{N_DEPTH}x{N_LAT}x{N_LON}".encode()
    hasher.update(grid_meta)

    # Checkpoint fingerprint
    if checkpoint_path:
        ckpt_p = Path(checkpoint_path)
        if ckpt_p.exists():
            try:
                # Hash the first 64KB and total file size for fast fingerprinting
                stat = ckpt_p.stat()
                hasher.update(f"{stat.st_size}_{stat.st_mtime}".encode())
                with ckpt_p.open("rb") as f:
                    chunk = f.read(65536)
                    hasher.update(chunk)
            except Exception as exc:
                log.warning("Could not read checkpoint for fingerprinting: %s", exc)
                hasher.update(str(ckpt_p.name).encode("utf-8"))
        else:
            hasher.update(f"no_ckpt:{ckpt_p.name}".encode())
    else:
        hasher.update(b"no_checkpoint")

    if data_dir:
        hasher.update(str(Path(data_dir).name).encode("utf-8"))

    return hasher.hexdigest()[:16]


class PredictionCache:
    """Disk-backed prediction cache engine storing float16 volumes with fingerprint validation."""

    def __init__(self, cache_dir: Path | str | None = None) -> None:
        self.cache_dir = Path(cache_dir or DEFAULT_CACHE_DIR)
        self.metadata_path = self.cache_dir / "metadata.json"

    def get_metadata(self) -> dict | None:
        """Loads metadata manifest if exists."""
        if not self.metadata_path.exists():
            return None
        try:
            with self.metadata_path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as exc:
            log.error("Failed to read cache metadata from %s: %s", self.metadata_path, exc)
            return None

    def is_valid(self, expected_fingerprint: str) -> bool:
        """Checks if cache exists, uses float16, and matches expected model fingerprint."""
        meta = self.get_metadata()
        if meta is None:
            return False
        if meta.get("dtype") != "float16":
            return False
        if meta.get("fingerprint") != expected_fingerprint:
            log.info(
                "Cache fingerprint mismatch (cached: %s, expected: %s). Cache invalid.",
                meta.get("fingerprint"),
                expected_fingerprint,
            )
            return False
        return True

    def get(self, date_str: str, expected_fingerprint: str | None = None) -> np.ndarray | None:
        """Retrieves cached volume for date as float32 numpy array.

        Returns None if cache is invalid, stale, or date is missing.
        """
        if expected_fingerprint and not self.is_valid(expected_fingerprint):
            return None

        file_path = self.cache_dir / f"pred_{date_str}.npy"
        if not file_path.exists():
            return None

        try:
            # Read stored float16 volume and convert back to float32
            vol_f16 = np.load(file_path)
            if vol_f16.shape != (N_DEPTH, N_LAT, N_LON):
                log.warning("Cached volume %s has unexpected shape %s", file_path.name, vol_f16.shape)
                return None
            return vol_f16.astype(np.float32)
        except Exception as exc:
            log.error("Error reading cached prediction %s: %s", file_path, exc)
            return None

    def put(self, date_str: str, volume_degc: np.ndarray, fingerprint: str) -> None:
        """Stores volume cast to float16 in cache and updates metadata manifest."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        file_path = self.cache_dir / f"pred_{date_str}.npy"

        try:
            # Cast volume to float16 (preserves NaN for land cells)
            vol_f16 = np.asarray(volume_degc, dtype=np.float16)

            # Atomic file save - np.save appends .npy if not present
            tmp_path = file_path.with_name(f"{file_path.stem}.tmp.npy")
            np.save(tmp_path, vol_f16)
            tmp_path.replace(file_path)

            # Update metadata manifest
            meta = self.get_metadata() or {
                "fingerprint": fingerprint,
                "dtype": "float16",
                "shape": [N_DEPTH, N_LAT, N_LON],
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "dates": [],
            }

            if meta.get("fingerprint") != fingerprint:
                # Reset manifest if fingerprint changed
                meta = {
                    "fingerprint": fingerprint,
                    "dtype": "float16",
                    "shape": [N_DEPTH, N_LAT, N_LON],
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "dates": [],
                }

            if date_str not in meta["dates"]:
                meta["dates"].append(date_str)
                meta["dates"].sort()

            tmp_meta = self.metadata_path.with_suffix(".json.tmp")
            with tmp_meta.open("w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)
            tmp_meta.replace(self.metadata_path)

        except Exception as exc:
            log.error("Failed to write volume for date %s to cache: %s", date_str, exc)

    def clear(self) -> None:
        """Removes all cached prediction files and metadata."""
        if not self.cache_dir.exists():
            return
        for file in self.cache_dir.glob("pred_*.npy"):
            try:
                file.unlink()
            except Exception as exc:
                log.warning("Could not delete %s: %s", file, exc)
        if self.metadata_path.exists():
            try:
                self.metadata_path.unlink()
            except Exception as exc:
                log.warning("Could not delete %s: %s", self.metadata_path, exc)
