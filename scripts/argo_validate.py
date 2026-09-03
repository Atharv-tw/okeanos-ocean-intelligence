"""Validate against ARGO on the validation split, contemporaneously.

Three rows, which is what the Track E brief asked for:

    GLORYS      the ceiling - how far the training target is from the floats
    Climatology the floor - what you get with no surface information at all
    U-Net       the result, read between those two

**Restricted to 2020-21.** The base RG file stops at 2018 and the monthly
updates (scripts/argo_extend.py) carry it to 2021, so the overlap with GLORYS
now runs 2010-2021 - but 2010-19 are the model's *training* years. Scoring it
there measures fit, not generalisation, so this uses the validation split only
and says how many months that is.

Everything is compared month against matching month on ARGO's own 1 degree
grid. Aggregating our 0.25 degree output up to ARGO is the honest direction:
it never invents resolution the observations do not have.

    .venv/Scripts/python.exe scripts/argo_validate.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from argo_ceiling import _reduce_like, argo_series  # noqa: E402

from okeanos.evaluate import evaluate, report  # noqa: E402
from okeanos.history import record  # noqa: E402
from okeanos.validate_argo import ARGO_FILE, aggregate_to_argo  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def argo_all():
    keys, arr, alat, alon = argo_series(ARGO_FILE)
    ext = ARGO_FILE.parent / "RG_extended.npz"
    if ext.exists():
        with np.load(ext) as z:
            ekeys = z["keys"].astype("datetime64[M]")
            etemp = _reduce_like(z["temp"], alat, alon)
        new = ~np.isin(ekeys, keys)
        keys = np.concatenate([keys, ekeys[new]])
        arr = np.concatenate([arr, etemp[new]])
        order = np.argsort(keys)
        keys, arr = keys[order], arr[order]
    return keys, arr, alat, alon


def monthly(data_dir: Path, years: list[int], loader):
    """Monthly means for `years`, one year at a time to bound memory."""
    keys, blocks = [], []
    for y in years:
        tp = data_dir / f"t_{y}.npy"
        if not tp.exists():
            continue
        t = np.load(tp).astype("datetime64[D]")
        field = loader(y)
        ym = t.astype("datetime64[M]")
        for k in np.unique(ym):
            sel = np.nonzero(ym == k)[0]
            blocks.append(np.nanmean(field[sel], axis=0))
            keys.append(k)
        del field
    return np.array(keys), np.stack(blocks)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", type=Path,
                    default=REPO / "data" / "processed_b")
    ap.add_argument("--checkpoint", type=Path,
                    default=REPO / "checkpoints_stage_b_t4" / "best.pt")
    ap.add_argument("--years", nargs=2, type=int, default=[2020, 2021])
    args = ap.parse_args()

    years = list(range(args.years[0], args.years[1] + 1))
    data = args.data_dir

    akeys, aarr, alat, alon = argo_all()
    raw = np.load(REPO / "data" / "processed" / "mask.npy").astype("float32")
    mask = aggregate_to_argo(raw[None, None], alat, alon)[0, 0] > 0.5

    # --- GLORYS, the ceiling -------------------------------------------
    gkeys, garr = monthly(data, years,
                          lambda y: np.load(data / f"Y_{y}.npy", mmap_mode="r"))
    common = np.intersect1d(akeys, gkeys)
    if not len(common):
        print("no overlapping months")
        return 1
    print(f"matched months: {common[0]} to {common[-1]}  ({len(common)})\n")
    a = aarr[np.searchsorted(akeys, common)]

    rows = {}
    g = aggregate_to_argo(garr[np.searchsorted(gkeys, common)], alat, alon)
    rows["GLORYS (ceiling)"] = evaluate(g, a, mask)

    # --- climatology, the floor ----------------------------------------
    from okeanos.baselines.climatology import fit, predict
    tr = [y for y in range(2010, 2020) if (data / f"Y_{y}.npy").exists()]
    Ys = [np.load(data / f"Y_{y}.npy", mmap_mode="r") for y in tr]
    ts = [np.load(data / f"t_{y}.npy") for y in tr]
    clim = fit(np.concatenate([np.asarray(y[::4]) for y in Ys]),
               np.concatenate([t[::4] for t in ts]))
    del Ys, ts
    ckeys, carr = monthly(data, years,
                          lambda y: predict(clim, np.load(data / f"t_{y}.npy")))
    c = aggregate_to_argo(carr[np.searchsorted(ckeys, common)], alat, alon)
    rows["Climatology (floor)"] = evaluate(c, a, mask)

    # --- the model ------------------------------------------------------
    import torch

    from okeanos.train import load_for_inference
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm, _ = load_for_inference(args.checkpoint, map_location=dev)
    model = model.to(dev).eval()

    def predict_year(y):
        X = np.load(data / f"X_{y}.npy", mmap_mode="r")
        out = []
        with torch.no_grad():
            for i in range(0, len(X), 16):
                # prepare_x, not nan_to_num-then-normalise. Filling before
                # normalising puts raw 0 degC into land, which lands about
                # fourteen standard deviations out for SST, where training
                # showed the model the channel mean.
                raw_x = np.asarray(X[i:i + 16], dtype="float32")
                xn = torch.as_tensor(norm.prepare_x(raw_x)).to(dev)
                out.append(norm.denormalize_y(model(xn).cpu()).numpy())
        return np.concatenate(out)

    ukeys, uarr = monthly(data, years, predict_year)
    u = aggregate_to_argo(uarr[np.searchsorted(ukeys, common)], alat, alon)
    rows["U-Net (Stage B)"] = evaluate(u, a, mask)

    for name, res in rows.items():
        print(report(res, name=f"{name} vs ARGO"))
        record({
            "model": f"{name.split()[0].lower()}_vs_argo",
            "stage": "B",
            "variant": f"{name.split()[0].lower()}-vs-argo-contemporaneous",
            "train_years": list(range(2010, 2020)),
            "eval_split": "val",
            "eval_years": years,
            "matched_months": int(len(common)),
            "rmse_mean_sub": res.get("rmse_mean_sub", float("nan")),
            "corr_mean_sub": res.get("corr_mean_sub", float("nan")),
            "rmse_thermocline": res.get("rmse_thermocline", float("nan")),
            "corr_thermocline": res.get("corr_thermocline", float("nan")),
        })

    print(f"\n{'model':22s} {'below-surface':>14s} {'thermocline':>12s}")
    for name, res in rows.items():
        print(f"{name:22s} {res['rmse_mean_sub']:14.3f} "
              f"{res['rmse_thermocline']:12.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
