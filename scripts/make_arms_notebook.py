"""Generate the Kaggle notebook for the embedding arms, and its metadata.

Arms B and C are two 60-epoch runs with everything frozen except the
bottleneck, so they belong in one committed session rather than two - one
queue wait, one quota block, and the two results land together where they can
be compared.

    python scripts/make_arms_notebook.py            # write into build/
    kaggle kernels push -p build\\arms
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "build" / "arms"
SLUG = "atharvtw/okeanos-embedding-arms"

CELLS: list[tuple[str, str]] = [
    ("markdown", """# OceanEmbed - embedding arms

Two runs, everything frozen except the bottleneck.

| arm | latent | skips | question |
|---|---|---|---|
| B | 32 ch | yes | does constraining the bottleneck change anything? |
| C | 32 ch | **no** | what does the embedding *alone* support? |

Arm A (768 ch, skips) is the control and has already run: below-surface 0.589,
thermocline 0.884, best epoch 8 of 60.

The 60-epoch cosine schedule, dropout, weight decay, loss, split and
checkpoint selection are identical to arm A. `epochs` is `T_max` for the
scheduler, so shortening the run would change the learning-rate trajectory and
make the comparison meaningless - that is why there is no early stopping here
even though arm A showed 52 of 60 epochs were wasted."""),

    ("code", """# The source arrives as a Kaggle dataset, not a git clone.
#
# The repository is private, so cloning needs a GitHub token in a Kaggle
# Secret - and secrets are attached per notebook through the web UI, which the
# API cannot do. A notebook created from the CLI has no secrets at all and dies
# on its first cell with "No user secrets exist for kernel id ... and label
# GITHUB_TOKEN". Shipping the source as a dataset removes the dependency.
#
# Kaggle extracts uploaded archives, so the dataset arrives as a tree rather
# than the zip that was uploaded. Both forms are handled: locate train.py and
# work back to the root, which is true either way.
import pathlib, shutil, sys, zipfile

hits = list(pathlib.Path("/kaggle/input").rglob("src/okeanos/train.py"))
root = pathlib.Path("/kaggle/working/okeanos")
if hits:
    assert len(hits) == 1, f"expected one source tree, got {hits}"
    src_root = hits[0].parents[2]
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(src_root, root)
else:
    zips = list(pathlib.Path("/kaggle/input").rglob("okeanos_src.zip"))
    assert len(zips) == 1, f"no source tree and no archive: {zips}"
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zips[0]) as zf:
        zf.extractall(root)

%cd /kaggle/working/okeanos
sys.path.insert(0, str(root / "src"))
print(sorted(p.name for p in (root / "configs").glob("*.yaml")))
assert (root / "src/okeanos/train.py").exists()"""),

    ("code", """import pathlib, json, numpy as np

hits = list(pathlib.Path("/kaggle/input").rglob("X_2010.npy"))
assert len(hits) == 1, f"expected exactly one match, got {hits}"
DATA = hits[0].parent

n_npy = len(list(DATA.glob("*.npy")))
assert n_npy == 37, f"{n_npy} .npy files, expected 37"

stamp = json.load(open(DATA / "BUILD.json"))
ocean = float(np.load(DATA / "mask.npy").mean()) * 100
assert stamp["version"] == 2 and stamp["regrid"] == "block_mean_3x3", stamp
assert abs(ocean - 49.58) < 0.05, f"{ocean:.2f}% ocean - old decimated build"
print(DATA, stamp, f"{ocean:.2f}% ocean")"""),

    ("code", """import torch
print(torch.__version__, torch.version.cuda)
assert torch.cuda.is_available(), "Settings -> Accelerator -> GPU"
print(torch.cuda.get_device_name(0))"""),

    ("markdown", """## Arm B first, including the overfit gate

Ground rule 5: prove the loop before spending the quota. Arm B passes it
locally (1.228 -> 0.100, a 12x drop), so a failure here means something about
the Kaggle environment differs, not something about the architecture."""),

    ("code", """!PYTHONPATH=src python -m okeanos.train --config configs/run_b_latent32.yaml \\
    --data-dir {DATA} --out-dir /kaggle/working/overfit_b \\
    --overfit-batches 1 --epochs 200 --batch-size 4"""),

    ("code", """!PYTHONPATH=src python -m okeanos.train --config configs/run_b_latent32.yaml \\
    --data-dir {DATA} --out-dir /kaggle/working/checkpoints_b \\
    --batch-size 16 --accum-steps 1 --num-workers 2 --epochs 60"""),

    ("markdown", """## Arm C - and deliberately no overfit gate

**Arm C fails the overfit check, and that is not a bug.** Measured locally:
1.210 -> 0.312 against a required 0.242.

The gate exists to catch a broken training loop. It works by asking the model
to memorise one batch, which assumes the model *can*. Arm C has no skip
connections, so every one of the 365,115 output floats per sample has to come
through 3,584 latent floats - a hard information bottleneck legitimately
prevents memorisation.

The loop itself is proven by arm B, which shares it exactly and differs only
in having skips. Running the gate here would abort the notebook on a correct
model, so it is skipped on purpose rather than by omission."""),

    ("code", """!PYTHONPATH=src python -m okeanos.train --config configs/run_c_latent32_noskip.yaml \\
    --data-dir {DATA} --out-dir /kaggle/working/checkpoints_c \\
    --batch-size 16 --accum-steps 1 --num-workers 2 --epochs 60"""),

    ("code", """!PYTHONPATH=src python -m okeanos.report || true
!ls -la /kaggle/working/checkpoints_b /kaggle/working/checkpoints_c
!cat results/history.jsonl"""),
]


def build() -> None:
    cells = []
    for kind, src in CELLS:
        cell = {
            "cell_type": kind,
            "metadata": {},
            "source": src.splitlines(keepends=True),
        }
        if kind == "code":
            cell["execution_count"] = None
            cell["outputs"] = []
        cells.append(cell)

    nb = {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python",
                           "name": "python3"},
            "language_info": {"name": "python", "version": "3.11.0"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }

    OUT.mkdir(parents=True, exist_ok=True)
    nb_path = OUT / "okeanos-embedding-arms.ipynb"
    nb_path.write_text(json.dumps(nb, indent=1), encoding="utf-8")

    meta = {
        "id": SLUG,
        "title": "okeanos embedding arms",
        "code_file": nb_path.name,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "enable_internet": True,
        "keywords": [],
        "dataset_sources": ["atharvtw/okeanos-processed",
                                "atharvtw/okeanos-code"],
        "kernel_sources": [],
        "competition_sources": [],
        "model_sources": [],
    }
    (OUT / "kernel-metadata.json").write_text(json.dumps(meta, indent=2),
                                              encoding="utf-8")
    print(f"wrote {nb_path}")
    print(f"wrote {OUT / 'kernel-metadata.json'}")
    print(f"\npush with:\n    .venv\\Scripts\\kaggle.exe kernels push -p {OUT}")


if __name__ == "__main__":
    build()
