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


# The shallowest target level is not a prediction. In Stage A the SST input is
# GLORYS thetao at its shallowest level and the 0 m target selects that same
# level, so the two are bit-identical and every model scores RMSE 0 there. Even
# in Stage B, where SST comes from a separate satellite product, the 0 m target
# is very nearly the input. Averaging it into a headline number flatters every
# model equally and hides where the skill actually is.
TRIVIAL_DEPTHS = 1                 # count of leading levels excluded from *_sub
THERMOCLINE = (50.0, 200.0)        # where reconstruction has operational value


def evaluate(pred, true, mask=None) -> dict:
    """Per-depth metrics, plus aggregates that exclude the trivial surface level.

    Report `rmse_mean_sub` rather than `rmse_mean` when comparing models: the
    latter includes a level that is handed to every model for free.
    """
    r = rmse_by_depth(pred, true, mask)
    b = bias_by_depth(pred, true, mask)
    c = corr_by_depth(pred, true, mask)

    sub = slice(TRIVIAL_DEPTHS, None)
    thermo = (THERMOCLINE[0] <= DEPTHS) & (THERMOCLINE[1] >= DEPTHS)

    return {
        "depths": DEPTHS,
        "rmse": r, "bias": b, "corr": c,
        "rmse_mean": float(np.nanmean(r)),
        "corr_mean": float(np.nanmean(c)),
        # excluding the surface level that the SST input determines outright
        "rmse_mean_sub": float(np.nanmean(r[sub])),
        "corr_mean_sub": float(np.nanmean(c[sub])),
        # the band that carries the operational value
        "rmse_thermocline": float(np.nanmean(r[thermo])),
        "corr_thermocline": float(np.nanmean(c[thermo])),
    }


def report(results: dict, name: str = "model", baseline: dict | None = None) -> str:
    """Readable per-depth table. Pass a baseline to show skill gain."""
    nan = float("nan")
    lines = [
        f"\n{name}",
        f"  below-surface  RMSE {results.get('rmse_mean_sub', nan):.3f} degC"
        f"   r {results.get('corr_mean_sub', nan):.3f}"
        "     <- compare models on this",
        f"  thermocline    RMSE {results.get('rmse_thermocline', nan):.3f} degC"
        f"   r {results.get('corr_thermocline', nan):.3f}",
        f"  all levels     RMSE {results['rmse_mean']:.3f} degC"
        f"   r {results['corr_mean']:.3f}"
        "     (includes the 0 m level the SST input determines)",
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
