"""Zero-copy memory-mapped access to ocean field data arrays (X, Y, t)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from okeanos.log import get

log = get("api.fields")

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "processed"


class FieldsReader:
    """Efficient memory-mapped data reader for X_<year>.npy, Y_<year>.npy, and t_<year>.npy."""

    def __init__(self, data_dir: Path | str | None = None) -> None:
        self.data_dir = Path(data_dir or DEFAULT_DATA_DIR)
        self._mmap_cache: dict[str, np.ndarray] = {}
        self._date_indices_cache: dict[tuple[int, str], int | None] = {}

    def _get_mmap(self, filename: str) -> np.ndarray | None:
        """Returns a memory-mapped array, loading and caching if not already open."""
        if filename in self._mmap_cache:
            return self._mmap_cache[filename]

        filepath = self.data_dir / filename
        if not filepath.exists():
            return None

        try:
            arr = np.load(filepath, mmap_mode="r")
            self._mmap_cache[filename] = arr
            return arr
        except Exception as exc:
            log.error("Failed to memory-map %s: %s", filepath, exc)
            return None

    def get_date_index(self, year: int, date_str: str) -> int | None:
        """Returns the index j within year's arrays for target date YYYY-MM-DD."""
        cache_key = (year, date_str)
        if cache_key in self._date_indices_cache:
            return self._date_indices_cache[cache_key]

        try:
            target_dt = np.datetime64(date_str, "D")
        except Exception:
            return None

        t_arr = self._get_mmap(f"t_{year}.npy")
        if t_arr is None:
            return None

        try:
            matches = np.nonzero(t_arr.astype("datetime64[D]") == target_dt)[0]
            if matches.size == 0:
                self._date_indices_cache[cache_key] = None
                return None
            idx = int(matches[0])
            self._date_indices_cache[cache_key] = idx
            return idx
        except Exception as exc:
            log.error("Error matching date %s in t_%d.npy: %s", date_str, year, exc)
            return None

    def get_surface(self, date_str: str) -> np.ndarray | None:
        """Loads physical surface input stack X (n_channels, n_lat, n_lon) for date."""
        try:
            year = int(date_str[:4])
        except Exception:
            return None

        j = self.get_date_index(year, date_str)
        if j is None:
            return None

        x_arr = self._get_mmap(f"X_{year}.npy")
        if x_arr is None:
            return None

        try:
            return np.asarray(x_arr[j], dtype=np.float32)
        except Exception as exc:
            log.error("Error reading surface field for date %s at index %d: %s", date_str, j, exc)
            return None

    def get_target(self, date_str: str) -> np.ndarray | None:
        """Loads target subsurface volume Y (15, n_lat, n_lon) for date."""
        try:
            year = int(date_str[:4])
        except Exception:
            return None

        j = self.get_date_index(year, date_str)
        if j is None:
            return None

        y_arr = self._get_mmap(f"Y_{year}.npy")
        if y_arr is None:
            return None

        try:
            return np.asarray(y_arr[j], dtype=np.float32)
        except Exception as exc:
            log.error("Error reading target volume for date %s at index %d: %s", date_str, j, exc)
            return None

    def clear(self) -> None:
        """Clears memory-mapped cache references."""
        self._mmap_cache.clear()
        self._date_indices_cache.clear()
