"""The satellite embedding engine: what the latent representation contains.

The problem statement is titled for this and asks for "compact satellite
embeddings ... that capture hidden ocean dynamics". `UNet.encode` produces the
tensor; this module asks whether it deserves the description.

That distinction matters. Every trained network has a bottleneck, and calling
it an embedding is free. What is not free is showing that its components track
things an oceanographer recognises - the seasonal cycle, the thermocline, the
difference between the Arabian Sea and the Bay of Bengal. If they do, the
embedding is a contribution. If they do not, we have a bottleneck and should
say so.

Three questions, each answerable from data already on disk:

1. **Does it know the season?** Project the per-day embedding onto its
   principal components and see whether the leading component traces the
   annual cycle. The monsoon dominates this basin, so an embedding that has
   learned anything about it should.

2. **Does it know the thermocline?** D20 - the depth of the 20 degC isotherm -
   is the standard thermocline proxy in the tropical Indian Ocean, and it comes
   straight out of the target array. If embedding components correlate with it,
   the latent carries the quantity the reconstruction actually needs.

3. **Does it know where it is?** The Arabian Sea and the Bay of Bengal are
   physically distinct - one evaporative and saline, the other freshened by
   river discharge with a much shallower mixed layer. A representation that
   separates them has learned regional dynamics rather than a global average.

Usage
-----
    python -m okeanos.embedding --checkpoint checkpoints/best.pt --year 2020
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from okeanos.grid import DEPTHS, LON
from okeanos.log import get
from okeanos.paths import results_dir

log = get("embedding")

REPO_ROOT = Path(__file__).resolve().parents[2]
REPORTS = REPO_ROOT / "reports"

# The Arabian Sea / Bay of Bengal split. India's southern tip is near 77 degE,
# so the basins are separated by the subcontinent north of about 8 degN and by
# convention below it. 78 degE is the usual dividing meridian.
BASIN_SPLIT_LON = 78.0

# The isotherm whose depth stands in for the thermocline. 20 degC is the
# convention in the tropical Indian and Pacific: it sits inside the strongest
# vertical gradient, so its depth moves with thermocline displacement.
D20_ISOTHERM = 20.0


def isotherm_depth(profile: np.ndarray, depths: np.ndarray,
                   value: float = D20_ISOTHERM) -> np.ndarray:
    """Depth at which a temperature profile first crosses `value`, going down.

    `profile` is (..., n_depth). Linear interpolation between the bracketing
    levels, which is the standard treatment - the alternative, taking the
    nearest level, quantises D20 onto our 15 depths and destroys exactly the
    variability we want to correlate against.

    NaN where the column never crosses: water column warmer than the isotherm
    all the way down, colder at the surface, or land.
    """
    prof = np.asarray(profile, dtype="float64")
    above = prof >= value
    # first level at or below the isotherm, searching downward
    crossing = above[..., :-1] & ~above[..., 1:]
    idx = np.argmax(crossing, axis=-1)
    found = crossing.any(axis=-1)

    take = np.take_along_axis
    i = idx[..., None]
    t0 = take(prof, i, axis=-1)[..., 0]
    t1 = take(prof, i + 1, axis=-1)[..., 0]
    z0 = depths[idx]
    z1 = depths[idx + 1]

    with np.errstate(invalid="ignore", divide="ignore"):
        frac = (t0 - value) / (t0 - t1)
    return np.where(found, z0 + frac * (z1 - z0), np.nan)


def encode_year(model, X: np.ndarray, norm, device, batch: int = 16) -> np.ndarray:
    """Embed every day of a year. Returns (n_days, C, h, w)."""
    import torch

    out = []
    model.eval()
    for start in range(0, len(X), batch):
        chunk = np.asarray(X[start:start + batch], dtype="float32")
        # prepare_x, not nan_to_num-then-normalise. Filling first puts raw
        # 0 degC into land, about fourteen standard deviations out for SST,
        # where training showed the model the channel mean. The embedding
        # figures published before this fix were computed on inputs the model
        # had never been trained on.
        x = torch.as_tensor(norm.prepare_x(chunk) if norm is not None else chunk)
        with torch.no_grad():
            z = model.encode(x.to(device))
        out.append(z.cpu().numpy())
    return np.concatenate(out)


def _pca(mat: np.ndarray, k: int = 3):
    """Principal components of (n_samples, n_features), centred."""
    centred = mat - mat.mean(axis=0, keepdims=True)
    u, s, vt = np.linalg.svd(centred, full_matrices=False)
    scores = u[:, :k] * s[:k]
    var = (s ** 2) / max((s ** 2).sum(), 1e-12)
    return scores, var[:k], vt[:k]


def _basin_masks(w: int):
    """Arabian Sea / Bay of Bengal masks on the *embedding* grid.

    The latent is (h, w) over the padded, downsampled domain, so a bottleneck
    position covers roughly 2**depth grid cells. Mapping it back is approximate
    by construction, which is why this returns coarse masks rather than
    pretending to a coordinate.
    """
    lon_edges = np.linspace(LON[0], LON[-1], w + 1)
    centres = 0.5 * (lon_edges[:-1] + lon_edges[1:])
    arabian = centres < BASIN_SPLIT_LON
    return arabian, ~arabian


def analyse(z: np.ndarray, Y: np.ndarray, t: np.ndarray, mask: np.ndarray,
            label: str) -> tuple:
    """The three questions, answered as numbers."""
    n_days = z.shape[0]
    pooled = z.reshape(n_days, z.shape[1], -1).mean(axis=-1)  # (days, C)
    scores, var, _ = _pca(pooled, k=3)

    doy = ((t.astype("datetime64[D]") - t.astype("datetime64[Y]")).astype(int) + 1)
    season = np.stack([np.cos(2 * np.pi * doy / 365.25),
                       np.sin(2 * np.pi * doy / 365.25)], axis=1)

    # 1. season: how much of PC1 does an annual harmonic explain?
    seasonal_r2 = []
    for k in range(3):
        design = np.column_stack([np.ones(n_days), season])
        coef, *_ = np.linalg.lstsq(design, scores[:, k], rcond=None)
        pred = design @ coef
        ss = np.sum((scores[:, k] - scores[:, k].mean()) ** 2)
        seasonal_r2.append(float(1 - np.sum((scores[:, k] - pred) ** 2) / max(ss, 1e-12)))

    # 2. thermocline: basin-mean D20 against each component
    d20 = isotherm_depth(np.moveaxis(np.asarray(Y, dtype="float32"), 1, -1), DEPTHS)
    d20[:, ~mask] = np.nan
    basin_d20 = np.nanmean(d20.reshape(n_days, -1), axis=1)
    ok = np.isfinite(basin_d20)
    d20_r = [float(np.corrcoef(scores[ok, k], basin_d20[ok])[0, 1]) for k in range(3)]

    # 3. region: can a component tell the two basins apart?
    arabian, bengal = _basin_masks(z.shape[3])
    per_pos = z.mean(axis=0)                       # (C, h, w) time-mean
    a = per_pos[:, :, arabian].reshape(z.shape[1], -1).mean(axis=1)
    b = per_pos[:, :, bengal].reshape(z.shape[1], -1).mean(axis=1)
    spread = per_pos.reshape(z.shape[1], -1).std(axis=1) + 1e-12
    separation = float(np.mean(np.abs(a - b) / spread))

    res = {
        "label": label,
        "days": int(n_days),
        "embedding_channels": int(z.shape[1]),
        "embedding_grid": [int(z.shape[2]), int(z.shape[3])],
        "floats_per_day": int(z[0].size),
        "pc_variance_explained": [float(v) for v in var],
        "pc_seasonal_r2": seasonal_r2,
        "pc_d20_correlation": d20_r,
        "basin_separation": separation,
        "basin_d20_mean_m": float(np.nanmean(basin_d20)),
    }
    log.info("%s | PC1 var %.3f seasonal r2 %.3f  D20 r %+.3f  basin sep %.2f",
             label, var[0], seasonal_r2[0], d20_r[0], separation)
    return res, scores, basin_d20, doy


def figure(scores, basin_d20, doy, res: dict, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))

    sc = axes[0].scatter(scores[:, 0], scores[:, 1], c=doy, cmap="twilight", s=12)
    axes[0].set_xlabel(f"PC1 ({res['pc_variance_explained'][0]:.0%} var)")
    axes[0].set_ylabel(f"PC2 ({res['pc_variance_explained'][1]:.0%} var)")
    axes[0].set_title("embedding by day of year")
    plt.colorbar(sc, ax=axes[0], label="day of year")

    ok = np.isfinite(basin_d20)
    axes[1].scatter(basin_d20[ok], scores[ok, 0], s=12, alpha=0.6)
    axes[1].set_xlabel("basin-mean D20 (m)")
    axes[1].set_ylabel("PC1")
    axes[1].set_title(f"thermocline depth, r = {res['pc_d20_correlation'][0]:+.3f}")

    axes[2].plot(doy, scores[:, 0], ".", ms=4)
    axes[2].set_xlabel("day of year")
    axes[2].set_ylabel("PC1")
    axes[2].set_title(f"seasonal cycle, r2 = {res['pc_seasonal_r2'][0]:.3f}")

    fig.suptitle(f"satellite embedding - {res['label']} "
                 f"({res['embedding_channels']} ch, "
                 f"{res['floats_per_day']:,} floats/day)")
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130)
    plt.close(fig)
    log.info("figure -> %s", out)


def main() -> None:
    from okeanos.train import load_for_inference

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--checkpoint", default="checkpoints/best.pt")
    ap.add_argument("--data-dir", default="data/processed")
    ap.add_argument("--year", type=int, default=2020)
    ap.add_argument("--label", default=None)
    ap.add_argument("--device", default=None)
    args = ap.parse_args()

    import torch
    device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
    model, norm, _meta = load_for_inference(Path(args.checkpoint),
                                            map_location=device)
    model.to(device)

    data = Path(args.data_dir)
    X = np.load(data / f"X_{args.year}.npy", mmap_mode="r")
    Y = np.load(data / f"Y_{args.year}.npy", mmap_mode="r")
    t = np.load(data / f"t_{args.year}.npy").astype("datetime64[D]")
    mask = np.load(data / "mask.npy")

    label = args.label or Path(args.checkpoint).parent.name
    z = encode_year(model, X, norm, device)
    log.info("embedded %d days -> %s (%d floats/day)", len(z), z.shape[1:],
             z[0].size)

    res, scores, basin_d20, doy = analyse(z, Y, t, mask, label)
    figure(scores, basin_d20, doy, res,
           REPORTS / f"embedding_{label}.png")

    out = results_dir() / f"embedding_{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
