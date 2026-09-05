# Baseline comparison

Subsurface temperature reconstruction for the North Indian Ocean
(5-30 N, 45-105 E, 0.25 deg, daily), scored out-of-sample.

**Stage B** - seven channels from five satellite products, with GLORYS as the training target only. This is the configuration the problem statement asks for.

## How to read these numbers

**Compare models on the below-surface figure, not the all-levels mean.**
The 0 m target and the SST input are the same GLORYS field at 0.494 m -
bit-identical - so every model scores near-zero error there for free and
the all-levels mean is inflated by a level nobody predicted.

The thermocline (50-200 m) column is where reconstruction carries
operational value: upper-ocean heat content for cyclone intensification,
and the thermal structure that drives fish aggregation.

**Every number on this page is scored against GLORYS**, which is the
training target - so a held-out year is held-out data, not an
independent observation. `argo_validation.md` is the comparison against
actual floats. Neither table substitutes for the other, and their
numbers are not on the same footing: read that one before quoting this
one as evidence the reconstruction is right.

## Headline

| Model | Below-surface RMSE | Below-surface r | Thermocline RMSE | Thermocline r |
|---|---:|---:|---:|---:|
| Climatology | 0.951 | 0.860 | 1.463 | 0.766 |
| Ridge | 0.871 | 0.867 | 1.245 | 0.808 |
| Gradient boosting | 0.689 | 0.920 | 1.009 | 0.879 |
| U-Net | 0.688 | 0.924 | 0.976 | 0.891 |

## Improvement over climatology

| Model | Below-surface | Thermocline |
|---|---:|---:|
| Ridge | +8.4% | +14.9% |
| Gradient boosting | +27.6% | +31.0% |
| U-Net | +27.6% | +33.2% |

## RMSE by depth (degC)

Thermocline levels in bold.

| Depth (m) | Climatology RMSE | Ridge RMSE | Gradient boosting RMSE | U-Net RMSE |
|---:|---:|---:|---:|---:|
| 0 | 0.659 | 0.447 | 0.411 | 0.490 |
| 5 | 0.653 | 0.467 | 0.420 | 0.484 |
| 10 | 0.651 | 0.490 | 0.431 | 0.486 |
| 20 | 0.696 | 0.621 | 0.500 | 0.530 |
| 30 | 0.811 | 0.859 | 0.608 | 0.625 |
| **50** | 1.071 | 1.117 | 0.806 | 0.776 |
| **75** | 1.589 | 1.352 | 1.080 | 1.036 |
| **100** | 1.787 | 1.435 | 1.159 | 1.145 |
| **125** | 1.746 | 1.345 | 1.148 | 1.126 |
| **150** | 1.464 | 1.199 | 1.022 | 0.975 |
| **200** | 1.118 | 1.023 | 0.840 | 0.801 |
| 300 | 0.527 | 0.723 | 0.490 | 0.496 |
| 500 | 0.382 | 0.550 | 0.355 | 0.365 |
| 700 | 0.393 | 0.543 | 0.373 | 0.377 |
| 1000 | 0.427 | 0.470 | 0.414 | 0.413 |

## Method

- **Climatology** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 3,652 training days; features: day_of_year, location.
- **Ridge** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 4,192,367 sampled rows; features: sst, sss, sla, ucur, vcur, uwnd, vwnd, lat, lon, sin_doy, cos_doy.
- **Gradient boosting** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 4,192,367 sampled rows; features: sst, sss, sla, ucur, vcur, uwnd, vwnd, lat, lon, sin_doy, cos_doy.
  - top features: sst 0.305, sla 0.209, lon 0.195, sss 0.122, lat 0.094
- **U-Net** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 0 training days; features: .

Full per-depth values: `baseline_comparison.csv`.
