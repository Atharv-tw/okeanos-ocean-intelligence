# Training on a Kaggle T4

The laptop GPU is a GTX 1650 with 4 GB of VRAM. That is enough to prove the
training loop is correct and not much else. Real runs happen on a free Kaggle
T4 (16 GB), and this file is the runbook for getting there.

Nothing here is Kaggle-specific in the model: the same command runs locally and
on the T4, and only `batch_size` and `accum_steps` change.

---

## 0. Before anything

| | |
|---|---|
| Kaggle account | free |
| **Phone verification** | **required** — without it, notebooks get no GPU and no internet, and there is no error message saying why |
| GPU quota | ~30 h/week, resets weekly |
| Session limit | ~12 h for a committed run; interactive sessions idle out much sooner |

Verify the phone number first. Everything below silently degrades without it.

---

## 1. Upload the data

The processed arrays are 8.7 GB across thirteen years, and the training and
validation splits alone are 7.9 GB - well under Kaggle's private-dataset limit.

**It is quick.** Measured 2026-09-02: the whole 7.9 GB went up in about 12
minutes, sustaining 11.3 MB/s. An earlier version of this file predicted 1.5-2
hours from a ~1.3 MB/s link figure that turned out to describe how fast
Copernicus serves GLORYS, not what the connection can do.

```bash
.venv/Scripts/python.exe -m pip install kaggle
```

Get `kaggle.json` from your Kaggle account settings (*Settings → API → Create
New Token*) and put it at `~/.kaggle/kaggle.json`. Then:

```bash
.venv/Scripts/python.exe scripts/make_kaggle_dataset.py --username <you>
```

That stages `data/kaggle/` out of hard links, so it costs no additional disk,
and writes `dataset-metadata.json`. It prints the two upload commands rather
than running them; `--upload` runs them for you.

**2022 is deliberately excluded.** It is the test split, to be scored once by a
model that was never tuned on it. Uploading it beside the training data leaves
that guarantee resting on nothing but memory. `--include-test` exists for the
single final evaluation and warns when you use it.

Re-uploading after new data lands is `kaggle datasets version`, not `create`.

```bash
.venv\Scripts\kaggle.exe datasets version -p data\kaggle -m "what changed"
```

Expect roughly 12 minutes, not hours.

**Two Windows traps, both paid for on 2026-09-02.**

The CLI is installed in the venv, so `kaggle` alone is not on PATH unless the
venv is activated. Use `.venv\Scripts\kaggle.exe`.

And **pass the path with backslashes.** `-p data/kaggle` fails on the first
file with

    [Errno 2] No such file or directory:
    ...Temp\.kaggle/uploads\data/kaggle_BUILD.json.json

which looks like a permissions or temp-directory problem and is neither. In
`kaggle_api_extended.py`, the resumable-upload bookkeeping builds a temp
filename as `path.replace(os.path.sep, '_')` - on Windows `os.path.sep` is
`\`, so a forward slash in the path survives into the temp name and becomes a
subdirectory that was never created. Kaggle 1.7.4.5; a POSIX-style path is
fine everywhere else in the project, which is what makes this one surprising.

**The 2 September 2026 upload replaced a stale dataset**, and the pattern will
recur: everything uploaded before that date was coarsened by taking the centre
cell of each 3 x 3 block, and the archive was rebuilt to average the block
instead - ~0.065 degC RMS on every target value, up to 2.55 degC at fronts. A
model trained on one build cannot be compared with a baseline scored on the
other, which is why the version check in section 3 exists.

---

## 2. Get the code onto the notebook

The repository is private, so a bare `git clone` will not work from Kaggle. Two
options, in order of preference:

**Kaggle Secrets (recommended).** *Add-ons → Secrets* in the notebook, add a
secret named `GITHUB_TOKEN` holding a GitHub personal access token with `repo`
read scope. Then in the first cell:

```python
from kaggle_secrets import UserSecretsClient
tok = UserSecretsClient().get_secret("GITHUB_TOKEN")
!git clone -q https://{tok}@github.com/sanchigoyal73/okeanos.git /kaggle/working/okeanos
```

The token never appears in the notebook source, so the notebook stays safe to
share.

**Or upload the source as a second dataset** — and for anything driven from the
CLI this is the *only* option that works.

Kaggle Secrets are attached **per notebook, through the web UI**, and the API
cannot attach them. A notebook created with `kaggle kernels push` therefore has
no secrets at all and dies on its first cell with

    No user secrets exist for kernel id <n> and label GITHUB_TOKEN

`scripts/make_code_dataset.py` packs `src/okeanos` and `configs` into one 87 KB
archive and uploads it as `okeanos-code`. One archive rather than a directory
tree, because `datasets create` silently skips subdirectories unless told how
to pack them - it reports success having uploaded nothing.

**Kaggle then extracts the archive**, so the dataset serves the tree rather
than the zip that was uploaded. The notebook locates `src/okeanos/train.py` and
works back to the root, which is right either way. The uploaded shape is not
the served shape, and assuming otherwise cost a run.

**Re-run it whenever the training code changes.** This is the sharp edge of
the approach: once a notebook reads the dataset instead of cloning, `git push`
no longer changes what Kaggle executes. The two are separate distribution
paths, and a commit that only reaches GitHub reaches nothing that runs.

It bit once already - a run whose whole purpose was to record which GPU
produced it was queued against a code dataset predating the commit that added
device recording. Nothing would have errored; the run would simply have
produced a row that did not answer the question it was launched to answer.

    python scripts/make_code_dataset.py --username <you>
    .venv\Scripts\kaggle.exe datasets version -p build\code -m "what changed"

**This is the path to use when a run is launched programmatically**; the secret
is fine for a notebook you create and edit in the browser.

---

## 3. Notebook setup

- *Settings → Accelerator →* **GPU T4 x2** (the code uses one; the second is
  spare).

**Pick the T4 explicitly, and do it in the UI.** Kaggle also assigns P100s, and
torch 2.10+cu128 has no kernels for one:

    Tesla P100-PCIE-16GB with CUDA capability sm_60 is not compatible
    supported: sm_70 sm_75 sm_80 sm_86 sm_90 sm_100 sm_120

`torch.cuda.is_available()` returns **True** on such a GPU, so a notebook that
only queries availability sails past the check and every training command then
dies — while the run still reports COMPLETE, because `!cmd` failures do not
fail a notebook. Probe with an actual matmul; the generated notebooks do.

**The API cannot pin the accelerator.** An `"accelerator": "nvidiaTeslaT4"`
field in `kernel-metadata.json` is accepted by `kernels push` and then silently
dropped — `kernels pull` returns metadata without it, and the run was assigned
a P100 twice in a row. So a fully automated run gets whatever Kaggle hands it.
A notebook whose accelerator was set once in the UI keeps that setting across
API pushes, which is the practical workaround.

**The consequence is a rule about *new* kernels.** An existing notebook is
safe to push and launch blind, because its UI setting persists. A slug being
created for the first time has no setting to persist, so its first run is a
coin flip — `okeanos-seeds` drew a P100 on version 1 and died 25 seconds in.
**Expect the first run of a new slug to be thrown away.** `kernels push` queues
a run immediately — there is no push-without-running — so the sequence cannot
be "pin, then run". It is:

    kernels push          # version 1 starts on whatever GPU Kaggle picks
    # if the log says P100: cancel, set Accelerator to T4 x2 in the UI, re-run
    # every push after that inherits the setting

Two new slugs in a row drew a P100 (`okeanos-seeds`, `okeanos-latent32-stage-b`),
so treat it as the default outcome rather than bad luck. The matmul probe keeps
the cost at about 25 seconds instead of a wasted hour.
- *Settings → Internet →* **on** (needed for the clone; not needed to train).
- *Add Data →* your `okeanos-processed` dataset.

**Do not assume the mount path.** Kaggle nests it by owner, and the layout has
changed at least once: what the docs described as
`/kaggle/input/okeanos-processed/` actually appeared at
`/kaggle/input/datasets/<owner>/okeanos-processed/`, with no `versions/` level
despite that being the documented shape elsewhere. Resolve it at runtime
instead, in a cell that fails loudly rather than half-working:

```python
import pathlib
hits = list(pathlib.Path("/kaggle/input").rglob("X_2010.npy"))
assert len(hits) == 1, f"expected one match, got {hits}"
DATA = hits[0].parent
print(DATA, "->", len(list(DATA.glob("*.npy"))), "npy files")   # expect 37
```

This matters more than it looks. The dataset loader takes whatever years it
finds, so a path that is merely *incomplete* - the attach still copying, say -
trains on fewer years than you think and reports a perfectly plausible number
for it. A wrong path errors; a partial one does not.

**Then check it is the right *version* of the data, not just the right path.**
Kaggle serves whatever version the notebook was attached to, and an old
attachment keeps working silently. The two builds are indistinguishable by
shape, by year count and by file size; they differ only in the values. Two
cheap invariants separate them:

```python
import json, numpy as np
stamp = json.load(open(DATA / "BUILD.json"))
ocean = float(np.load(DATA / "mask.npy").mean()) * 100
print(stamp, f"{ocean:.2f}% ocean")
assert stamp["version"] == 2 and stamp["regrid"] == "block_mean_3x3", stamp
assert abs(ocean - 49.58) < 0.05, f"{ocean:.2f}% - this is the old decimated build (49.46%)"
```

The old build reports **49.46%** ocean and the current one **49.58%**. If the
assert fires, the notebook is attached to a superseded dataset version -
re-attach rather than proceeding, because everything downstream will look fine
and be incomparable with every baseline.

Torch already ships with CUDA on Kaggle. **Do not `pip install torch`** — it
will replace a working build and can break the image. The only dependency the
training path needs beyond the base image is PyYAML, which is also preinstalled.

---

## 4. Prove the loop before spending quota

Ground rule 5 exists because a broken training loop produces a plausible loss
curve, not a crash. One cell, two minutes:

```python
%cd /kaggle/working/okeanos
!PYTHONPATH=src python -m okeanos.train \
    --data-dir /kaggle/input/datasets/<you>/okeanos-processed \
    --overfit-batches 1 --epochs 200 --batch-size 4
```

The mode now *enforces* this: it fails unless the loss ends below a fifth of
where it started, and prints `overfit PASSED` or `overfit FAILED` either way.
It used to print two hundred lines of `nan` and exit 0.

**Watch the first few lines for the precision check.** Before training, one
forward pass runs in fp32 and one under autocast, and the run drops to fp32 if
they disagree. On the development laptop they do disagree — cuDNN 9.10 returns
partly-NaN results from fp16 convolutions on a GTX 1650, documented in
`RESEARCH_LOG.md` §4.1. **The T4 is a different die and is not expected to hit
this**, but read the log rather than assuming: if you see

    ERROR  mixed precision is broken on this GPU

then the run is in fp32, it is correct but roughly two to three times slower,
and the epoch budget below needs revising.

---

## 5. The real run

```python
!PYTHONPATH=src python -m okeanos.train \
    --data-dir /kaggle/input/datasets/<you>/okeanos-processed \
    --out-dir /kaggle/working/checkpoints \
    --batch-size 16 --accum-steps 1 --num-workers 2 \
    --epochs 60
```

`batch_size 16 / accum_steps 1` on the T4 is numerically the same run as
`batch_size 4 / accum_steps 4` on the laptop — the effective batch is 16 either
way. That is why a local debugging run and a T4 run are comparable.

**`--out-dir` must be under `/kaggle/working`.** Anywhere else is discarded when
the session ends.

**Budget the epochs before you start.** The laptop GTX 1650 does ~3.7 min per
training epoch at batch 4 in fp32 (measured: 100 steps plus 10 validation steps
in 26 s, over a 3,652-day training split). A T4 with working fp16 and batch 16
should be several times quicker, but *measure the first epoch and multiply*
rather than trusting that. The session limit is hard, and a run that dies at
epoch 41 of 60 is only useful because it checkpointed.

Run it through *Save Version → Save & Run All (Commit)* rather than
interactively. A committed run keeps going after you close the tab; an
interactive one dies when the session idles out.

---

## 6. Surviving a dead session

Sessions die. The loop writes `last.pt` after every epoch — weights, optimizer,
scheduler, AMP scaler, epoch, best metric, the loss history and the
normalisation statistics — and `--resume` continues from exactly there.

To carry that across sessions:

1. *Add Data → Notebook Output →* the previous version of this notebook. It
   mounts at `/kaggle/input/<notebook-slug>/`.
2. Copy the checkpoint into the writable tree and resume:

```python
!mkdir -p /kaggle/working/checkpoints
!cp /kaggle/input/<notebook-slug>/checkpoints/*.pt /kaggle/working/checkpoints/
!PYTHONPATH=src python -m okeanos.train \
    --data-dir /kaggle/input/datasets/<you>/okeanos-processed \
    --out-dir /kaggle/working/checkpoints --resume \
    --batch-size 16 --accum-steps 1 --num-workers 2 --epochs 60
```

The restart is continuous, not a fresh start with a warm init: the loss curve
in the checkpoint is carried forward, and the normalisation statistics come
from the checkpoint rather than being recomputed. Recomputing them would change
the input scale mid-run and produce a model that is confidently wrong with no
error anywhere.

---

## 7. Getting results back

`/kaggle/working` is saved as the notebook's output when the version finishes.
Download `checkpoints/best.pt`, `results/history.jsonl` and `results/` figures,
drop them into the local tree, and regenerate every table and figure from them:

```bash
.venv/Scripts/python.exe -m okeanos.report
```

Every number in the deck has to come out of that command. A metric that was
read off a Kaggle cell and typed into a slide is not reproducible and does not
go in.

## Scoring the test split

2022 never appears in the uploaded dataset and is never touched during
training. When there is a final model, score it **once**, locally, from the
frozen checkpoint:

```bash
.venv/Scripts/python.exe -m okeanos.score --checkpoint checkpoints/best.pt --split test --confirm-final
```

`--confirm-final` is required, and the command refuses outright if a test row
already exists. That is deliberate: scoring a held-out split repeatedly and
keeping the best answer is how it stops being held out. `--force` exists for a
genuine rescore after the pipeline changes, and records that it was forced.

The same command scores `val` freely, and takes its normalisation from the
checkpoint rather than recomputing it - recomputing on the split being scored
would leak it into the input scaling and return a better number silently.

---

## What to watch on the first run

- **Compare against the baselines, not against zero.** Re-scored against the
  rebuilt targets on 2 September 2026, val 2020–21, full 731-day split:

  | Model | Below-surface | Thermocline |
  |---|---:|---:|
  | Climatology | 0.951 | 1.463 |
  | Ridge | 0.819 | 1.240 |
  | **Gradient boosting** | **0.592** | **0.916** |

  Those are the numbers to clear. A network that does not clear them is a
  reportable result rather than a reason to keep tuning.

  **The previous U-Net figures — 0.599 and 0.896 — are void.** They were
  measured against the decimated targets, and gradient boosting has since moved
  to 0.592 on the new ones. Whether the network still leads is currently
  unknown; this run is what answers it. Do not carry the old numbers forward
  into a comparison.
- **Read the per-depth table, never the aggregate.** The 0 m level is the SST
  input restated, so every model looks perfect there and the mean is inflated.
- **This is still Stage A.** Five input channels means GLORYS predicting
  GLORYS. It tells you the architecture works; it is not a scientific result
  and does not go in the deck as one. See `PS_COMPLIANCE.md`, Gap 1.
