# Is the ARGO result skill, or smoothness?

The network scores 0.784 against the floats where GLORYS scores 0.843.
The flattering reading is that it is closer to reality than its own
training target. The boring reading is the **double penalty**: an
MSE-trained model predicts the conditional mean, so it is smoother than
the truth, and a smooth field scored against a smooth 1 degree monthly
reference beats one carrying correct eddy-scale variance.

Some deficiency is *correct* - the conditional mean genuinely has less
variance than the truth - so the ratio alone settles nothing. The test
is whether the deficiency tracks the advantage across depth.

Computed over 731 days of the validation split, ocean cells only.

## Structure retained, network / GLORYS

| Depth (m) | spatial sd | grid gradient | temporal sd |
|---:|---:|---:|---:|
| 0 | 0.860 | 0.486 | 0.946 |
| 5 | 0.860 | 0.465 | 0.948 |
| 10 | 0.881 | 0.476 | 0.962 |
| 20 | 0.932 | 0.479 | 0.969 |
| 30 | 0.974 | 0.455 | 0.914 |
| **50** | 1.052 | 0.462 | 0.846 |
| **75** | 1.009 | 0.508 | 0.912 |
| **100** | 0.985 | 0.532 | 0.941 |
| **125** | 0.957 | 0.536 | 0.895 |
| **150** | 0.939 | 0.519 | 0.862 |
| **200** | 0.915 | 0.473 | 0.811 |
| 300 | 0.969 | 0.325 | 0.587 |
| 500 | 0.955 | 0.304 | 0.554 |
| 700 | 0.976 | 0.294 | 0.549 |
| 1000 | 0.952 | 0.221 | 0.422 |

`1.000` would mean the network reproduces exactly as much structure as
GLORYS. Below 1 means smoother. The **grid gradient** column is the one
that discriminates: spatial sd is dominated by the basin-scale gradient
that both fields share, while the gradient column is eddy-scale
structure directly.

## The test, and why it does not settle the question

| Depth (m) | gradient deficiency (1 - ratio) | ARGO advantage (GLORYS - U-Net) |
|---:|---:|---:|
| 0 | +0.514 | +nan |
| 5 | +0.535 | -0.006 |
| 10 | +0.524 | -0.017 |
| 20 | +0.521 | -0.027 |
| 30 | +0.545 | +0.024 |
| 50 | +0.538 | +0.113 |
| 75 | +0.492 | +0.114 |
| 100 | +0.468 | +0.143 |
| 125 | +0.464 | +0.097 |
| 150 | +0.481 | +0.080 |
| 200 | +0.527 | +0.093 |
| 300 | +0.675 | +0.061 |
| 500 | +0.696 | -0.021 |
| 700 | +0.706 | +0.134 |
| 1000 | +0.779 | +0.039 |

A **positive** r would mean the advantage concentrates where the
model is smoothest, which is what the double penalty predicts.
Across three deficiency measures and two normalisations of the
advantage:

| deficiency measure | vs absolute advantage | vs relative advantage |
|---|---:|---:|
| grid gradient | -0.185 | +0.236 |
| spatial sd | -0.625 | -0.514 |
| temporal sd | +0.047 | +0.385 |

**The sign is not stable.** r runs from -0.625 to +0.385 depending
on which measure of smoothness and which normalisation of the
advantage, over 15 levels that are not independent of each other.
That is not evidence against the double penalty; it is the
diagnostic failing to resolve the question. Do not report it as a
clearance.

### What would settle it

Smooth GLORYS until its grid-scale gradient matches the network's,
then score *that* against ARGO. Smoothing removes the double
penalty GLORYS is paying, so:

* if smoothed GLORYS then beats the network, the advantage was
  smoothness and the claim shrinks to 'competitive with the
  reanalysis, with a variance caveat';
* if the network still wins against a GLORYS matched to its own
  roughness, the advantage is skill and can be stated plainly.

It needs a spatial filter and a re-score - no retraining.

## Provenance

- Regenerate: `python -m okeanos.variance`
- ARGO advantage read from `reports/argo_validation.csv`
