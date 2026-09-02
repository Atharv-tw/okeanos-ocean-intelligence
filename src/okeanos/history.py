"""Append-only record of every scored run.

Skill changes for two different reasons - the model got better, or the dataset
got bigger - and a single overwritten results file cannot tell them apart. Every
run appends one line here with the years it used, so the progression is
recoverable months later without rerunning anything.

This is also the guard against a subtler mistake: as the ingest adds years, runs
made at different times stop being comparable. The recorded `train_years` and
`eval_years` are what make that visible instead of silent.

    from okeanos.history import record
    record({"model": "ridge", "train_years": [...], ...})
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from okeanos.log import get
from okeanos.paths import REPO_ROOT, results_dir

REPO_RESULTS = REPO_ROOT / "results"

log = get("history")

# Fields every record must carry for a row to be interpretable later.
REQUIRED = ("model", "train_years", "eval_years")


def record(entry: dict) -> dict:
    """Append one run. Returns the stored record, timestamp included."""
    missing = [k for k in REQUIRED if k not in entry]
    if missing:
        raise ValueError(f"history record missing {missing}")

    row = dict(entry)
    row.setdefault("recorded_at", datetime.now(timezone.utc)
                   .strftime("%Y-%m-%dT%H:%M:%SZ"))
    # train_years may legitimately be null - a checkpoint written before the
    # field existed can still be scored, and recording "unknown" is honest
    # where inventing a count would not be.
    years = entry["train_years"]
    row.setdefault("n_train_years", len(years) if years else None)

    out = results_dir()

    # Last line of defence, and it has already been needed. tests/conftest.py
    # redirects OKEANOS_RESULTS_DIR, but results/ is gitignored - so it is one
    # physical directory shared by every branch, and a test run from a branch
    # whose conftest predates that redirect writes synthetic runs straight into
    # the real record. Two rows scored on eight fake days landed between
    # genuine baselines exactly that way. Depending on conftest alone cannot
    # protect a directory that outlives the checkout.
    if os.environ.get("PYTEST_CURRENT_TEST") and out == REPO_RESULTS:
        raise RuntimeError(
            f"refusing to write a history row to {out} from inside a test. "
            "results/ is shared across branches, so this would put synthetic "
            "numbers in the real record. Set OKEANOS_RESULTS_DIR as "
            "tests/conftest.py does - and if this fired on a branch other "
            "than the one that added it, that branch needs the fix merged in."
        )

    out.mkdir(parents=True, exist_ok=True)
    with (out / "history.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    log.info("recorded %s (%d train years, sub RMSE %.3f)",
             row["model"], row["n_train_years"],
             row.get("rmse_mean_sub", float("nan")))
    return row


def load() -> list[dict]:
    """Every recorded run, oldest first. Bad lines are skipped, not fatal."""
    history = results_dir() / "history.jsonl"
    if not history.exists():
        return []
    rows = []
    with history.open(encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                log.warning("history line %d is not valid JSON - skipping", i)
    return rows


def latest_per_model() -> dict[str, dict]:
    """The most recent record for each model, by insertion order."""
    out: dict[str, dict] = {}
    for row in load():
        out[row["model"]] = row
    return out


def comparable(rows: list[dict]) -> bool:
    """True when every row used the same train and eval years.

    Runs made before and after a year finished ingesting are not comparable,
    however similar their numbers look.
    """
    if not rows:
        return True
    key = (tuple(rows[0]["train_years"]), tuple(rows[0]["eval_years"]))
    return all((tuple(r["train_years"]), tuple(r["eval_years"])) == key
               for r in rows)
