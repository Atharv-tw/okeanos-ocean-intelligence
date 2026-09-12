# Validation against independent ARGO observations

The problem statement asks for this twice, and it is the one number
here that is not circular: held-out years of GLORYS are held-out years
of the *training target*, not observations.

**Reference: INCOIS gridded ARGO (incois_argo_mnt_VAM, erddap.incois.gov.in), 1 deg monthly variational analysis.**

**Do not read these against `baseline_comparison.md`.** Those are daily,
0.25 degree, scored against GLORYS; these are monthly, 1 degree, scored
against floats. Aggregating our output up to the float grid is the
honest direction - it never invents resolution the observations do not
have - but it also smooths, so the absolute numbers are not comparable.

**24 matched months**, 2020-01 to 2021-12, on the `val` split. Month against matching
month - not climatology against climatology, which compared our
2020-21 years against a 2004-2018 mean and produced the retracted
result where climatology beat the reanalysis.

**Scored only where the floats determine the value.** A variational
analysis returns a number in every cell, observed or not, and INCOIS
fills cells no float reaches - the Persian Gulf, the Andaman Sea, the
shelves. The product's own relative analysis error (`TERR`: 0 where
observations fix the value, 1 where only the first guess does) marks
them, and values above **0.5** are excluded - the
relaxed of DIVA's two default thresholds, the one SeaDataNet and EMODnet
publish climatologies masked at for the same reason. It was fixed
from that convention before any model was scored, and the section
below shows what changes without it.

## Headline

| Model | Below-surface RMSE | Below-surface r | Thermocline RMSE | Thermocline r |
|---|---:|---:|---:|---:|
| GLORYS (target) | 0.906 | 0.859 | 1.364 | 0.777 |
| Climatology (floor) | 0.821 | 0.842 | 1.203 | 0.741 |
| U-Net (Stage B), 3 seeds | 0.854 ± 0.016 | 0.870 ± 0.003 | 1.262 ± 0.038 | 0.788 ± 0.007 |

## The floor

**Climatology is the closest row.** A day-of-year mean of the training
target - no surface information at all - scores 0.821
below the surface where the network scores 0.854, and
1.203 against 1.262 in the thermocline.

A monthly analysis of sparse floats on a 1 degree grid carries little of
the day-to-day and mesoscale variability that the network and GLORYS
both represent, and leans on its first guess where floats are sparse.
A reference like that rewards smoothness, and a ten-year day-of-year
mean is the smoothest field in this table - the same effect
`argo_final_table.md` measures between the network and GLORYS. So this
comparison cannot show that the network adds skill beyond climatology.
The daily 0.25 degree comparison is where that is measured
(`baseline_comparison.md`, `held_out_2022.md`), with its own caveat
that it is scored against the training target.

**Until 11 September 2026 this row was broken.** The floor was fitted on
every fourth day of each training year, which on 365-day years is the
same 92 days-of-year every year; the other 274 fell through to a flat
annual mean, so most of each month's climatology had no seasonal cycle.
It scored 0.965 against Roemmich-Gilson, where the correctly fitted floor scores 0.730, and the network's 19%
margin over climatology against floats, quoted until then, was that
bug. The row now reproduces the ladder's floor exactly: 0.951 against
GLORYS on validation.

## The network against its own target

The network is 0.854 where GLORYS is 0.906. This was once
described as impossible - a *ceiling* - on the reasoning that a
model trained on GLORYS cannot be closer to the floats than GLORYS
is. That reasoning is wrong. A model learns the part of GLORYS
predictable from surface fields and discards the rest, and the
discarded part is disproportionately GLORYS's own disagreement with
the floats. Being smoother pushes the same way against a 1 degree
monthly reference: `argo_final_table.md` holds the roughness-matched
control, which re-scores GLORYS smoothed to the network's own
grid-scale gradient. Read it before quoting this margin.

## Does it depend on where INCOIS is trusted?

The same predictions against the same product under three masks.
Absolute values move because the cells move; what matters is
whether the rows change order.

| Mask | GLORYS (target) below-surf | Climatology (floor) below-surf | U-Net (Stage B) below-surf | GLORYS (target) thermo | Climatology (floor) thermo | U-Net (Stage B) thermo |
|---|---:|---:|---:|---:|---:|---:|
| relative error <= 0.5 (headline) | 0.906 | 0.821 | 0.854 ± 0.016 | 1.364 | 1.203 | 1.262 ± 0.038 |
| relative error <= 0.3 | 0.752 | 0.752 | 0.738 ± 0.016 | 1.159 | 1.117 | 1.110 ± 0.043 |
| unmasked | 1.287 | 1.158 | 1.196 ± 0.020 | 1.546 | 1.358 | 1.410 ± 0.041 |

**The ordering changes with the mask**, so the headline depends on where INCOIS is trusted:
- relative error <= 0.5 (headline): below-surface Climatology (floor) < U-Net (Stage B) < GLORYS (target); thermocline Climatology (floor) < U-Net (Stage B) < GLORYS (target)
- relative error <= 0.3: below-surface U-Net (Stage B) < Climatology (floor) < GLORYS (target); thermocline U-Net (Stage B) < Climatology (floor) < GLORYS (target)
- unmasked: below-surface Climatology (floor) < U-Net (Stage B) < GLORYS (target); thermocline Climatology (floor) < U-Net (Stage B) < GLORYS (target)

Against the floor, scaled by the network's seed spread:

- relative error <= 0.5 (headline): the network trails climatology by 0.033 below the surface, 2.1 seed standard deviations
- relative error <= 0.3: the network leads climatology by 0.014 below the surface, 0.9 seed standard deviations
- unmasked: the network trails climatology by 0.038 below the surface, 1.9 seed standard deviations

Around two is where a three-seed difference starts to be weak
evidence. This is a scale, not a significance test.

## Cross-check against Roemmich-Gilson

A second objective analysis of largely the same floats - optimal
interpolation where INCOIS is variational, and on its own coverage,
so the cells differ. Compare orderings, not absolute values. It
matters here because most of the network's apparent advantage over
GLORYS against floats was traced to smoothness, and smoothness is
exactly what two mapping methods disagree on.

| Model | INCOIS below-surf | RG below-surf | INCOIS thermo | RG thermo |
|---|---:|---:|---:|---:|
| GLORYS (target) | 0.906 | 0.843 | 1.364 | 1.306 |
| Climatology (floor) | 0.821 | 0.730 | 1.203 | 1.102 |
| U-Net (Stage B) | 0.854 ± 0.016 | 0.776 ± 0.010 | 1.262 ± 0.038 | 1.190 ± 0.031 |

- below the surface: **the two products agree** - Climatology (floor) < U-Net (Stage B) < GLORYS (target).
- in the thermocline: **the two products agree** - Climatology (floor) < U-Net (Stage B) < GLORYS (target).
- network against GLORYS, below the surface: +5.8% against INCOIS, +7.9% against RG (positive means the network is closer to the floats).

## The network, seed by seed

Every frozen seed is scored; none is chosen. The headline row is their
mean, with the standard deviation across seeds.

| Seed | Checkpoint | Below-surface RMSE | Thermocline RMSE |
|---:|---|---:|---:|
| 42 | `a51b377ed943` | 0.8366 | 1.2194 |
| 43 | `12e47f7444de` | 0.8579 | 1.2933 |
| 44 | `11eec5f83cd7` | 0.8672 | 1.2741 |

## RMSE by depth (degC)

Thermocline levels in bold. The 0 m row is `nan` for every model, and
that is the observations talking: INCOIS's shallowest level is 5 m, and filling 0 m would
be extrapolation. The aggregates above exclude that level regardless.

| Depth (m) | GLORYS (target) rmse | Climatology (floor) rmse | U-Net (Stage B) rmse |
|---:|---:|---:|---:|
| 0 | nan | nan | nan |
| 5 | 0.583 | 0.610 | 0.585 |
| 10 | 0.616 | 0.613 | 0.630 |
| 20 | 0.693 | 0.667 | 0.720 |
| 30 | 0.744 | 0.691 | 0.753 |
| **50** | 0.908 | 0.776 | 0.871 |
| **75** | 1.222 | 1.133 | 1.120 |
| **100** | 2.093 | 1.726 | 1.993 |
| **125** | 1.404 | 1.370 | 1.285 |
| **150** | 1.213 | 1.168 | 1.110 |
| **200** | 1.344 | 1.049 | 1.194 |
| 300 | 0.476 | 0.453 | 0.438 |
| 500 | 0.322 | 0.319 | 0.318 |
| 700 | 0.654 | 0.533 | 0.533 |
| 1000 | 0.414 | 0.390 | 0.402 |

## Bias by depth (degC)

Positive is warm. Reported because an RMSE column alone hides a
systematic offset.

| Depth (m) | GLORYS (target) bias | Climatology (floor) bias | U-Net (Stage B) bias |
|---:|---:|---:|---:|
| 0 | +nan | +nan | +nan |
| 5 | +0.132 | -0.059 | +0.216 |
| 10 | +0.179 | -0.018 | +0.287 |
| 20 | +0.277 | +0.069 | +0.378 |
| 30 | +0.313 | +0.068 | +0.401 |
| **50** | +0.470 | +0.136 | +0.508 |
| **75** | +0.330 | -0.140 | +0.343 |
| **100** | +1.567 | +1.030 | +1.504 |
| **125** | +0.296 | -0.282 | +0.107 |
| **150** | +0.143 | -0.292 | -0.020 |
| **200** | +0.933 | +0.652 | +0.821 |
| 300 | -0.189 | -0.262 | -0.227 |
| 500 | -0.082 | -0.196 | -0.186 |
| 700 | +0.557 | +0.463 | +0.460 |
| 1000 | -0.235 | -0.312 | -0.324 |

## Provenance

- Reference: INCOIS gridded ARGO (incois_argo_mnt_VAM, erddap.incois.gov.in), 1 deg monthly variational analysis
- Cleaning over the whole record: 1,596 undeclared-fill values (|T| >= 100) and 56 outside [-2.5, 36.0] degC removed; 604,264 above relative error 0.5 masked. `okeanos.argo_incois` has why.
- Orientation check at 5 m against GLORYS: as read r = 0.914, latitude reversed r = 0.484, longitude reversed r = 0.312, one month early r = 0.747, one month late r = 0.670
- Scoring event `6458e9133350`
- Inputs: `data/processed_b`
- Regenerate: `python -m okeanos.validate_argo` and `python -m okeanos.validate_argo --source rg`, then `python -m okeanos.report`
