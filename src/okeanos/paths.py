"""Where results are written, and how tests keep out of them.

`results/` is the traceable record: `history.jsonl` plus the per-model arrays
every figure and table regenerates from. Four modules used to derive that path
independently from `__file__`, which made it unoverridable - and a test suite
that exercises the training loop then appends synthetic runs to the same file
the real ladder lives in. That happened: a `unet` row scored on eight
synthetic days of two fake years landed between real baseline records, in a
gitignored file where `git status` would never show it.

`OKEANOS_RESULTS_DIR` redirects the whole directory. `tests/conftest.py` points
it at a tmp tree for the session, on the same reasoning that already keeps test
logging out of `logs/okeanos.log`.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def results_dir() -> Path:
    """The results directory, honouring OKEANOS_RESULTS_DIR.

    Read on every call rather than cached at import, so a test fixture setting
    the variable works regardless of import order.
    """
    override = os.environ.get("OKEANOS_RESULTS_DIR")
    return Path(override) if override else REPO_ROOT / "results"
