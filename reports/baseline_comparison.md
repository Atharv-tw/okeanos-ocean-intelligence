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
| Climatology | 1.019 | 0.851 | 1.550 | 0.753 |
| Ridge | 0.834 | 0.872 | 1.258 | 0.808 |
| Gradient boosting | 0.626 | 0.931 | 0.964 | 0.893 |

## Improvement over climatology

| Model | Below-surface | Thermocline |
|---|---:|---:|
| Ridge | +18.1% | +18.8% |
| Gradient boosting | +38.5% | +37.8% |

## RMSE by depth (degC)

Thermocline levels in bold.

| Depth (m) | Climatology RMSE | Ridge RMSE | Gradient boosting RMSE |
|---:|---:|---:|---:|
| 0 | 0.730 | 0.000 | 0.088 |
| 5 | 0.724 | 0.153 | 0.157 |
| 10 | 0.722 | 0.246 | 0.215 |
| 20 | 0.773 | 0.495 | 0.366 |
| 30 | 0.896 | 0.824 | 0.542 |
| **50** | 1.163 | 1.152 | 0.769 |
| **75** | 1.668 | 1.376 | 1.016 |
| **100** | 1.866 | 1.444 | 1.078 |
| **125** | 1.846 | 1.339 | 1.098 |
| **150** | 1.564 | 1.196 | 1.000 |
| **200** | 1.195 | 1.044 | 0.823 |
| 300 | 0.564 | 0.779 | 0.503 |
| 500 | 0.417 | 0.583 | 0.381 |
| 700 | 0.420 | 0.566 | 0.391 |
| 1000 | 0.449 | 0.483 | 0.430 |

## Method

- **Climatology** - trained on [2010, 2011, 2012, 2013, 2014], evaluated on [2020, 2021] (val); 1,826 training days; features: day_of_year, location.
- **Ridge** - trained on [2010, 2011, 2012, 2013, 2014], evaluated on [2020, 2021] (val); 1,460,800 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
- **Gradient boosting** - trained on [2010, 2011, 2012, 2013, 2014], evaluated on [2020, 2021] (val); 1,095,600 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
  - top features: sst 0.327, sla 0.215, lon 0.196, sss 0.101, lat 0.096

Full per-depth values: `baseline_comparison.csv`.
