# Okeanos

Reconstructing the three-dimensional temperature field of the North Indian Ocean
from surface satellite observations alone.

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
| **Validated against** | Roemmich-Gilson gridded ARGO (independent) |

Every one of these numbers lives in [`src/okeanos/grid.py`](src/okeanos/grid.py).
Nothing else redefines the grid.

## Two-stage input strategy

GLORYS12V1 contains both the surface fields *and* the depth profile, so a single
download yields inputs and targets together.

- **Stage A — bootstrap.** Build and debug the whole pipeline in days.
  Scientifically circular (model input → model target), so it is scaffolding
  only. **Never submit Stage A as a result.**
- **Stage B — real satellite inputs.** Swap in NOAA OISST, CMEMS DUACS, SMAP and
  ERA5; keep GLORYS purely as the training target. This is the valid
  configuration and the one that gets presented.

## Setup

```bash
pip install -r requirements.txt
pip install -e .
copernicusmarine login    # free account at marine.copernicus.eu
```

## Running it

```bash
python -m okeanos.grid                                       # sanity-check the grid
python -m okeanos.data.download_glorys --years 2010 2012     # fetch (subset server-side)
python -m okeanos.data.download_glorys --check --years 2010 2022
python -m okeanos.data.build_dataset --years 2010 2012       # NetCDF -> cached arrays
python -m okeanos.baselines.climatology                      # first measurable result
```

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
  data/
    download_glorys.py    server-side subset of GLORYS12V1
    build_dataset.py      NetCDF -> cached arrays + land mask
  baselines/
    climatology.py        day-of-year climatology (the floor to beat)
  models/                 U-Net encoder-decoder
configs/                  run configuration
data/                     raw / interim / processed  (gitignored)
results/                  metrics and figures        (gitignored)
```

## Data sources

| Role | Product |
|---|---|
| Target | GLORYS12V1 — `GLOBAL_MULTIYEAR_PHY_001_030` |
| SST | NOAA OISST v2.1 (0.25° daily, native) |
| SLA + currents | CMEMS DUACS `SEALEVEL_GLO_PHY_L4_MY_008_047` |
| Winds | ERA5 single-levels, 10 m U/V |
| Salinity | SMAP / SMOS L3 |
| Validation | Roemmich-Gilson gridded ARGO |
