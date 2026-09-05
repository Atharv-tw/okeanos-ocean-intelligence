# ARGO comparison, with provenance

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
| `checkpoints_seed42` | full 768 | 42 | 5 | 0.457 | **0.761** | 0.843 | 0.800 |
| `checkpoints_seed43` | full 768 | 43 | 6 | 0.454 | **0.791** | 0.843 | 0.800 |
| `checkpoints_seed44` | full 768 | 44 | 6 | 0.458 | **0.793** | 0.843 | 0.800 |
| `checkpoints_lat32_s42` | latent 32 | 42 | 5 | 0.449 | **0.766** | 0.843 | 0.798 |
| `checkpoints_lat32_s43` | latent 32 | 43 | 4 | 0.453 | **0.781** | 0.843 | 0.799 |
| `checkpoints_lat32_s44` | latent 32 | 44 | 9 | 0.467 | **0.783** | 0.843 | 0.802 |

Below-surface RMSE against ARGO. Thermocline:

| checkpoint | U-Net | GLORYS | smoothed |
|---|---:|---:|---:|
| `checkpoints_seed42` | **1.174** | 1.306 | 1.248 |
| `checkpoints_seed43` | **1.215** | 1.306 | 1.248 |
| `checkpoints_seed44` | **1.217** | 1.306 | 1.248 |
| `checkpoints_lat32_s42` | **1.155** | 1.306 | 1.244 |
| `checkpoints_lat32_s43` | **1.211** | 1.306 | 1.245 |
| `checkpoints_lat32_s44` | **1.205** | 1.306 | 1.250 |

## By architecture

| arch | n | U-Net below-surf | vs smoothed GLORYS | U-Net thermocline | vs smoothed |
|---|---:|---|---|---|---|
| full 768 | 3 | 0.7816 +- 0.0182 | 0.800 (+1.7 sem) | 1.2017 +- 0.0243 | 1.248 (+3.3 sem) |
| latent 32 | 3 | 0.7764 +- 0.0095 | 0.800 (+4.2 sem) | 1.1902 +- 0.0309 | 1.246 (+3.2 sem) |

A positive `sem` figure means the network beat the roughness-matched
control by that many standard errors of its own seed spread. Around 2
is where a three-seed result stops being a coincidence and starts being
weak evidence; it is not a significance test.

## Provenance

- Regenerate: `python -m okeanos.argo_final`
- Control: `okeanos.smooth_control`; structure: `okeanos.variance`
