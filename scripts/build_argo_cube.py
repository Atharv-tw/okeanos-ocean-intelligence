"""Freeze the gridded ARGO record for the domain into one small array.

The problem statement names an "In-situ observations dataset - Gridded ARGO,
INCOIS Live Access Server (LAS)". By default this builds from exactly that:
INCOIS's gridded ARGO, fetched from its ERDDAP server by
`okeanos.argo_incois` - monthly, 1 degree, 2004 to the present. There are no
individual float trajectories in it, which is why `/observations/{month}` is a
501 and stays one.

The cube holds what `okeanos.validate_argo` scores against, and nothing else:
the same loader, the same cleaning, and the same relative-error mask, so a value
the viewer shows as an observation is one the validation would have counted.
A cell the product fills from its first guess - the Persian Gulf, the Andaman
Sea - comes back from the API as "no coverage", not as an observation.

`--source rg` builds from Roemmich-Gilson instead, the product this project
used first; run `scripts/argo_extend.py --years 2019 2022` before it.

Writes into `data/processed_b/` rather than `reports/` for two reasons:
`data/` is gitignored and `reports/` is tracked with a 2 MB pre-commit ceiling,
and `docker-compose.yml` already mounts `./data/processed_b` read-only, so the
container picks it up with no compose change.

    .venv/Scripts/python.exe scripts/build_argo_cube.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from okeanos.grid import DEPTHS, N_DEPTH  # noqa: E402
from okeanos.log import get  # noqa: E402
from okeanos.validate_argo import SOURCES, aggregate_to_argo, load_series  # noqa: E402

log = get("build_argo_cube")

REPO = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO / "data" / "processed_b" / "argo_cube.npz"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", default="incois", choices=sorted(SOURCES))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    stats: dict = {}
    keys, temp, lat, lon = load_series(args.source, stats)

    if temp.shape[1] != N_DEPTH:
        raise SystemExit(
            f"ARGO cube has {temp.shape[1]} depth levels, expected {N_DEPTH}. "
            "The loader should have put it on grid.DEPTHS."
        )

    # A 1 degree cell with no ocean node in it cannot hold an ocean observation.
    # INCOIS's 2025-01 analysis is filled over land, and nothing else would
    # stop the viewer offering it as a measurement.
    mask = np.load(REPO / "data" / "processed" / "mask.npy").astype("float32")
    ocean = aggregate_to_argo(mask[None, None], lat, lon)[0, 0] > 0
    land = int((np.isfinite(temp) & ~ocean[None, None]).sum())
    temp = np.where(ocean[None, None], temp, np.nan).astype("float32")
    if land:
        log.info("removed %d values over cells with no ocean node", land)

    # A month whose every cell is NaN is not coverage. The updates are published
    # before they are complete, so an empty month can arrive and would otherwise
    # be offered in the UI as an observation that renders as a blank chart.
    finite_per_month = np.isfinite(temp).reshape(temp.shape[0], -1).sum(axis=1)
    keep = finite_per_month > 0
    if not keep.all():
        dropped = keys[~keep]
        log.warning("dropping %d all-NaN month(s): %s", (~keep).sum(),
                    ", ".join(str(k) for k in dropped))
        keys, temp = keys[keep], temp[keep]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".npz.part")
    with tmp.open("wb") as fh:
        np.savez_compressed(
            fh,
            keys=keys.astype("datetime64[M]").astype("int64"),
            temp=temp.astype("float32"),
            lat=lat.astype("float64"),
            lon=lon.astype("float64"),
            depths=DEPTHS.astype("float64"),
            # The product travels with the numbers, so the API cannot label an
            # RG cube as INCOIS or the reverse.
            source=np.array(SOURCES[args.source]),
            max_rel_error=np.array(stats.get("max_rel_error", np.nan), dtype="float64"),
        )
    tmp.replace(args.out)

    log.info(
        "wrote %s  %.1f MB  %s  %d months %s..%s  grid %d lat x %d lon",
        args.out, args.out.stat().st_size / 2**20, args.source, len(keys),
        keys[0], keys[-1], len(lat), len(lon),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
