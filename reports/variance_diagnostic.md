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
| 10 | 0.858 | 0.463 | 0.946 |
| 20 | 0.879 | 0.454 | 0.938 |
| 30 | 0.909 | 0.424 | 0.877 |
| **50** | 0.967 | 0.437 | 0.812 |
| **75** | 0.948 | 0.505 | 0.904 |
| **100** | 0.943 | 0.537 | 0.942 |
| **125** | 0.937 | 0.551 | 0.899 |
| **150** | 0.931 | 0.532 | 0.863 |
| **200** | 0.909 | 0.479 | 0.805 |
| 300 | 0.947 | 0.305 | 0.538 |
| 500 | 0.935 | 0.275 | 0.474 |
| 700 | 0.949 | 0.266 | 0.460 |
| 1000 | 0.921 | 0.195 | 0.354 |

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
| 10 | +0.537 | -0.017 |
| 20 | +0.546 | -0.027 |
| 30 | +0.576 | +0.024 |
| 50 | +0.563 | +0.113 |
| 75 | +0.495 | +0.114 |
| 100 | +0.463 | +0.143 |
| 125 | +0.449 | +0.097 |
| 150 | +0.468 | +0.080 |
| 200 | +0.521 | +0.093 |
| 300 | +0.695 | +0.061 |
| 500 | +0.725 | -0.021 |
| 700 | +0.734 | +0.134 |
| 1000 | +0.805 | +0.039 |

A **positive** r would mean the advantage concentrates where the
model is smoothest, which is what the double penalty predicts.
Across three deficiency measures and two normalisations of the
advantage:

| deficiency measure | vs absolute advantage | vs relative advantage |
|---|---:|---:|
| grid gradient | -0.221 | +0.208 |
| spatial sd | -0.751 | -0.670 |
| temporal sd | +0.017 | +0.373 |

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
