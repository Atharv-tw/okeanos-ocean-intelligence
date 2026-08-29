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
| Climatology | 0.969 | 0.857 | 1.480 | 0.763 |
| Ridge | 0.831 | 0.872 | 1.255 | 0.807 |
| Gradient boosting | 0.613 | 0.933 | 0.942 | 0.897 |

## Improvement over climatology

| Model | Below-surface | Thermocline |
|---|---:|---:|
| Ridge | +14.2% | +15.2% |
| Gradient boosting | +36.7% | +36.3% |

## RMSE by depth (degC)

Thermocline levels in bold.

| Depth (m) | Climatology RMSE | Ridge RMSE | Gradient boosting RMSE |
|---:|---:|---:|---:|
| 0 | 0.676 | 0.000 | 0.083 |
| 5 | 0.671 | 0.153 | 0.154 |
| 10 | 0.669 | 0.246 | 0.213 |
| 20 | 0.717 | 0.495 | 0.364 |
| 30 | 0.837 | 0.822 | 0.534 |
| **50** | 1.097 | 1.148 | 0.757 |
| **75** | 1.603 | 1.372 | 0.999 |
| **100** | 1.801 | 1.444 | 1.066 |
| **125** | 1.763 | 1.338 | 1.078 |
| **150** | 1.482 | 1.190 | 0.965 |
| **200** | 1.135 | 1.035 | 0.790 |
| 300 | 0.542 | 0.772 | 0.493 |
| 500 | 0.399 | 0.576 | 0.369 |
| 700 | 0.406 | 0.561 | 0.382 |
| 1000 | 0.439 | 0.481 | 0.423 |

## Method

- **Climatology** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017], evaluated on [2020, 2021] (val); 2,922 training days; features: day_of_year, location.
- **Ridge** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017], evaluated on [2020, 2021] (val); 2,337,600 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
- **Gradient boosting** - trained on [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017], evaluated on [2020, 2021] (val); 1,753,200 sampled rows; features: sst, sss, sla, ucur, vcur, lat, lon, sin_doy, cos_doy.
  - top features: sst 0.324, sla 0.212, lon 0.198, sss 0.106, lat 0.095

Full per-depth values: `baseline_comparison.csv`.
