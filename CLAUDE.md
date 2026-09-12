# Okeanos — working notes

Subsurface ocean temperature reconstruction for **SIH26066** (Ministry of Earth
Sciences), Smart India Hackathon 2026. Team **Okeanos**.

Idea submission deadline: **20 September 2026.**

Read `README.md` for what the project is. This file is for how to work in it.

## Read these first

| | |
|---|---|
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | **Every consequential choice, why, and where the detail lives.** Start here. |
| [`docs/PROBLEM_STATEMENT.md`](docs/PROBLEM_STATEMENT.md) | The PS verbatim. **The source of truth for what we must build.** When a design decision and the PS disagree, the PS wins or the deviation gets written down. |
| [`docs/PS_COMPLIANCE.md`](docs/PS_COMPLIANCE.md) | Every requirement against what actually exists. Check before claiming anything is done. |
| [`docs/RESEARCH_LOG.md`](docs/RESEARCH_LOG.md) | Findings, decisions and why. Start here for a write-up. |
| [`docs/TEAM_TASKS.md`](docs/TEAM_TASKS.md) | Parallel workstreams and file ownership. |
| [`docs/TRACK_E_ARGO.md`](docs/TRACK_E_ARGO.md) | Brief for the ARGO validation track — Gap 2, **closed**; `reports/argo_validation.md` is the output. |
| [`docs/BACKEND_PLAN.md`](docs/BACKEND_PLAN.md) | The API build plan. **It currently serves Stage A** — read this before demoing it. |
| [`docs/KAGGLE.md`](docs/KAGGLE.md) | Runbook for training on a free T4. The 4 GB laptop GPU is for debugging only. |

## Where we stand against SIH26066

`docs/PROBLEM_STATEMENT.md` is the verbatim text and the source of truth.
`docs/PS_COMPLIANCE.md` owns the per-requirement status tables — **it is the
only place they live.** An earlier version of this file copied those tables
here so every session would load them; four of its claims were wrong within a
day. Duplicated status does not stay true. What follows is the short version
that changes slowly: the gaps, and the current numbers.

**The PS was revised on 1 September 2026.** The input products are now named
rather than chosen, ERA5 is out, and the theme moved to Disaster Management.
See the end of `PROBLEM_STATEMENT.md`.

### The three gaps

Each is a PS phrase that a plausible-looking implementation violates without
ever raising an error:

1. **"using only surface satellite observations"** — **closed.** All five
   products, all 13 years, harmonised and verified against the GLORYS channels
   already on the grid (`RESEARCH_LOG.md` §3.10), and the network plus all
   three baselines have been trained and scored on them. `reports/` is now a
   Stage B table and says so at the top.
2. **"validation framework using independent ARGO observations"** — **closed.**
   `okeanos.validate_argo` scores GLORYS, climatology and the network against
   **INCOIS gridded ARGO** - the product the PS names - over 24 contemporaneous
   months, with Roemmich-Gilson as a cross-check, and
   `reports/argo_validation.md` regenerates from it. Read that file before
   quoting `baseline_comparison.md` as evidence the reconstruction is right:
   everything in the latter is scored against the training target. **Against
   both float products a day-of-year climatology scores closest**, so the ARGO
   comparison does not by itself show skill beyond climatology. `DECISIONS.md`
   §6.7 has the two silent failures this went through first, §6.15 the switch
   to INCOIS and the broken floor it exposed.
3. **"satellite embeddings" / "embedding engine"** — `UNet.encode()` now exposes
   it and three arms measured what it carries. See `PS_COMPLIANCE.md` Gap 3;
   the structure analysis is `okeanos.embedding`.

All three are closed, so the results are no longer circular by construction.
That is not the same as being right — see the open debts in `DECISIONS.md` §6,
of which the largest is that every margin quoted anywhere is a single seed.

### Current standing

**Numbers change; this file does not track them.** `reports/baseline_comparison.md`
is authoritative and regenerates from `python -m okeanos.report`. Two things
about the current state that are worth carrying in your head:

- **The network and gradient boosting are level.** Tied below the surface on
  both stages, and on the **held-out 2022 year** gradient boosting is very
  slightly ahead there (0.688 against 0.6923 ± 0.0067). The thermocline
  advantage that looked like the network's real edge — 3.5% on validation —
  fell to **1.3%, under one seed standard deviation**, on 2022. It did not
  replicate at that size, and the write-up says so. `DECISIONS.md` §6.14.
- **Quote Stage B, never Stage A.** Stage A's inputs come from the target's own
  model, so 0 m is a pointwise copy and every per-cell model gets an unearned
  advantage. Stage B costs ~17% and is the honest number.

`docs/DECISIONS.md` §3.3 has the three embedding arms and what they measured.

## What "production research-grade" means here

This is a research project that has to behave like production software, because
it runs unattended for days on constrained hardware and its output has to
survive scrutiny. Concretely:

- **Every number is traceable.** If a figure appears in a slide, it regenerates
  from `python -m okeanos.report`, and the run that produced it is in
  `results/history.jsonl` with the years it used. Never quote a number you
  cannot regenerate.
- **Results are comparable or they are not reported.** Runs made before and
  after a year finished ingesting used different data. Rerun every model
  together before putting a comparison anywhere.
- **State weaknesses before a reviewer finds them.** The 0 m level is the SST
  input restated; skill below 500 m looks good partly because variance is low.
  Both belong in the write-up, not hidden by an aggregate.
- **A negative result is a result — stated at the width it earns.** If the
  network cannot beat gradient boosting, the conclusion is that *this*
  architecture, at *these* inputs and this resolution, did not outperform the
  baseline on the held-out period. That is publishable. "Deep learning is
  unnecessary for this problem" is a claim about every architecture and every
  input formulation, and one run does not license it. Quietly tuning until the
  network wins is not publishable either.
- **Compare models on equal information, or say which one you withheld.** The
  regressors get latitude, longitude and annual harmonics; the Stage A network
  gets five surface channels and nothing else. Those answer different
  questions, and both are worth asking — but a single RMSE table placing them
  side by side implies a fairness that is not there.
- **Distinguish "engineering works" from "science is valid".** The pipeline can
  be flawless while the experiment is circular. Both need to be true.
- **Correctness beats speed.** Every bug in the traps list below produced
  plausible output rather than a crash. Assume the next one will too.

---

## Environment

**Always use the venv.** The global Python has a broken `fastapi`/`starlette`
pair and no project deps.

```bash
.venv/Scripts/python.exe -m pytest tests -q
.venv/Scripts/python.exe -m ruff check src tests
.venv/Scripts/python.exe -m okeanos.data.ingest --all --check
```

Hardware this runs on, and what it constrains:

| | | Consequence |
|---|---|---|
| RAM | **7.3 GB** (~1.5 GB free during ingest) | Never load a year into memory. Use `mmap_mode="r"` and block processing. |
| GPU | GTX 1650, **4 GB VRAM** | Local runs are for debugging only. Batch sizes must fit 4 GB; target deploy is a 16 GB T4. |
| Link | **≥11 MB/s measured**; CMEMS delivers 1.6–2.5 MB/s | Downloads are **provider**-limited, not link-limited. Parallelism across granules can help — see below. |
| Disk | ~75 GB free | Ingest streams: build a year, then free its raw NetCDF. |

**On that link figure.** This file used to say ~1.3 MB/s and that the ingest was
bandwidth-bound, so parallelism could not help. That was wrong, and it shaped
planning for days. Measured 2026-09-02: the Kaggle upload sustained **11.3 MB/s**
across twelve 508 MB files, while CMEMS was delivering GLORYS at 1.6–2.5 MB/s
in the same period. The connection was never the constraint — the provider was.

Two consequences. Estimates built on 1.3 MB/s are roughly 8× pessimistic; the
7.9 GB dataset upload was predicted at 1.5–2 hours and took **12 minutes**. And
concurrency is worth trying where a provider serves many small objects, which
is exactly the Stage B OPeNDAP path (`download_satellite.DAP_WORKERS`, currently
a deliberately conservative 4).

What is still unmeasured is raw *download* capacity against a fast server, so
the honest claim is "the link does at least 11 MB/s in one direction and CMEMS
is slower than that", not a specific download ceiling.

## Non-negotiable correctness rules

These are the ways this class of project silently produces a number that cannot
be reproduced. Violating any of them invalidates every result downstream.

1. **Mask the loss and every metric over land.** `data/processed/mask.npy` marks
   ocean cells. Unmasked, the model spends capacity predicting land and the
   metrics are meaningless. `evaluate.py` takes a mask — pass it.
2. **Split by time, never randomly.** Use `grid.SPLITS`. Adjacent days are
   near-identical, so a shuffled split leaks and inflates every score.
3. **Report skill per depth level.** A single aggregate number hides the shape
   of the result: near-trivial at 0–10 m (SST gives it away), genuinely useful
   in the thermocline (50–200 m), weak below ~500 m. Say this before a judge
   does.
4. **Beat the baselines in order** — climatology → ridge → gradient boosting →
   the network. A model that cannot beat day-of-year climatology has learned
   nothing.
5. **Overfit one batch to ~zero loss** before any long training run. It proves
   the loop is correct.
6. **Normalisation statistics come from the training split only**, and travel
   with the checkpoint.
7. **Score the test split exactly once**, from a frozen checkpoint, via
   `python -m okeanos.score --split test --confirm-final`. It refuses a second
   scoring. Repeatedly scoring a held-out split and keeping the best answer is
   how it stops being held out.

## `grid.py` is the single source of truth

Domain, resolution, the 15 depth levels, channel order and the time splits all
live in `src/okeanos/grid.py`. **Import them. Never redefine them.** The grid is
101 × 241 = 24,341 **nodes** — points on the quarter degree, 5.00…30.00 and
45.00…105.00 inclusive. Those numbers appear in the pitch deck and the tests
pin them.

The PS fixes the domain and the resolution but **not** the grid: 100 × 240
cell-centres would satisfy it equally. Node was chosen deliberately on
2026-09-01 — GLORYS and OSCAR land on it exactly, and the target gets a
symmetric coarsening stencil — over a cell grid that would have suited the four
cell-centred satellite products better. `RESEARCH_LOG.md` §2.9 has the survey of
all six sources and the reasoning. Do not treat 101 × 241 as something the PS
mandates.

## Stage A vs Stage B

GLORYS12V1 contains both the surface fields and the depth profile, so one
download yields inputs and targets together.

- **Stage A** — GLORYS-derived inputs. Scaffolding to build the pipeline fast.
  Scientifically circular (model input → model target). **Never present it as a
  result.** It has **5** input channels (`STAGE_A_CHANNELS`), not the 7 in
  `grid.INPUT_VARS`.
- **Stage B** — real satellite inputs (OSTIA, SMOS/SMAP, DUACS, OSCAR, CCMP —
  recommended by the PS) with GLORYS as
  the training target only. This is the valid configuration and the one that
  gets presented.

Winds are the clearest illustration: they are 2 of the 7 input channels the PS
requires, and GLORYS carries none. They can *only* arrive with ERA5. Anything
reported from 5 channels is Stage A by definition.

Infer the input channel count from the data; do not hardcode 5 or 7.

## Data contract

`data/processed/`, per year:

```
X_<year>.npy   (n_days,  5, 101, 241)  float32   surface inputs
Y_<year>.npy   (n_days, 15, 101, 241)  float32   temperature by depth
t_<year>.npy   (n_days,)               datetime64[D]
mask.npy       (101, 241)              bool      True = ocean
```

`X_<year>.npy` is written **last**; its presence marks a complete year.
`data/` and `results/` are gitignored — never commit arrays.

## Traps already hit here

Each of these cost real time. They are pinned by tests in
`tests/test_download_paths.py`; do not regress them.

- **Libraries silently append extensions.** `np.save` adds `.npy` to any path
  lacking it; `copernicusmarine` adds `.nc`. Both caused a temp file to be
  written under an unexpected name and the atomic rename to fail — the second
  one *after* a multi-GB download had completed. Write via explicit file
  handles, and give temp paths the extension the library expects
  (`x.part.npy`, `x.part.nc`).
- **`copernicusmarine` preallocates the output file at full size**, then fills
  it in place. File size tells you **nothing** about progress. Read the progress
  bar, not `ls`.
- **`.gitignore` patterns that do not mean what they look like.** Twice now,
  in opposite directions. `data/` matched `src/okeanos/data/` and silently
  excluded source files from a commit - anchor as `/data/`. Then `checkpoints/`
  matched only that exact directory, so `checkpoints_b/`, `checkpoints_c/` and
  `checkpoints_stage_b/` were tracked: **1.3 GB of weights across eleven
  commits**, with nothing complaining until GitHub's pre-receive hook rejected
  the push for exceeding 100 MB per file. Now `checkpoints*/`. Before adding an
  output directory, check `git status` actually ignores it - `git check-ignore
  -v <path>` says which rule applies, or that none does.
- **pytest temp hoarding.** The synthetic-year fixture writes ~2 GB per run and
  pytest retains old roots; this reached 15 GB. Fixtures must delete their tree
  on teardown.
- **Mixed precision is verified, not assumed.** cuDNN 9.10 returns partly-NaN
  results from fp16 convolutions on the development GTX 1650, at some tensor
  shapes and not others — finite inputs, finite weights, no overflow possible.
  `train.amp_is_usable` compares an fp32 and an autocast forward pass on the
  real batch and falls back to fp32 when they disagree. A probe on a *slice* of
  the batch passes while the run still produces NaN; probe the exact shape.
- **A check that cannot fail certifies nothing.** `--overfit-batches` printed
  `loss nan` two hundred times and exited 0. It now asserts the loss fell below
  a fifth of its starting value, and a test pins that the assertion can fail.
- **Cached artefacts carry no provenance.** A `norm_stats.npz` built from one
  year survived in `checkpoints/` until all ten training years had landed, and
  would have been reused in silence. Day count is now checked against the split.
- **Regrid after selecting depths, not before.** GLORYS ships 36 levels in
  0–1100 m and we keep 15; interpolating first does 2.4× the work.
- **A variable's dimension order is not (time, lat, lon).** OSCAR stores
  currents as `(time, longitude, latitude)`; CCMP stores winds as
  `(time, latitude, longitude)`. Our window is 103 × 243, so indexing the wrong
  way round returns an array of exactly the right shape holding a different
  part of the world. Verifying the *axes* does not catch it — the axes were
  fetched, checked against `grid.LAT`/`LON`, and correct — because an axis says
  nothing about which axis a variable's index refers to. Read the order from
  the DMR, and cross-check against a field already on the target grid: this
  scored r = −0.05 against GLORYS surface currents, where correct scores +0.84.
  `RESEARCH_LOG.md` §3.9.

## Conventions

- **Logging, not `print`,** in library code: `log = get("name")` from
  `okeanos.log`. Console plus rotating file, UTC. Tests are console-only via
  `tests/conftest.py` — keep it that way so a test run cannot pollute a live
  ingest log.
- **Atomic writes.** Write to a temp path, verify, then rename. An interrupted
  run must never leave a file a later run mistakes for complete.
- **Resumable everything.** The ingest skips verified years; training must
  checkpoint every epoch and support `--resume`. Free Colab sessions die without
  warning.
- **Retry network calls** with exponential backoff and jitter.
- ruff, line length 100, config in `pyproject.toml`. CI runs lint + tests on
  push.
- Tests must not require the network or a GPU. The build path is covered by an
  integration test over a synthetic GLORYS-shaped file — extend that pattern.

## Git

- **Commit messages must not mention Claude or carry any AI co-author trailer.**
  This is explicit from the repo owner.
- Explain *why* in the body, not just what. Match the existing history.
- Do not push without being asked.

## Long-running work

A 13-year ingest takes roughly a day on this connection. It is unattended,
resumable and retrying — rerun the same command and it skips completed years.

**Do not kill python processes without checking what they are.** Killing the
ingest costs hours.

```bash
.venv/Scripts/python.exe -m okeanos.data.ingest --all --check   # what is done
tail -f logs/okeanos.log                                        # progress
```

Validation years are deliberately front-loaded (`--year-list 2010 2020 ...`) so
a baseline can be scored out-of-sample long before the full span finishes.
`--year-list` preserves the order you give it.
