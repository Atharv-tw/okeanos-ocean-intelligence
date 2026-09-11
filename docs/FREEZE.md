# The frozen model

**Frozen 5 September 2026.** Everything needed to reproduce the one number that
will be reported on the held-out 2022 split, and nothing that can be changed
without invalidating it.

> **SCORED 5 September 2026**, event `f2b52a5cee83`. The result is in
> `DECISIONS.md` §6.14 and the guard now refuses a second attempt. Everything
> below is the state it was scored in, kept so the number can be reproduced.
>
> | | below-surface | thermocline |
> |---|---:|---:|
> | Climatology | 0.9040 | 1.3780 |
> | Ridge | 0.8770 | 1.2570 |
> | Gradient boosting | 0.6880 | 0.9920 |
> | **U-Net, 3 seeds** | **0.6923 ± 0.0067** | **0.9788 ± 0.0166** |

---

## 1. Model configuration

[`configs/frozen.yaml`](../configs/frozen.yaml) — copied to
`checkpoints_frozen/frozen.yaml` beside the weights.

| | |
|---|---|
| architecture | U-Net, `base_channels` 48, `depth` 4 |
| input channels | **7** (sst, sss, ssh/adt, ucur, vcur, uwnd, vwnd) |
| output | 15 depth levels, `grid.DEPTHS` |
| **target** | **absolute temperature** |
| **latent_channels** | **32** (bottleneck is 768 without it) |
| **use_skips** | **true** |
| zero_skips | false |
| **pool** | **max** |
| dropout | 0.2 |
| depth weighting | on, alpha 1.0 |
| epochs / batch / accum | 20 / 4 / 4 (16 / 1 on the T4 — numerically the same run) |
| lr / weight decay | 3.0e-4 / 1.0e-3 |
| parameters | **16,339,487** |

**`use_skips`, `zero_skips` and `pool` are written out explicitly.** The config
this was derived from leaves them unset, so they fell back to `UNet`'s
constructor defaults — and a frozen configuration that depends on a default is
not frozen. `tests/test_freeze.py` pins that `configs/frozen.yaml` builds an
architecture identical to the checkpoints below, so a change to those defaults
fails the suite instead of silently changing what "frozen" means.

### Why this configuration

| choice | over | evidence |
|---|---|---|
| latent 32 | full 768 | no detectable penalty under **either** target formulation — architecture effect 0.3 sem, interaction 0.6–0.8 sem (§6.13) |
| absolute T | anomaly | anomalies 8.6% worse below-surface, 11.8% in the thermocline — 32 and 36 sem (§6.13) |
| skips on | zeroed | zeroing at a **bit-identical** parameter count costs 8.0%, 32 sd (§6.4b) |
| max pool | average | recommended and then **withdrawn**; against three control seeds the thermocline gain is 0.1 sd (§6.9) |

---

## 2. Checkpoints

Three seeds of one configuration, in `checkpoints_frozen/`. They are **not in
git** — `checkpoints*/` is gitignored, and this repository has already had a
1.3 GB weights incident. Identify them by fingerprint, not by path.

| seed | sha256[:12] | best epoch | training years |
|---|---|---:|---|
| 42 | `a51b377ed943` | 5 | 2010–2019 |
| 43 | `12e47f7444de` | 4 | 2010–2019 |
| 44 | `11eec5f83cd7` | 9 | 2010–2019 |

**All three are scored, not one.** Picking the best on validation would be
selection, and every other number in this project carries a spread. The test
number will be a mean over three seeds with its standard deviation.

Validation performance of these exact weights, for reference — **this is not the
test number**:

| | below-surface | thermocline |
|---|---:|---:|
| vs GLORYS, val 2020–21 | 0.6830 ± 0.0018 | 0.9733 ± 0.0052 |
| vs INCOIS gridded ARGO, 24 months | 0.8539 ± 0.0157 | 1.2623 ± 0.0383 |
| — climatology, same cells | 0.821 | 1.203 |
| — roughness-matched GLORYS | 0.858 (+0.5 sem) | 1.290 (+1.3 sem) |
| vs Roemmich-Gilson ARGO, 24 months | 0.7764 ± 0.0095 | 1.1902 ± 0.0309 |
| — climatology, same cells | 0.730 | 1.102 |
| — roughness-matched GLORYS | 0.800 (+4.2 sem) | 1.246 (+3.2 sem) |

The ARGO rows were re-measured on 11 September 2026 against INCOIS, the product
the PS names, with the climatology row fixed (`DECISIONS.md` §6.15). Nothing
frozen changed: same weights, same archive, same normalisation.

---

## 3. Preprocessing identity

| | |
|---|---|
| archive | `data/processed_b/` |
| `BUILD.json` sha256[:16] | `de889f7bd0045ffb` |
| build_version / version | 1 / 2 |
| channels | 7 — OSTIA, SMOS/SMAP, DUACS (**adt**), OSCAR ×2, CCMP ×2 |
| regrid | conservative area-weighted; target `block_mean_3x3`, radius 1, min block coverage 5 |
| mask ocean fraction | **49.5789%** — the fingerprint separating this build from the old decimated one |
| **normalisation fingerprint** | **`7ed4e965`**, identical across all three checkpoints |
| training years for those statistics | 2010–2019 |

The normalisation travels **inside** the checkpoint and is never recomputed at
scoring time. Recomputing it on the split being scored would leak that split
into the input scaling and return a confidently better number with nothing
raising anywhere.

Verified 4 September: recomputing the statistics from today's code and today's
archive reproduces `7ed4e965` exactly, so the data → `iter_blocks` →
`compute_norm_stats` path is unchanged since these weights were trained.

---

## 4. The final command

One invocation. It retrains nothing, recomputes no statistics, and scores the
three frozen checkpoints as a **single event**:

```bash
.venv/Scripts/python.exe -m okeanos.score \
  --checkpoint checkpoints_frozen/seed42/best.pt \
               checkpoints_frozen/seed43/best.pt \
               checkpoints_frozen/seed44/best.pt \
  --data-dir data/processed_b \
  --split test --confirm-final --max-days 0
```

What each part is protecting:

- **`okeanos.score`, not `okeanos.train`** — training and evaluation are
  separate acts. `train.py` scores validation as a by-product of finishing,
  which is convenient in development and exactly wrong for a final number.
- **three checkpoints in one invocation** — the guard refuses a *second*
  invocation, so this is the only way to score replicates honestly. All three
  are scored before any result is visible; there is no opportunity to look and
  choose. The rows share a `scoring_event` id recording that.
- **`--confirm-final`** — required for `--split test`, and the run refuses
  outright if a test row already exists. `--force` overrides and is recorded in
  the row, so an override is visible to whoever reads the history later.
- **`--max-days 0`** — the whole split, not a subsample.
- **normalisation** comes from each checkpoint. There is no flag to recompute
  it, by design.

### After it runs

Whatever comes out is the number. No tuning, no architecture change, no
threshold change, no re-normalisation, no second attempt. If the pipeline
itself turns out to be broken, that is a `--force` rescore with the reason
written into `DECISIONS.md` — not a quiet retry.

---

## What must not happen before it runs

- Do not open, plot or summarise `Y_2022.npy` / `X_2022.npy`.
- Do not change `configs/frozen.yaml`, the checkpoints, or `data/processed_b/`.
- Do not change `okeanos.dataset`, `okeanos.train` or `okeanos.evaluate` in any
  way that alters normalisation, validity masking or the metric definitions.
- Do not train anything else and add it to the comparison afterwards.

If any of those happen, say so in `DECISIONS.md` and re-freeze before scoring.
