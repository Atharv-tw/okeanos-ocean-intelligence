# Validation against independent ARGO observations

The problem statement asks for this twice, and it is the one number
here that is not circular: held-out years of GLORYS are held-out years
of the *training target*, not observations. These rows compare against
the Roemmich-Gilson gridded float product on its own 1 degree grid.

**Do not read these against `baseline_comparison.md`.** Those are daily,
0.25 degree, scored against GLORYS; these are monthly, 1 degree, scored
against floats. Aggregating our output up to ARGO is the honest
direction - it never invents resolution the observations do not have -
but it also smooths, so the absolute numbers are not comparable.

**24 matched months**, 2020-01 to 2021-12, on the `val` split. Month against matching
month - not climatology against climatology, which compared our
2020-21 years against a 2004-2018 mean and produced the retracted
result where climatology beat the reanalysis.

## Headline

| Model | Below-surface RMSE | Below-surface r | Thermocline RMSE | Thermocline r |
|---|---:|---:|---:|---:|
| GLORYS (target) | 0.843 | 0.901 | 1.306 | 0.836 |
| Climatology (floor) | 0.965 | 0.833 | 1.326 | 0.754 |
| U-Net (Stage B) | 0.784 | 0.918 | 1.200 | 0.854 |

## On the network scoring below its own target

The network is 0.784 where GLORYS is 0.843. This was once
described here as impossible - a *ceiling* - on the reasoning that a
model trained on GLORYS cannot be closer to the floats than GLORYS
is. That reasoning is wrong. A model does not merely approach its
target: it learns the part of GLORYS predictable from surface fields
and discards the rest, and the discarded part is disproportionately
GLORYS's own disagreement with the floats. Smoothing toward a 1
degree monthly reference pushes the same way. Treat the GLORYS row
as a reference point, not a bound.

## RMSE by depth (degC)

Thermocline levels in bold. The 0 m row is `nan` for every model, and
that is the observations talking: RG's shallowest pressure bin is 2.5
dbar, so interpolating it to 0 m would be extrapolation and is left
empty. The aggregates above exclude that level regardless.

| Depth (m) | GLORYS (target) RMSE | Climatology (floor) RMSE | U-Net (Stage B) RMSE |
|---:|---:|---:|---:|
| 0 | nan | nan | nan |
| 5 | 0.443 | 1.028 | 0.449 |
| 10 | 0.450 | 1.007 | 0.467 |
| 20 | 0.521 | 0.929 | 0.547 |
| 30 | 0.643 | 0.862 | 0.619 |
| **50** | 1.024 | 0.992 | 0.912 |
| **75** | 1.243 | 1.421 | 1.129 |
| **100** | 2.067 | 1.880 | 1.923 |
| **125** | 1.255 | 1.504 | 1.158 |
| **150** | 1.086 | 1.285 | 1.007 |
| **200** | 1.163 | 0.872 | 1.069 |
| 300 | 0.471 | 0.462 | 0.409 |
| 500 | 0.360 | 0.398 | 0.382 |
| 700 | 0.518 | 0.346 | 0.383 |
| 1000 | 0.554 | 0.525 | 0.515 |

## Bias by depth (degC)

Positive is warm. Reported because it is where the network is weakest,
and because an RMSE column alone hides a systematic offset.

| Depth (m) | GLORYS (target) bias | Climatology (floor) bias | U-Net (Stage B) bias |
|---:|---:|---:|---:|
| 0 | +nan | +nan | +nan |
| 5 | -0.045 | -0.230 | +0.149 |
| 10 | -0.018 | -0.204 | +0.188 |
| 20 | +0.083 | -0.112 | +0.278 |
| 30 | +0.165 | -0.076 | +0.273 |
| **50** | +0.467 | +0.123 | +0.404 |
| **75** | +0.392 | -0.109 | +0.290 |
| **100** | +1.546 | +0.946 | +1.423 |
| **125** | +0.196 | -0.467 | +0.042 |
| **150** | +0.043 | -0.481 | -0.047 |
| **200** | +0.837 | +0.467 | +0.770 |
| 300 | -0.205 | -0.324 | -0.240 |
| 500 | -0.213 | -0.348 | -0.318 |
| 700 | +0.418 | +0.294 | +0.323 |
| 1000 | -0.415 | -0.493 | -0.475 |

## Provenance

- Source: Roemmich-Gilson gridded Argo (sio-argo.ucsd.edu), plus the monthly updates fetched by `scripts/argo_extend.py`
- Inputs: `data/processed_b`
- Regenerate: `python -m okeanos.validate_argo`, then `python -m okeanos.report`
