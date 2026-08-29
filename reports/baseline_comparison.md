# Baseline comparison

Subsurface temperature reconstruction for the North Indian Ocean
(5-30 N, 45-105 E, 0.25 deg, daily), scored out-of-sample.

## How to read these numbers

**Compare models on the below-surface figure, not the all-levels mean.**
The 0 m target and the SST input are the same GLORYS field at 0.494 m -
bit-identical - so every model scores near-zero error there for free and
the all-levels mean is inflated by a level nobody predicted.

The thermocline (50-200 m) column is where reconstruction carries
operational value: upper-ocean heat content for cyclone intensification,
and the thermal structure that drives fish aggregation.

## Headline

| Model | Below-surface RMSE | Below-surface r | Thermocline RMSE | Thermocline r |
|---|---:|---:|---:|---:|
| Climatology | 1.042 | 0.841 | 1.590 | 0.736 |
| Ridge | 0.838 | 0.871 | 1.265 | 0.806 |
| Gradient boosting | 0.637 | 0.929 | 0.984 | 0.890 |

## Improvement over climatology

| Model | Below-surface | Thermocline |
|---|---:|---:|
| Ridge | +19.6% | +20.4% |
| Gradient boosting | +38.9% | +38.1% |

## RMSE by depth (degC)

Thermocline levels in bold.

| Depth (m) | Climatology RMSE | Ridge RMSE | Gradient boosting RMSE |
|---:|---:|---:|---:|
| 0 | 0.742 | 0.000 | 0.087 |
| 5 | 0.736 | 0.153 | 0.159 |
| 10 | 0.734 | 0.246 | 0.217 |
| 20 | 0.786 | 0.495 | 0.368 |
| 30 | 0.910 | 0.824 | 0.547 |
| **50** | 1.182 | 1.153 | 0.784 |
| **75** | 1.700 | 1.385 | 1.031 |
| **100** | 1.905 | 1.451 | 1.095 |
| **125** | 1.905 | 1.347 | 1.126 |
| **150** | 1.616 | 1.205 | 1.027 |
| **200** | 1.233 | 1.051 | 0.838 |
| 300 | 0.577 | 0.783 | 0.506 |
| 500 | 0.425 | 0.583 | 0.386 |
| 700 | 0.427 | 0.568 | 0.394 |
| 1000 | 0.457 | 0.484 | 0.434 |

## Method

- **Climatology** - trained on [2010, 2011, 2012, 2013], evaluated on [2020, 2021] (val); 1,461 training days; features: day_of_year, location.
- **Ridge** - trained on [2010, 2011, 2012, 2013], evaluated on [2020, 2021] (val); 1,168,800 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
- **Gradient boosting** - trained on [2010, 2011, 2012, 2013], evaluated on [2020, 2021] (val); 876,600 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
  - top features: sst 0.324, sla 0.219, lon 0.197, sss 0.098, lat 0.097

Full per-depth values: `baseline_comparison.csv`.
