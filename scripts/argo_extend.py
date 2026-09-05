"""Extend the ARGO climatology past 2018 with its monthly update files.

The base RG file covers 2004-2018 and our validation split is 2020-21, so they
share no months at all. That is what forced `okeanos.validate_argo` into a
climatology-against-climatology comparison, in which day-of-year climatology
beat the reanalysis (0.540 against 0.825) because the reference had no
interannual signal either.

The same page publishes one file per month afterwards - 6.6 MB each, currently
running to 2026 - each holding the anomaly for that month on the same grid.
Adding the anomaly to the base file's ARGO_TEMPERATURE_MEAN reconstructs an
absolute field for months the base file never covered, so the comparison can be
contemporaneous.

    .venv/Scripts/python.exe scripts/argo_extend.py --years 2020 2021
"""

from __future__ import annotations

import argparse
import gzip
import shutil
import sys
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

BASE = "https://sio-argo.ucsd.edu/RG/RG_ArgoClim_{ym}_2019.nc.gz"
REPO = Path(__file__).resolve().parents[1]
ARGO_DIR = REPO / "data" / "raw" / "argo"
MONTHLY_DIR = ARGO_DIR / "monthly"


def fetch_month(ym: str) -> Path | None:
    """One monthly update, cached. Returns the extracted .nc path."""
    MONTHLY_DIR.mkdir(parents=True, exist_ok=True)
    out = MONTHLY_DIR / f"RG_{ym}.nc"
    if out.exists() and out.stat().st_size > 1_000_000:
        return out
    url = BASE.format(ym=ym)
    tmp_gz = out.with_suffix(".nc.gz.part")
    try:
        urllib.request.urlretrieve(url, tmp_gz)
    except Exception as exc:
        print(f"  {ym}: {type(exc).__name__} {exc}")
        tmp_gz.unlink(missing_ok=True)
        return None
    tmp = out.with_suffix(".nc.part")
    with gzip.open(tmp_gz, "rb") as fi, tmp.open("wb") as fo:
        shutil.copyfileobj(fi, fo)
    tmp_gz.unlink(missing_ok=True)
    tmp.replace(out)
    print(f"  {ym}: {out.stat().st_size / 2**20:.1f} MB")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--years", nargs=2, type=int, default=[2020, 2021])
    args = ap.parse_args()

    months = [f"{y}{m:02d}" for y in range(args.years[0], args.years[1] + 1)
              for m in range(1, 13)]
    print(f"fetching {len(months)} monthly ARGO updates...")
    got = [p for ym in months if (p := fetch_month(ym)) is not None]
    print(f"\n{len(got)}/{len(months)} months available")
    if not got:
        return 1

    # The updates carry the anomaly only; the absolute field is that plus the
    # base file's long-term mean, which is what load_argo already assumes.
    import xarray as xr
    with xr.open_dataset(ARGO_DIR / "RG_ArgoClim_Temperature.nc",
                         decode_times=False) as base:
        mean = base["ARGO_TEMPERATURE_MEAN"].values.astype("float32")

    keys, blocks = [], []
    for p in got:
        with xr.open_dataset(p, decode_times=False) as ds:
            anom = ds["ARGO_TEMPERATURE_ANOMALY"].values.astype("float32")
            t = np.floor(ds["TIME"].values).astype(int)
        for i, m in enumerate(t):
            keys.append(np.datetime64("2004-01", "M") + int(m))
            blocks.append(anom[i] + mean)

    order = np.argsort(np.array(keys))
    keys = np.array(keys)[order]
    arr = np.stack(blocks)[order]
    out = ARGO_DIR / "RG_extended.npz"
    np.savez_compressed(out, keys=keys.astype("datetime64[M]").astype(int),
                        temp=arr)
    print(f"\nwrote {out}  {out.stat().st_size / 2**20:.0f} MB")
    print(f"months {keys[0]} to {keys[-1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
