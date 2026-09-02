"""Stage the processed arrays as an uploadable Kaggle dataset.

Training on a T4 means the arrays have to live on Kaggle, and getting that
wrong is expensive in two different ways.

**Uploading the test split would end the experiment.** 2022 is held out to be
scored exactly once, against a model that has never been tuned on it. Nothing
enforces that except discipline, so this script enforces it: ``test`` is
excluded unless you pass ``--include-test``, which prints a warning naming what
you are giving up. There is no reason to pass it before the final evaluation.

**Copying 8.7 GB to stage it is pure waste.** The staging directory is built
from hard links, so it occupies no additional disk and cannot drift from the
originals. Hard links work on NTFS without administrator rights as long as the
staging directory is on the same volume; the script falls back to copying and
says so when it is not.

The upload itself is a deliberate, separate step. This script prepares and
prints the command; it does not run it unless you pass ``--upload``.

Usage
-----
    python scripts/make_kaggle_dataset.py                 # stage train+val
    python scripts/make_kaggle_dataset.py --upload        # stage and push
    python scripts/make_kaggle_dataset.py --include-test  # final scoring only
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from okeanos.data.build_dataset import processed_ok  # noqa: E402
from okeanos.dataset import split_years  # noqa: E402
from okeanos.log import human_bytes  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = REPO_ROOT / "data" / "processed"
STAGING = REPO_ROOT / "data" / "kaggle"

SLUG = "okeanos-processed"
TITLE = "Okeanos processed GLORYS arrays (SIH26066)"


def link_or_copy(src: Path, dst: Path) -> str:
    """Hard link if we can, copy if we must. Returns which happened."""
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)
        return "link"
    except OSError:
        shutil.copy2(src, dst)
        return "copy"


def stage(splits: list[str], staging: Path) -> tuple[list[int], int]:
    staging.mkdir(parents=True, exist_ok=True)

    years: list[int] = []
    for split in splits:
        for year in split_years(split):
            if not processed_ok(year):
                print(f"  ! {year} ({split}) is not built - skipping")
                continue
            years.append(year)

    if not years:
        sys.exit("nothing to stage: no processed years found in data/processed")

    mask = PROCESSED / "mask.npy"
    if not mask.exists():
        sys.exit(f"missing {mask} - the loss cannot be masked without it")

    # BUILD.json travels with the arrays. Without it the uploaded dataset says
    # nothing about how it was coarsened, and a training run on Kaggle cannot
    # tell a current dataset from one built by an older method - the arrays
    # look identical and differ by 0.065 degC.
    stamp = PROCESSED / "BUILD.json"
    if not stamp.exists():
        sys.exit(f"missing {stamp} - these arrays predate build provenance; "
                 "re-run the ingest before uploading them")

    total, copied = 0, 0
    for year in years:
        for prefix in ("X", "Y", "t"):
            src = PROCESSED / f"{prefix}_{year}.npy"
            how = link_or_copy(src, staging / src.name)
            copied += how == "copy"
            total += src.stat().st_size
    for extra in (mask, stamp):
        copied += link_or_copy(extra, staging / extra.name) == "copy"
        total += extra.stat().st_size

    if copied:
        print(f"  note: {copied} file(s) had to be copied rather than linked "
              f"(staging is probably on another volume) - this used real disk")

    return years, total


def write_metadata(staging: Path, username: str, years: list[int]) -> Path:
    meta = {
        "title": TITLE,
        "id": f"{username}/{SLUG}",
        "licenses": [{"name": "CC-BY-NC-SA-4.0"}],
        "description": (
            "Daily 0.25 deg surface fields and 15-level subsurface temperature "
            "for the North Indian Ocean (5-30N, 45-105E), derived from "
            "GLORYS12V1 for SIH26066. Years: "
            + ", ".join(str(y) for y in years)
            + ". Arrays follow the contract in the Okeanos repository: "
            "X_<year>.npy (n_days, C, 101, 241), Y_<year>.npy "
            "(n_days, 15, 101, 241), t_<year>.npy (n_days,) datetime64[D], "
            "mask.npy (101, 241) bool where True is ocean."
        ),
    }
    path = staging / "dataset-metadata.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--username", default=os.environ.get("KAGGLE_USERNAME"),
                    help="Kaggle username; also read from $KAGGLE_USERNAME")
    ap.add_argument("--staging", type=Path, default=STAGING)
    ap.add_argument("--processed", type=Path, default=None,
                    help="source directory; default data/processed. Use "
                         "data/processed_b to stage the Stage B inputs.")
    ap.add_argument("--slug", default=None,
                    help="dataset slug; default okeanos-processed")
    ap.add_argument("--include-test", action="store_true",
                    help="also upload the 2022 test split (final scoring only)")
    ap.add_argument("--upload", action="store_true",
                    help="run the kaggle CLI as well as preparing the folder")
    ap.add_argument("--message", default="rebuild from data/processed",
                    help="version note when the dataset already exists")
    args = ap.parse_args()

    global PROCESSED, SLUG, TITLE
    if args.processed:
        PROCESSED = args.processed
    if args.slug:
        SLUG = args.slug
    if PROCESSED.name.endswith("_b"):
        TITLE = "Okeanos Stage B satellite inputs (SIH26066)"

    splits = ["train", "val"]
    if args.include_test:
        print("WARNING: including the test split.\n"
              "  2022 exists to be scored once, by a model that was never tuned\n"
              "  on it. Once it is on Kaggle beside the training data that\n"
              "  guarantee rests on nothing. Do this only for final scoring.\n")
        splits.append("test")

    print(f"staging {' + '.join(splits)} into {args.staging}")
    years, total = stage(splits, args.staging)
    print(f"  {len(years)} years, {human_bytes(total)}: "
          f"{', '.join(str(y) for y in years)}")

    if not args.username:
        print("\nNo Kaggle username given, so dataset-metadata.json was not written.")
        print("Rerun with --username <you> once you have an account.")
        return

    meta = write_metadata(args.staging, args.username, years)
    print(f"  wrote {meta}")

    # No --dir-mode: it governs how *subdirectories* are packed, and the
    # staging tree is deliberately flat. Passing --dir-mode zip here would
    # imply the arrays get compressed, which they do not - and float32 ocean
    # fields would barely compress anyway.
    create = ["kaggle", "datasets", "create", "-p", str(args.staging)]
    version = ["kaggle", "datasets", "version", "-p", str(args.staging),
               "-m", args.message]

    if not args.upload:
        print("\nTo upload (first time, then for every later refresh):")
        print("    " + " ".join(create))
        print("    " + " ".join(version))
        return

    if shutil.which("kaggle") is None:
        sys.exit("kaggle CLI not found: pip install kaggle, then place "
                 "kaggle.json in ~/.kaggle/")

    print("\nuploading - this is bandwidth-bound and will take hours on a slow link")
    rc = subprocess.call(create)
    if rc != 0:
        print("create failed (the dataset probably exists); trying version")
        rc = subprocess.call(version)
    sys.exit(rc)


if __name__ == "__main__":
    main()
