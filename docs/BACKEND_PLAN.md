# The backend

**Written 6 September 2026.** The build plan for `src/okeanos/api/` — what it
serves today, why that is wrong, and the order in which to fix it.

> **The API is serving the Stage A model.** `service.py:20-21` default to
> `checkpoints/best.pt` and `data/processed`. Booting it logs
> `Loaded checkpoint at epoch 8 (5 in_channels)`, and five channels is Stage A by
> definition. `docker-compose.yml` mounts the Stage A archive, so the container
> agrees with the code and both are wrong together.
>
> The frozen model is on disk and unused:
> `checkpoints_frozen/seed{42,43,44}/best.pt` over `data/processed_b/`.

---

## Why this is the last open requirement

`PS_COMPLIANCE.md` has exactly one row that is not done:

> | PoC over Bay of Bengal / Arabian Sea | **partial** | … Not runnable end to end until a checkpoint trained on the rebuilt data exists. |

That checkpoint exists — `FREEZE.md`, frozen 5 September, scored as event
`f2b52a5cee83`. The backend is the only thing that closes this row, and it cannot
close it while serving the configuration `CLAUDE.md` says must never be presented.

Note that the PS itself contains **no interface requirement at all** — no API, no
dashboard, no export format. Grepping `PROBLEM_STATEMENT.md` for `API`,
`dashboard`, `visual`, `export`, `NetCDF`, `JSON`, `query`, `real-time`,
`interface` returns nothing. The one line this work answers to is
*"Demonstration of a working Proof-of-Concept (PoC) over the Bay of Bengal /
Arabian Sea"*. Everything else here is a self-imposed deliverable, which is worth
remembering when scoping under time pressure.

---

## Decisions

| | |
|---|---|
| Model served | **seed42**, declared in `/metadata` by fingerprint `a51b377ed943` |
| Skill numbers | **never computed live** — read from `reports/` |
| Inference | **precomputed** float16 cache; `POST /predict` stays live |
| Transport | **float16 binary**, shape in headers |

**Why one seed and not an ensemble.** An ensemble mean of the three frozen seeds
is a *different model* whose skill has never been measured, and `okeanos.score`
refuses a second test scoring. Serving an ensemble while quoting
`0.6923 ± 0.0067` would attach a measured number to an unmeasured model.
`FREEZE.md` froze three seeds so the *reported* figure carries a spread; the
*served* field should come from one declared checkpoint.

**Why precompute.** The model is frozen and the input archive is fixed, so every
field the viewer can ever show is already determined. One day is ~40 ms on the
1650, so live inference is fast enough — the objection is that the demo then
depends on a working torch/CUDA stack at the moment it matters, and CPU time in
the container has never been measured.

---

## Phase 0 — Correctness

Nothing else lands before this. Every item below is a way the service currently
returns a plausible number that is wrong, without raising anything.

### 0.1 Configurable paths — `paths.py`

`paths.py` already resolves `results/` with an env override read on every call.
Its docstring records why: four modules once derived that path independently from
`__file__` and it became unoverridable. `service.py:19-21` is the same mistake
repeated for `data/` and `checkpoints/`.

```python
def data_dir() -> Path:         # OKEANOS_DATA_DIR,   default data/processed_b
def checkpoint_path() -> Path:  # OKEANOS_CHECKPOINT, default checkpoints_frozen/seed42/best.pt
```

`ModelService()` is constructed with no arguments at `main.py:29` and there is no
env var anywhere in `src/okeanos/api/`, so today this cannot be corrected without
editing source. **Defaults move to Stage B.** This is the change that makes the
service honest; the rest of Phase 0 stops it being wrong in other ways.

### 0.2 Mask bathymetry, not only land

`service.py:187` broadcasts the 2D surface mask over all 15 depths. `dataset.py:399`
defines validity per level:

```python
valid = self.mask[None, :, :] & np.isfinite(y)
```

because the sea floor rises above 1000 m over most of the shelf. `DECISIONS.md`
§6.12 measured it: **2,916 of 12,068 ocean cells at 1000 m — 24% — are below the
sea floor.** The API returns finite temperatures for every one of them, with
`is_ocean: true` and no flag.

This is the defect most likely to put a confidently wrong number on screen.
Precompute a single `valid.npy` and apply it in `predict`. Copy the rule from
`dataset.py:399`; do not restate it.

**It is one static file, not one per year.** The sea floor does not move: the
`np.isfinite(Y)` pattern is byte-identical across days within a year and between
2010 and 2022, checked. So the whole correction is **357 KB** — `(15, 101, 241)`
bool — and computing it needs `Y` exactly once, after which no consumer of this
fix needs the target archive at all. 12,068 ocean cells at 0 m, 9,765 at 200 m,
9,152 at 1000 m.

### 0.3 Fail loudly instead of fabricating

With no checkpoint, `_init_model` builds an **untrained** UNet — and not even the
frozen architecture, since it omits `latent_channels=32` — and pairs it with
identity normalisation, so raw network output is returned labelled `°C`. A
checkpoint that exists but fails to load takes the same path. `/health` returns
`status: "healthy"` regardless, and the Docker healthcheck hits `/health`, so a
broken checkpoint mount comes up green while serving invented numbers.

- `/health` returns **503** unless `model_loaded`.
- Keep the untrained path for local development behind an explicit
  `OKEANOS_ALLOW_UNTRAINED=1`. Without it, a load failure is fatal at startup.
- Let `load_mask` raise. `service.py:46-50` swallows the exception and substitutes
  an all-ocean mask — which fires exactly when `data_dir` is misconfigured, and
  then reports `is_ocean: true` for the Deccan plateau.

### 0.4 Say which model is answering

- `checkpoint_id` is `checkpoint_path.name` — the string `"best.pt"` for all seven
  checkpoint directories on disk. Use `score.checkpoint_fingerprint()`, which
  exists because *"two runs can share a filename, a split and an epoch count and
  still be different weights."*
- Add `stage` from `train.resolve_stage(cfg, in_channels)` — the function that
  refuses to infer stage from channel count, and the one call that would have made
  this whole class of error impossible.
- `/metadata` lists 7 names from `grid.INPUT_VARS` while reporting `in_channels: 5`.
  The two fields contradict each other; a client that zips them is silently
  misaligned. Slice the names to the model's actual channel count.
- Add `split` to every date response from `dataset.split_bounds`, so 2022 can be
  badged as the held-out year and a training day is never shown as a
  reconstruction without saying so.

### 0.5 Point Docker at Stage B

Mount `./data/processed_b` and `./checkpoints_frozen`, pass the two env vars, and
make the healthcheck assert `model_loaded` rather than mere liveness. `PORT` and
`WORKERS` are declared in `docker-compose.yml` and read by nothing — the `CMD`
hardcodes both. Honour them or delete them.

---

## Phase 1 — The cache

`scripts/build_cache.py` → `data/cache/`:

```
data/cache/volume/<date>.f16     15 x 101 x 241    730 KB
data/cache/embed/<date>.f16      32 x   7 x  16    ~7 KB     (Phase 3)
data/processed_b/valid.npy       15 x 101 x 241    357 KB    (0.2, static)
```

Cover val + test, 2020–2022, 1096 days — **about 800 MB**.

`/field` and `/reference` need no cache: they read one day out of the existing
`X_<year>.npy` / `Y_<year>.npy` with `mmap_mode="r"`, a 682 KB and 1.46 MB read.

`api/cache.py` holds the reader plus a `CACHE_BUILD.json` recording the checkpoint
fingerprint, the data `BUILD.json` sha and the date list, so a stale cache is
detectable rather than silently served. The build reuses `train.predict_split`,
which is the correct reference implementation of masked batched inference.

---

## Phase 2 — What the viewer needs

`frontend/src/lib/api.js` is the only seam — nine functions, imported by exactly
four components — so the 3D engine, HUD, shaders and camera do not change when the
data becomes real.

| endpoint | serves | source |
|---|---|---|
| `GET /field/{date}/{var}` | one surface input channel | `X_<year>.npy`, mmap |
| `GET /slice/{date}/{depth}` | one depth level of the prediction | cache |
| `GET /volume/{date}` | all 15 levels | cache |
| `GET /reference/{date}/{depth}` | the same slice from GLORYS | `Y_<year>.npy`, mmap |
| `GET /observations/{month}` | ARGO climatology cells — see below | `validate_argo.load_argo_series` |
| `GET /validation` | skill by depth | **static, from `reports/`** |

Binary responses carry `Content-Type: application/octet-stream`,
`X-Shape: 15,101,241`, `X-Dtype: float16`, `X-Fill: nan`. Land and sub-seafloor
cells are NaN, which float16 represents natively — no sentinel, no scale/offset.
A volume is 730 KB against ~2.5 MB as float32 JSON, and the JSON path builds
365,115 elements one at a time before Pydantic traverses them again. Serialisation
currently dominates the 40 ms forward pass by an order of magnitude.

`/validation` **computes nothing.** It serves the three-seed numbers from
`reports/held_out_2022.md` and `reports/argo_final_table.md`. `CLAIMS.md` forbids
quoting any single-run margin, and an endpoint scoring the one checkpoint it has
loaded would produce exactly that.

### ARGO: there are no floats

**This project has no individual ARGO float data.** `RG_extended.npz` is
`temp: (24, 58, 145, 360)` — the Roemmich-Gilson gridded **monthly** climatology.
`grep -riE "wmo|float_id|trajectory|cycle_number"` over `src/okeanos/` returns
nothing.

The frontend expects floats. `fetchObservations` returns `{id, type, label, wmo,
lat, lon}`; `fetchFloat` returns `cycle` and `lastTransmission`; `ArgoTrail.jsx`
draws trajectories. The mock backend invented all of it — 25 floats with
fabricated WMO numbers generated from a hardcoded seed list and a sine-based PRNG.

So `/observations` can honestly return RG **grid cells** for a **month**, each with
its observed profile. It cannot return float identities, trajectories, cycles or
transmission times. Serving invented WMO numbers is precisely what `CLAIMS.md`
exists to prevent. `ArgoTrail.jsx` has nothing real to draw and should be dropped
or repurposed rather than fed synthetic tracks.

The monthly-vs-daily mismatch is real too: the viewer's timeline is daily, the
ARGO comparison is monthly. Absorb that at the seam, not in the components.

---

## Phase 3 — `/embedding/{date}`

`UNet.encode()` exists at `models/unet.py:239` and no endpoint surfaces it, so the
concept the problem statement is *named for* is invisible in the demo. Return the
32-channel latent as float16.

Two caveats from the method's own docstring belong in the response and the OpenAPI
description:

- the spatial axes are the padded grid divided down, so **a position is a
  neighbourhood, not a coordinate**;
- with `use_skips: true`, which the frozen config has, the latent **is not a
  complete description of the input** — the decoder also sees full-resolution skip
  features, so the field cannot be reconstructed from this tensor alone.

`CLAIMS.md` bans *"our 32-channel embedding contains the ocean state"* and *"we
compressed the ocean 24×"*. The permitted phrasing is *"learns a 32-channel central
latent while retaining high-resolution skip pathways for spatial detail"* and
*"compressed the **central latent** representation 24×"*.

---

## What the API must never emit

In payloads, field names, or OpenAPI text. From `reports/CLAIMS.md`:

| not this | this |
|---|---|
| "beats gradient boosting" | **level** on the held-out year — 0.6880 vs 0.6923 ± 0.0067 |
| "beats the reanalysis against independent floats" | scores at least as close, with ~73% of the below-surface margin attributable to lower grid-scale variability |
| "resolves mesoscale features" | reconstructs basin-scale structure; grid-scale gradient is 0.46–0.55 of GLORYS, 0.20–0.33 below 300 m |
| any single-run margin | the mean and spread of three seeds |

Two limitations belong in `/metadata` rather than being left for a judge to find:
skill at **0 m is near-trivial** — it is the SST input restated — and day-to-day
variability falls to **0.42 at 1000 m**. A viewer that opens on the 0 m slice looks
spectacular for the wrong reason.

---

## Working on this without the full archive

`data/processed_b/` is 9.5 GB and `checkpoints_frozen/` is 561 MB; both are
gitignored, and the 187 MB checkpoint alone is over GitHub's 100 MB per-file
limit, so neither can travel through the repo. Nobody picking up this work needs
all of it. What each phase actually requires:

| phase | needs | cumulative |
|---|---|---|
| 0 — correctness | `seed42/best.pt`, `mask.npy`, `valid.npy`, a few days of `X` | **195 MB** |
| 1 — build the cache | `X_2020/21/22.npy` | +0.70 GB |
| 2 — `/reference` | `Y_2020/21/22.npy` | +1.49 GB |
| 2 — `/observations` | `data/raw/argo/RG_extended.npz` | +116 MB |
| 3 — `/embedding` | nothing beyond phase 1 | — |

**About 2.3 GB covers the entire plan.** The remaining 7.2 GB is 2010–2019, the
training years, and serving those is something the plan avoids anyway — a
reconstruction of a day the model memorised is not a demonstration. If they are
ever wanted, `available_years` and the `split` field already exist to label them
honestly.

Transfer is out of band. `scripts/make_kaggle_dataset.py` already stages a
hard-linked upload directory and excludes the test split unless asked; the
measured link does 11.3 MB/s, so even the full archive is about fifteen minutes.

## Files

| path | action |
|---|---|
| `src/okeanos/paths.py` | add `data_dir()`, `checkpoint_path()` |
| `src/okeanos/api/service.py` | rewire to `paths`; per-level valid mask; fingerprint; `resolve_stage`; fail loud |
| `src/okeanos/api/main.py` | new routes; binary responses; 503 health |
| `src/okeanos/api/schemas.py` | `stage`, `dates`, `split`, fingerprint; drop the constant `default_factory` fields |
| `src/okeanos/api/cache.py` | new — cache reader and provenance |
| `src/okeanos/api/fields.py` | new — mmap reads of `X_` / `Y_` |
| `scripts/build_cache.py` | new — one-off, reuses `train.predict_split` |
| `Dockerfile`, `docker-compose.yml` | Stage B mounts, env, real healthcheck |
| `tests/test_api.py` | see below |

Reused rather than rewritten: `train.load_for_inference`, `train.resolve_stage`,
`train.predict_split`, `dataset.NormStats.prepare_x` and `denormalize_y`,
`dataset.load_mask`, `dataset.available_years`, `dataset.split_bounds`,
`score.checkpoint_fingerprint`, `grid.*`.

**Do not touch** `okeanos.dataset`, `okeanos.train` or `okeanos.evaluate` in any way
that alters normalisation, validity masking or metric definitions — `FREEZE.md`
lines 149-157 — or the frozen number is invalidated.

---

## Verification

The existing suite has **no numerical assertion anywhere**, and never exercises the
date→array→prediction path: both date endpoints are tested only with `1990-01-01`,
which 404s. Every test passes if `get_surface_for_date` is a stub returning `None`.
`tests/conftest.py` already provides a `processed_dir` fixture with realistic
per-level NaN bathymetry, and `test_api.py` does not use it. Wire it in.

One new test per Phase 0 defect, so none can regress:

```python
test_serves_stage_b             # /metadata stage == "B", in_channels == 7
test_below_seafloor_is_null     # a shelf cell is null at 1000 m, not a number
test_no_checkpoint_is_503       # missing checkpoint -> unhealthy, not synthetic
test_input_vars_match_channels  # len(input_vars) == in_channels
test_date_roundtrip             # a real date returns a field (the happy path)
```

CI installs `fastapi` and `httpx` and fails the build if any module skips for a
missing import, so no `importorskip` guards.

```bash
.venv/Scripts/python.exe -m ruff check src tests
.venv/Scripts/python.exe -m pytest tests -q
.venv/Scripts/python.exe -m uvicorn okeanos.api.main:app --port 8000
```

`/metadata` must report `stage: "B"`, `in_channels: 7`, fingerprint `a51b377ed943`.
Check `GET /profile/2022-06-15?lat=15&lon=88` against the same column read straight
out of `Y_2022.npy` — shapes and land/sub-seafloor nulls must agree.

**Do not re-run `okeanos.score --split test`.** 2022 is scored, event
`f2b52a5cee83`, and the guard refuses a second attempt.

---

## Out of scope

- Rewriting `frontend/src/lib/api.js` against these endpoints. That is stage 1 of
  [`FRONTEND_BACKEND_PLAN.md`](FRONTEND_BACKEND_PLAN.md); this plan makes it
  possible.
- Training anything. The model is frozen.
- `DECISIONS.md` §6.1 — `grid.INPUT_VARS` calls channel 3 `sla` when it carries
  **ADT**. `/metadata` and `/field/{var}` inherit the wrong name. Renaming touches
  every checkpoint's recorded channel list; flagged there, not fixed here.
