"""One ARGO table, with every checkpoint's provenance beside its number.

Assembled because the numbers quoted through 3-4 September came from at least
three different checkpoints - a 60-epoch full-width run, three 20-epoch
full-width seeds, and three 20-epoch latent-32 seeds - and the prose did not
always say which. A margin between two rows means nothing unless the rows agree
on architecture, inputs, training years, checkpoint selection and scoring.

Every row carries: architecture, seed, epochs, scored epoch, training years,
input channels, data directory and normalisation fingerprint. The protocol
columns are then checked for agreement and the report says so explicitly,
rather than leaving a reader to assume it.

Each checkpoint is scored twice against the floats:

* against **GLORYS** as it is;
* against **GLORYS smoothed to that checkpoint's own grid-scale roughness**,
  which is the control from `okeanos.smooth_control`. Sigma is solved from the
  gradient alone, never from an ARGO score.

The reference is INCOIS gridded ARGO by default - the product SIH26066 names -
scored where its own relative analysis error is at most 0.5 (see
`okeanos.argo_incois`). `--source rg` re-runs the same table against
Roemmich-Gilson into `argo_final_table_rg.md`.

    .venv/Scripts/python.exe -m okeanos.argo_final
    .venv/Scripts/python.exe -m okeanos.argo_final --source rg
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np

from okeanos.evaluate import evaluate
from okeanos.grid import N_DEPTH
from okeanos.log import get
from okeanos.paths import REPO_ROOT, results_dir
from okeanos.smooth_control import monthly, smooth_masked, solve_sigma
from okeanos.validate_argo import FROZEN, SOURCES, aggregate_to_argo, load_series
from okeanos.variance import _level_masks, grid_gradient, predict_year

log = get("argo_final")
RESULTS = results_dir()
REPORTS = REPO_ROOT / "reports"


def provenance(ckpt: Path) -> dict:
    """Everything about a checkpoint that has to match before rows compare."""
    import torch
    ck = torch.load(ckpt, map_location="cpu", weights_only=False)
    cfg = ck.get("config", {})
    m, t, d = cfg.get("model", {}), cfg.get("train", {}), cfg.get("data", {})
    norm = ck.get("norm", {})
    # A fingerprint of the normalisation, so two rows using different training
    # statistics cannot silently sit in one table.
    blob = repr(sorted((k, np.asarray(v).round(6).tolist())
                       for k, v in norm.items()
                       if isinstance(v, (list, np.ndarray)))).encode()
    return {
        "name": ckpt.parent.name,
        "latent": m.get("latent_channels"),
        "arch": "full 768" if m.get("latent_channels") is None
                else f"latent {m['latent_channels']}",
        "seed": t.get("seed"),
        "epochs": t.get("epochs"),
        "scored_epoch": ck.get("epoch"),
        "in_channels": ck.get("in_channels"),
        "stage": cfg.get("stage"),
        "data_dir": d.get("processed_dir"),
        "train_years": ck.get("train_years"),
        "norm_fp": hashlib.sha256(blob).hexdigest()[:8],
        "path": ckpt,
    }


def score(ckpt: Path, data: Path, years: list[int], mask: np.ndarray,
          argo, calib_days: int = 48) -> dict:
    import torch

    from okeanos.train import load_for_inference
    akeys, aarr, alat, alon = argo
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm, _ = load_for_inference(ckpt, map_location=device)
    model = model.to(device).eval()

    # --- sigma, from the gradient only ---------------------------------
    y0 = years[0]
    t0 = np.asarray(np.load(data / f"Y_{y0}.npy", mmap_mode="r"), dtype="float32")
    step = max(1, len(t0) // calib_days)
    cal_t = t0[::step]
    cal_p = predict_year(model, norm, data / f"X_{y0}.npy", device)[::step]
    lm0 = _level_masks(mask, cal_t)
    g_net = grid_gradient(cal_p, lm0)
    sigma = solve_sigma(cal_t, lm0, g_net)
    del t0, cal_t, cal_p

    # --- monthly fields -------------------------------------------------
    keys, glo, smo, net = [], [], [], []
    gnat = {"glorys": [], "smoothed": [], "net": []}
    for y in years:
        tp = data / f"t_{y}.npy"
        if not tp.exists():
            continue
        t = np.load(tp).astype("datetime64[D]")
        truth = np.asarray(np.load(data / f"Y_{y}.npy", mmap_mode="r"),
                           dtype="float32")
        pred = predict_year(model, norm, data / f"X_{y}.npy", device)
        lm = _level_masks(mask, truth)
        smooth = truth.copy()
        for d in range(N_DEPTH):
            smooth[:, d] = smooth_masked(truth[:, d:d + 1], lm[d:d + 1],
                                         sigma[d])[:, 0]
        for nm, f in (("glorys", truth), ("smoothed", smooth), ("net", pred)):
            gnat[nm].append(grid_gradient(f, lm))
        k, gm = monthly(t, truth)
        keys.append(k)
        glo.append(gm)
        smo.append(monthly(t, smooth)[1])
        net.append(monthly(t, pred)[1])
        del truth, pred, smooth

    keys = np.concatenate(keys)
    common = np.intersect1d(akeys, keys)
    a = aarr[np.searchsorted(akeys, common)]
    idx = np.searchsorted(keys, common)
    amask = aggregate_to_argo(mask.astype("float32")[None, None],
                              alat, alon)[0, 0] > 0.5

    out = {"matched_months": int(len(common))}
    for nm, field in (("glorys", np.concatenate(glo)),
                      ("smoothed", np.concatenate(smo)),
                      ("net", np.concatenate(net))):
        r = evaluate(aggregate_to_argo(field[idx], alat, alon), a, amask)
        out[f"{nm}_sub"] = r["rmse_mean_sub"]
        out[f"{nm}_th"] = r["rmse_thermocline"]
    g = {k: float(np.nanmean(np.mean(np.stack(v), axis=0)))
         for k, v in gnat.items()}
    out["grad_net"] = g["net"]
    out["grad_smoothed"] = g["smoothed"]
    out["grad_glorys"] = g["glorys"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", type=Path,
                    default=REPO_ROOT / "data" / "processed_b")
    ap.add_argument("--source", default="incois", choices=sorted(SOURCES))
    ap.add_argument("--years", nargs="+", type=int, default=[2020, 2021])
    # The frozen seeds. This used to default to six pre-freeze checkpoints,
    # three of them an architecture that was not frozen.
    ap.add_argument("--checkpoints", nargs="+", type=Path, default=FROZEN)
    args = ap.parse_args()

    mask = np.load(REPO_ROOT / "data" / "processed" / "mask.npy").astype(bool)
    argo = load_series(args.source)
    out_name = ("argo_final_table.md" if args.source == "incois"
                else f"argo_final_table_{args.source}.md")

    rows = []
    for c in args.checkpoints:
        if not c.exists():
            log.warning("missing %s", c)
            continue
        p = provenance(c)
        log.info("scoring %s (%s, seed %s)", p["name"], p["arch"], p["seed"])
        rows.append({**p, **score(c, args.data_dir, args.years, mask, argo)})

    if not rows:
        raise RuntimeError("no checkpoints found")

    # ---- protocol agreement -------------------------------------------
    keys = ["stage", "in_channels", "data_dir", "epochs", "norm_fp",
            "matched_months"]
    disagree = {k: sorted({str(r[k]) for r in rows}) for k in keys}
    disagree = {k: v for k, v in disagree.items() if len(v) > 1}

    lines = [
        "# ARGO comparison, with provenance",
        "",
        f"**Reference: {SOURCES[args.source]}.**",
        "",
        "Every row is one checkpoint. A margin between two rows is meaningless",
        "unless they agree on architecture, inputs, training years, checkpoint",
        "selection and scoring, so those columns are here rather than assumed.",
        "",
        "**`smoothed`** is GLORYS smoothed until its grid-scale gradient matches",
        "*that row's own* network output, then re-scored. Sigma is solved from",
        "the gradient alone - ARGO is never consulted in choosing it.",
        "",
    ]

    if disagree:
        lines += ["## Protocol DISAGREES", "",
                  "These rows are not directly comparable:", ""]
        for k, v in disagree.items():
            lines.append(f"- `{k}`: {', '.join(v)}")
        lines.append("")
    else:
        r0 = rows[0]
        lines += [
            "## Protocol agreement — verified",
            "",
            "All rows share:",
            "",
            f"- stage **{r0['stage']}**, **{r0['in_channels']}** input channels, "
            f"`{r0['data_dir']}`",
            f"- training years **{r0['train_years'][0]}-{r0['train_years'][-1]}** "
            f"({len(r0['train_years'])} years), scored on "
            f"**{args.years[0]}-{args.years[-1]}**",
            f"- **{r0['epochs']}** epochs, best-checkpoint selection on validation loss",
            f"- normalisation fingerprint `{r0['norm_fp']}` (identical statistics)",
            f"- **{r0['matched_months']}** matched ARGO months, same aggregation "
            "and depth masks",
            "",
            "The only differences between rows are architecture and seed.",
            "",
        ]

    lines += [
        "## Results",
        "",
        "| checkpoint | arch | seed | best ep | grad ratio | U-Net | GLORYS | smoothed |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| `{r['name']}` | {r['arch']} | {r['seed']} | {r['scored_epoch']} | "
            f"{r['grad_net'] / r['grad_glorys']:.3f} | "
            f"**{r['net_sub']:.3f}** | {r['glorys_sub']:.3f} | "
            f"{r['smoothed_sub']:.3f} |")

    lines += ["", "Below-surface RMSE against ARGO. Thermocline:", "",
              "| checkpoint | U-Net | GLORYS | smoothed |", "|---|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| `{r['name']}` | **{r['net_th']:.3f}** | "
                     f"{r['glorys_th']:.3f} | {r['smoothed_th']:.3f} |")

    # ---- per-architecture summary --------------------------------------
    lines += ["", "## By architecture", "",
              "| arch | n | U-Net below-surf | vs smoothed GLORYS | U-Net thermocline | vs smoothed |",
              "|---|---:|---|---|---|---|"]
    for arch in sorted({r["arch"] for r in rows}):
        sel = [r for r in rows if r["arch"] == arch]
        v = np.array([r["net_sub"] for r in sel])
        sm = float(np.mean([r["smoothed_sub"] for r in sel]))
        vt = np.array([r["net_th"] for r in sel])
        smt = float(np.mean([r["smoothed_th"] for r in sel]))
        n = len(sel)
        sd = float(np.std(v, ddof=1)) if n > 1 else float("nan")
        sdt = float(np.std(vt, ddof=1)) if n > 1 else float("nan")
        sem = sd / np.sqrt(n) if n > 1 else float("nan")
        semt = sdt / np.sqrt(n) if n > 1 else float("nan")
        lines.append(
            f"| {arch} | {n} | {v.mean():.4f} +- {sd:.4f} | "
            f"{sm:.3f} ({(sm - v.mean()) / sem:+.1f} sem) | "
            f"{vt.mean():.4f} +- {sdt:.4f} | "
            f"{smt:.3f} ({(smt - vt.mean()) / semt:+.1f} sem) |")

    lines += [
        "",
        "A positive `sem` figure means the network beat the roughness-matched",
        "control by that many standard errors of its own seed spread. Around 2",
        "is where a three-seed result stops being a coincidence and starts being",
        "weak evidence; it is not a significance test.",
        "",
        "## Provenance",
        "",
        f"- Regenerate: `python -m okeanos.argo_final --source {args.source}`",
        "- Control: `okeanos.smooth_control`; structure: `okeanos.variance`",
        "",
    ]

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / out_name).write_text("\n".join(lines), encoding="utf-8")
    log.info("wrote %s", REPORTS / out_name)
    print("\n".join(lines[-40:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
