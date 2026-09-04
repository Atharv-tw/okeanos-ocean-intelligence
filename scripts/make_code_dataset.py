"""Ship the source to Kaggle as a dataset, so notebooks need no GitHub token.

The repository is private, so a notebook that clones it needs a personal access
token in a Kaggle Secret - and secrets are attached per notebook through the
web UI, which cannot be automated. A run created from the API therefore fails
on its first cell with

    No user secrets exist for kernel id <n> and label GITHUB_TOKEN

Uploading the source as a dataset removes the dependency: no token, no UI step,
and a notebook can be created and launched entirely from the CLI. The cost is
re-uploading when the code changes, which is a few hundred kilobytes and a few
seconds.

Only what training imports is included - src/ and configs/. Not tests, not
docs, not data.

    python scripts/make_code_dataset.py --username atharvtw --upload
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STAGING = REPO / "build" / "code"
SLUG = "okeanos-code"

INCLUDE = [("src/okeanos", "**/*.py"), ("configs", "*.yaml")]


ARCHIVE = "okeanos_src.zip"


def stage(staging: Path) -> int:
    """Collect the source into one archive.

    A single zip rather than a directory tree, because `kaggle datasets
    create` silently skips subdirectories unless told how to pack them - it
    reports success having uploaded nothing.

    Note what happens on the other side: **Kaggle extracts the archive**, so the
    dataset presents the tree, not the zip. The notebook therefore looks for
    `src/okeanos/train.py` and works back to the root, which is correct whether
    the archive was expanded or not. Do not assume the uploaded shape is the
    served shape.
    """
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    import zipfile
    n = 0
    with zipfile.ZipFile(staging / ARCHIVE, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, pattern in INCLUDE:
            for path in sorted((REPO / root).glob(pattern)):
                if "__pycache__" in path.parts:
                    continue
                zf.write(path, path.relative_to(REPO).as_posix())
                n += 1
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--username", default="atharvtw")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--message", default="sync source")
    args = ap.parse_args()

    n = stage(STAGING)
    size = sum(p.stat().st_size for p in STAGING.rglob("*") if p.is_file())
    print(f"staged {n} files, {size/1024:.0f} KB into {STAGING}")

    meta = {
        "title": "Okeanos source (SIH26066)",
        "id": f"{args.username}/{SLUG}",
        "licenses": [{"name": "CC-BY-NC-SA-4.0"}],
        "description": (
            "Training source for the Okeanos subsurface temperature "
            "reconstruction (SIH26066): src/okeanos and configs. Uploaded so "
            "Kaggle notebooks need no GitHub token for a private repository."
        ),
    }
    (STAGING / "dataset-metadata.json").write_text(json.dumps(meta, indent=2),
                                                   encoding="utf-8")

    kaggle = REPO / ".venv" / "Scripts" / "kaggle.exe"
    create = [str(kaggle), "datasets", "create", "-p", str(STAGING)]
    version = [str(kaggle), "datasets", "version", "-p", str(STAGING),
               "-m", args.message]

    if not args.upload:
        print("\nto upload:")
        print("   ", " ".join(create))
        print("   ", " ".join(version))
        return

    # Pass an absolute path with native separators: the CLI builds its
    # resumable-upload temp filename with path.replace(os.path.sep, '_') and a
    # forward slash survives into it as a directory that was never created.
    #
    # The exit code cannot be trusted. `datasets create` against an existing
    # title prints "Dataset creation error: The requested title ... is already
    # in use" and **exits 0**, so a `rc != 0` fallback never fires: the file
    # uploads, nothing is versioned, and the next notebook trains against
    # whatever code was there before. That is how a run gets scored with the
    # wrong source and nothing says so. Match the output, not the status.
    out = subprocess.run(create, capture_output=True, text=True)
    print(out.stdout, end="")
    if out.stderr:
        print(out.stderr, end="")
    combined = (out.stdout + out.stderr).lower()
    failed = out.returncode != 0 or "error" in combined

    if not failed:
        sys.exit(0)

    print("\ncreate did not take (dataset exists); pushing a version instead")
    ver = subprocess.run(version, capture_output=True, text=True)
    print(ver.stdout, end="")
    if ver.stderr:
        print(ver.stderr, end="")
    vcombined = (ver.stdout + ver.stderr).lower()
    if ver.returncode != 0 or "error" in vcombined:
        print("\nVERSION FAILED - Kaggle still has the previous source. "
              "A notebook launched now would train against stale code.")
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
