"""Generate Kaggle notebooks from one shared preamble.

Two notebooks exist - the embedding arms and the Stage B run - and they share
everything except which configs they train. Keeping the preamble in one place
is not tidiness: a cell that drifted between two notebooks is exactly what
makes their results incomparable, and it would not be visible in either.

Every check in the preamble is here because its absence cost a run:

* **the GPU is probed, not queried.** `torch.cuda.is_available()` returned True
  on a P100 whose architecture this PyTorch has no kernels for. The notebook
  sailed past the check and every training command died with
  `CUDA error: no kernel image is available for execution on the device`.
* **training runs through subprocess with check=True.** In a notebook, `!cmd`
  does not raise on a non-zero exit - so that same run reported COMPLETE having
  trained nothing at all.
* **the source comes from a dataset, not a clone.** Kaggle Secrets are attached
  per notebook through the web UI and the API cannot attach them, so a notebook
  created by `kernels push` can never clone a private repository.
* **the data is checked for version, not just presence.** The decimated and
  block-averaged builds are identical in shape, year count and file size.

    python scripts/make_notebook.py arms
    python scripts/make_notebook.py stage_b
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BUILD = REPO / "build"

SOURCE_CELL = '''# Source arrives as a Kaggle dataset, not a git clone: Secrets are attached
# per notebook through the web UI and the API cannot attach them, so a notebook
# created by `kernels push` has none. Kaggle also extracts uploaded archives,
# so the dataset may present a tree or a zip - both are handled by locating
# train.py and working back to the root.
import pathlib, shutil, sys, zipfile, os, subprocess

hits = list(pathlib.Path("/kaggle/input").rglob("src/okeanos/train.py"))
root = pathlib.Path("/kaggle/working/okeanos")
if hits:
    assert len(hits) == 1, f"expected one source tree, got {hits}"
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(hits[0].parents[2], root)
else:
    zips = list(pathlib.Path("/kaggle/input").rglob("okeanos_src.zip"))
    assert len(zips) == 1, f"no source tree and no archive: {zips}"
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zips[0]) as zf:
        zf.extractall(root)

os.chdir(root)
sys.path.insert(0, str(root / "src"))
print(sorted(p.name for p in (root / "configs").glob("*.yaml")))'''

GPU_CELL = '''import torch
name = torch.cuda.get_device_name(0)
cap = torch.cuda.get_device_capability(0)
print(torch.__version__, name, "sm_%d%d" % cap)

# Probe the GPU, do not merely ask whether one exists. is_available() returned
# True on a Tesla P100 (sm_60) that this PyTorch build has no kernels for; the
# notebook continued and every training command then failed while the run still
# reported COMPLETE. One matmul is the difference between a check and a claim.
try:
    (torch.zeros(64, 64, device="cuda") @ torch.zeros(64, 64, device="cuda")).sum().item()
except Exception as exc:
    raise SystemExit(
        f"{name} cannot run this PyTorch build ({exc}). Kaggle assigns T4 or "
        "P100 and torch 2.10+cu128 supports sm_70 and above, so a P100 is "
        "unusable here. Re-run to be reassigned, or pick T4 explicitly."
    ) from None
print("GPU executes kernels - ok")'''

RUNNER_CELL = '''def run(*args, allow_fail=False):
    """Train, and fail the notebook if training fails.

    `!cmd` does not raise on a non-zero exit, so a notebook whose every command
    died still reported COMPLETE and produced no checkpoints. check=True is
    what turns a silent failure into a visible one.

    `allow_fail` is for the overfit gate on an architecture that legitimately
    cannot memorise one batch. A hard information bottleneck prevents it - arm
    C failed the gate while being perfectly correct - and the first zeroskip
    attempt aborted on exactly that expected outcome, so the real run never
    happened. The gate is still run, and its number is still printed; only its
    exit status stops being fatal.
    """
    cmd = [sys.executable, "-m", "okeanos.train", *[str(a) for a in args]]
    print(" ".join(cmd), flush=True)
    done = subprocess.run(cmd, check=not allow_fail,
                          env={**os.environ, "PYTHONPATH": "src"})
    if allow_fail and done.returncode:
        print(f"[expected] exit {done.returncode} - continuing; see the note above")

print("runner ready")'''


def data_cell(channels: int, marker: str) -> str:
    return f'''import pathlib, json, numpy as np

# Resolve the mount rather than assuming it - Kaggle nests by owner and the
# layout has changed at least once.
hits = [p for p in pathlib.Path("/kaggle/input").rglob("X_2010.npy")]
assert len(hits) == 1, f"expected exactly one X_2010.npy, got {{hits}}"
DATA = hits[0].parent

n_npy = len(list(DATA.glob("*.npy")))
assert n_npy == 37, f"{{n_npy}} .npy files, expected 37 (12 years x 3 + mask)"

# Version, not just presence. The decimated and block-averaged builds are
# indistinguishable by shape, year count and file size - they differ only in
# their values, and the ocean fraction is what separates them.
stamp = json.load(open(DATA / "BUILD.json"))
ocean = float(np.load(DATA / "mask.npy").mean()) * 100
assert abs(ocean - 49.58) < 0.05, f"{{ocean:.2f}}% ocean - old decimated build"

# And the channel count, which is what makes this {marker}.
ch = np.load(DATA / "X_2010.npy", mmap_mode="r").shape[1]
assert ch == {channels}, f"{{ch}} input channels, expected {channels} for {marker}"
print(DATA, stamp, f"{{ocean:.2f}}% ocean, {{ch}} channels")'''


ARMS = {
    "slug": "atharvtw/okeanos-embedding-arms",
    "title": "okeanos embedding arms",
    "datasets": ["atharvtw/okeanos-processed", "atharvtw/okeanos-code"],
    "channels": 5,
    "marker": "Stage A",
    "intro": """# OceanEmbed - embedding arms

| arm | latent | skips | question |
|---|---|---|---|
| B | 32 ch | yes | does constraining the bottleneck change anything? |
| C | 32 ch | **no** | what does the embedding *alone* support? |

Everything except the bottleneck is frozen. `epochs` is `T_max` for the cosine
schedule, so shortening the run would change the learning-rate trajectory and
make the comparison meaningless.""",
    "runs": [
        ("Arm B, with the overfit gate. It passes locally at 1.228 -> 0.100.",
         ["--config", "configs/run_b_latent32.yaml", "--out-dir",
          "/kaggle/working/overfit_b", "--overfit-batches", "1",
          "--epochs", "200", "--batch-size", "4"]),
        ("Arm B, the real run.",
         ["--config", "configs/run_b_latent32.yaml", "--out-dir",
          "/kaggle/working/checkpoints_b", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "60"]),
        ("""Arm C - and deliberately no overfit gate.

**Arm C fails that check, and it is not a bug.** The gate proves the loop by
asking the model to memorise one batch, which assumes it can. Arm C has no
skips, so every output float must come through the latent, and a hard
information bottleneck legitimately prevents memorisation. Arm B shares the
loop exactly and passes, which is what establishes correctness.""",
         ["--config", "configs/run_c_latent32_noskip.yaml", "--out-dir",
          "/kaggle/working/checkpoints_c", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "60"]),
    ],
}

STAGE_B = {
    "slug": "atharvtw/okeanos-stage-b",
    "title": "okeanos stage B",
    "datasets": ["atharvtw/okeanos-processed-b", "atharvtw/okeanos-code"],
    "channels": 7,
    "marker": "Stage B",
    "intro": """# OceanEmbed - Stage B

**The configuration that can actually be submitted.** Seven channels from five
satellite products - OSTIA, SMOS/SMAP, DUACS, OSCAR, CCMP - with GLORYS kept
only as the training target.

Everything measured before this is Stage A: GLORYS surface fields predicting
GLORYS at depth, which is circular however good the numbers look.

Hyperparameters are identical to the Stage A run on purpose. The inputs change;
nothing else does, so the difference is attributable.

What it has to clear - **baselines re-fitted on these same seven channels**,
val 2020-21, full 731-day split:

| model | below-surface | thermocline |
|---|---:|---:|
| climatology | 0.951 | 1.463 |
| ridge | 0.871 | 1.245 |
| gradient boosting | 0.689 | 1.009 |
| U-Net (GTX 1650, fp32) | 0.688 | 0.988 |

**Do not compare against the Stage A baselines** - ridge 0.819, gradient
boosting 0.592. Those were fitted on GLORYS surface fields, which contain the
target's own surface level, so 0 m is a pointwise copy that no satellite
product offers. Scoring a Stage B model against them compares models on
unequal information.

**What this run is for.** Stage B has only trained on a GTX 1650 in fp32, since
the cuDNN fp16 defect on that card forces the fallback, while every other
trained model in this project came off a T4 in fp16. This removes that confound
from the Stage A / Stage B comparison. It is not expected to move the number
much - AMP against fp32 is usually well under 1%.""",
    "runs": [
        ("Prove the loop on seven channels. Passes locally at 1.316 -> 0.125.",
         ["--config", "configs/stage_b.yaml", "--out-dir",
          "/kaggle/working/overfit_sb", "--overfit-batches", "1",
          "--epochs", "200", "--batch-size", "4"]),
        ("The real run.",
         ["--config", "configs/stage_b.yaml", "--out-dir",
          "/kaggle/working/checkpoints_stage_b", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "60"]),
    ],
}

SCHEDULE = {
    # Slug and title must agree: Kaggle derives the slug from the title and
    # warns, then publishes at the title-derived URL - so a mismatched pair
    # creates a kernel at an id the metadata does not name, and every later
    # status or output call against the declared id returns 403.
    "slug": "atharvtw/okeanos-schedule-experiment",
    "title": "okeanos schedule experiment",
    "datasets": ["atharvtw/okeanos-processed-b", "atharvtw/okeanos-code"],
    "channels": 7,
    "marker": "Stage B",
    "intro": """# OceanEmbed - schedule experiment

Five runs now bottom early and spend the rest of the budget getting worse:

| run | best epoch of 60 |
|---|---:|
| Stage A, 768 ch, skips | 8 |
| arm B, 32 ch, skips | 5 |
| arm C, 32 ch, **no skips** | **24** |
| Stage B, GTX 1650 fp32 | 5 |
| Stage B, T4 fp16 | 6 |

Three architectures, two input sets, two devices - all turning between 5 and 8
except the one whose information bottleneck is load-bearing.

**The hypothesis.** `epochs` is also `T_max` for `CosineAnnealingLR`, so a
60-epoch schedule is still at 2.90e-4 of an initial 3.0e-4 when validation
bottoms at epoch 6. The model reaches its best point before annealing has done
anything, and never sees a low learning rate anywhere near the useful window.
Annealing over 20 epochs puts that phase where the window is.

**This is not early stopping.** Early stopping keeps the trajectory and
truncates it; this changes the trajectory. They answer different questions.

**Control:** the Stage B 60-epoch run on this same T4 - below-surface 0.688,
thermocline 0.988, best epoch 6. Nothing moves here except `epochs`.

**How to read the result.** Better than 0.688 means the schedule was costing us
skill. The same means the budget was merely wasted, which is worth knowing but
is a wall-clock finding rather than a modelling one. Worse means the long tail
was doing something after all.""",
    "runs": [
        ("Prove the loop. Same seven channels, so this should pass as before.",
         ["--config", "configs/run_d_short_schedule.yaml", "--out-dir",
          "/kaggle/working/overfit_d", "--overfit-batches", "1",
          "--epochs", "200", "--batch-size", "4"]),
        ("The run. 20 epochs, so about 18 minutes rather than 55.",
         ["--config", "configs/run_d_short_schedule.yaml", "--out-dir",
          "/kaggle/working/checkpoints_schedule", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20"]),
    ],
}

AVGPOOL = {
    "slug": "atharvtw/okeanos-avgpool",
    "title": "okeanos avgpool",
    "datasets": ["atharvtw/okeanos-processed-b", "atharvtw/okeanos-code"],
    "channels": 7,
    "marker": "Stage B",
    "intro": """# OceanEmbed - average pooling

Every downsampling step currently takes the **warmest** cell of each 2x2 and
discards the other three, four times over. That is the operation max pooling
was designed for - "is this feature present anywhere here" - and the wrong one
when the answer being regressed is a smooth field whose mean is the quantity of
interest.

**Parameter count is identical: 16,288,767 either way.** Unlike arm C, which
removed the skips and 11% of the parameters together, this changes the
operation and nothing else, so any difference is attributable to the operation.

**Control** - the short-schedule Stage B run, same 20 epochs, same everything
else: below-surface **0.686**, thermocline **0.987**.

Consistent with the observed bias structure, though not proof of it: the Stage
B model runs warm above 30 m (+0.177 degC at 0 m) and cold through the
thermocline (-0.189 at 125 m). If max pooling is injecting a warm bias at every
downsampling step, average pooling should shrink it.

**Read the bias, not just the RMSE.** The interesting outcome is a change in
bias structure even if RMSE barely moves.""",
    "runs": [
        ("Prove the loop on the new operation.",
         ["--config", "configs/run_e_avgpool.yaml", "--out-dir",
          "/kaggle/working/overfit_e", "--overfit-batches", "1",
          "--epochs", "200", "--batch-size", "4"]),
        ("The run. 20 epochs, ~18 minutes.",
         ["--config", "configs/run_e_avgpool.yaml", "--out-dir",
          "/kaggle/working/checkpoints_avgpool", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20"]),
    ],
}

ZEROSKIP = {
    "slug": "atharvtw/okeanos-zeroskip",
    "title": "okeanos zeroskip",
    # The overfit gate is expected to fail here and that is not a fault: with
    # the skips carrying zeros, every output float must come through the
    # bottleneck, and a hard information bottleneck prevents memorising one
    # batch. Arm C failed it too. Run it for the number, not as a gate.
    "gate_may_fail": True,
    "datasets": ["atharvtw/okeanos-processed-b", "atharvtw/okeanos-code"],
    "channels": 7,
    "marker": "Stage B",
    "intro": """# OceanEmbed - information flow vs capacity

Arm C removed the skips and got 20% worse, and it is tempting to read that as
information flow being the remaining lever. **It does not show that.** Dropping
the concatenation also drops 1.76M parameters (11%), because the decoder
convolutions stop taking a wider input. Two things moved at once.

Here the architecture is untouched - the concatenation still happens, the
decoder convolutions are the same width, the parameter count is **identical**
- and the skip tensors are filled with zeros. Only the information changes.

| | skips | params |
|---|---|---:|
| control | carry information | 16,288,767 |
| **this run** | **carry zeros** | **16,288,767** |
| use_skips=off | absent | 14,526,207 |

* control vs this - **information at fixed capacity**
* this vs no-skips - **capacity at fixed information**

**Control:** short-schedule Stage B, below-surface **0.686**, thermocline
**0.987**, same 20 epochs.

One argument already narrows it: the model overfits hard, so removing 11% of
parameters should *help* validation, and arm C got worse - making information
loss the likelier explanation. This measures it rather than arguing it.

Expect the overfit gate to be tight or to fail, as arm C's did: with the skips
carrying nothing, every output float must come through the bottleneck.""",
    "runs": [
        ("Overfit gate. It may legitimately fail, as arm C's did - a genuine "
         "information bottleneck prevents memorising one batch. Run it for the "
         "number, not as a gate.",
         ["--config", "configs/run_f_zeroskip.yaml", "--out-dir",
          "/kaggle/working/overfit_f", "--overfit-batches", "1",
          "--epochs", "200", "--batch-size", "4"]),
        ("The run.",
         ["--config", "configs/run_f_zeroskip.yaml", "--out-dir",
          "/kaggle/working/checkpoints_zeroskip", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20"]),
    ],
}

SEEDS = {
    "slug": "atharvtw/okeanos-seeds",
    "title": "okeanos seeds",
    "datasets": ["atharvtw/okeanos-processed-b", "atharvtw/okeanos-code"],
    "channels": 7,
    "marker": "Stage B",
    "intro": """# OceanEmbed - how big is run-to-run noise?

Every margin quoted anywhere in this project comes from **one run**, and
several of them are small enough that they might be nothing:

| comparison | margin |
|---|---:|
| U-Net vs gradient boosting, below-surface | 0.688 vs 0.689 - **0.1%** |
| average vs max pooling | 0.686 vs 0.683 - **0.4%** |
| 20 epochs vs 60 | 0.686 vs 0.688 - **0.3%** |
| zeroed skips vs control | 0.686 vs 0.741 - 8.0% |

Without a noise floor none of the first three can be called a result, and the
fourth cannot be given a width. That is the single largest debt in the
project - see `DECISIONS.md` section 6.2 - and it is cheap to close.

**Three replicates of the control**, identical in every respect except the
seed, which sets weight initialisation, dropout masks and shuffling order.

Seed 42 is deliberately included even though a run at that seed already exists
and scored **0.686**. If it does not reproduce, the runs are not deterministic
and the spread being measured here is not only seed variance - which is a
finding in itself, and one worth having before three arms are compared at the
half-percent level.

Report the **spread**, not the best. Picking the best of three and quoting it
against a single-run baseline is how a noise floor becomes a result.""",
    "runs": [
        ("Gate once. The architecture is unchanged from the control, so this "
         "is a check on the environment rather than on the model.",
         ["--config", "configs/run_d_short_schedule.yaml", "--out-dir",
          "/kaggle/working/overfit_seed", "--overfit-batches", "1",
          "--epochs", "200", "--batch-size", "4"]),
        ("Seed 42 - the reproducibility check against the recorded 0.686.",
         ["--config", "configs/run_d_short_schedule.yaml", "--out-dir",
          "/kaggle/working/checkpoints_seed42", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20",
          "--seed", "42"]),
        ("Seed 43.",
         ["--config", "configs/run_d_short_schedule.yaml", "--out-dir",
          "/kaggle/working/checkpoints_seed43", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20",
          "--seed", "43"]),
        ("Seed 44.",
         ["--config", "configs/run_d_short_schedule.yaml", "--out-dir",
          "/kaggle/working/checkpoints_seed44", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20",
          "--seed", "44"]),
    ],
}

LATENT32_B = {
    "slug": "atharvtw/okeanos-latent32-stage-b",
    "title": "okeanos latent32 stage B",
    "datasets": ["atharvtw/okeanos-processed-b", "atharvtw/okeanos-code"],
    "channels": 7,
    "marker": "Stage B",
    "intro": """# OceanEmbed - does the compact bottleneck survive real inputs?

The 32-channel bottleneck has only ever been measured on **Stage A**, where the
inputs come from the target's own model. There it cost 0.004 below-surface -
0.593 against 0.589 - and that was read as "compressible at negligible cost".

**That reading cannot be carried across.** Stage A hands every per-cell model
an unearned advantage, and an architecture adopted on it would be adopted on
the one configuration this project exists to avoid presenting. So this is arm B
rebuilt on the real satellite path.

**Control** - the 20-epoch Stage B run, mean of three seeds:

| | below-surface | thermocline |
|---|---:|---:|
| control (n=3) | 0.6850 +- 0.0012 | 0.9762 +- 0.0093 |

**Three seeds, not one.** The difference of two single runs has sd 0.0017
below-surface, and the Stage A effect being tested for is 0.004 - barely two of
them. One run per arm answers nothing. The last arm scored against a single
control was average pooling, and its thermocline gain evaporated entirely when
the control was run twice more: the number it had beaten turned out to be the
worst of three.

**What is being compressed, and what is not.** 768 channels at the coarsest
level projected to 32 by a 1x1 convolution: 24x narrower, **3,584 floats per
day against the input's 170,387**. Parameter count goes *up*, to 16,339,487 -
the projections cost more than they save, so this is a compression of the
representation and not of the model.

It also does **not** make the latent sufficient. The skips still route
full-resolution detail around the bottleneck, so this measures how narrow the
central path can be, not what the embedding contains. Arm C is the number that
speaks to sufficiency and it is 0.709 on Stage A.""",
    "runs": [
        ("Gate once.",
         ["--config", "configs/run_g_latent32_stage_b.yaml", "--out-dir",
          "/kaggle/working/overfit_g", "--overfit-batches", "1",
          "--epochs", "200", "--batch-size", "4"]),
        ("Seed 42.",
         ["--config", "configs/run_g_latent32_stage_b.yaml", "--out-dir",
          "/kaggle/working/checkpoints_lat32_s42", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20",
          "--seed", "42"]),
        ("Seed 43.",
         ["--config", "configs/run_g_latent32_stage_b.yaml", "--out-dir",
          "/kaggle/working/checkpoints_lat32_s43", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20",
          "--seed", "43"]),
        ("Seed 44.",
         ["--config", "configs/run_g_latent32_stage_b.yaml", "--out-dir",
          "/kaggle/working/checkpoints_lat32_s44", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20",
          "--seed", "44"]),
    ],
}

ANOMALY = {
    "slug": "atharvtw/okeanos-anomaly-target",
    "title": "okeanos anomaly target",
    # The gate is expected to be tight. The anomaly target has had the large,
    # easily-fitted seasonal and mean structure removed, so what is left on one
    # batch is the hard residual: measured locally, 40 epochs reach 3.0x on
    # anomalies where the absolute target reaches 5.3x. The training loop is
    # verified instead by tests/test_anomaly.py, which round-trips the real
    # dataset against the absolute target exactly - stronger evidence than the
    # gate provides. Run it for the number.
    "gate_may_fail": True,
    "datasets": ["atharvtw/okeanos-processed-b", "atharvtw/okeanos-code"],
    "channels": 7,
    "marker": "Stage B",
    "intro": """# OceanEmbed - anomaly target, as a 2x2

Every experiment so far has changed the *model*. This changes the **learning
problem**: instead of absolute temperature, the network regresses departure
from a day-of-year climatology, so it no longer spends capacity re-learning the
seasonal cycle and the mean stratification. We already have both in closed
form - climatology alone scores 0.951 degC below-surface knowing nothing but
the calendar and the cell.

**Crossed with the bottleneck, not sequenced after it.** Architecture and target
are separate axes, and running them in sequence could conclude "32-channel is
best" when that depends on the absolute-temperature target. The two absolute
cells are already measured at three seeds each:

| | absolute T | anomaly T |
|---|---|---|
| full 768 | 0.6850 +- 0.0012 | *this notebook* |
| latent 32 | 0.6830 +- 0.0019 | *this notebook* |

**Three seeds per cell**, because the below-surface difference-sd for two
single runs is 0.0017 and the effects being looked for are of that order.

### Three things that keep this honest

* the climatology is fitted on the **training years only** (2010-2019) and
  applied unchanged to 2020-21. Fitting it over whatever is on disk would put
  validation information into the target and the model would look excellent for
  a reason unrelated to skill;
* **every metric is computed in absolute space** - the climatology is added
  back before scoring - so these numbers are the same quantity as every other
  row in `reports/`. Without that, an anomaly run's error is against a much
  smaller quantity and reads as a huge improvement;
* the climatology is **fingerprinted, not stored**, and recomputed at load
  time, so a stale one cannot be reused in silence.

### One confound, stated rather than hidden

Anomaly variance is largest in the thermocline and small at the surface and at
depth, so switching the target re-weights the levels on its own, on top of the
explicit `depth_weighting` in the config. **A thermocline gain here belongs to
the pair, not to the target change alone.**""",
    "runs": [
        ("Gate. Expected to be tight - the anomaly target's easy structure has "
         "already been removed, and 40 epochs reach 3.0x locally where the "
         "absolute target reaches 5.3x. The loop is verified by "
         "tests/test_anomaly.py instead; run this for the number.",
         ["--config", "configs/run_h_anomaly_full.yaml", "--out-dir",
          "/kaggle/working/overfit_h", "--overfit-batches", "1",
          "--epochs", "200", "--batch-size", "4"]),
    ] + [
        (f"Full 768, anomaly, seed {s}.",
         ["--config", "configs/run_h_anomaly_full.yaml", "--out-dir",
          f"/kaggle/working/checkpoints_anom_full_s{s}", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20",
          "--seed", str(s)])
        for s in (42, 43, 44)
    ] + [
        (f"Latent 32, anomaly, seed {s}.",
         ["--config", "configs/run_i_anomaly_latent32.yaml", "--out-dir",
          f"/kaggle/working/checkpoints_anom_lat32_s{s}", "--batch-size", "16",
          "--accum-steps", "1", "--num-workers", "2", "--epochs", "20",
          "--seed", str(s)])
        for s in (42, 43, 44)
    ],
}

SPECS = {"arms": ARMS, "stage_b": STAGE_B, "schedule": SCHEDULE,
         "avgpool": AVGPOOL, "zeroskip": ZEROSKIP, "seeds": SEEDS,
         "latent32_b": LATENT32_B, "anomaly": ANOMALY}


def build(kind: str) -> Path:
    spec = SPECS[kind]
    cells: list[tuple[str, str]] = [
        ("markdown", spec["intro"]),
        ("code", SOURCE_CELL),
        ("code", data_cell(spec["channels"], spec["marker"])),
        ("code", GPU_CELL),
        ("code", RUNNER_CELL),
    ]
    for note, args in spec["runs"]:
        cells.append(("markdown", note))
        # An overfit gate on an architecture that legitimately cannot memorise
        # one batch must not abort the notebook. The first zeroskip attempt did
        # exactly that: the markdown said "run it for the number, not as a
        # gate" while the runner used check=True, so the expected failure
        # killed the real 20-epoch run that followed it.
        allow = (", allow_fail=True"
                 if spec.get("gate_may_fail") and "--overfit-batches" in args
                 else "")
        arglist = ",\n    ".join(f'"{a}"' for a in args)
        cells.append(("code",
                      f'run("--data-dir", str(DATA),\n    {arglist}{allow})'))
    cells.append(("code", 'subprocess.run([sys.executable, "-m", "okeanos.report"],\n'
                          '               env={**os.environ, "PYTHONPATH": "src"})\n'
                          'print(open("results/history.jsonl").read())'))

    nb = {
        "cells": [
            {"cell_type": k, "metadata": {}, "source": s.splitlines(keepends=True),
             **({"execution_count": None, "outputs": []} if k == "code" else {})}
            for k, s in cells
        ],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python",
                           "name": "python3"},
            "language_info": {"name": "python", "version": "3.11.0"},
        },
        "nbformat": 4, "nbformat_minor": 5,
    }

    out = BUILD / kind
    out.mkdir(parents=True, exist_ok=True)
    name = spec["slug"].split("/")[-1] + ".ipynb"
    (out / name).write_text(json.dumps(nb, indent=1), encoding="utf-8")
    (out / "kernel-metadata.json").write_text(json.dumps({
        "id": spec["slug"], "title": spec["title"], "code_file": name,
        "language": "python", "kernel_type": "notebook", "is_private": True,
        "enable_gpu": True, "enable_tpu": False, "enable_internet": True,
        # Kaggle assigns T4 or P100 by availability, and torch 2.10+cu128 has no
        # kernels for the P100 (sm_60). Ask for the T4 explicitly; the field is
        # ignored by older API versions, in which case the GPU probe fails fast.
        "accelerator": "nvidiaTeslaT4",
        "keywords": [], "dataset_sources": spec["datasets"],
        "kernel_sources": [], "competition_sources": [], "model_sources": [],
    }, indent=2), encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("kind", choices=sorted(SPECS))
    args = ap.parse_args()
    out = build(args.kind)
    print(f"wrote {out}")
    print(f"push with:  cd {out} && kaggle.exe kernels push -p .")


if __name__ == "__main__":
    main()
