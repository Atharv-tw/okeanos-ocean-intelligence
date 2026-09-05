# Processed archive characterisation

Domain 5-30 N, 45-105 E at 0.25 deg. Grid 101 x 241 = 24,341 cells, of which 12,068 (49.6%) are ocean at the surface.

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
| 10 | 28.41 | 1.75 | 97.7 |
| 20 | 28.32 | 1.73 | 95.3 |
| 30 | 28.03 | 1.79 | 92.8 |
| 50 | 27.19 | 2.03 | 89.5 |
| 75 | 24.87 | 2.43 | 84.5 |
| 100 | 23.35 | 2.48 | 83.1 |
| 125 | 19.30 | 2.18 | 81.8 |
| 150 | 17.33 | 1.92 | 81.3 |
| 200 | 15.70 | 1.69 | 80.9 |
| 300 | 12.61 | 1.44 | 79.9 |
| 500 | 10.80 | 1.17 | 78.7 |
| 700 | 10.10 | 1.20 | 78.3 |
| 1000 | 7.26 | 0.98 | 75.8 |

The standard-deviation column is the one that matters for
modelling: it peaks in the thermocline, which is both where the signal
lives and where every baseline is weakest.
