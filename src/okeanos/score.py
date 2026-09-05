"""Score a frozen checkpoint against a split, without training anything.

Training and evaluation are separate acts, and conflating them costs you the
one thing a test split is for. `train.py` scores the validation split as a
by-product of finishing; that is convenient during development and exactly
wrong for a final number. This module exists so a checkpoint can be scored:

  * **once**, deliberately, long after the run that produced it;
  * with the normalisation statistics **from the checkpoint**, never recomputed
    - recomputing them on the split being scored leaks it into the input
      scaling and returns a confidently better number with no error anywhere;
  * with the result recorded in `results/history.jsonl` alongside the
    baselines, so it is comparable rather than merely printed.

The test split is treated as one-shot. 2022 is held out to be scored by a model
that was never tuned on it, and that property survives exactly as long as
nobody scores it twice and keeps the better answer. Scoring `test` therefore
requires `--confirm-final`, and refuses outright if a test row for this model
already exists - `--force` overrides, and is recorded in the row so the
override is visible to whoever reads the history later.

Usage
-----
    python -m okeanos.score --checkpoint checkpoints/best.pt --split val
    python -m okeanos.score --checkpoint checkpoints/best.pt --split test \
        --confirm-final
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from pathlib import Path

import numpy as np
import torch

from okeanos.dataset import OceanDataset, load_mask
from okeanos.evaluate import evaluate, report, save_curve
from okeanos.history import load as load_history
from okeanos.history import record
from okeanos.log import get
from okeanos.paths import results_dir
from okeanos.train import (
    DEFAULT_DATA,
    REPO_ROOT,
    load_for_inference,
    predict_split,
    resolve_device,
    resolve_stage,
)

log = get("score")


def checkpoint_fingerprint(path: Path) -> str:
    """First 12 hex of the file's sha256.

    Two runs can share a filename, a split and an epoch count and still be
    different weights. The fingerprint is what makes a recorded number point at
    one specific set of them.
    """
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:12]


def already_scored(split: str) -> list[dict]:
    """Existing history rows for this model on this split."""
    return [r for r in load_history()
            if r.get("model") == "unet" and r.get("eval_split") == split]


def score(args: argparse.Namespace, ckpt: Path, stem_suffix: str = "",
          event: str | None = None) -> dict:
    ckpt = Path(ckpt)
    if not ckpt.exists():
        sys.exit(f"no checkpoint at {ckpt}")

    data_dir = Path(args.data_dir or DEFAULT_DATA)
    if not data_dir.is_absolute():
        data_dir = REPO_ROOT / data_dir

    device = resolve_device(args.device)
    model, norm, ck = load_for_inference(ckpt, map_location=device)
    model = model.to(device)

    fingerprint = checkpoint_fingerprint(ckpt)
    train_years = ck.get("train_years")
    if train_years is None:
        # Checkpoints written before train_years was stored. The row would be
        # uninterpretable without it, so say so rather than recording a guess.
        log.warning("%s predates train_years being stored; the history row will "
                    "carry null for it", ckpt.name)

    mask = load_mask(data_dir)
    ds = OceanDataset(data_dir, args.split, norm=norm, mask=mask,
                      max_days=args.max_days)
    log.info("scoring %s on %s: %d days across %s, checkpoint %s (epoch %s)",
             ckpt.name, args.split, len(ds),
             ", ".join(str(y) for y in ds.years), fingerprint,
             ck.get("epoch", "?"))

    pred, true = predict_split(model, ds, device, norm, args.batch_size)
    res = evaluate(pred, true, mask)
    print(report(res, name=f"unet [{args.split}, {len(ds)} days, {fingerprint}]"))

    out = results_dir()
    out.mkdir(parents=True, exist_ok=True)
    stem = ("unet" if args.split == "val" else f"unet_{args.split}") + stem_suffix
    np.savez(out / f"baseline_{stem}.npz",
             **{k: v for k, v in res.items() if isinstance(v, np.ndarray)})

    in_channels = int(ck["in_channels"])
    meta = {
        "model": "unet",
        "train_years": train_years,
        "eval_split": args.split,
        "eval_years": ds.years,
        "eval_days": len(ds),
        "in_channels": in_channels,
        # From the checkpoint's own config, not from the channel count: a
        # Stage A run with derived coordinate channels has nine of them and
        # would otherwise be recorded as the valid satellite configuration.
        "stage": resolve_stage(ck["config"], in_channels),
        "checkpoint": ckpt.name,
        "checkpoint_sha": fingerprint,
        "checkpoint_epoch": ck.get("epoch"),
        "scored_from_checkpoint": True,
        "mean_rmse": res["rmse_mean"],
        "mean_corr": res["corr_mean"],
    }
    if args.force:
        meta["forced_rescore"] = True
    if event is not None:
        # Checkpoints scored in one invocation share this. It is what
        # distinguishes three seed replicates of a single frozen configuration
        # from three separate attempts at the same split.
        meta["scoring_event"] = event
    with (out / f"baseline_{stem}.json").open("w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
    save_curve(res, out / f"rmse_by_depth_{stem}.png", title=f"U-Net ({args.split})")

    record({**meta,
            "rmse_mean_sub": res["rmse_mean_sub"],
            "corr_mean_sub": res["corr_mean_sub"],
            "rmse_thermocline": res["rmse_thermocline"],
            "corr_thermocline": res["corr_thermocline"]})
    return res


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--checkpoint", type=Path, required=True, nargs="+",
                    help="one or more checkpoints. Several are scored as a "
                         "single event, which is the honest way to score seed "
                         "replicates of one frozen configuration: they are all "
                         "scored before any result is seen, so there is no "
                         "opportunity to look and choose.")
    ap.add_argument("--split", default="val", choices=["train", "val", "test"])
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--device", default=None, help="cuda, cpu; default: auto")
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--max-days", type=int, default=60,
                    help="evenly spread subsample; predictions and truth are "
                         "held in RAM, and a full split is ~21 GB. 0 for all.")
    ap.add_argument("--confirm-final", action="store_true",
                    help="required to score the test split")
    ap.add_argument("--force", action="store_true",
                    help="score a split that has already been scored; recorded")
    args = ap.parse_args(argv)

    if args.max_days == 0:
        args.max_days = None

    if args.split == "test":
        if not args.confirm_final:
            sys.exit(
                "Refusing to score the test split without --confirm-final.\n"
                "  2022 is held out so one number can be produced by a model that\n"
                "  was never tuned on it. That is worth one deliberate keystroke."
            )
        prior = already_scored("test")
        if prior and not args.force:
            when = ", ".join(str(r.get("recorded_at")) for r in prior)
            sys.exit(
                f"The test split has already been scored ({when}).\n"
                "  Scoring it again and keeping the better answer is how a held-out\n"
                "  split stops being held out. If you genuinely need to rescore -\n"
                "  the pipeline changed, say - pass --force; the row will record\n"
                "  that it was forced."
            )
        log.warning("scoring the TEST split - this is the one-shot final number")

    ckpts = [Path(c) for c in args.checkpoint]
    for c in ckpts:
        if not c.exists():
            sys.exit(f"no checkpoint at {c}")

    # One identifier for the whole invocation, so the rows say they came from a
    # single event rather than from repeated attempts.
    event = uuid.uuid4().hex[:12] if len(ckpts) > 1 else None
    results = []
    with torch.no_grad():
        for c in ckpts:
            suffix = "" if len(ckpts) == 1 else f"_{c.parent.name}"
            results.append((c.parent.name, score(args, c, suffix, event)))

    if len(results) > 1:
        subs = np.array([r["rmse_mean_sub"] for _, r in results])
        ths = np.array([r["rmse_thermocline"] for _, r in results])
        print()
        print(f"{len(results)} checkpoints, one scoring event {event}")
        print(f"{'checkpoint':30s} {'below-surface':>14s} {'thermocline':>12s}")
        for name, r in results:
            print(f"{name:30s} {r['rmse_mean_sub']:14.4f} "
                  f"{r['rmse_thermocline']:12.4f}")
        print(f"{'mean':30s} {subs.mean():14.4f} {ths.mean():12.4f}")
        if len(results) > 2:
            print(f"{'sd':30s} {subs.std(ddof=1):14.4f} "
                  f"{ths.std(ddof=1):12.4f}")


if __name__ == "__main__":
    main()
