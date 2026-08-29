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
from datetime import datetime, timezone
from pathlib import Path

from okeanos.log import get

log = get("history")

REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS = REPO_ROOT / "results"
HISTORY = RESULTS / "history.jsonl"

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
    row.setdefault("n_train_years", len(entry["train_years"]))

    RESULTS.mkdir(exist_ok=True)
    with HISTORY.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    log.info("recorded %s (%d train years, sub RMSE %.3f)",
             row["model"], row["n_train_years"],
             row.get("rmse_mean_sub", float("nan")))
    return row


def load() -> list[dict]:
    """Every recorded run, oldest first. Bad lines are skipped, not fatal."""
    if not HISTORY.exists():
        return []
    rows = []
    with HISTORY.open(encoding="utf-8") as fh:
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
