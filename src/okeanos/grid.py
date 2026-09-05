"""Target grid for OceanEmbed / SIH26066.

Every number here is fixed by the problem statement. Nothing downstream should
redefine a grid; import from this module instead so the pipeline, the model and
the evaluation all agree on shape and ordering.
"""

from __future__ import annotations

import numpy as np

# --- Domain: North Indian Ocean, per the problem statement -------------------
LAT_MIN, LAT_MAX = 5.0, 30.0
LON_MIN, LON_MAX = 45.0, 105.0
RESOLUTION = 0.25

LAT = np.arange(LAT_MIN, LAT_MAX + RESOLUTION / 2, RESOLUTION)
LON = np.arange(LON_MIN, LON_MAX + RESOLUTION / 2, RESOLUTION)

N_LAT = len(LAT)   # 101
N_LON = len(LON)   # 241

# --- The 15 target depth levels, in metres -----------------------------------
DEPTHS = np.array(
    [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000],
    dtype=float,
)
N_DEPTH = len(DEPTHS)  # 15

# --- Surface input channels, in fixed order ----------------------------------
# The model's input channel order is defined here and nowhere else.
INPUT_VARS = ["sst", "sss", "sla", "ucur", "vcur", "uwnd", "vwnd"]
N_INPUT = len(INPUT_VARS)  # 7

# --- Time splits: strictly separated, never shuffled -------------------------
# Adjacent days are near-identical, so a random split leaks and inflates scores.
SPLITS = {
    "train": ("2010-01-01", "2019-12-31"),
    "val": ("2020-01-01", "2021-12-31"),
    "test": ("2022-01-01", "2022-12-31"),
}


def grid_shape() -> tuple[int, int]:
    """(n_lat, n_lon) of the target grid."""
    return N_LAT, N_LON


def target_shape() -> tuple[int, int, int]:
    """(n_depth, n_lat, n_lon) of one day's target field."""
    return N_DEPTH, N_LAT, N_LON


def input_shape() -> tuple[int, int, int]:
    """(n_input, n_lat, n_lon) of one day's input stack."""
    return N_INPUT, N_LAT, N_LON


def describe() -> str:
    cells = N_LAT * N_LON
    return (
        f"OceanEmbed target grid\n"
        f"  domain     {LAT_MIN}-{LAT_MAX}N, {LON_MIN}-{LON_MAX}E @ {RESOLUTION} deg\n"
        f"  grid       {N_LAT} lat x {N_LON} lon = {cells:,} cells\n"
        f"  depths     {N_DEPTH} levels, {DEPTHS[0]:.0f}-{DEPTHS[-1]:.0f} m\n"
        f"  inputs     {N_INPUT} channels: {', '.join(INPUT_VARS)}\n"
        f"  splits     " + "  ".join(f"{k}:{v[0][:4]}-{v[1][:4]}" for k, v in SPLITS.items())
    )


if __name__ == "__main__":
    print(describe())
