"""Skill metrics for OceanEmbed.

Everything is reported PER DEPTH LEVEL. A single aggregate number hides the only
thing that matters: skill is near-trivial at 0-10 m (SST gives it away), peaks in
usefulness around the thermocline (50-200 m), and decays below ~500 m where
surface signals carry little information.

All metrics ignore land via the mask, and ignore NaNs.
"""

from __future__ import annotations

import numpy as np

from okeanos.grid import DEPTHS


def _valid(pred: np.ndarray, true: np.ndarray, mask: np.ndarray | None):
    """Boolean array of cells to score: finite in both, and ocean."""
    ok = np.isfinite(pred) & np.isfinite(true)
    if mask is not None:
        ok &= mask[None, None, :, :] if ok.ndim == 4 else mask
    return ok


def rmse_by_depth(pred, true, mask=None) -> np.ndarray:
    """(n_depth,) root-mean-square error per level."""
    ok = _valid(pred, true, mask)
    out = np.full(pred.shape[1], np.nan)
    for d in range(pred.shape[1]):
        sel = ok[:, d]
        if sel.any():
            err = pred[:, d][sel] - true[:, d][sel]
            out[d] = np.sqrt(np.mean(err ** 2))
    return out


def bias_by_depth(pred, true, mask=None) -> np.ndarray:
    """(n_depth,) mean signed error per level. Positive = model runs warm."""
    ok = _valid(pred, true, mask)
    out = np.full(pred.shape[1], np.nan)
    for d in range(pred.shape[1]):
        sel = ok[:, d]
        if sel.any():
            out[d] = np.mean(pred[:, d][sel] - true[:, d][sel])
    return out


def corr_by_depth(pred, true, mask=None) -> np.ndarray:
    """(n_depth,) Pearson correlation per level."""
    ok = _valid(pred, true, mask)
    out = np.full(pred.shape[1], np.nan)
    for d in range(pred.shape[1]):
        sel = ok[:, d]
        if sel.sum() < 2:
            continue
        a = pred[:, d][sel].ravel()
        b = true[:, d][sel].ravel()
        if a.std() == 0 or b.std() == 0:
            continue
        out[d] = np.corrcoef(a, b)[0, 1]
    return out


def evaluate(pred, true, mask=None) -> dict:
    """All three metrics, per depth, plus ocean-volume-agnostic means."""
    r = rmse_by_depth(pred, true, mask)
    b = bias_by_depth(pred, true, mask)
    c = corr_by_depth(pred, true, mask)
    return {
        "depths": DEPTHS,
        "rmse": r, "bias": b, "corr": c,
        "rmse_mean": float(np.nanmean(r)),
        "corr_mean": float(np.nanmean(c)),
    }


def report(results: dict, name: str = "model", baseline: dict | None = None) -> str:
    """Readable per-depth table. Pass a baseline to show skill gain."""
    lines = [
        f"\n{name}  |  mean RMSE {results['rmse_mean']:.3f} degC"
        f"   mean r {results['corr_mean']:.3f}",
    ]
    head = f"{'depth (m)':>10} {'RMSE':>8} {'bias':>8} {'corr':>7}"
    if baseline is not None:
        head += f" {'vs base':>9}"
    lines.append(head)
    lines.append("-" * len(head))
    for i, d in enumerate(results["depths"]):
        row = (f"{d:>10.0f} {results['rmse'][i]:>8.3f} "
               f"{results['bias'][i]:>+8.3f} {results['corr'][i]:>7.3f}")
        if baseline is not None:
            base = baseline["rmse"][i]
            gain = 100.0 * (base - results["rmse"][i]) / base if base else np.nan
            row += f" {gain:>+8.1f}%"
        lines.append(row)
    return "\n".join(lines)


def save_curve(results: dict, path, baseline: dict | None = None, title: str = "") -> None:
    """Write the RMSE-vs-depth figure. This is the headline artefact."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(5.2, 6.4))
    if baseline is not None:
        ax.plot(baseline["rmse"], results["depths"], "o--", color="#B0561A",
                lw=1.6, ms=4, label="climatology baseline")
    ax.plot(results["rmse"], results["depths"], "o-", color="#0E7C86",
            lw=2.0, ms=4.5, label=title or "model")

    ax.axhspan(50, 200, color="#B0561A", alpha=0.08)
    ax.text(ax.get_xlim()[1], 125, " thermocline", va="center",
            fontsize=8, color="#B0561A")

    ax.invert_yaxis()
    ax.set_yscale("symlog", linthresh=100)
    ax.set_yticks([0, 10, 30, 50, 100, 200, 300, 500, 700, 1000])
    ax.get_yaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.set_xlabel("RMSE (degC)")
    ax.set_ylabel("depth (m)")
    ax.set_title(title or "Reconstruction skill by depth", fontsize=11)
    ax.grid(alpha=0.25, lw=0.6)
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
    print(f"figure -> {path}")
