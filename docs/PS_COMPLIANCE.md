# Compliance with SIH26066

Every requirement the problem statement makes, and what actually exists. **This
file owns the status tables** — `CLAUDE.md` carries only the gaps and the
headline numbers, and points here. Kept honest deliberately: a green row means
the thing is built and verified, not planned.

Status key: **done** · **partial** · **missing**

Against the **1 September 2026 revision** of the PS, which names the input
products rather than leaving them to us. Last reviewed: 1 September 2026.

---

## "The proposed system shall"

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Preprocessing and harmonisation pipeline for multi-source satellite and ocean datasets | **done** | Five products - OSTIA, SMOS/SMAP, DUACS, OSCAR, CCMP - harmonised onto the grid by one conservative area-weighted rule, all 13 years, verified channel by channel against GLORYS (`RESEARCH_LOG.md` §3.10). Resumable, retrying, memory-bounded. |
| 2 | Standardise to 0.25° × 0.25°, daily | **done** | Enforced in `grid.py`; 101 × 241 nodes, daily. The PS fixes domain and resolution but not the grid convention — node was chosen deliberately, `RESEARCH_LOG.md` §2.9. Coarsening averages each 3 × 3 block rather than decimating. |
| 3 | Inputs: SST, SSS, SSH/SLA, currents (U,V), **winds (U,V)** | **done** | All 7 channels. Winds are CCMP v3.1, 6-hourly averaged to daily, with mean speed kept separately since stress goes as the square. The SSH channel carries **adt**, not `sla` — see §2.2, the name in `grid.INPUT_VARS` is still wrong (§6.1). |
| 4 | Generate compact **satellite embeddings** using CNN / ViT / autoencoder / GNN / attention | **done** | `UNet.encode()` returns the embedding; `latent_channels` makes it compact — 34× against the full-width bottleneck's 1.4×. Measured: with the skips removed so the latent is the only path, 3,584 floats/day reconstruct at 0.709 °C, beating ridge and losing to gradient boosting. `okeanos.embedding` shows it tracks the seasonal cycle and D20. See §Gap 3. |
| 5 | Train reconstruction models mapping surface state → temperature profiles | **done** | Stage B, trained on 2010-2019, scored on the full 731-day validation split, three seeds. Beats climatology, ridge and gradient boosting in the thermocline; tied with gradient boosting below the surface. |
| 6 | Reconstruct temperature at the 15 named standard depths | **done** | Exactly the PS list, in `grid.DEPTHS`. |
| 7 | Evaluate using **independent observations** and correlation, RMSE, bias | **done** | All three, per depth level, plus below-surface and thermocline aggregates, against both held-out GLORYS years (`baseline_comparison.md`) and **INCOIS gridded ARGO** - the in-situ product the PS names - over 24 contemporaneous months, with Roemmich-Gilson as a cross-check (`argo_validation.md`). See §Gap 2. |

## "Expected Solution"

| Deliverable | Status | Notes |
|---|---|---|
| End-to-end preprocessing pipeline | **done** | Resumable, retrying, memory-bounded; 13 years verified on disk. |
| Satellite embedding engine | **done** | `UNet.encode()` returns it, and `latent_channels` sets its width. 768 -> 32 channels is 24x narrower and produced **no detectable penalty under either target formulation** (absolute 0.6830 vs 0.6850, anomaly 0.7434 vs 0.7425; architecture effect 0.3 sem, interaction 0.6-0.8 sem). 3,584 floats/day against the input's 170,387. See §Gap 3 and `DECISIONS.md` §3.4, §6.13. |
| Deep learning reconstruction model | **done** *(Stage A)* | Trained, selected on validation, scored, recorded with a checkpoint fingerprint. |
| Standardised daily 0.25° output | **done** | The `X_`/`Y_` contract in `CLAUDE.md`. |
| **Validation framework using independent ARGO observations** | **done** | `okeanos.validate_argo` against INCOIS gridded ARGO, month against matching month on its 1 deg grid, only where its own relative error says floats determine the value. The network (0.854 ± 0.016) beats GLORYS (0.906), but **day-of-year climatology (0.821) beats both**, against INCOIS and RG alike. See §Gap 2 before quoting any of it. |
| PoC over Bay of Bengal / Arabian Sea | **partial** | Domain covers both. The inference API is **complete** — five endpoints, Docker, tests, normalisation taken from the checkpoint. Viewer in flight on a branch. Not runnable end to end until a checkpoint trained on the rebuilt data exists. |

---

## Measured results

Val 2020–21, all models scored over the full 731-day split on the full grid, so
these are comparable. From `reports/baseline_comparison.md`.

| Model | Below-surface RMSE | Thermocline RMSE | vs climatology |
|---|---:|---:|---:|
| Climatology | 0.951 | 1.463 | — |
| Ridge | 0.819 | 1.240 | +13.9% |
| Gradient boosting | 0.592 | 0.916 | +37.8% |
| **U-Net** | **0.589** | **0.884** | **+38.1% / +39.6%** |

Re-measured 2026-09-02 against the rebuilt archive; every earlier figure was
scored against decimated targets and is void.

**The network no longer leads below the surface in any meaningful sense.**
0.589 against 0.592 is 0.5%, and the validation curve moves more than that
between adjacent epochs — plateau standard deviation 0.0025, median
epoch-to-epoch change 0.0011, the six best epochs inside a band of 0.003.
Selecting the best of sixty noisy epochs and quoting the winner is a selection
bias the size of the margin being claimed. Below the surface, **the two are
tied**, and the write-up should say so.

The thermocline is different: 0.884 against 0.916 is 3.5%, several times that
noise floor, and the previous build showed the same advantage independently at
4.0%. Two runs on different targets agreeing on a depth-localised result is
weak but genuine evidence.

**Where the network's advantage lies.** Entirely between 30 m and 200 m. It
loses to gradient boosting in the top 20 m, where SST determines the answer
pointwise and a per-cell model simply copies it, and ties below 300 m where the
surface signal is too weak for anyone. That is the thermocline — the band the
PS locates the value in — so the result is mechanistically legible rather than a
lucky aggregate.

**Two weaknesses to state before a reviewer finds them.** The 0 m level is the
SST input restated, so every model scores near-perfectly there and any
all-levels mean is inflated; quote the below-surface and thermocline figures.
And the network's thermocline bias is twice gradient boosting's (mean |bias|
0.147 vs 0.075 °C, peaking at −0.290 °C at 125 m) — a systematic cold bias,
which for upper-ocean heat content is the wrong direction to be wrong in.

**The 2022 test split has never been scored.** It is reserved for one
evaluation, from a frozen checkpoint, once the final configuration is settled.
`okeanos.score --split test` requires `--confirm-final` and refuses a second
scoring.

---

## The three gaps that matter

### Gap 1 — Stage B satellite inputs

What we trained on is **GLORYS, a model reanalysis**, as both input and target.
That is circular, and the PS asks for *satellite* observations. **Stage A cannot
be submitted as a result**, however good the numbers look.

The revision improved this position. The products are now named, and the one we
would have had to defend is gone:

| Channel | Product named by the PS | Account | State |
|---|---|---|---|
| sst | OSTIA 0.05° daily | Copernicus Marine | **written** |
| sss | SMOS/SMAP multi-obs, daily | Copernicus Marine | **written** |
| sla | DUACS C3S two-satellite, 0.25° daily | Copernicus Marine | **written** |
| ucur, vcur | OSCAR L4 OC FINAL v2.0 | PODAAC | **written** |
| uwnd, vwnd | CCMP v3.1 (ASCAT-C is the alternative) | PODAAC | **written** |

**ERA5 is no longer in scope.** It was a reanalysis being used to satisfy a
satellite-observation requirement — the largest declared deviation this project
would have had to carry. The PS now names scatterometer products instead.
**ECMWF CDS is no longer needed.**

**On "deviation".** The PS calls its dataset table *"recommended for building
the training and evaluation pipeline"*, and the regridding clause permits
substitution. So a different product is a choice needing a reason, not a
violation. One choice currently stands:

- **CCMP rather than ASCAT-C for winds.** Both are listed, so this is free.
  But CCMP is a blended L4 analysis that fills gaps using a reanalysis
  background, where ASCAT-C is the raw scatterometer retrieval. The write-up
  must not let "satellite winds" imply a pure scatterometer product.

**Two things verified against the live catalogue on 1 September 2026**, rather
than inferred from the stated resolutions:

- **SSS does not align to our grid.** It is 0.125°, which divides 0.25°
  exactly, so the exact-indexing path looks like it should apply. It does not:
  the axes are cell-centred at a half-cell offset (5.0625, 5.1875, …) where
  ours sit on the quarter degree. This is the first product that genuinely
  needs interpolation, and the PS's regridding clause covers it.
- **SSS covers 1993 onward**, seventeen years before SMOS launched, because it
  blends satellite retrievals with *in situ salinity measurements* and satellite
  SST. The pre-2010 years therefore contain no satellite salinity at all.
  **The training window stays at 2010** — using earlier years would put an
  in-situ reconstruction into the channel labelled satellite SSS.

**One correction on record.** We had written that DUACS no longer publishes a
0.25° dataset and that 0.125° would need subsampling. That was wrong — true of
`SEALEVEL_GLO_PHY_L4_MY_008_047`, which this project picked independently, and
false of `SEALEVEL_GLO_PHY_CLIMATE_L4_MY_008_057`, where the PS's DOI resolves.
The C3S two-satellite record is 0.25° daily, needs no regridding at all, and is
the better choice anyway: a stable constellation avoids the instrumental trend
that "allsat" carries as satellites are added across a decade. **Resolve the
DOI; do not infer the product from its name.**

**All five downloaders now exist.** PODAAC publishes only whole global
granules, so the two products there are fetched through OPeNDAP with an index
constraint - 300 GB of transfer reduced to about 5 GB. OSCAR turns out to be
node-registered exactly as GLORYS is and needs no interpolation at all;
`RESEARCH_LOG.md` §3.9 records the measurement and the dimension-order trap
that made the first version silently return the wrong ocean.

**The harmoniser is written too** - `src/okeanos/data/harmonise.py`, one
conservative area-weighted rule for all five products, which reduces to direct
indexing for OSCAR, the four-point mean for CCMP/DUACS/SSS and a 36-cell mean
for OSTIA, and matches what `build_dataset` already does to GLORYS. It is
tested over synthetic files on the real product axes and **has not yet seen a
real product file**, because none are downloaded.

So Gap 1 is no longer blocked on code or on an account. What is left is to run
it: download five products (~5 GB for the two PODAAC ones, plus the CMEMS
three), harmonise, and retrain. Track B in `TEAM_TASKS.md`.

### Gap 2 — Independent ARGO validation - CLOSED

The PS asks twice: requirement 7 says "evaluate using **independent
observations**", and the Expected Solution names a "validation framework using
**independent ARGO observations**".

`okeanos.validate_argo` does it against **INCOIS gridded ARGO** - the
in-situ product the PS names, "Gridded ARGO, INCOIS Live Access Server" - over
24 contemporaneous months (2020-01 to 2021-12) on its own 1 deg grid, for the
three frozen seeds. Roemmich-Gilson, which this project used first, is kept as
a cross-check.

| below-surface RMSE | INCOIS | RG |
|---|---:|---:|
| GLORYS (the training target) | 0.906 | 0.843 |
| **Climatology (floor)** | **0.821** | **0.730** |
| U-Net, 3 seeds | 0.854 ± 0.016 | 0.776 ± 0.010 |
| GLORYS smoothed to the network's roughness | 0.858 | 0.800 |

**Climatology is the closest row, against both products.** Until 11 September
this table showed the network 19% ahead of climatology; that floor had been
fitted on the same 92 days-of-year every year and was broken. Fitted properly
it reproduces the ladder's floor exactly and beats the network. A monthly
1 degree analysis of sparse floats rewards smoothness, and a ten-year
day-of-year mean is the smoothest field in the table - so **this comparison
cannot show skill beyond climatology**. That claim rests on the daily 0.25
degree comparison against GLORYS, which is scored against the training target.

**What it does show.** The network is closer to the floats than its own
target on both products. Against INCOIS a roughness-matched GLORYS closes 92%
of that margin (+0.5 sem left; against RG, +4.2 sem), so it is mostly
smoothness. Where INCOIS is most tightly constrained by floats (relative error
<= 0.3) the network leads climatology by 0.9 seed sd - not a claim. On
correlation it beats climatology at every level to 200 m; on RMSE it loses
largely through a warm thermocline bias inherited from GLORYS (+1.5 degC at
100 m). `DECISIONS.md` section 6.15 has all of it.

**Why INCOIS is masked.** A variational analysis fills every cell, and INCOIS
fills 740 a month where RG maps 592 - the Persian Gulf, the Andaman Sea, the
shelves - which is extrapolation, not observation. Its own relative error field
marks them, and the headline excludes values above 0.5, DIVA's relaxed default
threshold, fixed before any model was scored. 0.3 and unmasked are reported
beside it.

`reports/argo_validation.md` regenerates from `python -m okeanos.report`.
`DECISIONS.md` section 6.7 records the two silent failures this went through
first: a period mismatch that made climatology beat the reanalysis, and figures
written by different code from the numbers we were quoting.

Held-out GLORYS years 2020-21 remain a legitimate train/test split, but GLORYS
is the *same product* as the target, so that split alone could never answer
whether the model has been tested against reality. That is why both tables
exist, and why neither substitutes for the other.

**But "independent" needs qualifying, and we should be the ones to qualify it.**
GLORYS assimilates in-situ temperature and salinity profiles — Argo, in this
era — and the recommended SSS input blends Argo salinity too. So Argo
information sits on both the target side and one input side. ARGO validation is
*substantially* more independent than held-out GLORYS years, and it is not
*fully* independent. Both halves of that sentence belong in the write-up. See
`RESEARCH_LOG.md` §2.8; the tension is between two of the PS's own
recommendations, not something we introduced.

**What it used, and the reconciliation.** INCOIS's `incois_argo_mnt_VAM`
from `erddap.incois.gov.in` (1 deg monthly, on metre levels that include all 14
of ours below the surface, so no vertical interpolation), fetched by
`okeanos.argo_incois`; and for the cross-check the Roemmich-Gilson product
(`sio-argo.ucsd.edu`) plus its monthly updates. Our 0.25 deg daily
output is aggregated *up* to ARGO's 1 deg monthly grid rather than the
reverse: that direction never invents resolution the floats do not have. It
does smooth, which is one reason the ARGO numbers are not comparable with
the GLORYS-scored ones.

### Gap 3 — The embedding, and whether it deserves the word "compact"

The PS is titled *Satellite Embedding-Based Deep Learning Framework* and
requirement 4 asks for "compact satellite embeddings". The word appeared
nowhere in the source, and the tensor it names was unreachable: `forward`
computed the bottleneck and consumed it in the same expression.

**`UNet.encode()` now returns it.** That was the easy half. The hard half is
that the bottleneck was never compact:

| | floats/day | compression |
|---|---:|---:|
| input, 5 × 101 × 241 | 121,705 | — |
| full-width bottleneck, 768 × 7 × 16 | 86,016 | **1.4×** |
| 32-channel latent, 32 × 7 × 16 | 3,584 | **34×** |

A 1.4× reduction does not survive being called a compact latent
representation, and a judge can do that division. `latent_channels` projects
the bottleneck through a 1×1 convolution, so the number is literally the width
of the representation at each bottleneck position.

**The skip connections are the complication**, and they decide whether any
claim here is supportable. With skips intact the decoder also sees
full-resolution encoder features, so the field cannot be reconstructed from the
embedding alone and the model can route around a narrow bottleneck entirely.
Measured before spending GPU time, via the overfit-one-batch gate:

| arm | latent | skips | overfit | reading |
|---|---|---|---|---|
| A | 768 ch | yes | passed, 12.0× | control |
| B | 32 ch | yes | passed, 12.3× | **the bottleneck is not load-bearing** |
| C | 32 ch | **no** | failed, 3.9× | 34× genuinely binds |

B memorising as well as A with a bottleneck 24× narrower is the evidence that
the skips carry the load. So a Stage-B-style result of "no skill lost" would be
ambiguous by construction, and arm C — where the latent is the only path — is
what actually measures the embedding. The A−C gap is a direct measurement of
how much the skips carry, a number this project has never had.

**Both arms have run**, 60 epochs each on a T4, scored from `best.pt`:

| arm | latent | skips | below-surface | thermocline | best epoch |
|---|---|---|---:|---:|---:|
| A | 768 ch | on | 0.589 | 0.884 | 8 |
| B | 32 ch | on | 0.593 | 0.888 | 5 |
| C | 32 ch | **off** | 0.709 | 1.049 | 24 |

Arm B cost 0.7% — inside the epoch-selection noise. As predicted, that is **not**
evidence the state compresses 34×; it is evidence the skips carry the
information, so the latent can be throttled without the decoder noticing.

**Arm C is the result worth quoting.** With no path to the decoder but the
latent, 3,584 floats per day reconstruct the subsurface field at **0.709 °C** —
beating ridge regression (0.819) and losing to gradient boosting (0.592). And
the A−C gap of **20%** is the measurement of what the skip connections carry.

Arm C's validation also bottoms at epoch 24 where the control bottoms at 8 and
arm B at 5: the constriction genuinely delays overfitting, but only in the arm
where it is load-bearing — a tidy confirmation that arm B's bottleneck does
nothing.

**The structure analysis** (`okeanos.embedding`) finds a seasonal component at
r² > 0.8 and D20 correlation of 0.54–0.65 in both arms. **It carries a caveat
that must travel with it:** structure in a latent shows the latent *contains*
that information, not that the model *uses* it — arm B's latent has structure
and is provably ignored. Arm C's reconstruction number is what shows use.

What remains: optionally the autoencoder pretraining the PS lists, which would
make the embedding an object in its own right rather than a by-product.

**A naming debt.** `grid.INPUT_VARS` calls the third channel `sla`, and it now
carries ADT (see `RESEARCH_LOG.md` §3.10). The name was already inaccurate for
Stage A, which fed GLORYS `zos`. `ssh` would be correct for both; renaming
touches the single source of truth and every checkpoint's recorded channel
list, so it is flagged rather than done quietly.

---

## What is genuinely ahead of requirement

- **Baseline ladder.** The PS asks only for skill metrics. Climatology, ridge
  and gradient boosting scored on identical splits answers "do you actually need
  deep learning?" before it is asked — and here the answer is a measured yes, by
  a modest margin, in a specific depth band.
- **Per-depth reporting**, and the finding that the 0 m level is the SST input
  restated, so aggregate scores are inflated for every model.
- **Reproducibility.** Every figure and table regenerates from `python -m
  okeanos.report`; every scored run is in `results/history.jsonl` with its
  training years, evaluation years, input channel count, Stage A/B label and a
  checkpoint fingerprint.
- **A one-shot test split**, enforced in code rather than by discipline.

---

## Honest summary

The **engineering** is in good shape and ahead of where it needs to be, and the
**Stage A modelling question is now answered**: a convolutional model does beat
per-cell baselines, in the thermocline, for a legible reason.

The **science is now compliant in structure.** All three gaps are closed: the
inputs are real satellite products, the embedding is exposed and measured, and
the reconstruction has been scored against floats rather than against its own
training target. The system no longer predicts a reanalysis from itself.

That is a floor, not a finish. The largest remaining debt is that every margin
quoted anywhere in this repository comes from a single seed, and several of
them - the network against gradient boosting above all - are smaller than the
validation curve moves between adjacent epochs. See `DECISIONS.md` section
6.2.
