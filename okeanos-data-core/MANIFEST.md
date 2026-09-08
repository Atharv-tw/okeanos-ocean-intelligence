# Okeanos — the data that is not in git

Everything under `/data/`, every `*.npy` / `*.npz` / `*.nc`, and `checkpoints*/`
are gitignored, so a fresh clone cannot serve a single real number. These two
archives are that missing set.

Extract **at the repository root**, so the paths land where the code looks:

    cd /path/to/SIH
    tar -xzf okeanos-data-core.tar.gz
    tar -xzf okeanos-data-glorys.tar.gz     # optional, see below

## okeanos-data-core.tar.gz — required

| Path | What it is |
|---|---|
| `data/processed_b/X_<year>.npy` ×13 | Stage B surface inputs, 7 satellite channels, 2010–2022. `(n_days, 7, 101, 241)` float32 |
| `data/processed_b/t_<year>.npy` ×13 | the dates for each year, `datetime64[D]` |
| `data/processed_b/mask.npy` | `(101, 241)` bool, True = ocean |
| `data/processed_b/valid.npy` | `(15, 101, 241)` bool — ocean **and** above the sea floor. Without it the service falls back to the surface mask and returns temperatures for the ~2,900 cells at 1000 m where there is no water |
| `data/processed_b/argo_cube.npz` | gridded ARGO (Roemmich-Gilson), 228 months 2004-01…2022-12, 1° grid, on the 15 standard depths |
| `data/processed_b/BUILD.json` | which product supplied which channel |
| `checkpoints_frozen/seed{42,43,44}/` | the frozen ensemble. seed42 is the one served; 43 and 44 exist so reported margins can carry a spread |
| `data/cache/` | precomputed float16 volumes. Pure speedup — it is keyed by a fingerprint of the checkpoint and data directory, and is ignored if either differs |

## okeanos-data-glorys.tar.gz — optional

| Path | What it is |
|---|---|
| `data/processed_b/Y_<year>.npy` ×13 | the GLORYS12V1 training target, `(n_days, 15, 101, 241)` float32 |

Inference never touches these. They are needed only for `/reference/{date}/{depth}`
and `/reference-profile/{date}` — the GLORYS comparison shown beside the
reconstruction. Skip this archive and everything else still works; the GLORYS
series simply does not appear.

## Not included, and why

- **`data/raw/`** (~15 GB) — the raw NetCDF downloads. Only needed to *rebuild*
  the processed archive. `data/raw/argo/` specifically is only needed to rebuild
  `argo_cube.npz`, which is already in the core archive.
- **`data/processed/`** (8.7 GB) — the Stage A archive: five GLORYS-derived input
  channels feeding a GLORYS target. That is circular, and `CLAUDE.md` says it may
  never be presented as a result. Deliberately excluded.
- **`.venv/`, `node_modules/`** — rebuild them: `pip install -r requirements.txt`
  and `yarn install --frozen-lockfile` in `frontend/`.
- **`frontend/public/maplibre-gl-*.mjs`** — staged automatically from
  `node_modules` by `craco.config.js` on every start and build.

## Running it

    powershell -ExecutionPolicy Bypass -File scripts/run_stack.ps1

or by hand:

    .venv/Scripts/python.exe -m uvicorn okeanos.api.main:app --port 8000
    cd frontend && yarn start

Paths are overridable: `OKEANOS_DATA_DIR` (default `data/processed_b`) and
`OKEANOS_CHECKPOINT` (default `checkpoints_frozen/seed42/best.pt`).

## Two caveats

`argo_cube.npz` is read by `src/okeanos/api/argo.py`, which lives on the
**`frontend-atharv`** branch. On `backend` the file is simply unused.

Nothing in the repository regenerates `valid.npy` — it is read in two places and
written in none. Keep the copy in this archive; there is no command to recreate it.
