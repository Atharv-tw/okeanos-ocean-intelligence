# Connecting the viewer to the real model

Plan for joining `solving-frontend-scattered-solving` to the trained network.
Written 5 September 2026, after surveying that branch against `main`.

---

## What actually exists

### Two backends, and only one of them is real

| | `backend/server.py` (frontend branch) | `src/okeanos/api/` (main) |
|---|---|---|
| source of numbers | **fabricated** | the frozen checkpoint |
| how | `temp_profile()` is an analytic exponential; `_hash01()` is a sine-based PRNG; float positions are hard-coded seeds | `ModelService` loads a checkpoint and runs the U-Net |
| dependencies | FastAPI + **MongoDB** (`motor`, `MONGO_URL`) | FastAPI + torch |
| dates | `OBSERVATION_DATES` = six days in **2024** | 2010–2022, whatever is on disk |
| grid | 60 × 32 invented | **101 × 241**, `grid.py` |
| tests | `backend/tests/test_ocean_api.py` | `tests/test_api.py` |

`backend/server.py` is a **mock harness** — useful for building the visuals
without waiting for the model, which is exactly what it was for. It is not a
backend to extend. Nothing in it computes anything about the ocean, and its
MongoDB dependency buys nothing we need.

**The plan is to delete it and point the frontend at `src/okeanos/api/`.** Not
to merge them.

> **Corrected 6 September 2026.** This table originally said `ModelService`
> "reads `data/processed_b`". It does not. `service.py:20-21` default to
> `checkpoints/best.pt` and `data/processed` — the **Stage A** archive, five
> channels — and `docker-compose.yml` mounts the same. The real backend is
> therefore not yet serving the frozen model either, which is the first thing
> [`BACKEND_PLAN.md`](BACKEND_PLAN.md) fixes. The rest of the comparison stands:
> one side fabricates its numbers, the other is wired to the wrong ones.
>
> `backend/server.py` was deleted on merge; the branch remains the record of it.

### The frontend has one clean data seam

`frontend/src/lib/api.js` — 128 lines, every function returning generated
arrays, imported by exactly four components:

```
OceanExperience.jsx · HUDRightPanel.jsx · OceanScene.jsx · CuboidAnalyzer.js
```

That is unusually good news. **The entire connection is one file.** The 3D
engine, HUD, shaders and camera work never touch the network directly, so they
do not change when the data becomes real.

---

## The gap, function by function

| `api.js` function | real API today | work |
|---|---|---|
| `fetchMeta()` | `GET /metadata` exists but returns *model* metadata (channels, arch, checkpoint id) — not grid, timesteps or datasets | **extend** the response |
| `fetchVolume({day, dataset})` | `GET /predict/{date}` returns the full 15 × 101 × 241 volume | **shape adapter** + downsample |
| `fetchSlice({depth, day})` | — | **new**: one depth level |
| `fetchSurface({variable, day})` | — | **new**: an input channel, straight off `X_<year>.npy` |
| `fetchCurrents({day, depth})` | — | **new**: the ucur/vcur channels as a vector pair |
| `fetchObservationProfile({id, day})` | `GET /profile/{date}?lat&lon` — close | **adapt** |
| `fetchObservations({day})` | — | **new**: ARGO float positions, from the RG grid |
| `fetchValidation({day})` | — | **new**: static, read from `reports/` |
| `fetchFloat(id)` | — | **new** |

Four of the nine are trivial (they read an array and slice it). Two are
adapters. `fetchValidation` should not be computed at all — it is the contents
of `reports/argo_final_table.md`, which is already generated.

---

## Two decisions worth making before writing code

### 1. Precompute, do not infer live

The model is **frozen** and the input archive is **fixed**, so every prediction
the viewer will ever show is already determined. Live inference in the demo
path buys nothing and costs a GPU, a cold start and a torch install on whatever
machine is presenting.

Measured: one day is ~40 ms on the 1650 (731 days in 30 s), so live inference
is fast *enough* — the objection is not speed, it is that the demo then depends
on a working CUDA stack at the moment it matters.

**Precompute a cache**: pick the dates the viewer offers, run them once, store
volumes as float16. Keep `POST /predict` live so the model can be demonstrated
on demand, but let the visuals read the cache.

Sizes, which drive the whole transport decision:

| payload | float32 JSON | float16 binary |
|---|---:|---:|
| one depth slice (101 × 241) | ~170 KB | **48 KB** |
| one volume (15 × 101 × 241) | ~2.5 MB | **730 KB** |
| 30 days of volumes | 75 MB | **21 MB** |

JSON at 2.5 MB per day makes timeline scrubbing unusable. Serve
`Float16Array` buffers and decode in the browser, or encode each slice as a
16-bit PNG and let the GPU sample it as a texture — the latter is the natural
fit for a three.js viewer and is how the existing `DepthSlice`/`VolumetricStack`
components want to receive data anyway.

### 2. Fix the grid and date mismatches at the seam, not in the components

The frontend assumes 60 × 32 and dates in 2024. The truth is 101 × 241 and
2010–2022. Both differences should be absorbed inside `api.js` + the new
endpoints, so no component learns about them:

- **grid** — serve at native 101 × 241 and let the shader sample it. The
  invented 60 × 32 was a placeholder; there is no reason to downsample to it,
  and 24,341 cells is nothing for a texture.
- **dates** — `GET /metadata` returns the real list of available dates. The
  timeline builds from that rather than generating `2024-01-DD`.
- **2022 is now scored and may be shown.** Before today it had to be excluded
  from anything user-facing; that constraint has lifted, but the viewer should
  label it as the held-out year rather than blending it in.

---

## Proposed backend shape

Extend `src/okeanos/api/`, one module per concern, keeping `ModelService` as
the only thing that touches torch:

```
src/okeanos/api/
  main.py        existing endpoints + the new ones below
  service.py     ModelService — unchanged
  fields.py      NEW: read input channels and target arrays off disk
  cache.py       NEW: precomputed volume store, float16 on disk
  schemas.py     extended
```

New endpoints, all read-only:

```
GET /metadata                  + grid, depth_levels, dates, datasets, variables
GET /field/{date}/{variable}   one surface input channel   (sst, sss, ssh, ucur, ...)
GET /slice/{date}/{depth}      one depth level of the prediction
GET /volume/{date}             all 15 levels, float16 binary
GET /reference/{date}/{depth}  the same slice from GLORYS, for the A/B compare
GET /observations/{date}       ARGO float positions and profiles
GET /validation                static, from reports/
```

`/reference/` is worth having explicitly: the viewer's most compelling shot is
**AI reconstruction beside the reanalysis**, and the `DATASETS` list in the mock
backend already anticipates it (`ai`, `glorys`, `satellite`).

---

## Sequence

**Stage 1 — make it real, unchanged visuals.** Rewrite `api.js` against the
extended `/metadata`, `/volume`, `/slice`. Delete `backend/server.py` and the
MongoDB dependency. The viewer looks identical and every number is real. This
is the only stage that must land before the deadline.

**Stage 2 — the comparison.** Add `/reference/` and wire the dataset toggle, so
the AI reconstruction can be shown against GLORYS at the same depth and date.

**Stage 3 — the observations.** ARGO floats as markers; clicking one shows the
measured profile beside the predicted one. This is the strongest scientific
visual available and it is already what `ObservationMarkers.jsx` and
`ArgoTrail.jsx` are built for.

**Stage 4 — polish.** Marine-heatwave case study, D20 isotherm surface.

---

## Cruft on that branch to resolve first

> **Settled 5 September 2026.** The branch is merged
> (`--allow-unrelated-histories`; it had no common ancestor). Everything listed
> below was left behind, along with `backend/`, the emergent.sh telemetry in
> `public/index.html`, and a `data/raw/argo/RG_ArgoClim_Temperature.nc` that was
> a 12-month subset rather than the 180-month source. The `data/` and `results/`
> collision this section warned about is real and did happen: `git merge`
> overwrites gitignored files without complaint, so the branch's copies of
> `logs/okeanos.log`, `results/rmse_by_depth_unet.png` and that ARGO file
> replaced the local ones. `RG_extended.npz`, which `validate_argo.py` prefers,
> was untouched.


The branch carries artefacts of a three-way merge that should not reach `main`:

```
app_conflict.js  app_frontend_code.js  app_sanchi.js
pkg_conflict.json  pkg_sanchi.json
conflict_files.txt  frontend_code_files.txt  sanchi_files.txt  comparison.txt
ocean_scene_old.js
frontend/src/components/three/OceanScene_old.jsx
frontend/src/components/three/SurfaceWater_old.jsx
```

It also has its own `data/`, `logs/`, `results/`, `src/`, `tests/` and `memory/`
at top level, which will collide with the ML repo's directories of the same
names on merge. **That collision needs settling before any merge**, not during
one — `data/` and `results/` are gitignored here and hold multi-GB archives.

---

## What I would not do

- **Do not merge the two backends.** One of them fabricates data; the merge
  would preserve that code path and someone would eventually demo it.
- **Do not put torch in the browser-facing critical path.** Precompute.
- **Do not let the viewer invent numbers when the API is down.** The mock
  returns plausible fields on failure, which is the exact failure mode this
  project has spent a week eliminating elsewhere. It should show an error.
