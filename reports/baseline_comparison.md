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
| Climatology | 1.146 | 0.804 | 1.769 | 0.667 |
| Ridge | 0.867 | 0.865 | 1.318 | 0.797 |
| Gradient boosting | 0.677 | 0.922 | 1.058 | 0.876 |

## Improvement over climatology

| Model | Below-surface | Thermocline |
|---|---:|---:|
| Ridge | +24.3% | +25.5% |
| Gradient boosting | +40.9% | +40.2% |

## RMSE by depth (degC)

Thermocline levels in bold.

| Depth (m) | Climatology RMSE | Ridge RMSE | Gradient boosting RMSE |
|---:|---:|---:|---:|
| 0 | 0.786 | 0.000 | 0.087 |
| 5 | 0.779 | 0.156 | 0.165 |
| 10 | 0.774 | 0.256 | 0.229 |
| 20 | 0.838 | 0.520 | 0.401 |
| 30 | 0.986 | 0.858 | 0.601 |
| **50** | 1.286 | 1.206 | 0.864 |
| **75** | 1.887 | 1.498 | 1.150 |
| **100** | 2.122 | 1.541 | 1.200 |
| **125** | 2.150 | 1.372 | 1.187 |
| **150** | 1.810 | 1.224 | 1.075 |
| **200** | 1.362 | 1.069 | 0.869 |
| 300 | 0.618 | 0.776 | 0.495 |
| 500 | 0.471 | 0.583 | 0.394 |
| 700 | 0.470 | 0.586 | 0.407 |
| 1000 | 0.487 | 0.496 | 0.445 |

## Method

- **Climatology** - trained on [2010, 2011], evaluated on [2020] (val); 730 training days; features: day_of_year, location.
- **Ridge** - trained on [2010, 2011], evaluated on [2020] (val); 584,000 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
- **Gradient boosting** - trained on [2010, 2011], evaluated on [2020] (val); 438,000 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
  - top features: sst 0.327, sla 0.221, lon 0.182, sss 0.100, lat 0.099

Full per-depth values: `baseline_comparison.csv`.
