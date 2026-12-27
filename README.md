# Okeanos

Reconstructing the three-dimensional temperature field of the North Indian Ocean
from surface satellite observations alone.

**[Watch the demo](https://youtu.be/uufrmJR8MEI)** · **[Live site](https://okeanos-pirates.vercel.app)**

**Smart India Hackathon 2026 — Problem Statement [SIH26066](https://sih.gov.in/sih2026PS)**
(*OceanEmbed: Satellite Embedding-Based Deep Learning Framework for Reconstruction
of Subsurface Ocean Temperature from Surface Satellite Observations*),
Ministry of Earth Sciences. Team **Okeanos**.

---

## The problem

Subsurface ocean temperature drives marine heatwaves, cyclone intensification,
monsoon variability and fisheries — but it is measured almost entirely by ARGO
floats, which are sparse in space and time. Satellites watch the ocean
continuously, yet only at the surface.

Okeanos learns the mapping from surface to depth.

| | |
|---|---|
| **Domain** | 5°N–30°N, 45°E–105°E (North Indian Ocean) |
| **Grid** | 0.25°, daily — **101 × 241 = 24,341 cells** |
| **Inputs** | 7 surface channels: SST, SSS, SLA, currents (U,V), winds (U,V) |
| **Outputs** | temperature at **15 depths**, 0 m → 1000 m |
| **Trained against** | GLORYS12V1 reanalysis |
| **Validated against** | INCOIS gridded ARGO (independent; the product the PS names), Roemmich-Gilson as a cross-check |

Every one of these numbers lives in [`src/okeanos/grid.py`](src/okeanos/grid.py).
Nothing else redefines the grid.

## Two-stage input strategy

GLORYS12V1 contains both the surface fields *and* the depth profile, so a single
download yields inputs and targets together.

- **Stage A — bootstrap.** Build and debug the whole pipeline in days.
  Scientifically circular (model input → model target), so it is scaffolding
  only. **Never submit Stage A as a result.**
- **Stage B — real satellite inputs.** Swap in the products the PS names —
  OSTIA, SMAP/SMOS, DUACS, OSCAR and CCMP — keeping GLORYS purely as the
  training target. This is the valid configuration and the one that gets
  presented.

## Setup

Always work inside the virtual environment - the project pins its own stack and
must not depend on whatever is installed globally.

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows;  source .venv/bin/activate elsewhere
pip install -r requirements.txt
pip install -e .
copernicusmarine login          # free account at marine.copernicus.eu
```

## Running it

`ingest` is the entry point: it downloads a year, builds its arrays, frees the
raw NetCDF, then moves on. It is resumable - rerun it and it skips whatever is
already complete.

```bash
python -m okeanos.grid                          # sanity-check the grid
python -m okeanos.data.ingest --all             # 2010-2022, streaming
python -m okeanos.data.ingest --split train     # just the training years
python -m okeanos.data.ingest --all --check     # what is on disk, download nothing
python -m okeanos.baselines.climatology         # first measurable result
```

Add `--keep-raw` to retain the NetCDF after building (needs ~6.3 GB per year).

### The API and the viewer

```bash
uvicorn okeanos.api.main:app --port 8000    # /health /metadata /predict /profile
cd frontend && yarn install && yarn start   # http://localhost:3000
```

The viewer still reads `frontend/src/lib/api.js`, which generates its own
numbers - it is not yet connected to the API above, so nothing it displays is a
model output. Wiring it up is stage 1 of
[`docs/FRONTEND_BACKEND_PLAN.md`](docs/FRONTEND_BACKEND_PLAN.md).

## Development

```bash
pytest tests -q            # 30 tests, ~70 s
ruff check src tests
pre-commit install
```

The build path is covered by an integration test that runs the real transform
over a synthetic GLORYS-shaped file, so regridding, depth selection, channel
order and the land mask are all verified without touching the network.

## Documentation

- [`docs/RESEARCH_LOG.md`](docs/RESEARCH_LOG.md) - findings, decisions and their
  rationale, measured numbers, and every bug worth remembering. Start here if
  you are writing up the project.
- [`docs/TEAM_TASKS.md`](docs/TEAM_TASKS.md) - parallel workstreams and file
  ownership.
- [`CLAUDE.md`](CLAUDE.md) - environment, correctness rules, traps.
- `reports/` - generated figures and tables, all reproducible with
  `python -m okeanos.report`.

## Ground rules

These are the ways this class of project quietly goes wrong. They are not
negotiable.

1. **Split by time, never randomly.** Adjacent days are near-identical; a random
   split leaks and inflates every score. Train 2010–19 · val 2020–21 · test 2022.
2. **Mask the loss over land.** Otherwise the model spends capacity on land and
   the metrics are meaningless.
3. **Report skill per depth level.** A single aggregate number hides the shape of
   the result — trivial near the surface, valuable in the thermocline, weak below
   ~500 m.
4. **Beat the baselines before believing anything.** Climatology → ridge →
   gradient boosting → the network, in that order.
5. **Overfit one batch to ~zero loss first.** It proves the training loop is
   correct before any long run.

## Layout

```
src/okeanos/
  grid.py                 the fixed grid, depths, channels, splits
  evaluate.py             RMSE / bias / correlation, per depth + the headline figure
  log.py                  logging to console and rotating file
  data/
    ingest.py             download -> build -> free raw, resumable
    download_glorys.py    server-side subset, retried and verified
    build_dataset.py      NetCDF -> cached arrays + land mask
  baselines/
    climatology.py        day-of-year climatology (the floor to beat)
  models/                 U-Net encoder-decoder
  api/                    FastAPI service over the frozen checkpoint
configs/                  run configuration
frontend/                 3D viewer (React + three.js), still on mock data
tests/                    unit + integration tests
data/                     raw / interim / processed  (gitignored)
results/                  metrics and figures        (gitignored)
logs/                     ingest logs                (gitignored)
```

## Data sources

Recommended by the problem statement as revised on 1 September 2026. The PS's
own word is "recommended" and its regridding clause permits substitution, so an
alternative is a choice needing a reason — recorded in
[`docs/PS_COMPLIANCE.md`](docs/PS_COMPLIANCE.md) — rather than a violation.

| Role | Product | Source |
|---|---|---|
| Target | GLORYS12V1 — `GLOBAL_MULTIYEAR_PHY_001_030` | Copernicus Marine |
| SST | OSTIA, 0.05° daily | Copernicus Marine |
| Salinity | SMOS/SMAP multi-obs, daily | Copernicus Marine |
| SLA | DUACS C3S two-satellite, 0.25° daily | Copernicus Marine |
| Currents | OSCAR L4 OC FINAL v2.0, 0.25° daily | PODAAC |
| Winds | CCMP v3.1, 0.25° 6-hourly | PODAAC |
| Validation | INCOIS gridded ARGO (`incois_argo_mnt_VAM`, ERDDAP); Roemmich-Gilson cross-check | open |

ERA5 was the planned wind source and is no longer in scope: it is a reanalysis,
and the revision named scatterometer products instead. **The ECMWF CDS account
is not needed.** Of the winds options the PS lists, we use CCMP rather than
ASCAT-C — see `docs/TEAM_TASKS.md` for why.
