"""Validate against ARGO on the validation split, contemporaneously.

This script used to carry its own copy of the contemporaneous comparison while
`okeanos.validate_argo` still ran the climatological one - so the module wrote
the figures in `reports/` and the script produced the numbers we quoted, and
the two disagreed. The logic now lives in the module, which is what runs.

    .venv/Scripts/python.exe -m okeanos.validate_argo
    .venv/Scripts/python.exe scripts/argo_validate.py --years 2020 2021
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from okeanos.validate_argo import main  # noqa: E402

if __name__ == "__main__":
    # --years was this script's own spelling; the module takes --eval-split,
    # which reads the same years out of grid.SPLITS instead of trusting a pair
    # typed on the command line.
    argv = sys.argv[1:]
    if "--years" in argv:
        i = argv.index("--years")
        del argv[i:i + 3]
        sys.argv = [sys.argv[0], *argv]
        print("note: --years is ignored; the split comes from grid.SPLITS")
    raise SystemExit(main())
