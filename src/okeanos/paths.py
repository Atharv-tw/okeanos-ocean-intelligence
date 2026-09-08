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


def data_dir() -> Path:
    """The processed archive, honouring OKEANOS_DATA_DIR.

    Defaults to Stage B. `data/processed` is Stage A - five GLORYS-derived
    channels - which `CLAUDE.md` says may never be presented as a result, so it
    is not a safe default for anything user-facing.
    """
    override = os.environ.get("OKEANOS_DATA_DIR")
    return Path(override) if override else REPO_ROOT / "data" / "processed_b"


def checkpoint_path() -> Path:
    """The checkpoint to serve, honouring OKEANOS_CHECKPOINT.

    Defaults to seed 42 of the frozen ensemble (`docs/FREEZE.md`). One declared
    seed rather than an ensemble mean: averaging the three would be a different
    model whose skill has never been measured, and `okeanos.score` refuses a
    second scoring of the test split.
    """
    override = os.environ.get("OKEANOS_CHECKPOINT")
    if override:
        return Path(override)
    return REPO_ROOT / "checkpoints_frozen" / "seed42" / "best.pt"
