"""How far the training target itself is from ARGO floats.

A reference point, and it needs no model. It converts a free-floating
"0.688 degC" into "0.688 against a target that is itself X from reality",
which is what a scientific claim looks like.

**It is not a ceiling, though this file used to say so.** The argument was that
a model trained on GLORYS cannot be closer to ARGO than GLORYS is. That is
false, and measurably: on 2020-21 the Stage B network scores 0.784 where GLORYS
scores 0.843. A model does not merely approach its target - it learns the part
of GLORYS predictable from surface fields and discards the rest, and the
discarded part is disproportionately GLORYS's own disagreement with the floats.

**Contemporaneous, not climatological.** `okeanos.validate_argo` collapses both
sides to a 12-month climatology, and the RG file covers 2004-2018 while the
validation split is 2020-21 - so it compared our specific years against a
fifteen-year mean from a different period. Anything carrying an interannual
signal was penalised for having one, and day-of-year climatology beat the
reanalysis, 0.540 against 0.825. That is not a statement about the reanalysis;
it is an artefact of the mismatch.

This script compares month against matching month, over the years the two
sources actually share, and reports how many months that was.

    .venv/Scripts/python.exe scripts/argo_ceiling.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from okeanos.evaluate import evaluate, report  # noqa: E402
from okeanos.validate_argo import (  # noqa: E402
    ARGO_FILE,
    aggregate_to_argo,
    load_argo_series,
)

REPO = Path(__file__).resolve().parents[1]
PROCESSED = REPO / "data" / "processed"


def glorys_months(years: list[int]):
    """GLORYS monthly means, one year at a time.

    Nine years held at once is ~6 GB against 7.3 GB of RAM, so each year is
    reduced to twelve monthly fields before the next is opened.
    """
    keys, blocks = [], []
    for y in years:
        yp, tp = PROCESSED / f"Y_{y}.npy", PROCESSED / f"t_{y}.npy"
        if not (yp.exists() and tp.exists()):
            continue
        Y = np.load(yp, mmap_mode="r")
        t = np.load(tp).astype("datetime64[D]")
        ym = t.astype("datetime64[M]")
        for k in np.unique(ym):
            sel = np.nonzero(ym == k)[0]
            blocks.append(np.nanmean(np.asarray(Y[sel], dtype="float32"), axis=0))
            keys.append(k)
        del Y
    return np.array(keys), np.stack(blocks)


def main() -> int:
    if not ARGO_FILE.exists():
        print(f"no ARGO file at {ARGO_FILE}; run okeanos.validate_argo first")
        return 1

    print("loading ARGO...")
    # load_argo_series folds in RG_extended.npz itself. The base file stops
    # at 2018-12 and the validation split is 2020-21, so without those
    # updates there is nothing contemporaneous to compare against.
    akeys, aarr, alat, alon = load_argo_series(ARGO_FILE)

    print(f"  ARGO: {akeys[0]} to {akeys[-1]}  ({len(akeys)} months)")

    years = sorted({int(str(k)[:4]) for k in akeys})
    print(f"loading GLORYS for {years[0]}-{years[-1]}...")
    gkeys, garr = glorys_months([y for y in years if
                                 (PROCESSED / f"Y_{y}.npy").exists()])
    print(f"  GLORYS: {gkeys[0]} to {gkeys[-1]}  ({len(gkeys)} months)")

    common = np.intersect1d(akeys, gkeys)
    if not len(common):
        print("no overlapping months - nothing to compare")
        return 1
    print(f"\noverlap: {common[0]} to {common[-1]}  ({len(common)} months)")

    a = aarr[np.searchsorted(akeys, common)]
    g = garr[np.searchsorted(gkeys, common)]

    mask_p = PROCESSED / "mask.npy"
    raw = np.load(mask_p).astype("float32")[None, None]
    mask = aggregate_to_argo(raw, alat, alon)[0, 0] > 0.5

    g_on_argo = aggregate_to_argo(g, alat, alon)
    res = evaluate(g_on_argo, a, mask)
    print(report(res, name=f"GLORYS vs ARGO, {len(common)} matched months"))

    print("\nGLORYS's own distance from the floats.")
    print()
    print("This was called a *ceiling* - no model trained on GLORYS could be")
    print("closer to ARGO than GLORYS is. That reasoning is wrong. Measured")
    print("contemporaneously on 2020-21 (scripts/argo_validate.py), the Stage B")
    print("network scores 0.784 against GLORYS's 0.843.")
    print()
    print("A model does not merely approach its target. It learns the part of")
    print("GLORYS predictable from the surface and discards the rest, and the")
    print("discarded part is disproportionately GLORYS's own disagreement with")
    print("the floats. Smoothing toward a 1 deg monthly reference pushes the")
    print("same way. The number is a reference point, not a bound.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
