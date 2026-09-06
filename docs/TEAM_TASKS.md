# Parallel workstreams

Four tracks that need no machine learning, do not block on the 13-year data
download, and do not touch each other's files. Each is independently
demonstrable, which matters: if one stalls, nothing else stops.

**Before starting anything**, read `README.md` (what the project is) and
`CLAUDE.md` (how to work in it - environment, correctness rules, traps already
hit). Both are short and will save you a day.

## Ground rules for everyone

- **Work on a branch**, one per track: `git checkout -b viewer` etc. Merge to
  `main` via PR so CI runs.
- **Use the venv.** The global Python is broken for this project.
  `.venv\Scripts\python.exe`, never bare `python`.
- **Do not touch these files** - they are the ML track and change often:
  `src/okeanos/grid.py`, `evaluate.py`, `train.py`, `dataset.py`,
  `models/`, `baselines/`, `data/build_dataset.py`, `data/ingest.py`.
- **Do not kill python processes.** A multi-day ingest is running; killing it
  costs hours. Check `logs/okeanos.log` before assuming a process is stray.
- **Commit messages must not mention Claude or any AI co-author.**
- `pytest tests -q` and `ruff check src tests` must pass before you open a PR.

## The data you can rely on

`data/processed/` already holds five complete years and grows as the ingest
runs. Contract, per year:

```
X_<year>.npy   (n_days,  5, 101, 241)  float32   surface inputs
Y_<year>.npy   (n_days, 15, 101, 241)  float32   temperature by depth
t_<year>.npy   (n_days,)               datetime64[D]
mask.npy       (101, 241)              bool      True = ocean
```

Grid and depth levels come from `src/okeanos/grid.py` - **import them, never
retype the numbers**. Load with `np.load(path, mmap_mode="r")`; a year is
678 MB and the machine has 7.3 GB of RAM.

---

## Track A - 3-D ocean viewer  (2 people, highest visible value)

**Why it matters.** This is the demo. A judge remembers a rotating, sliceable
ocean they can scrub through time; they do not remember an RMSE table. It is
also the one deliverable that cannot be rushed the night before.

**Build**

- A small **FastAPI** service in `src/okeanos/viewer/` that reads the `.npy`
  arrays and serves: available years/dates, a horizontal slice at a chosen
  depth and date, and a vertical profile at a clicked lat/lon.
- A **browser front end** in `web/` using Three.js or deck.gl: the temperature
  field as a 3-D volume or stacked depth planes, a depth slider, a date
  scrubber, and a click-to-inspect profile chart.

**Details that matter**

- Serve downsampled data by default. 101 x 241 x 15 per day is small, but do
  not stream a whole year to the browser.
- Land is `NaN`. Render it as land, not as temperature 0 - a blue continent is
  the kind of thing that gets noticed on stage.
- Use a perceptually uniform colour map (viridis, cmocean thermal). Rainbow
  maps invent structure that is not in the data.
- The thermocline (50-200 m) is the interesting band; make it easy to look at.

**Done when** you can load a date, drag through depth, click a point and see its
profile, all in a browser, from real data.

---

## Track B - Stage B satellite inputs  (1 person, on the critical path)

**Why it matters.** What we trained on is GLORYS, a model reanalysis. Using it
for both input and target is circular, and the problem statement asks for
*satellite* inputs. **Stage A cannot be submitted.** Stage B is what makes the
result valid, and it is the least-finished part of the project.

**The products are now recommended by the PS.** The 1 September revision lists
them explicitly. "Recommended" is the PS's own word and the regridding clause
permits substitution, so an alternative is a choice needing a reason rather
than a violation — but follow the table by default, and put any reason in
`PS_COMPLIANCE.md`. Dataset IDs below were resolved from the PS's DOIs against
the live catalogue, which is not the same as guessing from the product name:

| Channel | Product | Source | Account |
|---|---|---|---|
| sst | **OSTIA** 0.05 deg daily | Copernicus Marine | **written** |
| sss | **SMOS/SMAP multi-obs** daily | Copernicus Marine | **written** |
| sla | **DUACS C3S two-satellite** 0.25 deg daily | Copernicus Marine | **written** |
| ucur, vcur | **OSCAR L4 OC FINAL v2.0** 0.25 deg daily | PODAAC | NASA Earthdata |
| uwnd, vwnd | **CCMP v3.1** 0.25 deg 6-hourly | PODAAC | NASA Earthdata |

**Three of the five come from Copernicus Marine**, which already works here -
`download_glorys.py` and the DUACS path in `download_satellite.py` are working
templates with retries, atomic `.part.nc` writes, verification and
resumability. Copy that pattern rather than inventing one.

**Every account now exists**, Earthdata included, and all five downloaders are
written. The remaining work on this track is harmonisation. ECMWF CDS is **no longer
needed** - the revision replaced ERA5 with scatterometer winds, so do not
create it and do not write `download_era5.py`.

**On winds, we have chosen CCMP.** The PS lists two options and either
complies:

- **CCMP v3.1** is L4, gridded, 0.25 deg, 6-hourly. Daily-average it and it
  lands on our grid directly. It does assimilate a model background, so it is
  not purely observational.
- **ASCAT-C L2 Coastal** is swath data - irregular passes, real gaps, and
  gridding to daily 0.25 deg is a project in itself. Genuinely observational.

CCMP first, because it unblocks a complete seven-channel Stage B quickly.
ASCAT is worth revisiting as a purity variant if there is time; if we ship
CCMP only, say so plainly in the write-up rather than letting "satellite
winds" imply a pure scatterometer product.

**Build order**, cheapest unblock first:

1. ~~`fetch_ostia`~~ and ~~`fetch_sss`~~ - **done**, both CMEMS, both sharing
   the `_fetch_cmems` helper that the DUACS path proved. Three of the five
   channels are now downloadable with the account we already have.
2. ~~`fetch_oscar` and `fetch_ccmp`~~ - **done**, and not the way this list
   assumed. PODAAC does no server-side subsetting, so a naive port of the CMEMS
   pattern would have transferred ~300 GB of global granules to keep ~150 MB.
   Both go through OPeNDAP with an index constraint instead: ~5 GB, and OSCAR
   lands on our grid exactly. Read `RESEARCH_LOG.md` §3.9 before touching it -
   especially the dimension-order trap, which returns the right shape over the
   wrong ocean.
3. ~~A harmonisation step~~ - **written** as `src/okeanos/data/harmonise.py`,
   and **not yet run against a real product file**, because none are downloaded
   yet. It is tested over synthetic files on each product's real axes, the way
   the GLORYS build path is.

   It uses **one rule rather than five**: every source is treated as cells of
   its own size, our target as 0.25 deg cells centred on our nodes, and a
   target value is the area-weighted mean of the source cells overlapping it.
   That reduces exactly to direct indexing for OSCAR, the four-point mean for
   CCMP/DUACS/SSS, and a 36-cell mean for OSTIA - and it is the same operation
   `build_dataset` already applies to GLORYS, so the whole pipeline coarsens by
   one definition a reviewer can check. Interpolation would have been wrong for
   OSTIA specifically: bilinear reads 4 of its 36 cells and aliases the rest.

   Output goes to `data/processed_b/` with the target, dates and mask hard-linked
   from the Stage A build, so `train.py --data-dir data/processed_b` is the
   whole change.

**Traps, already paid for once each:** `copernicusmarine` appends `.nc` to any
filename lacking it and preallocates output at full size, so file size tells you
nothing about progress. `np.save` appends `.npy`. Write through explicit file
handles. And regrid *after* selecting what you need, not before.

**Done when** `python -m okeanos.data.download_satellite --product ostia
--years 2020 2020` produces a verified file on the target grid, resumably - and
ultimately when a Stage B `X_<year>.npy` has seven channels and `train.py` runs
against it unmodified.

---

## Track C - Inference API and packaging  (DONE)

> **Delivered.** `src/okeanos/api/` serves all five endpoints below, with a
> `Dockerfile` and `docker-compose.yml`, covered by `tests/test_api.py`.
> Normalisation comes from the checkpoint via `load_for_inference`, which was
> the one thing that could have gone silently wrong.
>
> **What is left** (updated 6 September 2026): the frozen checkpoint now exists,
> so the blocker described here has cleared — but the swap has not happened. The
> service still defaults to `checkpoints/best.pt` over `data/processed`, which is
> **Stage A**, five channels, the configuration that may never be presented. It
> is also a larger change than "the checkpoint path": the per-level bathymetry
> mask, the untrained fallback and the Docker mounts all have to move with it.
> [`BACKEND_PLAN.md`](BACKEND_PLAN.md) is the plan for that, and for the
> endpoints the viewer needs on top.

<details>
<summary>Spec (delivered - kept as the contract record)</summary>

**Why it matters.** A model in a notebook is not a deliverable. This is also
what a "sovereign, deployable" claim in the pitch has to be backed by.

**Where it sits.** Two things consume this service: the Track A viewer, for
every slice and profile it draws, and the live demo. Agree the response shape
with Track A on day one and both tracks can build in parallel.

**Build** in `src/okeanos/api/`:

- FastAPI service, a `Dockerfile`, and `docker-compose.yml`.
- Response caching, request validation, sane errors.

**Endpoint contract** - settle this with Track A before writing much:

| Endpoint | Takes | Returns |
|---|---|---|
| `GET /health` | - | liveness, loaded checkpoint path |
| `GET /metadata` | - | grid bounds, 101x241 shape, the 15 depths, input channel names, checkpoint id, training years |
| `GET /predict/{date}` | ISO date | 15 x 101 x 241 field for a date whose surface inputs are already on disk |
| `POST /predict` | surface field, 5 or 7 x 101 x 241 | same shape out - the real capability, not tied to stored data |
| `GET /profile/{date}` | date + `lat`, `lon` | 15 values, one per depth - what the viewer draws when someone clicks |

Return `NaN` (JSON `null`) over land rather than a number. Take the ocean mask
from `data/processed/mask.npy`.

**Start without a trained model.** `okeanos.train.build_model(cfg, in_channels)`
returns an untrained network of the correct shape. Build the whole service
against that; when training finishes, only the checkpoint path changes.

**The one thing that will silently ruin this.** Normalisation statistics must
come *from the checkpoint*, never be recomputed. `load_for_inference` in
`train.py` returns the model together with the exact `NormStats` it was trained
with - use it, do not reimplement it. A service that normalises with the wrong
statistics returns plausible, confidently wrong numbers and raises no error.

**Done when** the service starts from a checkpoint path, answers every endpoint
above with correctly shaped output, runs in Docker, and swapping the checkpoint
path is the only change needed to serve the real model.

---

</details>

## Track E - Independent ARGO validation  (Yash, critical path)

**Why it matters.** The problem statement asks twice for validation against
*independent observations*, and names ARGO specifically. We currently validate
on held-out GLORYS years - a legitimate split, but GLORYS is the same product as
the target, so the model has never been compared against a real measurement. A
reviewer will notice. See `docs/PS_COMPLIANCE.md`, Gap 2.

**Full brief: [`TRACK_E_ARGO.md`](TRACK_E_ARGO.md)** - read that rather than
this summary. It covers why the first number to compute is GLORYS-versus-ARGO
rather than the model's, and the independence caveat that has to be stated
before a reviewer finds it.

**Build** `src/okeanos/validate_argo.py`:

- Fetch the Roemmich-Gilson gridded ARGO climatology (1 deg monthly, 2004-2022)
  from `sio-argo.ucsd.edu/RG_Climatology.html`. Small compared to GLORYS.
- Reconcile the mismatches honestly: ARGO is 1 deg where we are 0.25 deg, and
  monthly where we are daily. Either aggregate our output to ARGO's grid and
  cadence, or score at ARGO locations. Whichever you choose, write down why -
  it will be asked about.
- Reuse `okeanos.evaluate` for the metrics. Do not write new ones.
- Record runs through `okeanos.history.record` so they appear in the reports.

**Careful:** ARGO depths are pressure bins, not our 15 metre levels. Interpolate
onto `grid.DEPTHS` and state the method.

**Done when** `python -m okeanos.validate_argo` produces RMSE, bias and
correlation per depth against real float observations, and the numbers appear in
`reports/`.

## Track D - Deck, docs and demo  (1 person)

**Why it matters.** The idea submission is due **20 September**. The deck
currently claims feasibility; we now have measured numbers that prove it.

**Do**

- Update `Okeanos_SIH26066.pptx` with the real results from `reports/`:
  `baseline_comparison.png` and the headline table. The Feasibility slide
  should show measured skill, not a claim.
- **Quote the below-surface and thermocline numbers, never the all-levels
  mean.** The 0 m level is the SST input restated, so every model scores
  perfectly there and the overall mean is inflated. `reports/baseline_comparison.md`
  explains this - read it before writing any number into a slide.
- Draw a proper architecture diagram: satellite inputs -> encoder -> embedding
  -> decoder -> 15 depths, with training target and validation shown.
- Write the demo script: what gets shown, in what order, and what the fallback
  is if live inference fails on the day.

**Done when** every number in the deck traces to a file in `reports/`.

---

## What is deliberately not on this list

- **Training the network.** One GPU, one person, and it needs the full dataset.
- **Anything inside `src/okeanos/` ML modules.** Shared ownership there means
  merge conflicts on files that are changing hourly.

## If you finish early

Take the next-highest-value thing rather than polishing: Track B is the one that
decides whether the submission is scientifically valid, so it absorbs help
first.
