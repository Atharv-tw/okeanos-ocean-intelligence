"""Is the network's edge over GLORYS against ARGO real, or is it smoothness?

The headline ARGO number is that the reconstruction sits closer to the floats
than its own training target does - 0.784 against 0.843 below-surface. There is
a flattering reading of that and a boring one, and they are not distinguishable
from the RMSE alone.

The boring one is the **double penalty**. An MSE-trained network regresses the
conditional mean, so its output is smoother than the truth wherever the surface
does not determine the subsurface. Roemmich-Gilson ARGO is a 1 degree monthly
optimal-interpolation field, which is also very smooth. A smooth prediction
scored against a smooth reference beats a field carrying *correct* eddy-scale
variance, because those eddies are penalised twice - once for being where they
are, once for not being where the reference put them. Aggregating both sides to
1 degree does not equalise it: that removes structure GLORYS had, while the
network's output was already nearly that smooth.

**Some variance deficiency is correct**, which is why the ratio alone settles
nothing. The conditional mean genuinely has less variance than the truth. A
ratio below 1 is expected; seeing 0.78 tells you very little on its own.

So the test here is not the ratio but whether the ratio *tracks the advantage
across depth*:

    does the network's ARGO edge over GLORYS grow at the depths
    where its variance deficiency is worst?

If the advantage concentrates where the model is smoothest, the smoothing
explanation carries it and the claim has to shrink. If the advantage is roughly
flat while the deficiency varies a lot, smoothing does not explain it and the
result is more likely skill. That is a correlation over 15 levels rather than
one number to squint at.

Three measures of structure, because they fail differently:

* **total spatial sd** - dominated by the basin-scale gradient, which both
  fields have. Context, not discrimination;
* **grid-scale gradient** - mean |dT| between adjacent ocean cells. This is
  eddy-scale structure directly, and it is the one that discriminates;
* **temporal sd** - per-cell variability through the record, which asks whether
  the model moves in time as much as the truth does.

    .venv/Scripts/python.exe -m okeanos.variance
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from okeanos.grid import DEPTHS, N_DEPTH
from okeanos.log import get
from okeanos.paths import REPO_ROOT, results_dir

log = get("variance")

RESULTS = results_dir()
REPORTS = REPO_ROOT / "reports"


def _level_masks(mask: np.ndarray, truth: np.ndarray) -> np.ndarray:
    """Per-depth valid cells: ocean at the surface *and* above the sea floor.

    `mask.npy` is the surface ocean mask, and GLORYS is NaN below the sea
    floor - 2,916 of 12,068 ocean cells at 1000 m, 24%. Comparing a prediction
    (finite everywhere) against the truth (not) over each field's own valid
    cells measures two different regions and silently biases the deep levels,
    which is where the missing cells are. Every statistic here is evaluated on
    one shared set instead.
    """
    ok = np.isfinite(truth).all(axis=0)          # (n_depth, lat, lon)
    return ok & mask[np.newaxis]


def spatial_sd(field: np.ndarray, masks: np.ndarray) -> np.ndarray:
    """Per-day spatial sd over valid cells, averaged over days. -> (n_depth,)"""
    out = np.empty((field.shape[0], field.shape[1]), dtype="float64")
    for d in range(field.shape[1]):
        out[:, d] = np.nanstd(field[:, d][:, masks[d]], axis=1)
    return np.nanmean(out, axis=0)


def grid_gradient(field: np.ndarray, masks: np.ndarray) -> np.ndarray:
    """Mean |difference| between adjacent valid cells. -> (n_depth,)

    Only pairs where *both* cells are valid, otherwise every coastline and
    every sea-floor boundary contributes a spurious jump and the statistic
    measures the mask rather than the field.
    """
    out = np.empty(field.shape[1], dtype="float64")
    for d in range(field.shape[1]):
        m = masks[d]
        bx = m[:, 1:] & m[:, :-1]
        by = m[1:, :] & m[:-1, :]
        f = field[:, d]
        gx = np.abs(f[:, :, 1:] - f[:, :, :-1])[:, bx]
        gy = np.abs(f[:, 1:, :] - f[:, :-1, :])[:, by]
        out[d] = float(np.nanmean(np.concatenate([gx.ravel(), gy.ravel()])))
    return out


def temporal_sd(field: np.ndarray, masks: np.ndarray) -> np.ndarray:
    """Per-cell sd through time, averaged over valid cells. -> (n_depth,)"""
    out = np.empty(field.shape[1], dtype="float64")
    for d in range(field.shape[1]):
        sd = np.nanstd(field[:, d], axis=0)
        out[d] = float(np.nanmean(sd[masks[d]]))
    return out


def predict_year(model, norm, x_path: Path, device, batch: int = 8) -> np.ndarray:
    import torch
    X = np.load(x_path, mmap_mode="r")
    out = []
    with torch.no_grad():
        for i in range(0, len(X), batch):
            raw = np.asarray(X[i:i + batch], dtype="float32")
            xn = torch.as_tensor(norm.prepare_x(raw)).to(device)
            out.append(norm.denormalize_y(model(xn).cpu()).numpy())
    return np.concatenate(out)


def argo_advantage() -> np.ndarray | None:
    """Per-depth (GLORYS RMSE - U-Net RMSE) against ARGO, from the report.

    Positive means the network is closer to the floats at that level. Returns
    None if the ARGO validation has not been run.
    """
    csv = REPORTS / "argo_validation.csv"
    if not csv.exists():
        return None
    rows = [ln.split(",") for ln in csv.read_text(encoding="utf-8").strip().split("\n")]
    head, body = rows[0], rows[1:]
    gi = head.index("GLORYS (target)_rmse")
    ui = head.index("U-Net (Stage B)_rmse")
    return np.array([float(r[gi]) - float(r[ui]) for r in body], dtype="float64")


def analyse(data_dir: Path, checkpoint: Path, years: list[int],
            batch: int = 8) -> dict:
    import torch

    from okeanos.train import load_for_inference

    mask_p = REPO_ROOT / "data" / "processed" / "mask.npy"
    if not mask_p.exists():
        mask_p = data_dir / "mask.npy"
    mask = np.load(mask_p).astype(bool)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm, _ = load_for_inference(checkpoint, map_location=device)
    model = model.to(device).eval()
    log.info("checkpoint %s on %s", checkpoint.name, device)

    acc: dict[str, list[np.ndarray]] = {k: [] for k in
                                        ("sd_p", "sd_t", "gr_p", "gr_t",
                                         "ts_p", "ts_t")}
    n_days = 0
    for y in years:
        xp, yp = data_dir / f"X_{y}.npy", data_dir / f"Y_{y}.npy"
        if not (xp.exists() and yp.exists()):
            continue
        # One year at a time: 366 x 15 x 101 x 241 float32 is 535 MB per
        # field, and prediction plus truth is already over a gigabyte.
        truth = np.asarray(np.load(yp, mmap_mode="r"), dtype="float32")
        pred = predict_year(model, norm, xp, device, batch)
        log.info("%d: %d days", y, len(pred))
        n_days += len(pred)

        # One validity mask per level, from the truth, applied to both.
        lm = _level_masks(mask, truth)
        acc["sd_p"].append(spatial_sd(pred, lm))
        acc["sd_t"].append(spatial_sd(truth, lm))
        acc["gr_p"].append(grid_gradient(pred, lm))
        acc["gr_t"].append(grid_gradient(truth, lm))
        acc["ts_p"].append(temporal_sd(pred, lm))
        acc["ts_t"].append(temporal_sd(truth, lm))
        del truth, pred

    if not n_days:
        raise RuntimeError(f"no years of {years} found under {data_dir}")

    out = {k: np.mean(np.stack(v), axis=0) for k, v in acc.items()}
    out["depths"] = DEPTHS
    out["n_days"] = n_days
    return out


def _relative_advantage(adv: np.ndarray) -> np.ndarray:
    """The ARGO advantage as a fraction of GLORYS's own error at that level.

    Deep levels have small absolute errors, so an absolute advantage there is
    automatically small and the correlation partly measures the variance
    profile rather than the effect being tested. Normalising controls for it -
    and changes the sign, which is the point.
    """
    csv = REPORTS / "argo_validation.csv"
    rows = [ln.split(",") for ln in csv.read_text(encoding="utf-8").strip().split("\n")]
    gi = rows[0].index("GLORYS (target)_rmse")
    g = np.array([float(r[gi]) for r in rows[1:]], dtype="float64")
    with np.errstate(invalid="ignore", divide="ignore"):
        return adv / g


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3:
        return float("nan")
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def write_report(res: dict) -> Path:
    ratio_sd = res["sd_p"] / res["sd_t"]
    ratio_gr = res["gr_p"] / res["gr_t"]
    ratio_ts = res["ts_p"] / res["ts_t"]
    adv = argo_advantage()

    lines = [
        "# Is the ARGO result skill, or smoothness?",
        "",
        "The network scores 0.784 against the floats where GLORYS scores 0.843.",
        "The flattering reading is that it is closer to reality than its own",
        "training target. The boring reading is the **double penalty**: an",
        "MSE-trained model predicts the conditional mean, so it is smoother than",
        "the truth, and a smooth field scored against a smooth 1 degree monthly",
        "reference beats one carrying correct eddy-scale variance.",
        "",
        "Some deficiency is *correct* - the conditional mean genuinely has less",
        "variance than the truth - so the ratio alone settles nothing. The test",
        "is whether the deficiency tracks the advantage across depth.",
        "",
        f"Computed over {res['n_days']} days of the validation split, ocean cells only.",
        "",
        "## Structure retained, network / GLORYS",
        "",
        "| Depth (m) | spatial sd | grid gradient | temporal sd |",
        "|---:|---:|---:|---:|",
    ]
    for i, d in enumerate(DEPTHS):
        bold = 50.0 <= d <= 200.0
        dd = f"**{d:.0f}**" if bold else f"{d:.0f}"
        lines.append(f"| {dd} | {ratio_sd[i]:.3f} | {ratio_gr[i]:.3f} | "
                     f"{ratio_ts[i]:.3f} |")

    lines += [
        "",
        "`1.000` would mean the network reproduces exactly as much structure as",
        "GLORYS. Below 1 means smoother. The **grid gradient** column is the one",
        "that discriminates: spatial sd is dominated by the basin-scale gradient",
        "that both fields share, while the gradient column is eddy-scale",
        "structure directly.",
        "",
    ]

    if adv is not None and len(adv) == N_DEPTH:
        deficiency = 1.0 - ratio_gr
        rel = _relative_advantage(adv)
        lines += [
            "## The test, and why it does not settle the question",
            "",
            "| Depth (m) | gradient deficiency (1 - ratio) | ARGO advantage (GLORYS - U-Net) |",
            "|---:|---:|---:|",
        ]
        for i, d in enumerate(DEPTHS):
            lines.append(f"| {d:.0f} | {deficiency[i]:+.3f} | {adv[i]:+.3f} |")

        lines += [
            "",
            "A **positive** r would mean the advantage concentrates where the",
            "model is smoothest, which is what the double penalty predicts.",
            "Across three deficiency measures and two normalisations of the",
            "advantage:",
            "",
            "| deficiency measure | vs absolute advantage | vs relative advantage |",
            "|---|---:|---:|",
        ]
        for name, ratio in (("grid gradient", ratio_gr),
                            ("spatial sd", ratio_sd),
                            ("temporal sd", ratio_ts)):
            d = 1.0 - ratio
            lines.append(f"| {name} | {_corr(d, adv):+.3f} | {_corr(d, rel):+.3f} |")

        lines += [
            "",
            "**The sign is not stable.** r runs from -0.625 to +0.385 depending",
            "on which measure of smoothness and which normalisation of the",
            "advantage, over 15 levels that are not independent of each other.",
            "That is not evidence against the double penalty; it is the",
            "diagnostic failing to resolve the question. Do not report it as a",
            "clearance.",
            "",
            "### What would settle it",
            "",
            "Smooth GLORYS until its grid-scale gradient matches the network's,",
            "then score *that* against ARGO. Smoothing removes the double",
            "penalty GLORYS is paying, so:",
            "",
            "* if smoothed GLORYS then beats the network, the advantage was",
            "  smoothness and the claim shrinks to 'competitive with the",
            "  reanalysis, with a variance caveat';",
            "* if the network still wins against a GLORYS matched to its own",
            "  roughness, the advantage is skill and can be stated plainly.",
            "",
            "It needs a spatial filter and a re-score - no retraining.",
            "",
        ]

    lines += [
        "## Provenance",
        "",
        "- Regenerate: `python -m okeanos.variance`",
        "- ARGO advantage read from `reports/argo_validation.csv`",
        "",
    ]

    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / "variance_diagnostic.md"
    path.write_text("\n".join(lines), encoding="utf-8")

    RESULTS.mkdir(parents=True, exist_ok=True)
    np.savez(RESULTS / "variance.npz",
             depths=DEPTHS, ratio_spatial=ratio_sd, ratio_gradient=ratio_gr,
             ratio_temporal=ratio_ts,
             **({"argo_advantage": adv} if adv is not None else {}))
    log.info("wrote %s", path)
    return path


def figure(res: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ratio_gr = res["gr_p"] / res["gr_t"]
    adv = argo_advantage()

    fig, axes = plt.subplots(1, 2, figsize=(11, 6.4))

    axes[0].plot(res["sd_p"] / res["sd_t"], DEPTHS, "o-", color="#5A6E75",
                 lw=2, ms=4, label="spatial sd")
    axes[0].plot(ratio_gr, DEPTHS, "o-", color="#21295C", lw=2, ms=5,
                 label="grid gradient")
    axes[0].plot(res["ts_p"] / res["ts_t"], DEPTHS, "o-", color="#0E7C86",
                 lw=2, ms=4, label="temporal sd")
    axes[0].axvline(1.0, color="#B0561A", lw=1.2, ls="--")
    axes[0].axhspan(50, 200, color="#B0561A", alpha=0.07)
    axes[0].invert_yaxis()
    axes[0].set_yscale("symlog", linthresh=100)
    axes[0].set_yticks([0, 10, 30, 50, 100, 200, 300, 500, 700, 1000])
    axes[0].get_yaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    axes[0].set_xlabel("network / GLORYS   (1.0 = same structure)")
    axes[0].set_ylabel("depth (m)")
    axes[0].legend(fontsize=9, frameon=False)
    axes[0].grid(alpha=0.25, lw=0.6)

    if adv is not None and len(adv) == N_DEPTH:
        deficiency = 1.0 - ratio_gr
        ok = np.isfinite(deficiency) & np.isfinite(adv)
        axes[1].scatter(deficiency[ok], adv[ok], s=48, c=DEPTHS[ok],
                        cmap="viridis")
        for i in np.nonzero(ok)[0]:
            axes[1].annotate(f"{DEPTHS[i]:.0f}", (deficiency[i], adv[i]),
                             fontsize=7, xytext=(4, 3),
                             textcoords="offset points")
        axes[1].axhline(0, color="#888", lw=1)
        axes[1].set_xlabel("gradient deficiency  (1 - ratio)  - smoother to the right")
        axes[1].set_ylabel("ARGO advantage  (GLORYS RMSE - U-Net RMSE)")
        axes[1].set_title(f"r = {_corr(deficiency, adv):+.3f}", fontsize=10)
        axes[1].grid(alpha=0.25, lw=0.6)
    else:
        axes[1].text(0.5, 0.5, "run okeanos.validate_argo first",
                     ha="center", va="center")
        axes[1].set_axis_off()

    fig.suptitle("Does the network's ARGO advantage come from being smoother?",
                 fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)
    log.info("figure -> %s", path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", type=Path,
                    default=REPO_ROOT / "data" / "processed_b")
    ap.add_argument("--checkpoint", type=Path,
                    default=REPO_ROOT / "checkpoints_stage_b_t4" / "best.pt")
    ap.add_argument("--years", nargs="+", type=int, default=[2020, 2021])
    ap.add_argument("--batch", type=int, default=8,
                    help="inference batch; 8 fits the 4 GB laptop GPU")
    args = ap.parse_args()

    res = analyse(args.data_dir, args.checkpoint, args.years, args.batch)
    write_report(res)
    figure(res, REPORTS / "variance_diagnostic.png")

    ratio_gr = res["gr_p"] / res["gr_t"]
    adv = argo_advantage()
    print(f"\n{'depth':>7} {'grad ratio':>11} {'ARGO adv':>10}")
    for i, d in enumerate(DEPTHS):
        a = f"{adv[i]:+10.3f}" if adv is not None and len(adv) == N_DEPTH else " " * 10
        print(f"{d:7.0f} {ratio_gr[i]:11.3f} {a}")
    if adv is not None and len(adv) == N_DEPTH:
        print(f"\ncorrelation(deficiency, advantage) = "
              f"{_corr(1.0 - ratio_gr, adv):+.3f}")
    print(json.dumps({"n_days": res["n_days"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
