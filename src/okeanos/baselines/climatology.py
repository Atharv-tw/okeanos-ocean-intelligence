"""Day-of-year climatology: the floor every model must clear.

For each calendar day and depth, predict the mean temperature observed on that
day-of-year across the training period. It uses no surface information at all,
so anything that cannot beat it has learned nothing.

This is deliberately the first thing in the repo that produces a number. A
measured baseline is worth more in a submission than any claim.

Usage
-----
    python -m okeanos.baselines.climatology
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from okeanos.evaluate import evaluate, report, save_curve
from okeanos.grid import SPLITS
from okeanos.history import record
from okeanos.paths import results_dir

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA = REPO_ROOT / "data" / "processed"
RESULTS = results_dir()


def _years(split: str) -> list[int]:
    a, b = SPLITS[split]
    return list(range(int(a[:4]), int(b[:4]) + 1))


def _available(split: str) -> list[int]:
    """Years of `split` actually present on disk, not merely defined."""
    return [y for y in _years(split) if (DATA / f"Y_{y}.npy").exists()]


def _load(years: list[int]):
    """Concatenate Y and t across whichever of `years` are on disk."""
    Ys, ts = [], []
    for y in years:
        yp, tp = DATA / f"Y_{y}.npy", DATA / f"t_{y}.npy"
        if yp.exists() and tp.exists():
            Ys.append(np.load(yp))
            ts.append(np.load(tp))
    if not Ys:
        return None, None
    return np.concatenate(Ys), np.concatenate(ts)


def _doy(times: np.ndarray) -> np.ndarray:
    """Day-of-year 1..366 from datetime64[D]."""
    years = times.astype("datetime64[Y]")
    return ((times - years).astype(int) + 1)


def fit(Y: np.ndarray, times: np.ndarray) -> np.ndarray:
    """Return (367, n_depth, lat, lon) lookup indexed by day-of-year."""
    n_depth, n_lat, n_lon = Y.shape[1:]
    clim = np.full((367, n_depth, n_lat, n_lon), np.nan, dtype="float32")
    doy = _doy(times)
    for d in range(1, 367):
        sel = doy == d
        if sel.any():
            clim[d] = np.nanmean(Y[sel], axis=0)
    # Fill any day-of-year never observed with the overall mean.
    overall = np.nanmean(Y, axis=0)
    gaps = ~np.isfinite(clim)
    clim[gaps] = np.broadcast_to(overall, clim.shape)[gaps]
    return clim


def predict(clim: np.ndarray, times: np.ndarray) -> np.ndarray:
    return clim[_doy(times)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--eval-split", default="val", choices=list(SPLITS))
    ap.add_argument("--data-dir", type=Path, default=None,
                    help="processed directory; default data/processed. "
                         "Point at data/processed_b for the Stage B inputs.")
    args = ap.parse_args()

    # Stage A and Stage B baselines are the same code over different
    # inputs, and a row that does not say which is worse than no row:
    # a Stage B network compared against Stage A baselines is exactly
    # the unequal-information comparison CLAUDE.md forbids.
    global DATA
    if args.data_dir:
        DATA = args.data_dir
    stage = "B" if DATA.name.endswith("_b") else "A"
    print(f"climatology | data {DATA} | stage {stage}")

    mask_p = DATA / "mask.npy"
    mask = np.load(mask_p) if mask_p.exists() else None

    Ytr, ttr = _load(_years("train"))
    if Ytr is None:
        raise SystemExit(
            f"No processed training data in {DATA}.\n"
            "Run:  python -m okeanos.data.download_glorys --years 2010 2012\n"
            "then: python -m okeanos.data.build_dataset --years 2010 2012"
        )
    print(f"train: {Ytr.shape[0]} days")

    Yev, tev = _load(_years(args.eval_split))
    if Yev is None:
        print(f"No data for '{args.eval_split}' split yet; scoring on train "
              "(in-sample, for pipeline validation only).")
        Yev, tev = Ytr, ttr

    clim = fit(Ytr, ttr)
    pred = predict(clim, tev)

    res = evaluate(pred, Yev, mask)
    print(report(res, name=f"climatology  [{args.eval_split}]"))

    RESULTS.mkdir(exist_ok=True)
    # Split-suffixed, so scoring "test" cannot overwrite the "val" arrays.
    # It did once: the baselines were scored on test, then re-scored on val to
    # restore the comparison table, and the test per-depth curves were lost.
    # The aggregates survived only because history.jsonl is append-only.
    suffix = "" if args.eval_split == "val" else f"_{args.eval_split}"
    np.savez(RESULTS / f"baseline_climatology{suffix}.npz", **{
        k: v for k, v in res.items() if isinstance(v, np.ndarray)
    })
    # Recorded so the generated report can state how each number was produced.
    import json
    with (RESULTS / f"baseline_climatology{suffix}.json").open("w", encoding="utf-8") as fh:
        json.dump({
            "model": "climatology",
        # Climatology uses no inputs at all - only day-of-year and the target -
        # so its number is identical under both stages. Recorded anyway, so a
        # reader does not have to know that to trust the row.
            "stage": stage,
            "variant": f"climatology-stage{stage}",
            "data_dir": str(DATA),
            # The years actually on disk, not the full split definition - the
            # ingest is still running and quoting unavailable years would
            # misstate what produced these numbers.
            "train_years": _available("train"),
            "eval_split": args.eval_split,
            "eval_years": _available(args.eval_split),
            "n_training_days": int(Ytr.shape[0]),
            "features": ["day_of_year", "location"],
            "mean_rmse": res["rmse_mean"],
            "mean_corr": res["corr_mean"],
        }, fh, indent=2)

    record({
        "model": "climatology",
        # Climatology uses no inputs at all - only day-of-year and the target -
        # so its number is identical under both stages, and it was in fact
        # identical to three decimals. Recorded anyway: a reader should not
        # have to know that to trust the row, and an unlabelled row is what
        # made the first Stage B baseline indistinguishable from a Stage A one.
        "stage": stage,
        "variant": f"climatology-stage{stage}",
        "data_dir": str(DATA),
        "train_years": _available("train"),
        "eval_split": args.eval_split,
        "eval_years": _available(args.eval_split),
        "n_training_days": int(Ytr.shape[0]),
        "rmse_mean_sub": res["rmse_mean_sub"],
        "corr_mean_sub": res["corr_mean_sub"],
        "rmse_thermocline": res["rmse_thermocline"],
        "corr_thermocline": res["corr_thermocline"],
    })
    save_curve(res, RESULTS / "rmse_by_depth_climatology.png",
               title="Climatology baseline")


if __name__ == "__main__":
    main()
