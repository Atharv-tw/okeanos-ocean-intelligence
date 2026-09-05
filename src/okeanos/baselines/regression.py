"""Ridge and gradient-boosting baselines: the honest "do you need deep learning?" test.

Climatology uses no surface information at all, so beating it proves very
little. These two do use the surface fields, which makes them the baselines that
actually matter: if a U-Net cannot beat ridge regression on the same inputs, the
network is not earning its complexity.

Fairness matters more than convenience here. Climatology gets day-of-year and
location for free, so these models are given the same - latitude, longitude and
seasonal harmonics - on top of the five surface channels. Handicapping the
baseline would make the network look good for the wrong reason.

Both fit one model per depth level, because the surface-to-depth relationship is
not the same at 5 m as at 1000 m.

Usage
-----
    python -m okeanos.baselines.regression --model ridge
    python -m okeanos.baselines.regression --model gbm --samples-per-day 1500
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from okeanos.evaluate import evaluate, report, save_curve
from okeanos.grid import DEPTHS, INPUT_VARS, LAT, LON, N_DEPTH, SPLITS
from okeanos.history import record
from okeanos.log import get, human_time
from okeanos.paths import results_dir

log = get("baseline.regression")

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA = REPO_ROOT / "data" / "processed"
RESULTS = results_dir()

EXTRA_FEATURES = ["lat", "lon", "sin_doy", "cos_doy"]


def feature_names(n_channels: int) -> list[str]:
    """Channel names plus the appended coordinates and harmonics.

    Derived from the channel count rather than fixed, because the count is not
    fixed: Stage A has 5 and Stage B has 7. A hardcoded list sized for Stage A
    made `zip(..., strict=True)` raise on the first Stage B run - after every
    metric had been computed and printed, but before any of them were written.
    The strictness was right; the constant was not.
    """
    names = list(INPUT_VARS[:n_channels])
    if n_channels > len(INPUT_VARS):
        names += [f"ch{i}" for i in range(len(INPUT_VARS), n_channels)]
    return names + EXTRA_FEATURES


# --------------------------------------------------------------------------
# features
# --------------------------------------------------------------------------
def day_features(x_day: np.ndarray, doy: int) -> np.ndarray:
    """(n_channels, lat, lon) for one day -> (cells, n_features).

    Latitude, longitude and the annual harmonics are appended so this model has
    access to everything climatology has, plus the surface state.
    """
    n_c, n_lat, n_lon = x_day.shape
    flat = x_day.reshape(n_c, -1).T                       # (cells, channels)

    lat = np.repeat(LAT, n_lon).astype("float32")[:, None]
    lon = np.tile(LON, n_lat).astype("float32")[:, None]
    ang = 2.0 * np.pi * doy / 365.25
    season = np.empty((flat.shape[0], 2), dtype="float32")
    season[:, 0] = np.sin(ang)
    season[:, 1] = np.cos(ang)

    return np.concatenate([flat, lat, lon, season], axis=1).astype("float32")


def _doy(times: np.ndarray) -> np.ndarray:
    years = times.astype("datetime64[Y]")
    return (times - years).astype(int) + 1


def _years(split: str) -> list[int]:
    a, b = SPLITS[split]
    return list(range(int(a[:4]), int(b[:4]) + 1))


def _available(split: str) -> list[int]:
    return [y for y in _years(split) if (DATA / f"X_{y}.npy").exists()]


def sample_training_set(years: list[int], mask: np.ndarray, per_day: int,
                        seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Draw `per_day` ocean cells from each training day.

    Using every cell of every day would be ~9 million rows per depth level and
    will not fit in memory here. Sampling uniformly across days keeps the
    seasonal cycle represented, which matters because the thermocline moves.
    """
    rng = np.random.default_rng(seed)
    ocean = np.flatnonzero(mask.ravel())
    feats, targs = [], []

    for year in years:
        X = np.load(DATA / f"X_{year}.npy", mmap_mode="r")
        Y = np.load(DATA / f"Y_{year}.npy", mmap_mode="r")
        doys = _doy(np.load(DATA / f"t_{year}.npy"))
        for d in range(X.shape[0]):
            pick = rng.choice(ocean, size=min(per_day, ocean.size), replace=False)
            f = day_features(np.asarray(X[d]), int(doys[d]))[pick]
            t = np.asarray(Y[d]).reshape(N_DEPTH, -1).T[pick]
            good = np.isfinite(f).all(axis=1)
            feats.append(f[good])
            targs.append(t[good])
        log.info("sampled %d: %d rows so far", year, sum(len(a) for a in feats))

    return np.concatenate(feats), np.concatenate(targs)


# --------------------------------------------------------------------------
# models
# --------------------------------------------------------------------------
def fit_ridge(F: np.ndarray, T: np.ndarray, alpha: float = 1.0):
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler().fit(F)
    Fs = scaler.transform(F)
    models = []
    for d in range(N_DEPTH):
        ok = np.isfinite(T[:, d])
        m = Ridge(alpha=alpha)
        m.fit(Fs[ok], T[ok, d])
        models.append(m)
        log.info("ridge depth %4.0f m: %d rows, R2 %.4f",
                 DEPTHS[d], int(ok.sum()), m.score(Fs[ok], T[ok, d]))
    return scaler, models


def fit_gbm(F: np.ndarray, T: np.ndarray, n_estimators: int = 200,
            max_depth: int = 6, lr: float = 0.1):
    import xgboost as xgb

    models = []
    for d in range(N_DEPTH):
        ok = np.isfinite(T[:, d])
        m = xgb.XGBRegressor(
            n_estimators=n_estimators, max_depth=max_depth, learning_rate=lr,
            subsample=0.8, colsample_bytree=0.8, tree_method="hist",
            n_jobs=0, random_state=0,
        )
        m.fit(F[ok], T[ok, d], verbose=False)
        models.append(m)
        log.info("gbm depth %4.0f m: %d rows", DEPTHS[d], int(ok.sum()))
    return None, models


def predict_split(years: list[int], scaler, models, kind: str) -> tuple[np.ndarray, np.ndarray]:
    """Predict a whole split, one day at a time, into a preallocated array."""
    n_days = sum(np.load(DATA / f"t_{y}.npy", mmap_mode="r").shape[0] for y in years)
    n_lat, n_lon = len(LAT), len(LON)
    pred = np.empty((n_days, N_DEPTH, n_lat, n_lon), dtype="float32")
    true = np.empty_like(pred)

    i = 0
    for year in years:
        X = np.load(DATA / f"X_{year}.npy", mmap_mode="r")
        Y = np.load(DATA / f"Y_{year}.npy", mmap_mode="r")
        doys = _doy(np.load(DATA / f"t_{year}.npy"))
        for d in range(X.shape[0]):
            f = day_features(np.asarray(X[d]), int(doys[d]))
            # Land cells hold NaN and would poison the regressors; predict on
            # finite rows only and leave the rest NaN for the metrics to skip.
            good = np.isfinite(f).all(axis=1)
            fs = scaler.transform(f[good]) if scaler is not None else f[good]
            out = np.full((f.shape[0], N_DEPTH), np.nan, dtype="float32")
            for k in range(N_DEPTH):
                out[good, k] = models[k].predict(fs)
            pred[i] = out.T.reshape(N_DEPTH, n_lat, n_lon)
            true[i] = np.asarray(Y[d])
            i += 1
        log.info("predicted %d (%s)", year, kind)
    return pred, true


# --------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", choices=["ridge", "gbm"], default="ridge")
    ap.add_argument("--eval-split", default="val", choices=list(SPLITS))
    ap.add_argument("--samples-per-day", type=int, default=1200)
    ap.add_argument("--alpha", type=float, default=1.0)
    ap.add_argument("--n-estimators", type=int, default=200)
    ap.add_argument("--max-depth", type=int, default=6)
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
    log.info("%s | data %s | stage %s", "baseline", DATA, stage)

    mask_p = DATA / "mask.npy"
    if not mask_p.exists():
        raise SystemExit(f"no mask at {mask_p}; run the ingest first")
    mask = np.load(mask_p)

    train_years = _available("train")
    eval_years = _available(args.eval_split)
    if not train_years:
        raise SystemExit("no processed training years yet")
    if not eval_years:
        raise SystemExit(f"no processed {args.eval_split} years yet")

    log.info("%s | train %s | %s %s | %d samples/day",
             args.model, train_years, args.eval_split, eval_years,
             args.samples_per_day)

    t0 = time.time()
    # The feature matrix is channels + lat + lon + two harmonics, so the
    # channel count is recoverable from its width - and it differs by stage,
    # which is exactly what a fixed FEATURE_NAMES list got wrong.
    F, T = sample_training_set(train_years, mask, args.samples_per_day)
    n_channels = F.shape[1] - len(EXTRA_FEATURES)
    log.info("training matrix %s, targets %s (%.0f MB)",
             F.shape, T.shape, (F.nbytes + T.nbytes) / 1e6)

    if args.model == "ridge":
        scaler, models = fit_ridge(F, T, alpha=args.alpha)
    else:
        scaler, models = fit_gbm(F, T, n_estimators=args.n_estimators,
                                 max_depth=args.max_depth)
    log.info("fitted in %s", human_time(time.time() - t0))

    pred, true = predict_split(eval_years, scaler, models, args.eval_split)
    res = evaluate(pred, true, mask)
    print(report(res, name=f"{args.model}  [{args.eval_split}]"))

    RESULTS.mkdir(exist_ok=True)
    # Split-suffixed, so scoring "test" cannot overwrite the "val" arrays.
    # It did once: the baselines were scored on test, then re-scored on val to
    # restore the comparison table, and the test per-depth curves were lost.
    # The aggregates survived only because history.jsonl is append-only.
    suffix = "" if args.eval_split == "val" else f"_{args.eval_split}"
    np.savez(RESULTS / f"baseline_{args.model}{suffix}.npz",
             **{k: v for k, v in res.items() if isinstance(v, np.ndarray)})
    save_curve(res, RESULTS / f"rmse_by_depth_{args.model}.png",
               title=f"{args.model} baseline")

    meta = {
        "model": args.model,
        # Which inputs these are. Computed since the beginning of main and, for
        # one run, not actually recorded - which made a Stage B baseline
        # indistinguishable from a Stage A one in history.jsonl, defeating the
        # reason for adding --data-dir at all.
        "stage": stage,
        "variant": f"{args.model}-stage{stage}",
        "data_dir": str(DATA),
        "train_years": train_years,
        "eval_split": args.eval_split,
        "eval_years": eval_years,
        "samples_per_day": args.samples_per_day,
        "n_training_rows": int(F.shape[0]),
        "features": feature_names(n_channels),
        "mean_rmse": res["rmse_mean"],
        "mean_corr": res["corr_mean"],
    }
    if args.model == "gbm":
        imp = np.mean([m.feature_importances_ for m in models], axis=0)
        meta["feature_importance"] = dict(
            zip(feature_names(n_channels), [float(v) for v in imp],
                strict=True))
    with (RESULTS / f"baseline_{args.model}{suffix}.json").open("w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)

    record({**{k: v for k, v in meta.items() if k != "feature_importance"},
            "rmse_mean_sub": res["rmse_mean_sub"],
            "corr_mean_sub": res["corr_mean_sub"],
            "rmse_thermocline": res["rmse_thermocline"],
            "corr_thermocline": res["corr_thermocline"]})
    log.info("wrote results for %s", args.model)


if __name__ == "__main__":
    main()
