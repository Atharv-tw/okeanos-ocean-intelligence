# ARGO comparison, with provenance

**Reference: Roemmich-Gilson gridded ARGO (sio-argo.ucsd.edu), 1 deg monthly optimal interpolation, plus the monthly updates from scripts/argo_extend.py.**

Every row is one checkpoint. A margin between two rows is meaningless
unless they agree on architecture, inputs, training years, checkpoint
selection and scoring, so those columns are here rather than assumed.

**`smoothed`** is GLORYS smoothed until its grid-scale gradient matches
*that row's own* network output, then re-scored. Sigma is solved from
the gradient alone - ARGO is never consulted in choosing it.

## Protocol agreement — verified

All rows share:

- stage **B**, **7** input channels, `data/processed_b`
- training years **2010-2019** (10 years), scored on **2020-2021**
- **20** epochs, best-checkpoint selection on validation loss
- normalisation fingerprint `7ed4e965` (identical statistics)
- **24** matched ARGO months, same aggregation and depth masks

The only differences between rows are architecture and seed.

## Results

| checkpoint | arch | seed | best ep | grad ratio | U-Net | GLORYS | smoothed |
|---|---|---:|---:|---:|---:|---:|---:|
| `seed42` | latent 32 | 42 | 5 | 0.449 | **0.766** | 0.843 | 0.798 |
| `seed43` | latent 32 | 43 | 4 | 0.453 | **0.781** | 0.843 | 0.799 |
| `seed44` | latent 32 | 44 | 9 | 0.467 | **0.783** | 0.843 | 0.802 |

Below-surface RMSE against ARGO. Thermocline:

| checkpoint | U-Net | GLORYS | smoothed |
|---|---:|---:|---:|
| `seed42` | **1.155** | 1.306 | 1.244 |
| `seed43` | **1.211** | 1.306 | 1.245 |
| `seed44` | **1.205** | 1.306 | 1.250 |

## By architecture

| arch | n | U-Net below-surf | vs smoothed GLORYS | U-Net thermocline | vs smoothed |
|---|---:|---|---|---|---|
| latent 32 | 3 | 0.7764 +- 0.0095 | 0.800 (+4.2 sem) | 1.1902 +- 0.0309 | 1.246 (+3.2 sem) |

A positive `sem` figure means the network beat the roughness-matched
control by that many standard errors of its own seed spread. Around 2
is where a three-seed result stops being a coincidence and starts being
weak evidence; it is not a significance test.

## Provenance

- Regenerate: `python -m okeanos.argo_final --source rg`
- Control: `okeanos.smooth_control`; structure: `okeanos.variance`
