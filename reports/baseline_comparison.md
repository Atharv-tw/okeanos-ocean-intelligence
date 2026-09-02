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
| Climatology | 0.951 | 0.860 | 1.463 | 0.766 |
| Ridge | 0.819 | 0.874 | 1.240 | 0.811 |
| Gradient boosting | 0.592 | 0.937 | 0.916 | 0.903 |

## Improvement over climatology

| Model | Below-surface | Thermocline |
|---|---:|---:|
| Ridge | +13.9% | +15.2% |
| Gradient boosting | +37.8% | +37.4% |

## RMSE by depth (degC)

Thermocline levels in bold.

| Depth (m) | Climatology RMSE | Ridge RMSE | Gradient boosting RMSE |
|---:|---:|---:|---:|
| 0 | 0.659 | 0.000 | 0.075 |
| 5 | 0.653 | 0.144 | 0.141 |
| 10 | 0.651 | 0.235 | 0.196 |
| 20 | 0.696 | 0.483 | 0.336 |
| 30 | 0.811 | 0.809 | 0.497 |
| **50** | 1.071 | 1.136 | 0.728 |
| **75** | 1.589 | 1.357 | 0.969 |
| **100** | 1.787 | 1.428 | 1.038 |
| **125** | 1.746 | 1.318 | 1.048 |
| **150** | 1.464 | 1.174 | 0.941 |
| **200** | 1.118 | 1.024 | 0.772 |
| 300 | 0.527 | 0.760 | 0.478 |
| 500 | 0.382 | 0.567 | 0.354 |
| 700 | 0.393 | 0.555 | 0.372 |
| 1000 | 0.427 | 0.473 | 0.413 |

## Method

- **Climatology** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 3,652 training days; features: day_of_year, location.
- **Ridge** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 4,382,400 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
- **Gradient boosting** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 4,382,400 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
  - top features: sst 0.329, sla 0.211, lon 0.200, sss 0.103, lat 0.096

Full per-depth values: `baseline_comparison.csv`.
