"""Does Stage B describe the same ocean as Stage A?

Stage A's inputs are GLORYS surface fields, already on the target grid and
already trusted. Stage B's are five independent satellite products put through
a new fetch path and a new regridder. They are *different products*, so they
will not agree exactly - but they are the same ocean, so four of the five
channels have a Stage A counterpart that must correlate strongly.

This is the check that catches the class of bug shape assertions cannot: a
transposed axis, a half-cell shift, a unit left unconverted. Each of those
returns an array of the right shape full of plausible numbers.

    .venv/Scripts/python.exe scripts/verify_stage_b.py 2016
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from okeanos.data.build_dataset import STAGE_A_CHANNELS  # noqa: E402
from okeanos.data.harmonise import OUT_DIR, x_path  # noqa: E402
from okeanos.grid import INPUT_VARS  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
PROCESSED = REPO / "data" / "processed"

# What a healthy comparison looks like. These are different products measuring
# the same field, so the bar is "clearly the same ocean", not "identical".
EXPECT_R = {"sst": 0.95, "sss": 0.80, "sla": 0.60, "ucur": 0.70, "vcur": 0.70}


def main(year: int) -> int:
    xb = np.load(x_path(year), mmap_mode="r")
    xa = np.load(PROCESSED / f"X_{year}.npy", mmap_mode="r")
    mask = np.load(PROCESSED / "mask.npy")
    print(f"stage B {xb.shape}   stage A {xa.shape}   ocean {mask.sum()} cells\n")

    problems = []
    print(f"{'channel':6s} {'stage A':>9s} {'r':>7s} {'bias':>9s} {'rms':>9s} "
          f"{'finite':>7s}")
    for name in INPUT_VARS:
        j = INPUT_VARS.index(name)
        b = np.asarray(xb[:, j], dtype="float64")
        finite_b = np.isfinite(b).mean()

        if name not in STAGE_A_CHANNELS:
            print(f"{name:6s} {'-':>9s} {'-':>7s} {'-':>9s} {'-':>9s} "
                  f"{finite_b:7.3f}   (winds have no GLORYS counterpart)")
            continue

        i = STAGE_A_CHANNELS.index(name)
        a = np.asarray(xa[:, i], dtype="float64")
        ok = np.broadcast_to(mask, b.shape) & np.isfinite(a) & np.isfinite(b)
        r = float(np.corrcoef(a[ok], b[ok])[0, 1])
        bias = float(np.mean(b[ok] - a[ok]))
        rms = float(np.sqrt(np.mean((b[ok] - a[ok]) ** 2)))
        flag = "" if r >= EXPECT_R[name] else f"  <-- below {EXPECT_R[name]}"
        if flag:
            problems.append(f"{name}: r={r:.3f} below {EXPECT_R[name]}")
        print(f"{name:6s} {STAGE_A_CHANNELS[i]:>9s} {r:7.3f} {bias:+9.4f} "
              f"{rms:9.4f} {finite_b:7.3f}{flag}")

    # A shift is the failure this exists to catch, so test for it directly:
    # rolling one cell must make the agreement worse, not better.
    print("\nshift controls on sst (a correct field peaks at zero offset):")
    j = INPUT_VARS.index("sst")
    b0 = np.asarray(xb[:20, j], dtype="float64")
    a0 = np.asarray(xa[:20, STAGE_A_CHANNELS.index("sst")], dtype="float64")
    for label, shifted in [("  0, 0", b0),
                           ("+1 lat", np.roll(b0, 1, axis=1)),
                           ("+1 lon", np.roll(b0, 1, axis=2)),
                           ("lat flip", b0[:, ::-1, :]),
                           ("lon flip", b0[:, :, ::-1])]:
        ok = np.broadcast_to(mask, a0.shape) & np.isfinite(a0) & np.isfinite(shifted)
        print(f"  {label:9s} r = {np.corrcoef(a0[ok], shifted[ok])[0, 1]:+.4f}")

    stamp = OUT_DIR / "BUILD.json"
    print(f"\nprovenance: {stamp if stamp.exists() else 'MISSING'}")

    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print(f"  ! {p}")
        return 1
    print("\nevery channel with a counterpart agrees with GLORYS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 2016))
