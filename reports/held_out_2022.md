# The held-out year

**2022, scored once.** Every model here was fitted on 2010-2019 only, and the network's normalisation came from inside its checkpoints and was never recomputed.

The network's three seeds were scored in one invocation, event `f2b52a5cee83` - all three before any result was visible, so there was no opportunity to look and choose. `okeanos.score` refuses a second scoring of this split.

| model | n | below-surface | thermocline |
|---|---:|---|---|
| Climatology | 1 | 0.9039 | 1.3784 |
| Ridge | 1 | 0.8767 | 1.2572 |
| Gradient boosting | 1 | 0.6882 | 0.9924 |
| U-Net | 3 | **0.6923 ± 0.0067** | **0.9788 ± 0.0166** |

## Against the floor

The network improves on day-of-year climatology by **23.4%** below the surface and **29.0%** in the thermocline. That is the claim this project can make without qualification.

## Against gradient boosting

| | gradient boosting | U-Net | difference |
|---|---:|---:|---|
| below-surface | 0.6882 | 0.6923 | GBM ahead by 0.0041 (0.6 of the network's seed sd) |
| thermocline | 0.9924 | 0.9788 | U-Net ahead by 0.0136 (0.8 sd) |

**Neither difference is larger than the network's own spread across seeds.** On the held-out year the two methods are level. The thermocline margin was 3.5% on validation and did not replicate at that size.

The comparison is also not on equal information: the regressors receive latitude, longitude and annual harmonics that the network never sees. That asymmetry favours the baseline and was never resolved.

## Provenance

- Regenerate: `python -m okeanos.report`
- Source: `results/history.jsonl`, append-only
- Frozen configuration and the exact command: `docs/FREEZE.md`
