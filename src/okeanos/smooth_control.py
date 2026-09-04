"""Roughness-matched GLORYS: does the ARGO advantage survive the control?

The network scores 0.784 against the floats where GLORYS scores 0.843. The
boring explanation is the **double penalty**: the network produces about half
GLORYS's grid-scale gradient (`okeanos.variance`), and a smooth field scored
against a smooth 1 degree monthly reference beats one carrying correct eddy
variance, because those eddies are penalised twice - once for being where they
are, once for not being where the reference put them.

The control removes the penalty from GLORYS's side. Smooth GLORYS until its
grid-scale gradient matches the network's, freeze that, and re-score:

* if smoothed GLORYS then beats the network, the advantage was roughness;
* if the network still wins against a GLORYS matched to its own smoothness,
  the advantage is not explained by smoothing.

**The smoothing scale is fixed from the gradient diagnostic alone.** Per depth
level, sigma is solved so that the smoothed GLORYS reproduces the network's
measured gradient - a quantity computed from GLORYS and the network only, with
ARGO nowhere in it. Choosing sigma by which value scores best against ARGO
would make the external validation a tuning set, which is the one thing this
comparison cannot afford. Nothing here reads an ARGO score until the sigmas are
frozen.

Two aggregates are reported, because they answer different things:

* **on the 0.25 degree grid** - what was actually matched;
* **on ARGO's 1 degree grid** - whether any roughness difference survives the
  block-averaging that scoring applies to both fields anyway. If it does not,
  the double penalty was never operating at the scale the score is computed on,
  and that is worth knowing before interpreting the control.

    .venv/Scripts/python.exe -m okeanos.smooth_control
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from okeanos.evaluate import evaluate, report
from okeanos.grid import DEPTHS, N_DEPTH
from okeanos.log import get
from okeanos.paths import REPO_ROOT, results_dir
from okeanos.validate_argo import aggregate_to_argo, load_argo_series
from okeanos.variance import _level_masks, grid_gradient, predict_year

log = get("smooth_control")

RESULTS = results_dir()
REPORTS = REPO_ROOT / "reports"


def smooth_masked(field: np.ndarray, valid: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian smoothing that respects the sea floor as well as the coast.

    Normalised convolution - smooth the masked field and the mask itself, then
    divide - so land does not bleed into the ocean. `valid` must be the
    *per-level* validity, not the surface mask: GLORYS is NaN below the sea
    floor, and an earlier version filled those with `nan_to_num` before
    smoothing, which put 0 degC holes into a 25 degC ocean. Smoothing then
    *raised* the grid-scale gradient - 0.2168 to 0.7022 at sigma 1 - which is
    impossible for a smoothing operator and is what exposed the bug.

    Cells outside `valid` come back NaN, as they went in.
    """
    from scipy.ndimage import gaussian_filter
    if sigma <= 0:
        return field.copy()
    out = np.full_like(field, np.nan)
    for d in range(field.shape[1]):
        v = valid[d] if valid.ndim == 3 else valid
        w = v.astype("float32")
        ws = gaussian_filter(w, sigma, mode="nearest")
        for i in range(field.shape[0]):
            f = np.where(v, np.nan_to_num(field[i, d]), 0.0).astype("float32")
            fs = gaussian_filter(f, sigma, mode="nearest")
            with np.errstate(invalid="ignore", divide="ignore"):
                sm = np.where(ws > 1e-6, fs / ws, field[i, d])
            out[i, d] = np.where(v, sm, np.nan)
    return out


def solve_sigma(truth: np.ndarray, masks: np.ndarray, target_grad: np.ndarray,
                lo: float = 0.0, hi: float = 24.0, iters: int = 20) -> np.ndarray:
    """Per depth, the sigma whose smoothed GLORYS matches `target_grad`.

    Bisection on a monotone function - more smoothing, less gradient. ARGO is
    not consulted; `target_grad` comes from the network's own output.
    """
    sig = np.zeros(truth.shape[1], dtype="float64")
    hit = 0
    for d in range(truth.shape[1]):
        one = truth[:, d:d + 1]
        lvl = masks[d:d + 1]
        a, b = lo, hi
        for _ in range(iters):
            m = 0.5 * (a + b)
            g = grid_gradient(smooth_masked(one, lvl, m), lvl)[0]
            if g > target_grad[d]:
                a = m          # still too rough, smooth harder
            else:
                b = m
        sig[d] = 0.5 * (a + b)
        if sig[d] > 0.95 * hi:
            hit += 1
    if hit:
        # A saturated sigma means the target was never reached and the "matched"
        # field is not matched. Silence here is how the first run reported a
        # control that had failed at 13 of 15 levels.
        raise RuntimeError(
            f"sigma hit the {hi} ceiling at {hit} of {len(sig)} levels: the "
            "network is smoother than any amount of Gaussian smoothing makes "
            "GLORYS, so a roughness-matched control cannot be built this way.")
    return sig


def monthly(times: np.ndarray, field: np.ndarray):
    ym = times.astype("datetime64[M]")
    keys = np.unique(ym)
    out = np.stack([np.nanmean(field[ym == k], axis=0) for k in keys])
    return keys, out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", type=Path,
                    default=REPO_ROOT / "data" / "processed_b")
    ap.add_argument("--checkpoint", type=Path,
                    default=REPO_ROOT / "checkpoints_stage_b_t4" / "best.pt")
    ap.add_argument("--years", nargs="+", type=int, default=[2020, 2021])
    ap.add_argument("--calib-days", type=int, default=48,
                    help="days used to solve for sigma; the gradient is a "
                         "stable statistic so a subsample is enough")
    args = ap.parse_args()

    import torch

    from okeanos.train import load_for_inference

    data = args.data_dir
    mask_p = REPO_ROOT / "data" / "processed" / "mask.npy"
    mask = np.load(mask_p).astype(bool)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm, _ = load_for_inference(args.checkpoint, map_location=device)
    model = model.to(device).eval()

    # ---- stage 1: fix the smoothing scale, with ARGO untouched -----------
    y0 = args.years[0]
    truth0 = np.asarray(np.load(data / f"Y_{y0}.npy", mmap_mode="r"),
                        dtype="float32")
    step = max(1, len(truth0) // args.calib_days)
    cal_truth = truth0[::step]
    cal_pred = predict_year(model, norm, data / f"X_{y0}.npy", device)[::step]

    cal_lm = _level_masks(mask, cal_truth)
    g_net = grid_gradient(cal_pred, cal_lm)
    g_glo = grid_gradient(cal_truth, cal_lm)
    log.info("calibrating sigma on %d days of %d", len(cal_truth), y0)
    sigma = solve_sigma(cal_truth, cal_lm, g_net)
    del cal_truth, cal_pred, truth0

    print(f"\n{'depth':>7} {'GLORYS grad':>12} {'net grad':>10} "
          f"{'ratio':>7} {'sigma':>7}")
    for i, d in enumerate(DEPTHS):
        print(f"{d:7.0f} {g_glo[i]:12.4f} {g_net[i]:10.4f} "
              f"{g_net[i]/g_glo[i]:7.3f} {sigma[i]:7.3f}")
    np.savez(RESULTS / "smooth_control_sigma.npz",
             depths=DEPTHS, sigma=sigma, grad_glorys=g_glo, grad_net=g_net)
    log.info("sigmas frozen; ARGO is read from here on")

    # ---- stage 2: build the three fields, monthly ------------------------
    akeys, aarr, alat, alon = load_argo_series()
    amask = aggregate_to_argo(mask.astype("float32")[None, None],
                              alat, alon)[0, 0] > 0.5

    keys_all, glo_m, smo_m, net_m = [], [], [], []
    grad_native = {"glorys": [], "smoothed": [], "net": []}
    grad_argo = {"glorys": [], "smoothed": [], "net": []}
    for y in args.years:
        tp = data / f"t_{y}.npy"
        if not tp.exists():
            continue
        t = np.load(tp).astype("datetime64[D]")
        truth = np.asarray(np.load(data / f"Y_{y}.npy", mmap_mode="r"),
                           dtype="float32")
        pred = predict_year(model, norm, data / f"X_{y}.npy", device)
        lm = _level_masks(mask, truth)
        smooth = truth.copy()
        # Per-depth sigma, so each level is matched to the network at that level.
        for d in range(N_DEPTH):
            smooth[:, d] = smooth_masked(truth[:, d:d + 1], lm[d:d + 1],
                                         sigma[d])[:, 0]

        for name, f in (("glorys", truth), ("smoothed", smooth), ("net", pred)):
            grad_native[name].append(grid_gradient(f, lm))

        k, gm = monthly(t, truth)
        _, sm = monthly(t, smooth)
        _, nm = monthly(t, pred)
        keys_all.append(k)
        glo_m.append(gm)
        smo_m.append(sm)
        net_m.append(nm)
        del truth, pred, smooth
        log.info("%d: %d months", y, len(k))

    keys = np.concatenate(keys_all)
    glo = np.concatenate(glo_m)
    smo = np.concatenate(smo_m)
    net = np.concatenate(net_m)

    common = np.intersect1d(akeys, keys)
    if not len(common):
        raise RuntimeError("no overlapping months with ARGO")
    a = aarr[np.searchsorted(akeys, common)]
    idx = np.searchsorted(keys, common)

    rows = {}
    for name, field in (("GLORYS", glo), ("GLORYS smoothed to match", smo),
                        ("U-Net", net)):
        on_argo = aggregate_to_argo(field[idx], alat, alon)
        grad_argo[{"GLORYS": "glorys",
                   "GLORYS smoothed to match": "smoothed",
                   "U-Net": "net"}[name]] = grid_gradient(
                       on_argo, np.repeat(amask[None], N_DEPTH, axis=0))
        rows[name] = evaluate(on_argo, a, amask)

    # ---- stage 3: report --------------------------------------------------
    print(f"\n{len(common)} matched months, {common[0]} to {common[-1]}\n")
    for name, res in rows.items():
        print(report(res, name=f"{name} vs ARGO"))

    print(f"\n{'model':28s} {'below-surface':>14s} {'thermocline':>12s}")
    for name, res in rows.items():
        print(f"{name:28s} {res['rmse_mean_sub']:14.3f} "
              f"{res['rmse_thermocline']:12.3f}")

    gn = {k: np.mean(np.stack(v), axis=0) for k, v in grad_native.items()}
    print("\ngrid gradient, mean over depths")
    print(f"  0.25 deg   GLORYS {np.nanmean(gn['glorys']):.4f}   "
          f"smoothed {np.nanmean(gn['smoothed']):.4f}   "
          f"net {np.nanmean(gn['net']):.4f}")
    print(f"  1 deg      GLORYS {np.nanmean(grad_argo['glorys']):.4f}   "
          f"smoothed {np.nanmean(grad_argo['smoothed']):.4f}   "
          f"net {np.nanmean(grad_argo['net']):.4f}")

    np.savez(RESULTS / "smooth_control.npz",
             depths=DEPTHS, sigma=sigma, matched_months=len(common),
             **{f"rmse_{k.split()[0].lower()}": v["rmse"] for k, v in rows.items()},
             **{f"agg_{k}": np.array([rows[k]["rmse_mean_sub"],
                                      rows[k]["rmse_thermocline"]])
                for k in rows},
             grad_native_glorys=gn["glorys"], grad_native_smoothed=gn["smoothed"],
             grad_native_net=gn["net"],
             grad_argo_glorys=grad_argo["glorys"],
             grad_argo_smoothed=grad_argo["smoothed"],
             grad_argo_net=grad_argo["net"])
    log.info("wrote %s", RESULTS / "smooth_control.npz")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
