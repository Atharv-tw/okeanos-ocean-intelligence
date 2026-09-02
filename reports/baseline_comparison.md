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
| Climatology | 0.962 | 0.858 | 1.473 | 0.763 |
| Ridge | 0.829 | 0.872 | 1.252 | 0.808 |
| Gradient boosting | 0.606 | 0.935 | 0.933 | 0.900 |
| U-Net | 0.599 | 0.939 | 0.896 | 0.911 |

## Improvement over climatology

| Model | Below-surface | Thermocline |
|---|---:|---:|
| Ridge | +13.7% | +15.0% |
| Gradient boosting | +37.0% | +36.7% |
| U-Net | +37.7% | +39.2% |

## RMSE by depth (degC)

Thermocline levels in bold.

| Depth (m) | Climatology RMSE | Ridge RMSE | Gradient boosting RMSE | U-Net RMSE |
|---:|---:|---:|---:|---:|
| 0 | 0.668 | 0.000 | 0.077 | 0.209 |
| 5 | 0.663 | 0.153 | 0.150 | 0.229 |
| 10 | 0.662 | 0.246 | 0.210 | 0.254 |
| 20 | 0.709 | 0.495 | 0.357 | 0.362 |
| 30 | 0.825 | 0.823 | 0.521 | 0.501 |
| **50** | 1.083 | 1.149 | 0.746 | 0.694 |
| **75** | 1.600 | 1.370 | 0.989 | 0.934 |
| **100** | 1.798 | 1.440 | 1.054 | 1.005 |
| **125** | 1.757 | 1.334 | 1.065 | 1.055 |
| **150** | 1.475 | 1.186 | 0.956 | 0.935 |
| **200** | 1.128 | 1.034 | 0.787 | 0.756 |
| 300 | 0.538 | 0.772 | 0.490 | 0.493 |
| 500 | 0.390 | 0.572 | 0.362 | 0.365 |
| 700 | 0.400 | 0.560 | 0.379 | 0.386 |
| 1000 | 0.434 | 0.480 | 0.420 | 0.425 |

## Method

- **Climatology** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 3,652 training days; features: day_of_year, location.
- **Ridge** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 2,921,600 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
- **Gradient boosting** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 2,191,200 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
  - top features: sst 0.325, sla 0.211, lon 0.203, sss 0.105, lat 0.094
- **U-Net** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019], evaluated on [2020, 2021] (val); 0 training days; features: .

Full per-depth values: `baseline_comparison.csv`.
