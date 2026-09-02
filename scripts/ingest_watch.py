"""One-shot health check for a running ingest.

Watching a long job by tailing its log tells you it is alive, not that it is
well. This reports progress and then checks the specific ways this ingest has
failed or could fail, so a monitor can say "fine" with something behind it.

Exit status is the signal: 0 healthy, 1 something needs attention, 2 finished.

    .venv/Scripts/python.exe scripts/ingest_watch.py
"""

from __future__ import annotations

import contextlib
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from okeanos.data.build_dataset import (  # noqa: E402
    BUILD_VERSION,
    check_build_stamp,
    processed_ok,
)
from okeanos.grid import N_DEPTH, N_LAT, N_LON, SPLITS  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
PROCESSED = REPO / "data" / "processed"
RAW = REPO / "data" / "raw"
LOG = REPO / "logs" / "okeanos.log"

YEARS = list(range(int(SPLITS["train"][0][:4]),
                   max(int(v[1][:4]) for v in SPLITS.values()) + 1))

# Thresholds. Free space is the one with real consequences: a year needs its
# ~6.3 GB of raw plus the arrays it builds before the raw is freed.
MIN_FREE_GB = 15.0
MAX_WORKER_MB = 5800          # a worker peaked at ~5.5 GB of 7.3 GB total
STALL_MINUTES = 30            # nothing written for this long means stuck

# The mask is the load-bearing check on this particular rebuild. Block averaging
# with a 5-of-9 coverage rule measured 49.58% ocean; the old centre-point rule
# gave 49.46%. The two failure modes have distinctive values, so the number
# says which one happened rather than merely that something is wrong.
MASK_EXPECTED = 49.58
MASK_TOLERANCE = 0.25
MASK_DIAGNOSIS = [
    (50.97, "coverage threshold not applied at all (this is the >=1-of-9 result)"),
    (47.72, "requiring all 9 source points (MIN_BLOCK_COVERAGE too strict)"),
    (49.46, "the old decimated mask survived - it was not deleted before rebuilding"),
]


def free_gb() -> float:
    return shutil.disk_usage(REPO).free / 2**30


def idle_minutes() -> tuple[float | None, str]:
    """Minutes since anything moved, and what last moved.

    The log alone is the wrong signal. copernicusmarine reports download
    progress through a progress bar, not through our logger, so a perfectly
    healthy year writes nothing to okeanos.log for the twenty to forty minutes
    its profile takes to arrive. A stall check watching only the log would fire
    on every single year.

    A download that is progressing is writing to its .part file, so the
    freshest of (log, temp files) is what actually distinguishes working from
    stuck.
    """
    stamps: list[tuple[float, str]] = []
    if LOG.exists():
        stamps.append((LOG.stat().st_mtime, "log"))
    for p in RAW.rglob("*.part*"):
        with contextlib.suppress(OSError):
            stamps.append((p.stat().st_mtime, f"download {p.name[:40]}"))
    if not stamps:
        return None, "nothing"
    newest, what = max(stamps)
    return (time.time() - newest) / 60.0, what


def workers() -> list[tuple[str, int]]:
    """(pid, resident MB) for every running python, via tasklist."""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV"],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return []
    found = []
    for line in out.splitlines()[1:]:
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 5:
            mem = re.sub(r"[^\d]", "", parts[4])
            if mem:
                found.append((parts[1], int(mem) // 1024))
    return found


def tail(n: int = 3) -> list[str]:
    if not LOG.exists():
        return []
    with LOG.open(encoding="utf-8", errors="replace") as fh:
        return [ln.rstrip() for ln in fh.readlines()[-n:]]


def main() -> int:
    problems: list[str] = []
    notes: list[str] = []

    done = [y for y in YEARS if processed_ok(y)]
    outstanding = [y for y in YEARS if y not in done]
    finished = not outstanding

    print(f"[{datetime.now(timezone.utc):%H:%M:%SZ}] "
          f"{len(done)}/{len(YEARS)} years built"
          + (f"  ({', '.join(str(y) for y in done)})" if done else ""))

    # --- disk -------------------------------------------------------------
    gb = free_gb()
    print(f"  disk free   : {gb:.1f} GB")
    if gb < MIN_FREE_GB:
        problems.append(f"disk free {gb:.1f} GB is below {MIN_FREE_GB} GB")

    # --- memory -----------------------------------------------------------
    procs = workers()
    if procs:
        worst = max(procs, key=lambda p: p[1])
        print(f"  python procs: {len(procs)}, largest {worst[1]} MB (pid {worst[0]})")
        if worst[1] > MAX_WORKER_MB:
            problems.append(f"worker pid {worst[0]} at {worst[1]} MB "
                            f"(limit {MAX_WORKER_MB} MB of 7.3 GB total)")
    elif not finished:
        problems.append("no python process running, but the ingest is not finished")

    # --- progress ---------------------------------------------------------
    age, what = idle_minutes()
    if age is not None:
        print(f"  last moved  : {age:.0f} min ago ({what})")
        if age > STALL_MINUTES and not finished:
            problems.append(f"nothing has moved for {age:.0f} min - "
                            "download or build may be stuck")

    # --- years that gave up ------------------------------------------------
    # A give-up is a fact about the past, not a live fault. The ingest is
    # resumable, so an abandoned year is picked up by a second pass rather than
    # needing intervention now. Reporting it as a problem on every cycle would
    # make the monitor cry continuously for something already understood, and a
    # monitor that always complains is one nobody reads. It becomes a note; the
    # year simply stays in `outstanding` until a retry pass builds it.
    gave_up: list[str] = []
    if LOG.exists():
        text = LOG.read_text(encoding="utf-8", errors="replace")[-400_000:]
        for m in re.finditer(r"(\d{4}) (\w+) giving up after \d+ attempts", text):
            year = int(m.group(1))
            if not processed_ok(year):
                gave_up.append(f"{m.group(1)} {m.group(2)}")
    if gave_up:
        seen = sorted(set(gave_up))
        print(f"  gave up     : {', '.join(seen)}  (a second ingest pass will "
              "retry these; completed years are skipped)")

    # --- stray temp files -------------------------------------------------
    # Only a temp file that has stopped being written is a stray. The one the
    # current download is filling is the healthiest thing on the disk.
    strays = [p for p in list(RAW.rglob("*.part*")) + list(PROCESSED.glob("*.part*"))
              if time.time() - p.stat().st_mtime > STALL_MINUTES * 60]
    for p in strays:
        problems.append(f"stale temp file left behind: {p.name}")

    # --- shapes of what has been built ------------------------------------
    import numpy as np
    for y in done:
        x = np.load(PROCESSED / f"X_{y}.npy", mmap_mode="r")
        t = np.load(PROCESSED / f"Y_{y}.npy", mmap_mode="r")
        days = 366 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 365
        if x.shape[0] != days or t.shape[0] != days:
            problems.append(f"{y}: {x.shape[0]} days, expected {days}")
        if x.shape[2:] != (N_LAT, N_LON) or t.shape[1:] != (N_DEPTH, N_LAT, N_LON):
            problems.append(f"{y}: wrong shape X={x.shape} Y={t.shape}")

    # --- the mask, which is what this rebuild is actually about ------------
    mask_file = PROCESSED / "mask.npy"
    if mask_file.exists():
        pct = float(np.load(mask_file).mean()) * 100
        line = f"  mask        : {pct:.2f}% ocean (expect {MASK_EXPECTED:.2f}%)"
        if abs(pct - MASK_EXPECTED) > MASK_TOLERANCE:
            why = next((d for v, d in MASK_DIAGNOSIS if abs(pct - v) < 0.2),
                       "unrecognised - investigate before trusting any of this")
            problems.append(f"mask is {pct:.2f}% ocean, expected "
                            f"{MASK_EXPECTED:.2f}%: {why}")
            line += "  <-- WRONG"
        print(line)

    # --- provenance -------------------------------------------------------
    stale = check_build_stamp(PROCESSED)
    if stale and done:
        problems.append(f"build stamp: {stale}")
    elif not stale:
        notes.append(f"BUILD.json present, version {BUILD_VERSION}")

    for ln in tail(2):
        print(f"  | {ln[:130]}")

    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print(f"  ! {p}")
        return 1

    if finished:
        print(f"\nFINISHED: {len(done)}/{len(YEARS)} years, "
              + "; ".join(notes))
        print("  Every existing model number is now void - re-run the baselines")
        print("  and the network together before quoting any of them.")
        return 2

    print(f"  healthy; {len(outstanding)} year(s) outstanding")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
