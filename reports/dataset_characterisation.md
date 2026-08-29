# Processed archive characterisation

Domain 5-30 N, 45-105 E at 0.25 deg. Grid 101 x 241 = 24,341 cells, of which 12,038 (49.5%) are ocean at the surface.

Years processed so far:

- **train**: 2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019
- **val**: 2020, 2021
- **test**: 2022

## Why the deep levels are harder than they look

Validity is depth-dependent. The surface mask is not sufficient: the
sea floor is shallower than 1000 m across much of the domain, so a
large share of surface-ocean cells have no target at depth. Any loss
or metric must test validity per level, not once in two dimensions.

## Profile

| Depth (m) | Mean (degC) | s.d. (degC) | Valid ocean (%) |
|---:|---:|---:|---:|
| 0 | 28.48 | 1.80 | 100.0 |
| 5 | 28.42 | 1.79 | 100.0 |
| 10 | 28.41 | 1.75 | 97.8 |
| 20 | 28.32 | 1.75 | 95.5 |
| 30 | 28.02 | 1.80 | 93.1 |
| 50 | 27.19 | 2.05 | 89.7 |
| 75 | 24.87 | 2.44 | 84.6 |
| 100 | 23.36 | 2.49 | 83.3 |
| 125 | 19.30 | 2.19 | 82.0 |
| 150 | 17.33 | 1.92 | 81.5 |
| 200 | 15.70 | 1.69 | 81.1 |
| 300 | 12.61 | 1.44 | 80.1 |
| 500 | 10.80 | 1.18 | 78.8 |
| 700 | 10.10 | 1.20 | 78.3 |
| 1000 | 7.26 | 0.98 | 75.9 |

The standard-deviation column is the one that matters for
modelling: it peaks in the thermocline, which is both where the signal
lives and where every baseline is weakest.
