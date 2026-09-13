"""Turn saved run outputs into durable, citable artifacts.

`results/` holds raw per-run arrays and is disposable. `reports/` holds the
curated output - figures and tables meant to be read, cited in the write-up, and
committed - so a result can be reproduced and quoted months later without
re-running anything.

Two things are generated:

* **Baseline comparison** - every model's skill by depth, as one overlaid figure
  plus CSV and Markdown tables.
* **Dataset characterisation** - the temperature profile and data availability
  of the processed archive, which is what justifies the modelling choices.

Usage
-----
    python -m okeanos.report                 # everything available
    python -m okeanos.report --dataset-only
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from okeanos.grid import DEPTHS, N_DEPTH, SPLITS
from okeanos.history import comparable
from okeanos.history import load as load_history
from okeanos.log import get
from okeanos.paths import results_dir

log = get("report")

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA = REPO_ROOT / "data" / "processed"
RESULTS = results_dir()
REPORTS = REPO_ROOT / "reports"

# Display name -> results stem. Order is the ladder from README ground rule 4:
# each model must beat the one above it.
MODELS = [
    ("Climatology", "climatology"),
    ("Ridge", "ridge"),
    ("Gradient boosting", "gbm"),
    ("U-Net", "unet"),
]

PALETTE = {
    "Climatology": "#B0561A",
    "Ridge": "#5A6E75",
    "Gradient boosting": "#0E7C86",
    "U-Net": "#21295C",
}


def _load_results() -> list[tuple[str, dict]]:
    out = []
    for label, stem in MODELS:
        path = RESULTS / f"baseline_{stem}.npz"
        if not path.exists():
            continue
        with np.load(path) as z:
            out.append((label, {k: z[k] for k in z.files}))
    return out


def _meta(stem: str) -> dict:
    path = RESULTS / f"baseline_{stem}.json"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _aggregates(rmse: np.ndarray, corr: np.ndarray) -> dict:
    thermo = (DEPTHS >= 50.0) & (DEPTHS <= 200.0)
    return {
        "rmse_sub": float(np.nanmean(rmse[1:])),
        "corr_sub": float(np.nanmean(corr[1:])),
        "rmse_thermo": float(np.nanmean(rmse[thermo])),
        "corr_thermo": float(np.nanmean(corr[thermo])),
    }


# --------------------------------------------------------------------------
# baseline comparison
# --------------------------------------------------------------------------
def baseline_tables(found: list[tuple[str, dict]]) -> tuple[str, str]:
    """Per-depth RMSE for every model, as (csv, markdown)."""
    labels = [lab for lab, _ in found]

    csv = ["depth_m," + ",".join(f"{lab}_rmse,{lab}_corr" for lab in labels)]
    for i, d in enumerate(DEPTHS):
        row = [f"{d:.0f}"]
        for _, res in found:
            row += [f"{res['rmse'][i]:.4f}", f"{res['corr'][i]:.4f}"]
        csv.append(",".join(row))

    md = ["| Depth (m) | " + " | ".join(f"{lab} RMSE" for lab in labels) + " |",
          "|---:|" + "---:|" * len(labels)]
    for i, d in enumerate(DEPTHS):
        cells = " | ".join(f"{res['rmse'][i]:.3f}" for _, res in found)
        marker = " **" if 50.0 <= d <= 200.0 else " "
        md.append(f"|{marker}{d:.0f}{marker.strip() and '**' or ''} | {cells} |")
    return "\n".join(csv), "\n".join(md)


def baseline_figure(found: list[tuple[str, dict]], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 6.8), sharey=True)
    for label, res in found:
        colour = PALETTE.get(label, "#333333")
        axes[0].plot(res["rmse"], DEPTHS, "o-", color=colour, lw=2, ms=4, label=label)
        axes[1].plot(res["corr"], DEPTHS, "o-", color=colour, lw=2, ms=4, label=label)

    for ax, xlabel in ((axes[0], "RMSE (degC)  - lower is better"),
                       (axes[1], "Correlation  - higher is better")):
        ax.axhspan(50, 200, color="#B0561A", alpha=0.07)
        ax.invert_yaxis()
        ax.set_yscale("symlog", linthresh=100)
        ax.set_yticks([0, 10, 30, 50, 100, 200, 300, 500, 700, 1000])
        ax.get_yaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_xlabel(xlabel)
        ax.grid(alpha=0.25, lw=0.6)
    axes[0].set_ylabel("depth (m)")
    axes[0].legend(fontsize=9, frameon=False)
    axes[1].text(axes[1].get_xlim()[0], 125, " thermocline", va="center",
                 fontsize=8, color="#B0561A")

    fig.suptitle("Subsurface temperature reconstruction skill by depth\n"
                 "North Indian Ocean, validated out-of-sample", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)
    log.info("figure -> %s", path)


def bias_figure(found: list[tuple[str, dict]], path: Path) -> None:
    """Bias by depth, plotted because it is where our model is weakest.

    RMSE hides the direction of an error. The network's thermocline bias is
    roughly twice gradient boosting's and it is systematically cold, which for
    upper-ocean heat content - cyclone intensification, marine heatwaves - is
    the wrong direction to be wrong in. A report that only showed RMSE would let
    that go unmentioned until someone asked.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 6.8))
    for label, res in found:
        if "bias" not in res:
            continue
        ax.plot(res["bias"], DEPTHS, "o-", color=PALETTE.get(label, "#333333"),
                lw=2, ms=4, label=label)
    ax.axvline(0.0, color="#555555", lw=1, ls="--")
    ax.axhspan(50, 200, color="#B0561A", alpha=0.07)
    ax.invert_yaxis()
    ax.set_yscale("symlog", linthresh=100)
    ax.set_yticks([0, 10, 30, 50, 100, 200, 300, 500, 700, 1000])
    ax.get_yaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.set_xlabel("bias (degC)  - negative is too cold")
    ax.set_ylabel("depth (m)")
    ax.grid(alpha=0.25, lw=0.6)
    ax.legend(fontsize=9, frameon=False)
    ax.set_title("Systematic error by depth", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)
    log.info("figure -> %s", path)


def write_training_curve() -> bool:
    """Plot the per-epoch loss curve that already lives inside a checkpoint.

    train.py has always recorded it - weights, optimizer state and a `history`
    list of {epoch, train, val} - and nothing has ever drawn it. The curve is
    the only artefact showing *how* a run behaved rather than where it ended:
    the first real run hit its best validation loss at epoch 8 of 60 and drifted
    upward for the remaining 52. That is invisible in a single RMSE, and it is
    the entire reason the reported metrics come from best.pt rather than from
    whatever the last epoch left in memory.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import torch

    # Find the checkpoint that produced the *reported* run, not whatever is in
    # checkpoints/. Several runs now coexist - Stage A, two embedding arms,
    # Stage B on two devices - each in its own directory, and the reported
    # numbers come from results/baseline_unet.json. Drawing checkpoints/last.pt
    # regardless put a Stage A curve inside a report labelled Stage B, which is
    # the mixed-provenance failure this report is otherwise careful about.
    #
    # best_metric is the identity key: it is a float written by the same run
    # that wrote the json, so a match is not a coincidence.
    meta = _meta("unet")
    want = meta.get("best_metric")
    ckpt = None
    for cand in sorted(REPO_ROOT.glob("checkpoints*/last.pt")):
        try:
            with cand.open("rb") as fh:
                probe = torch.load(fh, map_location="cpu", weights_only=False)
        except Exception:
            continue
        if want is None or abs(float(probe.get("best_metric", -1)) - want) < 1e-9:
            ckpt = cand
            break
    if ckpt is None:
        log.info("no checkpoint matching the reported run (best_metric=%s); "
                 "skipping the training curve", want)
        return False
    log.info("training curve from %s", ckpt.parent.name)
    with ckpt.open("rb") as fh:
        state = torch.load(fh, map_location="cpu", weights_only=False)
    history = state.get("history") or []
    if not history:
        log.warning("%s carries no loss history", ckpt.name)
        return False

    ep = [h["epoch"] for h in history]
    tr = [h["train"] for h in history]
    va = [h.get("val") for h in history]

    fig, ax = plt.subplots(figsize=(8.2, 5.2))
    ax.plot(ep, tr, lw=2, color="#0E7C86", label="train")
    finite = [(e, v) for e, v in zip(ep, va, strict=True) if v is not None]
    if finite:
        ax.plot(ep, va, lw=2, color="#B0561A", label="validation")
        best_ep, best_va = min(finite, key=lambda t: t[1])
        ax.axvline(best_ep, color="#B0561A", lw=1, ls="--", alpha=0.7)
        ax.plot([best_ep], [best_va], "o", color="#B0561A", ms=8)
        ax.annotate(f"best epoch {best_ep} ({best_va:.4f})",
                    xy=(best_ep, best_va), xytext=(8, 14),
                    textcoords="offset points", fontsize=9, color="#B0561A")
    ax.set_xlabel("epoch")
    ax.set_ylabel("masked MSE loss (normalised units)")
    ax.grid(alpha=0.25, lw=0.6)
    ax.legend(frameon=False)
    ax.set_title("Training and validation loss", fontsize=11)
    fig.tight_layout()
    fig.savefig(REPORTS / "training_curve.png", dpi=170)
    plt.close(fig)
    log.info("figure -> %s", REPORTS / "training_curve.png")

    rows = ["epoch,train,val"]
    for e, t, v in zip(ep, tr, va, strict=True):
        rows.append(f"{e},{t:.6f}," + ("" if v is None else f"{v:.6f}"))
    (REPORTS / "training_curve.csv").write_text("\n".join(rows) + "\n",
                                                encoding="utf-8")
    return True


def _split_disagreement(found: list[tuple[str, dict]]) -> str | None:
    """Which split each model's stored result came from, if they disagree.

    Scoring the baselines on `test` overwrites `results/baseline_<stem>.json`,
    so a table built afterwards puts test baselines next to whatever split the
    network was last scored on. That happened on 2026-09-05: three test
    baselines against a validation U-Net, rendered as one ladder, with only a
    warning underneath. A table that cannot be read correctly should not be
    written at all.
    """
    splits: dict[str, set[str]] = {}
    for label, _ in found:
        meta = _meta(dict(MODELS)[label])
        splits.setdefault(str(meta.get("eval_split", "?")), set()).add(label)
    if len(splits) < 2:
        return None
    return "; ".join(f"{k}: {', '.join(sorted(v))}" for k, v in sorted(splits.items()))


def write_baseline_report() -> bool:
    found = _load_results()
    if not found:
        log.warning("no results in %s yet", RESULTS)
        return False

    mixed = _split_disagreement(found)
    if mixed:
        log.error(
            "REFUSING to write baseline_comparison: the stored results are from "
            "different splits (%s). Re-score every model on one split before "
            "quoting a comparison - see CLAUDE.md, 'results are comparable or "
            "they are not reported'. The existing report is left untouched.",
            mixed)
        return False

    REPORTS.mkdir(exist_ok=True)
    csv, md_table = baseline_tables(found)
    (REPORTS / "baseline_comparison.csv").write_text(csv + "\n", encoding="utf-8")
    baseline_figure(found, REPORTS / "baseline_comparison.png")
    bias_figure(found, REPORTS / "bias_by_depth.png")

    stem_of = dict(MODELS)

    # Which stage produced this table. A Stage A number and a Stage B number
    # differ by roughly 17% and are not comparable, so a table that does not
    # say which it is invites exactly the wrong reading - and both stages write
    # to the same results/ files, so the answer is not inferable from the
    # filenames.
    stages = {(_meta(stem_of[lab]) or {}).get("stage") for lab, _ in found}
    stages.discard(None)
    if stages == {"B"}:
        provenance = ("**Stage B** - seven channels from five satellite products, "
                      "with GLORYS as the training target only. This is the "
                      "configuration the problem statement asks for.")
    elif stages == {"A"}:
        provenance = ("**Stage A** - GLORYS surface fields predicting GLORYS at "
                      "depth. Circular, and **not presentable as a result**; it "
                      "exists to prove the pipeline.")
    elif stages:
        provenance = ("**MIXED STAGES - do not quote this table.** It contains "
                      f"{', '.join(sorted(stages))}, which differ by roughly 17% "
                      "and are not comparable. Re-run every model on one stage.")
    else:
        provenance = "Stage not recorded - re-run the models to label them."

    lines = [
        "# Baseline comparison",
        "",
        "Subsurface temperature reconstruction for the North Indian Ocean",
        "(5-30 N, 45-105 E, 0.25 deg, daily), scored out-of-sample.",
        "",
        provenance,
        "",
        "## How to read these numbers",
        "",
        "**Compare models on the below-surface figure, not the all-levels mean.**",
        "The 0 m target and the SST input are the same GLORYS field at 0.494 m -",
        "bit-identical - so every model scores near-zero error there for free and",
        "the all-levels mean is inflated by a level nobody predicted.",
        "",
        "The thermocline (50-200 m) column is where reconstruction carries",
        "operational value: upper-ocean heat content for cyclone intensification,",
        "and the thermal structure that drives fish aggregation.",
        "",
        "**Every number on this page is scored against GLORYS**, which is the",
        "training target - so a held-out year is held-out data, not an",
        "independent observation. `argo_validation.md` is the comparison against",
        "actual floats. Neither table substitutes for the other, and their",
        "numbers are not on the same footing: read that one before quoting this",
        "one as evidence the reconstruction is right.",
        "",
        "## Headline",
        "",
        "| Model | Below-surface RMSE | Below-surface r | Thermocline RMSE | Thermocline r |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, res in found:
        a = _aggregates(res["rmse"], res["corr"])
        lines.append(f"| {label} | {a['rmse_sub']:.3f} | {a['corr_sub']:.3f} | "
                     f"{a['rmse_thermo']:.3f} | {a['corr_thermo']:.3f} |")

    base = found[0]
    ba = _aggregates(base[1]["rmse"], base[1]["corr"])
    lines += ["", "## Improvement over climatology", "",
              "| Model | Below-surface | Thermocline |", "|---|---:|---:|"]
    for label, res in found[1:]:
        a = _aggregates(res["rmse"], res["corr"])
        lines.append(
            f"| {label} | {100 * (ba['rmse_sub'] - a['rmse_sub']) / ba['rmse_sub']:+.1f}% | "
            f"{100 * (ba['rmse_thermo'] - a['rmse_thermo']) / ba['rmse_thermo']:+.1f}% |")

    lines += ["", "## RMSE by depth (degC)", "",
              "Thermocline levels in bold.", "", md_table, "",
              "## Method", ""]
    for label, _ in found:
        m = _meta(stem_of.get(label, ""))
        if not m:
            continue
        lines.append(
            f"- **{label}** - trained on {m.get('train_years')}, evaluated on "
            f"{m.get('eval_years')} ({m.get('eval_split')}); "
            f"{m.get('n_training_rows') or m.get('n_training_days', 0):,} "
            f"{'sampled rows' if m.get('n_training_rows') else 'training days'}; "
            f"features: {', '.join(m.get('features', []))}.")
        if "feature_importance" in m:
            top = sorted(m["feature_importance"].items(),
                         key=lambda kv: -kv[1])[:5]
            lines.append("  - top features: " +
                         ", ".join(f"{k} {v:.3f}" for k, v in top))

    lines += ["", "Full per-depth values: `baseline_comparison.csv`.", ""]
    (REPORTS / "baseline_comparison.md").write_text("\n".join(lines), encoding="utf-8")
    log.info("wrote %s", REPORTS / "baseline_comparison.md")
    return True


# --------------------------------------------------------------------------
# dataset characterisation
# --------------------------------------------------------------------------
def _processed_years() -> dict[str, list[int]]:
    out = {}
    for split, (a, b) in SPLITS.items():
        years = [y for y in range(int(a[:4]), int(b[:4]) + 1)
                 if (DATA / f"X_{y}.npy").exists()]
        if years:
            out[split] = years
    return out


def write_dataset_report() -> bool:
    if not (DATA / "mask.npy").exists():
        log.warning("no processed data yet")
        return False

    REPORTS.mkdir(exist_ok=True)
    mask = np.load(DATA / "mask.npy")
    years = _processed_years()
    train_years = years.get("train", [])
    if not train_years:
        log.warning("no processed training years yet")
        return False

    Y = np.load(DATA / f"Y_{train_years[0]}.npy", mmap_mode="r")
    n = Y.shape[0]
    idx = np.linspace(0, n - 1, min(60, n)).astype(int)   # sample across the year

    mean_t = np.full(N_DEPTH, np.nan)
    std_t = np.full(N_DEPTH, np.nan)
    valid_frac = np.full(N_DEPTH, np.nan)
    for d in range(N_DEPTH):
        block = np.asarray(Y[idx, d])[:, mask]
        mean_t[d] = np.nanmean(block)
        std_t[d] = np.nanstd(block)
        valid_frac[d] = np.isfinite(block).mean()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(13, 6), sharey=False)

    axes[0].plot(mean_t, DEPTHS, "o-", color="#0E7C86", lw=2, ms=4)
    axes[0].fill_betweenx(DEPTHS, mean_t - std_t, mean_t + std_t,
                          color="#0E7C86", alpha=0.15)
    axes[0].set_xlabel("temperature (degC)")
    axes[0].set_ylabel("depth (m)")
    axes[0].set_title("Mean profile +/- 1 s.d.", fontsize=10)

    axes[1].plot(std_t, DEPTHS, "o-", color="#B0561A", lw=2, ms=4)
    axes[1].set_xlabel("standard deviation (degC)")
    axes[1].set_title("Variability - what a model must explain", fontsize=10)

    axes[2].plot(100 * valid_frac, DEPTHS, "o-", color="#21295C", lw=2, ms=4)
    axes[2].set_xlabel("valid ocean cells (%)")
    axes[2].set_title("Data availability - bathymetry cuts deep levels", fontsize=10)

    for ax in axes:
        ax.axhspan(50, 200, color="#B0561A", alpha=0.07)
        ax.invert_yaxis()
        ax.set_yscale("symlog", linthresh=100)
        ax.set_yticks([0, 10, 30, 50, 100, 200, 300, 500, 700, 1000])
        ax.get_yaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.grid(alpha=0.25, lw=0.6)

    fig.suptitle(f"Processed archive characterisation - {train_years[0]}, "
                 f"North Indian Ocean", fontsize=12)
    fig.tight_layout()
    fig.savefig(REPORTS / "dataset_characterisation.png", dpi=170)
    plt.close(fig)

    csv = ["depth_m,mean_temp_c,std_temp_c,valid_ocean_pct"]
    for d in range(N_DEPTH):
        csv.append(f"{DEPTHS[d]:.0f},{mean_t[d]:.3f},{std_t[d]:.3f},"
                   f"{100 * valid_frac[d]:.2f}")
    (REPORTS / "dataset_characterisation.csv").write_text("\n".join(csv) + "\n",
                                                          encoding="utf-8")

    lines = [
        "# Processed archive characterisation", "",
        f"Domain 5-30 N, 45-105 E at 0.25 deg. Grid {mask.shape[0]} x "
        f"{mask.shape[1]} = {mask.size:,} cells, of which {int(mask.sum()):,} "
        f"({100 * mask.mean():.1f}%) are ocean at the surface.", "",
        "Years processed so far:", "",
    ]
    for split, ys in years.items():
        lines.append(f"- **{split}**: {', '.join(str(y) for y in ys)}")
    lines += [
        "", "## Why the deep levels are harder than they look", "",
        "Validity is depth-dependent. The surface mask is not sufficient: the",
        "sea floor is shallower than 1000 m across much of the domain, so a",
        "large share of surface-ocean cells have no target at depth. Any loss",
        "or metric must test validity per level, not once in two dimensions.",
        "", "## Profile", "",
        "| Depth (m) | Mean (degC) | s.d. (degC) | Valid ocean (%) |",
        "|---:|---:|---:|---:|",
    ]
    for d in range(N_DEPTH):
        lines.append(f"| {DEPTHS[d]:.0f} | {mean_t[d]:.2f} | {std_t[d]:.2f} | "
                     f"{100 * valid_frac[d]:.1f} |")
    lines += [
        "", "The standard-deviation column is the one that matters for",
        "modelling: it peaks in the thermocline, which is both where the signal",
        "lives and where every baseline is weakest.", "",
    ]
    (REPORTS / "dataset_characterisation.md").write_text("\n".join(lines),
                                                         encoding="utf-8")
    log.info("wrote %s", REPORTS / "dataset_characterisation.md")
    return True


def write_progression_report() -> bool:
    """How skill has moved as training years accumulated.

    Two things change over this project: the model, and the size of the archive.
    Plotting skill against the number of training years keeps them separable -
    and makes visible that the baselines get *harder* to beat as data arrives,
    which is the honest direction for a comparison to move.
    """
    rows = load_history()
    if not rows:
        log.warning("no run history yet")
        return False

    REPORTS.mkdir(exist_ok=True)
    by_model: dict[str, list[dict]] = {}
    for r in rows:
        # ARGO rows are scored against floats on a 1 degree monthly grid, not
        # against GLORYS daily; on these axes they would read as the same
        # quantity. They stay in the run-history table below.
        if "_vs_argo" in r["model"]:
            continue
        by_model.setdefault(r["model"], []).append(r)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    label_of = {stem: lab for lab, stem in MODELS}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    for stem, runs in by_model.items():
        runs = sorted(runs, key=lambda r: r["n_train_years"])
        label = label_of.get(stem, stem)
        colour = PALETTE.get(label, "#333333")
        n = [r["n_train_years"] for r in runs]
        axes[0].plot(n, [r.get("rmse_mean_sub") for r in runs],
                     "o-", color=colour, lw=2, ms=5, label=label)
        axes[1].plot(n, [r.get("rmse_thermocline") for r in runs],
                     "o-", color=colour, lw=2, ms=5, label=label)

    for ax, title in ((axes[0], "Below-surface RMSE"),
                      (axes[1], "Thermocline RMSE (50-200 m)")):
        ax.set_xlabel("training years used")
        ax.set_ylabel("RMSE (degC)")
        ax.set_title(title, fontsize=10)
        ax.grid(alpha=0.25, lw=0.6)
        ax.legend(fontsize=8, frameon=False)
    fig.suptitle("Skill against archive size - lower is better", fontsize=12)
    fig.tight_layout()
    fig.savefig(REPORTS / "skill_progression.png", dpi=170)
    plt.close(fig)

    lines = [
        "# Run history", "",
        "Every scored run, oldest first. The years are recorded because runs",
        "made before and after a year finished ingesting are **not** comparable,",
        "however similar the numbers look.", "",
        "The **variant** column matters as much as the model name: three runs",
        "recorded as `unet` can differ in their bottleneck, and without it they",
        "are indistinguishable here.", "",
        "| Recorded (UTC) | Model | Stage | Variant | Train yrs | Eval | Below-surf RMSE | Thermocline RMSE |",
        "|---|---|---|---|---:|---|---:|---:|",
    ]
    for r in rows:
        ev = r.get("eval_years") or []
        span = f"{ev[0]}-{ev[-1]}" if ev else "?"
        lines.append(
            f"| {r.get('recorded_at', '?')} | {r['model']} | "
            f"{r.get('stage') or '-'} | {r.get('variant') or '-'} | "
            f"{r.get('n_train_years', 0)} | {span} | "
            f"{r.get('rmse_mean_sub', float('nan')):.3f} | "
            f"{r.get('rmse_thermocline', float('nan')):.3f} |")

    # Keyed by variant, not by model name. Three architecture arms all record
    # as "unet", so keying by the name would let the most recent arm stand in
    # for the headline model in the comparability check - and the arms are
    # deliberately different, so "the latest unet" is not a meaningful thing.
    latest: dict[str, dict] = {}
    for r in rows:
        latest[r.get("variant") or r["model"]] = r
    if not comparable(list(latest.values())):
        lines += ["",
                  "> **Warning:** the latest run of each model did not use the",
                  "> same years. Rerun them together before quoting a comparison."]
    lines.append("")
    (REPORTS / "run_history.md").write_text("\n".join(lines), encoding="utf-8")
    log.info("wrote %s", REPORTS / "run_history.md")
    return True




# --------------------------------------------------------------------------
# ARGO validation (Gap 2)
# --------------------------------------------------------------------------
# Deliberately a separate report from the baseline ladder. Those numbers are
# scored against GLORYS on the 0.25 deg grid daily; these are scored against
# floats on ARGO's 1 deg grid monthly. Putting them in one table would imply a
# comparability that is not there - the two answer different questions, and
# only this one is an observation.
ARGO_MODELS = [
    ("GLORYS (target)", "glorys"),
    ("Climatology (floor)", "climatology"),
    ("U-Net (Stage B)", "unet"),
]

# Short name -> display name. The first is the headline: INCOIS is the in-situ
# product SIH26066 names. RG is the product this project validated against
# first, kept as a cross-check.
ARGO_SOURCES = [
    ("incois", "INCOIS gridded ARGO"),
    ("rg", "Roemmich-Gilson"),
]

ARGO_PALETTE = {
    "GLORYS (target)": "#7A4E8C",
    "Climatology (floor)": "#B0561A",
    "U-Net (Stage B)": "#21295C",
}

ARGO_AGGS = ("rmse_mean_sub", "corr_mean_sub", "rmse_thermocline", "corr_thermocline")


def _relative(path: str | None) -> str:
    """Repo-relative, so a committed report does not carry someone's home dir."""
    if not path:
        return "unknown"
    try:
        return Path(path).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _load_argo(source: str) -> list[tuple[str, dict, dict]]:
    """(label, arrays, metadata) for every model scored against `source`.

    Reads only `argo_<source>_<stem>` - files named without a source predate
    the INCOIS switch and are never mixed into a table.
    """
    out = []
    for label, stem in ARGO_MODELS:
        name = f"argo_{source}_{stem}"
        npz = RESULTS / f"{name}.npz"
        if not npz.exists():
            continue
        with np.load(npz) as z:
            arrays = {k: z[k] for k in z.files}
        meta_p = RESULTS / f"{name}.json"
        meta = {}
        if meta_p.exists():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
        out.append((label, arrays, meta))
    return out


def _argo_aggs(arrays: dict, meta: dict) -> dict:
    """The four headline aggregates: as recorded, else recomputed from the curves."""
    a = _aggregates(arrays["rmse"], arrays["corr"])
    fallback = {"rmse_mean_sub": a["rmse_sub"], "corr_mean_sub": a["corr_sub"],
                "rmse_thermocline": a["rmse_thermo"], "corr_thermocline": a["corr_thermo"]}
    return {k: float(meta.get(k, fallback[k])) for k in ARGO_AGGS}


def _with_spread(meta: dict, key: str, value: float) -> str:
    sd = (meta.get("spread") or {}).get(key)
    if sd is not None and len(meta.get("seeds") or []) > 1:
        return f"{value:.3f} ± {sd:.3f}"
    return f"{value:.3f}"


def _label(label: str, meta: dict) -> str:
    n = len(meta.get("seeds") or [])
    return f"{label}, {n} seeds" if n > 1 else label


def _ordering(aggs: dict[str, dict], key: str) -> tuple[str, ...]:
    return tuple(sorted(aggs, key=lambda lab: aggs[lab][key]))


def argo_figure(found: list[tuple[str, dict, dict]], path: Path, product: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 6.8), sharey=True)
    for label, res, meta in found:
        colour = ARGO_PALETTE.get(label, "#333333")
        style = "o--" if label.startswith("GLORYS") else "o-"
        axes[0].plot(res["rmse"], DEPTHS, style, color=colour, lw=2, ms=4,
                     label=_label(label, meta))
        axes[1].plot(res["corr"], DEPTHS, style, color=colour, lw=2, ms=4,
                     label=_label(label, meta))

    for ax, xlabel in ((axes[0], "RMSE (degC)  - lower is better"),
                       (axes[1], "Correlation  - higher is better")):
        ax.axhspan(50, 200, color="#B0561A", alpha=0.07)
        ax.invert_yaxis()
        ax.set_yscale("symlog", linthresh=100)
        ax.set_yticks([0, 10, 30, 50, 100, 200, 300, 500, 700, 1000])
        ax.get_yaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_xlabel(xlabel)
        ax.grid(alpha=0.25, lw=0.6)
    axes[0].set_ylabel("depth (m)")
    axes[0].legend(fontsize=9, frameon=False)
    axes[1].text(axes[1].get_xlim()[0], 125, " thermocline", va="center",
                 fontsize=8, color="#B0561A")

    months = next((m.get("matched_months") for _, _, m in found if m), None)
    span = next(((m.get("first_month"), m.get("last_month"))
                 for _, _, m in found if m.get("first_month")), None)
    sub = f"{months} matched months" if months else "matched months"
    if span:
        sub += f", {span[0]} to {span[1]}"
    fig.suptitle(f"Validated against {product}\n"
                 f"North Indian Ocean, on its 1 deg grid - {sub}", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)
    log.info("figure -> %s", path)


def _argo_sidecar(product: str, meta: dict, unet_meta: dict, path: Path,
                  found: list[tuple[str, dict, dict]] | None = None) -> None:
    """What the CSV beside it is a measurement *of*.

    The API serves these numbers to the viewer, and a skill figure without its
    reference product, its period and its scope is a number a reader will
    reasonably assume is the error at the point they clicked. The CSV has no
    room for that, so it travels here.

    It also carries the two aggregates this project actually defends -
    below-surface and thermocline, defined in `evaluate.py` - because a viewer
    left to aggregate the per-depth column itself will invent a third one. A
    flat mean over fifteen levels appears in no report here and cannot be
    regenerated; a mean of *signed* bias is worse still, since +1.5 degC at
    100 m partly cancels -0.3 at 1000 m and the result describes nothing.

    And the provenance: the cleaning counts, the axis-orientation check and the
    masking sensitivity. All of it is already recorded per model in `results/`;
    none is recomputed here. `results/` is gitignored and dockerignored, so
    `reports/` is the only place it can reach a deployed API.
    """
    aggregates = None
    if found:
        aggregates = {
            "definition": {
                "below_surface": ("mean over the 14 levels below 0 m; 0 m is excluded "
                                  "because the SST input very nearly determines it"),
                "thermocline": "mean over 50-200 m inclusive",
            },
            "models": {},
        }
        for label, arrays, m in found:
            entry = dict(_argo_aggs(arrays, m))
            n = len(m.get("seeds") or [])
            if n > 1:
                entry["seeds"] = n
                entry["spread"] = dict(m.get("spread") or {})
            aggregates["models"][label] = entry

    provenance = {k: unet_meta[k] for k in ("cleaning", "orientation_r_5m", "sensitivity",
                                            "scoring_event") if unet_meta.get(k)}
    provenance["regenerate"] = "python -m okeanos.validate_argo && python -m okeanos.report"

    path.write_text(json.dumps({
        "product": product,
        "source": meta.get("argo_description"),
        "scope": "basin-wide",
        "eval_split": meta.get("eval_split"),
        "matched_months": meta.get("matched_months"),
        "first_month": meta.get("first_month"),
        "last_month": meta.get("last_month"),
        "seeds": len(unet_meta.get("seeds") or []),
        "note": ("Basin-wide skill against independent gridded ARGO over the "
                 "matched months. Not the error at any particular point."),
        "aggregates": aggregates,
        "provenance": provenance,
    }, indent=2) + "\n", encoding="utf-8")


def _argo_csv(found: list[tuple[str, dict, dict]], path: Path) -> None:
    """Per-depth table. The column names are a contract: the API's /validation
    and `okeanos.variance` read `<label>_rmse` from the headline file."""
    csv = ["depth_m," + ",".join(f"{lab}_rmse,{lab}_bias,{lab}_corr"
                                 for lab, _, _ in found)]
    for i, d in enumerate(DEPTHS):
        row = [f"{d:.0f}"]
        for _, res, _ in found:
            row += [f"{res['rmse'][i]:.4f}", f"{res['bias'][i]:.4f}",
                    f"{res['corr'][i]:.4f}"]
        csv.append(",".join(row))
    path.write_text("\n".join(csv) + "\n", encoding="utf-8")


def _depth_table(found, key: str, fmt: str, title: str, note: list[str]) -> list[str]:
    lines = ["", f"## {title}", "", *note, "",
             "| Depth (m) | " + " | ".join(f"{lab} {key}" for lab, _, _ in found) + " |",
             "|---:|" + "---:|" * len(found)]
    for i, d in enumerate(DEPTHS):
        cells = " | ".join(format(res[key][i], fmt) for _, res, _ in found)
        depth = f"**{d:.0f}**" if 50.0 <= d <= 200.0 else f"{d:.0f}"
        lines.append(f"| {depth} | {cells} |")
    return lines


def write_argo_report() -> bool:
    by_source = {src: _load_argo(src) for src, _ in ARGO_SOURCES}
    scored = [src for src, _ in ARGO_SOURCES if by_source[src]]
    if not scored:
        log.info("no results/argo_<source>_*.npz; skipping the ARGO report "
                 "(run python -m okeanos.validate_argo)")
        return False

    head = scored[0]
    found = by_source[head]
    names = dict(ARGO_SOURCES)
    meta = next((m for _, _, m in found if m), {})
    product = meta.get("argo_description") or names[head]
    aggs = {label: _argo_aggs(res, m) for label, res, m in found}
    metas = {label: m for label, _, m in found}

    argo_figure(found, REPORTS / "argo_validation.png", names[head])

    lines = [
        "# Validation against independent ARGO observations",
        "",
        "The problem statement asks for this twice, and it is the one number",
        "here that is not circular: held-out years of GLORYS are held-out years",
        "of the *training target*, not observations.",
        "",
        f"**Reference: {product}.**",
        "",
    ]
    if head != "incois":
        lines += [
            "> **INCOIS has not been scored**, so this page shows the cross-check",
            "> product instead. SIH26066 names INCOIS gridded ARGO as its in-situ",
            "> dataset; run `python -m okeanos.validate_argo` before quoting this.",
            "",
        ]
    lines += [
        "**Do not read these against `baseline_comparison.md`.** Those are daily,",
        "0.25 degree, scored against GLORYS; these are monthly, 1 degree, scored",
        "against floats. Aggregating our output up to the float grid is the",
        "honest direction - it never invents resolution the observations do not",
        "have - but it also smooths, so the absolute numbers are not comparable.",
        "",
    ]
    if meta.get("matched_months"):
        lines += [
            f"**{meta['matched_months']} matched months**, "
            f"{meta.get('first_month', '?')} to {meta.get('last_month', '?')}, "
            f"on the `{meta.get('eval_split', '?')}` split. Month against matching",
            "month - not climatology against climatology, which compared our",
            "2020-21 years against a 2004-2018 mean and produced the retracted",
            "result where climatology beat the reanalysis.",
            "",
        ]

    cleaning = meta.get("cleaning") or {}
    if head == "incois" and cleaning.get("max_rel_error") is not None:
        lines += [
            "**Scored only where the floats determine the value.** A variational",
            "analysis returns a number in every cell, observed or not, and INCOIS",
            "fills cells no float reaches - the Persian Gulf, the Andaman Sea, the",
            "shelves. The product's own relative analysis error (`TERR`: 0 where",
            "observations fix the value, 1 where only the first guess does) marks",
            f"them, and values above **{cleaning['max_rel_error']}** are excluded - the",
            "relaxed of DIVA's two default thresholds, the one SeaDataNet and EMODnet",
            "publish climatologies masked at for the same reason. It was fixed",
            "from that convention before any model was scored, and the section",
            "below shows what changes without it.",
            "",
        ]

    lines += [
        "## Headline",
        "",
        "| Model | Below-surface RMSE | Below-surface r | Thermocline RMSE | Thermocline r |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, _, m in found:
        a = aggs[label]
        lines.append(
            f"| {_label(label, m)} | {_with_spread(m, 'rmse_mean_sub', a['rmse_mean_sub'])} | "
            f"{_with_spread(m, 'corr_mean_sub', a['corr_mean_sub'])} | "
            f"{_with_spread(m, 'rmse_thermocline', a['rmse_thermocline'])} | "
            f"{_with_spread(m, 'corr_thermocline', a['corr_thermocline'])} |")

    rg_aggs = {label: _argo_aggs(res, m) for label, res, m in by_source.get("rg", [])}
    if "Climatology (floor)" in aggs and "U-Net (Stage B)" in aggs:
        c, u = aggs["Climatology (floor)"], aggs["U-Net (Stage B)"]
        lines += ["", "## The floor", ""]
        if c["rmse_mean_sub"] < u["rmse_mean_sub"]:
            lines += [
                "**Climatology is the closest row.** A day-of-year mean of the training",
                f"target - no surface information at all - scores {c['rmse_mean_sub']:.3f}",
                f"below the surface where the network scores {u['rmse_mean_sub']:.3f}, and",
                f"{c['rmse_thermocline']:.3f} against {u['rmse_thermocline']:.3f} in the "
                "thermocline.",
                "",
                "A monthly analysis of sparse floats on a 1 degree grid carries little of",
                "the day-to-day and mesoscale variability that the network and GLORYS",
                "both represent, and leans on its first guess where floats are sparse.",
                "A reference like that rewards smoothness, and a ten-year day-of-year",
                "mean is the smoothest field in this table - the same effect",
                "`argo_final_table.md` measures between the network and GLORYS. So this",
                "comparison cannot show that the network adds skill beyond climatology.",
                "The daily 0.25 degree comparison is where that is measured",
                "(`baseline_comparison.md`, `held_out_2022.md`), with its own caveat",
                "that it is scored against the training target.",
                "",
            ]
        rg_floor = rg_aggs.get("Climatology (floor)", {}).get("rmse_mean_sub")
        now = f", where the correctly fitted floor scores {rg_floor:.3f}" if rg_floor else ""
        lines += [
            "**Until 11 September 2026 this row was broken.** The floor was fitted on",
            "every fourth day of each training year, which on 365-day years is the",
            "same 92 days-of-year every year; the other 274 fell through to a flat",
            "annual mean, so most of each month's climatology had no seasonal cycle.",
            f"It scored 0.965 against Roemmich-Gilson{now}, and the network's 19%",
            "margin over climatology against floats, quoted until then, was that",
            "bug. The row now reproduces the ladder's floor exactly: 0.951 against",
            "GLORYS on validation.",
        ]

    if "GLORYS (target)" in aggs and "U-Net (Stage B)" in aggs:
        g = aggs["GLORYS (target)"]["rmse_mean_sub"]
        u = aggs["U-Net (Stage B)"]["rmse_mean_sub"]
        lines += ["", "## The network against its own target", ""]
        if u < g:
            lines += [
                f"The network is {u:.3f} where GLORYS is {g:.3f}. This was once",
                "described as impossible - a *ceiling* - on the reasoning that a",
                "model trained on GLORYS cannot be closer to the floats than GLORYS",
                "is. That reasoning is wrong. A model learns the part of GLORYS",
                "predictable from surface fields and discards the rest, and the",
                "discarded part is disproportionately GLORYS's own disagreement with",
                "the floats. Being smoother pushes the same way against a 1 degree",
                "monthly reference: `argo_final_table.md` holds the roughness-matched",
                "control, which re-scores GLORYS smoothed to the network's own",
                "grid-scale gradient. Read it before quoting this margin.",
            ]
        else:
            lines += [
                "Against this reference the network does not score below its",
                f"target: {u:.3f} against GLORYS's {g:.3f}.",
            ]

    sens = meta.get("sensitivity") or {}
    if sens:
        tags = [("headline", f"relative error <= {cleaning.get('max_rel_error')} (headline)")]
        tags += [(t, t.replace("rel_error<=", "relative error <= ")) for t in sens]
        table = {"headline": aggs, **sens}
        lines += [
            "",
            "## Does it depend on where INCOIS is trusted?",
            "",
            "The same predictions against the same product under three masks.",
            "Absolute values move because the cells move; what matters is",
            "whether the rows change order.",
            "",
            "| Mask | " + " | ".join(f"{lab} below-surf" for lab, _ in ARGO_MODELS) +
            " | " + " | ".join(f"{lab} thermo" for lab, _ in ARGO_MODELS) + " |",
            "|---|" + "---:|" * (2 * len(ARGO_MODELS)),
        ]
        def cell(row: dict, lab: str, key: str) -> str:
            v = row[lab][key]
            sd = (row[lab].get("spread") or {}).get(key)
            if sd is None and lab in metas and row is aggs:
                sd = (metas[lab].get("spread") or {}).get(key)
            return f"{v:.3f} ± {sd:.3f}" if sd is not None and np.isfinite(sd) else f"{v:.3f}"

        orders = {}
        for tag, name in tags:
            row = table[tag]
            if not all(lab in row for lab, _ in ARGO_MODELS):
                continue
            cells = [cell(row, lab, "rmse_mean_sub") for lab, _ in ARGO_MODELS]
            cells += [cell(row, lab, "rmse_thermocline") for lab, _ in ARGO_MODELS]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
            orders[name] = (_ordering(row, "rmse_mean_sub"), _ordering(row, "rmse_thermocline"))
        distinct = set(orders.values())
        lines.append("")
        if len(distinct) == 1:
            below, thermo = next(iter(distinct))
            lines.append(
                f"**The ordering is the same under every mask**: below the surface "
                f"{' < '.join(below)}; in the thermocline {' < '.join(thermo)}.")
        else:
            lines.append("**The ordering changes with the mask**, so the headline "
                         "depends on where INCOIS is trusted:")
            for name, (below, thermo) in orders.items():
                lines.append(f"- {name}: below-surface {' < '.join(below)}; "
                             f"thermocline {' < '.join(thermo)}")

        # Against the floor, in units of the network's own seed spread - the
        # only noise estimate a three-seed result has.
        margins = []
        for tag, name in tags:
            row = table[tag]
            un, cl = row.get("U-Net (Stage B)"), row.get("Climatology (floor)")
            if not (un and cl):
                continue
            spread = un.get("spread") or (metas.get("U-Net (Stage B)", {}).get("spread")
                                          if row is aggs else None) or {}
            sd = spread.get("rmse_mean_sub")
            if sd is None or not np.isfinite(sd) or sd <= 0:
                continue
            d = cl["rmse_mean_sub"] - un["rmse_mean_sub"]
            margins.append(f"- {name}: the network {'leads' if d > 0 else 'trails'} "
                           f"climatology by {abs(d):.3f} below the surface, "
                           f"{abs(d) / sd:.1f} seed standard deviations")
        if margins:
            lines += ["", "Against the floor, scaled by the network's seed spread:", "",
                      *margins, "",
                      "Around two is where a three-seed difference starts to be weak",
                      "evidence. This is a scale, not a significance test."]

    if head == "incois" and by_source.get("rg"):
        rg = {label: _argo_aggs(res, m) for label, res, m in by_source["rg"]}
        rg_meta = {label: m for label, _, m in by_source["rg"]}
        both = [lab for lab, _ in ARGO_MODELS if lab in aggs and lab in rg]
        lines += [
            "",
            "## Cross-check against Roemmich-Gilson",
            "",
            "A second objective analysis of largely the same floats - optimal",
            "interpolation where INCOIS is variational, and on its own coverage,",
            "so the cells differ. Compare orderings, not absolute values. It",
            "matters here because most of the network's apparent advantage over",
            "GLORYS against floats was traced to smoothness, and smoothness is",
            "exactly what two mapping methods disagree on.",
            "",
            "| Model | INCOIS below-surf | RG below-surf | INCOIS thermo | RG thermo |",
            "|---|---:|---:|---:|---:|",
        ]
        for lab in both:
            lines.append(
                f"| {lab} | {_with_spread(metas[lab], 'rmse_mean_sub', aggs[lab]['rmse_mean_sub'])} | "
                f"{_with_spread(rg_meta[lab], 'rmse_mean_sub', rg[lab]['rmse_mean_sub'])} | "
                f"{_with_spread(metas[lab], 'rmse_thermocline', aggs[lab]['rmse_thermocline'])} | "
                f"{_with_spread(rg_meta[lab], 'rmse_thermocline', rg[lab]['rmse_thermocline'])} |")
        sub_i = {lab: aggs[lab] for lab in both}
        sub_r = {lab: rg[lab] for lab in both}
        lines.append("")
        for key, what in (("rmse_mean_sub", "below the surface"),
                          ("rmse_thermocline", "in the thermocline")):
            oi, orr = _ordering(sub_i, key), _ordering(sub_r, key)
            if oi == orr:
                lines.append(f"- {what}: **the two products agree** - {' < '.join(oi)}.")
            else:
                lines.append(f"- {what}: **the two products disagree** - INCOIS "
                             f"{' < '.join(oi)}; RG {' < '.join(orr)}.")
        if "GLORYS (target)" in both and "U-Net (Stage B)" in both:
            def margin(t):
                g, u = t["GLORYS (target)"]["rmse_mean_sub"], t["U-Net (Stage B)"]["rmse_mean_sub"]
                return 100.0 * (g - u) / g
            lines.append(
                f"- network against GLORYS, below the surface: {margin(sub_i):+.1f}% "
                f"against INCOIS, {margin(sub_r):+.1f}% against RG (positive means the "
                "network is closer to the floats).")
        _argo_csv(by_source["rg"], REPORTS / "argo_validation_rg.csv")
        argo_figure(by_source["rg"], REPORTS / "argo_validation_rg.png", names["rg"])

    unet_meta = metas.get("U-Net (Stage B)", {})
    seeds = unet_meta.get("seeds") or []
    if seeds:
        lines += [
            "",
            "## The network, seed by seed",
            "",
            "Every frozen seed is scored; none is chosen. The headline row is their",
            "mean, with the standard deviation across seeds.",
            "",
            "| Seed | Checkpoint | Below-surface RMSE | Thermocline RMSE |",
            "|---:|---|---:|---:|",
        ]
        for s in seeds:
            lines.append(f"| {s.get('seed')} | `{s.get('checkpoint_sha')}` | "
                         f"{s['rmse_mean_sub']:.4f} | {s['rmse_thermocline']:.4f} |")

    shallowest = ("INCOIS's shallowest level is 5 m" if head == "incois"
                  else "RG's shallowest pressure bin is 2.5 dbar")
    lines += _depth_table(found, "rmse", ".3f", "RMSE by depth (degC)", [
        "Thermocline levels in bold. The 0 m row is `nan` for every model, and",
        f"that is the observations talking: {shallowest}, and filling 0 m would",
        "be extrapolation. The aggregates above exclude that level regardless.",
    ])
    lines += _depth_table(found, "bias", "+.3f", "Bias by depth (degC)", [
        "Positive is warm. Reported because an RMSE column alone hides a",
        "systematic offset.",
    ])

    lines += ["", "## Provenance", "", f"- Reference: {product}"]
    if head == "incois" and cleaning:
        lines.append(
            f"- Cleaning over the whole record: {cleaning.get('undeclared_fill', 0):,} "
            "undeclared-fill values (|T| >= 100) and "
            f"{cleaning.get('non_physical', 0):,} outside "
            f"{cleaning.get('physical_range')} degC removed; "
            f"{cleaning.get('unsupported', 0):,} above relative error "
            f"{cleaning.get('max_rel_error')} masked. `okeanos.argo_incois` has why.")
    orient = meta.get("orientation_r_5m")
    if isinstance(orient, dict) and orient:
        lines.append("- Orientation check at 5 m against GLORYS: " + ", ".join(
            f"{k} r = {v:.3f}" for k, v in orient.items()))
    if meta.get("scoring_event"):
        lines.append(f"- Scoring event `{meta['scoring_event']}`")
    lines += [
        f"- Inputs: `{_relative(meta.get('data_dir'))}`",
        "- Regenerate: `python -m okeanos.validate_argo` and "
        "`python -m okeanos.validate_argo --source rg`, then `python -m okeanos.report`",
        "",
    ]

    _argo_csv(found, REPORTS / "argo_validation.csv")
    _argo_sidecar(names[head], meta, metas.get("U-Net (Stage B)", {}),
                  REPORTS / "argo_validation.json", found)
    (REPORTS / "argo_validation.md").write_text("\n".join(lines), encoding="utf-8")
    log.info("wrote %s", REPORTS / "argo_validation.md")
    return True


# --------------------------------------------------------------------------
# the held-out year
# --------------------------------------------------------------------------
def write_held_out_report() -> bool:
    """The 2022 table, rebuilt from history.jsonl rather than transcribed.

    The headline number has to regenerate like every other number here. It is
    built from the append-only history rather than from `results/`, because the
    per-depth arrays for the baselines on test were overwritten when they were
    re-scored on val to restore the comparison table - the aggregates survived
    only because history is append-only. That is now prevented (the baselines
    write split-suffixed files), but this report deliberately depends on the
    durable record rather than on files that can be clobbered.
    """
    rows = [r for r in load_history() if r.get("eval_split") == "test"]
    if not rows:
        log.info("no test rows in history; skipping the held-out report")
        return False

    order = ["climatology", "ridge", "gbm", "unet"]
    names = {"climatology": "Climatology", "ridge": "Ridge",
             "gbm": "Gradient boosting", "unet": "U-Net"}
    by_model: dict[str, list[dict]] = {}
    for r in rows:
        by_model.setdefault(str(r.get("model")), []).append(r)

    years = sorted({y for r in rows for y in (r.get("eval_years") or [])})
    event = next((r.get("scoring_event") for r in rows if r.get("scoring_event")),
                 None)

    lines = [
        "# The held-out year",
        "",
        f"**{', '.join(str(y) for y in years)}, scored once.** Every model here was "
        "fitted on 2010-2019 only, and the network's normalisation came from "
        "inside its checkpoints and was never recomputed.",
        "",
    ]
    if event:
        lines += [
            f"The network's three seeds were scored in one invocation, event "
            f"`{event}` - all three before any result was visible, so there was "
            "no opportunity to look and choose. `okeanos.score` refuses a second "
            "scoring of this split.",
            "",
        ]
    lines += [
        "| model | n | below-surface | thermocline |",
        "|---|---:|---|---|",
    ]

    agg: dict[str, tuple[float, float, float, float]] = {}
    for key in order:
        rs = by_model.get(key) or []
        if not rs:
            continue
        sub = np.array([r["rmse_mean_sub"] for r in rs], dtype="float64")
        th = np.array([r["rmse_thermocline"] for r in rs], dtype="float64")
        n = len(rs)
        if n > 1:
            s_sd, t_sd = sub.std(ddof=1), th.std(ddof=1)
            cell_s = f"**{sub.mean():.4f} ± {s_sd:.4f}**"
            cell_t = f"**{th.mean():.4f} ± {t_sd:.4f}**"
        else:
            s_sd = t_sd = float("nan")
            cell_s, cell_t = f"{sub.mean():.4f}", f"{th.mean():.4f}"
        agg[key] = (sub.mean(), s_sd, th.mean(), t_sd)
        lines.append(f"| {names[key]} | {n} | {cell_s} | {cell_t} |")

    if "unet" in agg and "climatology" in agg:
        u, u_sd, ut, ut_sd = agg["unet"]
        c, _, ct, _ = agg["climatology"]
        lines += [
            "",
            "## Against the floor",
            "",
            f"The network improves on day-of-year climatology by "
            f"**{(c - u) / c * 100:.1f}%** below the surface and "
            f"**{(ct - ut) / ct * 100:.1f}%** in the thermocline. That is the "
            "claim this project can make without qualification.",
        ]

    if "unet" in agg and "gbm" in agg:
        u, u_sd, ut, ut_sd = agg["unet"]
        g, _, gt, _ = agg["gbm"]
        lines += [
            "",
            "## Against gradient boosting",
            "",
            "| | gradient boosting | U-Net | difference |",
            "|---|---:|---:|---|",
            f"| below-surface | {g:.4f} | {u:.4f} | "
            f"{'GBM' if g < u else 'U-Net'} ahead by {abs(u - g):.4f} "
            f"({abs(u - g) / u_sd:.1f} of the network's seed sd) |",
            f"| thermocline | {gt:.4f} | {ut:.4f} | "
            f"{'GBM' if gt < ut else 'U-Net'} ahead by {abs(ut - gt):.4f} "
            f"({abs(ut - gt) / ut_sd:.1f} sd) |",
            "",
            "**Neither difference is larger than the network's own spread across "
            "seeds.** On the held-out year the two methods are level. The "
            "thermocline margin was 3.5% on validation and did not replicate at "
            "that size.",
            "",
            "The comparison is also not on equal information: the regressors "
            "receive latitude, longitude and annual harmonics that the network "
            "never sees. That asymmetry favours the baseline and was never "
            "resolved.",
        ]

    lines += [
        "",
        "## Provenance",
        "",
        "- Regenerate: `python -m okeanos.report`",
        "- Source: `results/history.jsonl`, append-only",
        "- Frozen configuration and the exact command: `docs/FREEZE.md`",
        "",
    ]

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "held_out_2022.md").write_text("\n".join(lines), encoding="utf-8")
    log.info("wrote %s", REPORTS / "held_out_2022.md")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dataset-only", action="store_true")
    ap.add_argument("--baselines-only", action="store_true")
    args = ap.parse_args()

    if not args.baselines_only:
        write_dataset_report()
    if not args.dataset_only:
        write_baseline_report()
        write_argo_report()
        write_held_out_report()
        write_progression_report()
        write_training_curve()


if __name__ == "__main__":
    main()
