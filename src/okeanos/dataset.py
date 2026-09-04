"""Torch Dataset over the cached arrays produced by okeanos.data.build_dataset.

Three constraints shape everything in this module.

**Time-based splits.** Days are assigned to train/val/test purely by date, using
``grid.SPLITS``. Adjacent days in this ocean are near-identical, so a random
split leaks the answer across the boundary and inflates every score. The
splitting happens once, here, by filtering the ``t_<year>.npy`` date arrays -
which makes it structurally impossible for a test day to reach the training set.

**Memory.** Thirteen years of targets are ~155 GB; the machine that builds them
has 7.3 GB of RAM. Every array is opened with ``mmap_mode="r"`` and only the
days in the current batch are ever materialised.

**Land.** ``mask.npy`` marks ocean at the surface, but the sea floor rises above
1000 m over most of the shelf, so deeper levels are land in more places than the
surface is. Each sample therefore carries its own ``valid`` volume - the surface
mask AND-ed with "the target is finite at this level" - and that is what the
loss and the metrics are restricted to.

Normalisation statistics are computed from the *training* split only and travel
with the checkpoint, so inference applies exactly the transform training saw.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset

from okeanos.grid import N_DEPTH, N_LAT, N_LON, SPLITS
from okeanos.log import get

log = get("dataset")

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "processed"

# Days materialised at once when scanning for normalisation statistics. One
# block of Y is block x 15 x 101 x 241 float32, ~29 MB at 20.
STATS_BLOCK = 20


# --------------------------------------------------------------------------
# normalisation
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class NormStats:
    """Per-channel input and per-level target statistics.

    Computed over ocean cells of the training split only. Anything else leaks
    validation or test information into the model's input scaling.
    """

    x_mean: np.ndarray          # (n_input,)
    x_std: np.ndarray           # (n_input,)
    y_mean: np.ndarray          # (n_depth,)
    y_std: np.ndarray           # (n_depth,)
    split: str = "train"
    n_days: int = 0

    def save(self, path: Path) -> None:
        """Write to `path` exactly as named.

        np.savez appends '.npz' to a plain string path, which has already cost
        this repo two bugs, so the write goes through an open handle.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")
        with tmp.open("wb") as fh:
            np.savez(
                fh,
                x_mean=self.x_mean, x_std=self.x_std,
                y_mean=self.y_mean, y_std=self.y_std,
                split=np.asarray(self.split), n_days=np.asarray(self.n_days),
            )
        tmp.replace(path)

    @classmethod
    def load(cls, path: Path) -> NormStats:
        with np.load(Path(path), allow_pickle=False) as z:
            return cls(
                x_mean=z["x_mean"], x_std=z["x_std"],
                y_mean=z["y_mean"], y_std=z["y_std"],
                split=str(z["split"]) if "split" in z else "train",
                n_days=int(z["n_days"]) if "n_days" in z else 0,
            )

    def to_dict(self) -> dict:
        return {
            "x_mean": self.x_mean, "x_std": self.x_std,
            "y_mean": self.y_mean, "y_std": self.y_std,
            "split": self.split, "n_days": self.n_days,
        }

    @classmethod
    def from_dict(cls, d: dict) -> NormStats:
        return cls(
            x_mean=np.asarray(d["x_mean"], dtype="float32"),
            x_std=np.asarray(d["x_std"], dtype="float32"),
            y_mean=np.asarray(d["y_mean"], dtype="float32"),
            y_std=np.asarray(d["y_std"], dtype="float32"),
            split=d.get("split", "train"),
            n_days=int(d.get("n_days", 0)),
        )

    def normalize_x(self, x):
        return (x - self._as(self.x_mean, x)) / self._as(self.x_std, x)

    def prepare_x(self, x, mask=None):
        """Normalise inputs, then fill land with the training mean.

        **The order is the whole point.** Filling before normalising puts a raw
        0 degC and 0 PSU into land cells, which normalise to a large negative
        outlier - roughly -28/sigma for SST - sitting next to real ocean. The
        network was trained on land as *zero after normalisation*, which is the
        channel mean: the least misleading thing to feed it where there is no
        water.

        Three inference paths had three different answers here and none matched
        training. The API never filled at all, so NaN propagated through every
        convolution that touched a coast and the service returned NaN for any
        realistic field. The ARGO validation filled raw, so the model saw an
        outlier where it had been trained to see the mean. Both produced
        plausible-looking code and wrong numbers, which is why this now lives in
        one place that everything calls.

        Accepts and returns numpy or torch, matching what it was given.
        """
        import torch as _t
        was_tensor = isinstance(x, _t.Tensor)
        arr = x.detach().cpu().numpy() if was_tensor else np.asarray(x)

        arr = self.normalize_x(arr)
        ok = np.isfinite(arr)
        if mask is not None:
            ok = ok & np.asarray(mask, dtype=bool)
        out = np.where(ok, arr, 0.0).astype("float32")
        return _t.from_numpy(out) if was_tensor else out

    def normalize_y(self, y):
        return (y - self._as(self.y_mean, y)) / self._as(self.y_std, y)

    def denormalize_y(self, y):
        """Back to degrees Celsius. Every reported metric goes through here."""
        return y * self._as(self.y_std, y) + self._as(self.y_mean, y)

    @staticmethod
    def _as(stat: np.ndarray, like):
        """Reshape a per-channel stat to broadcast over (..., C, lat, lon).

        Tiles when the input carries more channels than there are statistics,
        which is what history stacking produces: the same variables repeated
        for each prior day, so each copy takes the same mean and standard
        deviation. A non-multiple is a real mismatch and raises.
        """
        arr = np.asarray(stat, dtype="float32")
        n = like.shape[-3] if getattr(like, "ndim", 0) >= 3 else arr.size
        if n != arr.size:
            if n % arr.size:
                raise ValueError(
                    f"{n} channels is not a multiple of {arr.size} statistics"
                )
            arr = np.tile(arr, n // arr.size)
        arr = arr.reshape(-1, 1, 1)
        if isinstance(like, torch.Tensor):
            return torch.as_tensor(arr, dtype=like.dtype, device=like.device)
        return arr


# --------------------------------------------------------------------------
# paths and split resolution
# --------------------------------------------------------------------------
def split_years(split: str) -> list[int]:
    """Calendar years touched by a split."""
    if split not in SPLITS:
        raise KeyError(f"unknown split {split!r}; expected one of {list(SPLITS)}")
    a, b = SPLITS[split]
    return list(range(int(a[:4]), int(b[:4]) + 1))


def split_bounds(split: str) -> tuple[np.datetime64, np.datetime64]:
    a, b = SPLITS[split]
    return np.datetime64(a, "D"), np.datetime64(b, "D")


def available_years(data_dir: Path, split: str) -> list[int]:
    """Years of `split` that are actually built on disk."""
    data_dir = Path(data_dir)
    return [
        y for y in split_years(split)
        if (data_dir / f"X_{y}.npy").exists()
        and (data_dir / f"Y_{y}.npy").exists()
        and (data_dir / f"t_{y}.npy").exists()
    ]


def load_mask(data_dir: Path = DATA_DIR) -> np.ndarray:
    """The (101, 241) ocean mask. True = ocean."""
    path = Path(data_dir) / "mask.npy"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found - build at least one year first:\n"
            "  python -m okeanos.data.build_dataset --years 2010 2010"
        )
    mask = np.load(path)
    if mask.shape != (N_LAT, N_LON):
        raise ValueError(f"mask has shape {mask.shape}, expected {(N_LAT, N_LON)}")
    return mask.astype(bool)


# --------------------------------------------------------------------------
# dataset
# --------------------------------------------------------------------------
class OceanDataset(Dataset):
    """One day of surface inputs -> one day of the temperature volume.

    Each item is a dict of tensors:

        x      (n_input, 101, 241)  float32, normalised, land zeroed
        y      (15, 101, 241)       float32, normalised, invalid cells zeroed
        valid  (15, 101, 241)       bool, True where the loss should be counted
        date   ()                   int64, days since the epoch

    `y` is only meaningful where `valid`; both loss and metrics must restrict
    themselves to it.
    """

    def __init__(
        self,
        data_dir: Path = DATA_DIR,
        split: str = "train",
        norm: NormStats | None = None,
        mask: np.ndarray | None = None,
        stride: int = 1,
        max_days: int | None = None,
        history: int = 0,
        climatology: np.ndarray | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.split = split
        self.norm = norm
        # When set, the target becomes departure-from-climatology. It must have
        # been fitted on the *training* years whatever split this is, or the
        # evaluation target carries information from the evaluation period.
        self.climatology = climatology
        self.mask = load_mask(self.data_dir) if mask is None else mask.astype(bool)

        from okeanos.data.build_dataset import check_build_stamp

        stale = check_build_stamp(self.data_dir)
        if stale:
            log.warning("STALE PROCESSED DATA: %s", stale)

        years = available_years(self.data_dir, split)
        if not years:
            raise FileNotFoundError(
                f"no built years for split {split!r} in {self.data_dir}. "
                f"Expected some of {split_years(split)}; run okeanos.data.ingest."
            )

        lo, hi = split_bounds(split)
        self.years: list[int] = []
        index: list[tuple[int, int]] = []
        dates: list[np.datetime64] = []
        for year in years:
            t = np.load(self.data_dir / f"t_{year}.npy").astype("datetime64[D]")
            keep = np.nonzero((t >= lo) & (t <= hi))[0]
            if keep.size == 0:
                continue
            yi = len(self.years)
            self.years.append(year)
            index.extend((yi, int(j)) for j in keep)
            dates.extend(t[keep].tolist())

        if not index:
            raise ValueError(f"no days fall inside the {split!r} window {lo}..{hi}")

        order = np.argsort(np.asarray(dates, dtype="datetime64[D]"), kind="stable")
        index = [index[i] for i in order]
        dates_sorted = np.asarray(dates, dtype="datetime64[D]")[order]

        if stride > 1:
            index = index[::stride]
            dates_sorted = dates_sorted[::stride]
        if max_days is not None and len(index) > max_days:
            # Thin evenly rather than truncating, so a subsample still spans the
            # whole seasonal cycle instead of one season.
            pick = np.linspace(0, len(index) - 1, max_days).round().astype(int)
            index = [index[i] for i in pick]
            dates_sorted = dates_sorted[pick]

        # History stacking. `history` days *before* each sample are prepended
        # as extra channels, which tests whether the single-day formulation is
        # the limitation: thermocline depth integrates weeks of wind forcing,
        # and one map cannot know that. It costs a dataset change and no new
        # architecture, so it answers the question before a recurrent model is
        # justified.
        #
        # Days without a full history inside their own year are dropped rather
        # than padded or borrowed across the year boundary - `history` days per
        # year out of 365, and a fabricated history would be worse than a
        # slightly shorter split.
        self.history = int(history)
        if self.history:
            keep = [(k, (yi, j)) for k, (yi, j) in enumerate(index)
                    if j >= self.history]
            if not keep:
                raise ValueError(
                    f"history={self.history} leaves no usable days")
            index = [ij for _, ij in keep]
            dates_sorted = dates_sorted[[k for k, _ in keep]]

        self.index = index
        self.dates = dates_sorted
        self._arrays: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        self._pid = os.getpid()

        x0, _ = self._open(0)
        # What the files hold, and what the model receives. With history
        # stacking these differ, and conflating them breaks the shape check
        # (which reads files) and the statistics (which stream raw blocks).
        self.n_raw_input = int(x0.shape[1])
        self.n_input = self.n_raw_input * (self.history + 1)
        self._check_shapes()

        log.info(
            "%s split: %d days across %s, %d input channels",
            split, len(self.index),
            ", ".join(str(y) for y in self.years), self.n_input,
        )
        if self.history:
            log.info("  history: %d prior day(s) stacked -> %d channels",
                     self.history, self.n_input)

    # -- memmap handling ---------------------------------------------------
    # np.memmap objects do not survive pickling to a DataLoader worker on
    # Windows (spawn), so they are opened lazily per process and dropped from
    # the pickled state.
    def _open(self, yi: int) -> tuple[np.ndarray, np.ndarray]:
        if os.getpid() != self._pid:
            self._arrays.clear()
            self._pid = os.getpid()
        if yi not in self._arrays:
            year = self.years[yi]
            self._arrays[yi] = (
                np.load(self.data_dir / f"X_{year}.npy", mmap_mode="r"),
                np.load(self.data_dir / f"Y_{year}.npy", mmap_mode="r"),
            )
        return self._arrays[yi]

    def __getstate__(self) -> dict:
        state = self.__dict__.copy()
        state["_arrays"] = {}
        return state

    def _check_shapes(self) -> None:
        for yi in range(len(self.years)):
            X, Y = self._open(yi)
            if X.shape[1:] != (self.n_raw_input, N_LAT, N_LON):
                raise ValueError(
                    f"X_{self.years[yi]}.npy has shape {X.shape}, expected "
                    f"(days, {self.n_raw_input}, {N_LAT}, {N_LON})"
                )
            if Y.shape[1:] != (N_DEPTH, N_LAT, N_LON):
                raise ValueError(
                    f"Y_{self.years[yi]}.npy has shape {Y.shape}, expected "
                    f"(days, {N_DEPTH}, {N_LAT}, {N_LON})"
                )

    # -- Dataset protocol --------------------------------------------------
    def __len__(self) -> int:
        return len(self.index)

    def __getitem__(self, i: int) -> dict[str, torch.Tensor]:
        yi, j = self.index[i]
        X, Y = self._open(yi)
        if self.history:
            # Most recent day first, so channels 0..C-1 are always "today" and
            # a model trained without history sees the same leading channels.
            x = np.concatenate(
                [np.asarray(X[j - k], dtype="float32")
                 for k in range(self.history + 1)], axis=0)
        else:
            x = np.asarray(X[j], dtype="float32")
        y = np.asarray(Y[j], dtype="float32")

        # Deeper levels are land wherever the sea floor is shallower than the
        # level, so validity is per level, not the 2D surface mask alone.
        # Computed on the absolute field, before any climatology is removed:
        # the climatology is finite over cells the target is not, so deriving
        # validity from the anomaly would silently change which cells count.
        valid = self.mask[None, :, :] & np.isfinite(y)

        if self.climatology is not None:
            from okeanos.anomaly import doy_index
            y = y - self.climatology[doy_index(self.dates[i])]

        if self.norm is not None:
            x = self.norm.prepare_x(x, self.mask[None, :, :])
            y = self.norm.normalize_y(y)
        else:
            x = np.where(self.mask[None, :, :] & np.isfinite(x), x, 0.0)
            x = x.astype("float32")
        y = np.where(valid, y, 0.0).astype("float32")

        return {
            "x": torch.from_numpy(x),
            "y": torch.from_numpy(y),
            "valid": torch.from_numpy(valid),
            "date": torch.tensor(self.dates[i].astype("datetime64[D]").astype("int64")),
        }

    # -- bulk access for statistics ---------------------------------------
    def iter_blocks(self, block: int = STATS_BLOCK) -> Iterator[tuple[np.ndarray, np.ndarray]]:
        """Yield (X_block, Y_block) raw (un-normalised) arrays, day-blocked.

        Grouped by year so each read stays contiguous in the memmap.
        """
        # Carry the item position with each day so the climatology can be
        # looked up without rescanning the index.
        by_year: dict[int, list[tuple[int, int]]] = {}
        for i, (yi, j) in enumerate(self.index):
            by_year.setdefault(yi, []).append((j, i))
        for yi, pairs in by_year.items():
            X, Y = self._open(yi)
            for s in range(0, len(pairs), block):
                chunk = pairs[s:s + block]
                sel = [j for j, _ in chunk]
                xb = np.asarray(X[sel], dtype="float32")
                yb = np.asarray(Y[sel], dtype="float32")
                if self.climatology is not None:
                    # Normalisation statistics have to describe the quantity
                    # actually regressed. Anomalies are roughly a tenth the
                    # spread of absolute temperature, so statistics taken on
                    # the absolute field would scale the target to near zero.
                    from okeanos.anomaly import doy_index
                    dts = np.array([self.dates[i] for _, i in chunk],
                                   dtype="datetime64[D]")
                    yb = yb - self.climatology[doy_index(dts)]
                yield xb, yb

    def raw_targets(self) -> np.ndarray:
        """All targets for this dataset in degC, (n_days, 15, 101, 241).

        Only for subsampled datasets - a full split will not fit in RAM. Use
        `stride` or `max_days` to bound it.
        """
        out = np.empty((len(self), N_DEPTH, N_LAT, N_LON), dtype="float32")
        k = 0
        for _, yb in self.iter_blocks():
            out[k:k + len(yb)] = yb
            k += len(yb)
        return out


# --------------------------------------------------------------------------
def compute_norm_stats(dataset: OceanDataset, block: int = STATS_BLOCK) -> NormStats:
    """Mean/std over ocean cells of `dataset`, streamed over the memmaps.

    Must be handed the *training* dataset. Statistics from val or test would
    leak information about the evaluation period into the inputs the model sees.
    """
    if dataset.split != "train":
        log.warning(
            "normalisation statistics are being computed from the %r split; "
            "training statistics must come from 'train' only", dataset.split
        )

    # Raw, not stacked: iter_blocks yields what the files hold, and a stacked
    # input is the same channels repeated, so one set of statistics is correct
    # for all copies. NormStats tiles them at apply time.
    n_in = dataset.n_raw_input
    mask = dataset.mask
    xs = np.zeros(n_in, dtype="float64")
    xss = np.zeros(n_in, dtype="float64")
    xn = np.zeros(n_in, dtype="float64")
    ys = np.zeros(N_DEPTH, dtype="float64")
    yss = np.zeros(N_DEPTH, dtype="float64")
    yn = np.zeros(N_DEPTH, dtype="float64")

    for xb, yb in dataset.iter_blocks(block):
        ok = mask[None, None, :, :] & np.isfinite(xb)
        vals = np.where(ok, xb, 0.0).astype("float64")
        xs += vals.sum(axis=(0, 2, 3))
        xss += (vals ** 2).sum(axis=(0, 2, 3))
        xn += ok.sum(axis=(0, 2, 3))

        ok = mask[None, None, :, :] & np.isfinite(yb)
        vals = np.where(ok, yb, 0.0).astype("float64")
        ys += vals.sum(axis=(0, 2, 3))
        yss += (vals ** 2).sum(axis=(0, 2, 3))
        yn += ok.sum(axis=(0, 2, 3))

    def finish(s, ss, n):
        n = np.maximum(n, 1.0)
        mean = s / n
        var = np.maximum(ss / n - mean ** 2, 0.0)
        std = np.sqrt(var)
        # A constant channel would otherwise divide by zero and produce NaNs
        # that only surface as a dead loss several epochs in.
        std[std < 1e-6] = 1.0
        return mean.astype("float32"), std.astype("float32")

    x_mean, x_std = finish(xs, xss, xn)
    y_mean, y_std = finish(ys, yss, yn)
    log.info(
        "norm stats from %d %s days: x_mean=%s y_mean[0]=%.2f y_mean[-1]=%.2f",
        len(dataset), dataset.split,
        np.array2string(x_mean, precision=2), y_mean[0], y_mean[-1],
    )
    return NormStats(x_mean, x_std, y_mean, y_std, dataset.split, len(dataset))


def make_loader(
    dataset: OceanDataset,
    batch_size: int = 4,
    shuffle: bool = False,
    num_workers: int = 0,
    pin_memory: bool = False,
    drop_last: bool = False,
    seed: int | None = None,
) -> DataLoader:
    """DataLoader over one split.

    Shuffling *within* a split is fine and desirable - the split boundary is
    what must never be crossed, and that is already enforced by construction.
    """
    generator = None
    if shuffle and seed is not None:
        generator = torch.Generator()
        generator.manual_seed(seed)
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        num_workers=num_workers,
        pin_memory=pin_memory,
        drop_last=drop_last,
        persistent_workers=num_workers > 0,
        generator=generator,
    )
