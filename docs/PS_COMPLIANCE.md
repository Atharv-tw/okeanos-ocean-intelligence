# Compliance with SIH26066

Every requirement the problem statement makes, and what actually exists. Kept
honest deliberately: a green row means the thing is built and verified, not
planned.

Status key: **done** · **partial** · **missing**

---

## "The proposed system shall"

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Preprocessing and harmonisation pipeline for multi-source satellite and ocean datasets | **partial** | Pipeline exists end to end, but currently harmonises one source (GLORYS). Multi-source is Stage B. |
| 2 | Standardise to 0.25° × 0.25°, daily | **done** | Enforced in `grid.py`; 101 × 241, daily. Tests pin it. |
| 3 | Inputs: SST, SSS, SSH/SLA, currents (U,V), **winds (U,V)** | **partial** | 5 of 7. **Winds are absent** — GLORYS carries no winds, so they only arrive with ERA5 in Stage B. |
| 4 | Generate compact **satellite embeddings** using CNN / ViT / autoencoder / GNN / attention | **partial** | A U-Net encoder produces a bottleneck, which is an embedding in substance. But nothing is *named*, exposed, or demonstrated as one. See §Gap 3. |
| 5 | Train reconstruction models mapping surface state → temperature profiles | **partial** | Model, dataset and training loop are built and tested; the loop is verified to learn. **Not yet trained on real data.** |
| 6 | Reconstruct temperature at the 15 named standard depths | **done** | Exactly the PS list, in `grid.DEPTHS`. |
| 7 | Evaluate using **independent observations** and correlation, RMSE, bias | **partial** | All three metrics exist, per depth level. But evaluation is against held-out GLORYS years, **not independent observations**. See §Gap 2. |

## "Expected Solution"

| Deliverable | Status | Notes |
|---|---|---|
| End-to-end preprocessing pipeline | **done** | Resumable, retrying, memory-bounded, verified on 6 years. |
| Satellite embedding engine | **partial** | Exists implicitly; not surfaced. |
| Deep learning reconstruction model | **partial** | Built and tested; untrained. |
| Standardised daily 0.25° output | **done** | |
| **Validation framework using independent ARGO observations** | **missing** | No ARGO code exists. See §Gap 2. |
| PoC over Bay of Bengal / Arabian Sea | **done** | Domain covers both; 6 years processed and validated physically. |

---

## The three gaps that matter

### Gap 1 — Stage B satellite inputs (known, tracked)

What is downloading now is **GLORYS, a model reanalysis**. Using it as both
input and target is circular, and the PS asks for *satellite* observations.
Stage A cannot be submitted as a result.

Missing: ERA5 winds (which are also 2 of the 7 required input channels), SMAP
salinity, and the harmonisation step across four products. OISST and DUACS
downloaders exist.

This is Track B in `TEAM_TASKS.md`, and it is the critical path.

### Gap 2 — Independent ARGO validation (not previously tracked)

The PS asks twice for this: requirement 7 says "evaluate using **independent
observations**", and the Expected Solution names a "validation framework using
**independent ARGO observations**".

Current validation holds out GLORYS years 2020–21. That is a legitimate
train/test split, but GLORYS is the *same product* as the target — it is not an
independent observation. A reviewer can reasonably say the model has never been
tested against reality.

**What is needed:** the Roemmich-Gilson gridded ARGO climatology (1° monthly,
2004–2022, `sio-argo.ucsd.edu/RG_Climatology.html`) — already named in the
README and the plan, and never built. Comparison needs regridding 1° → 0.25° or
scoring at ARGO locations, and monthly-vs-daily aggregation.

This is now the second critical-path item and is **not** assigned to anyone.

### Gap 3 — The embedding is not surfaced

The problem statement is titled *Satellite Embedding-Based Deep Learning
Framework* and requirement 4 asks for "compact satellite embeddings". The word
does not appear anywhere in the source.

A U-Net bottleneck *is* a learned latent representation, so this is arguably
satisfied in substance — but a judge reading the PS title and then the code will
look for it explicitly. Cheap to fix and worth doing:

- Name the bottleneck what it is, and expose a method returning it.
- Show the embedding carries ocean structure — e.g. that its components
  correlate with mixed-layer depth or thermocline depth, or cluster by regime
  (Arabian Sea vs Bay of Bengal, monsoon vs inter-monsoon).
- Optionally add the autoencoder pretraining the PS lists, which would make the
  embedding an object in its own right rather than a by-product.

That last item turns a framing weakness into a genuine contribution.

---

## What is genuinely ahead of requirement

- **Baseline ladder.** The PS asks only for skill metrics. Having climatology,
  ridge and gradient boosting scored on identical splits answers "do you need
  deep learning?" before it is asked.
- **Per-depth reporting**, and the discovery that the 0 m level is the SST input
  restated, so aggregate scores are inflated for every model.
- **Reproducibility.** Every figure and table regenerates from `python -m
  okeanos.report`; every scored run is recorded with the years it used.

---

## Honest summary

The **engineering** is in good shape and ahead of where it needs to be. The
**science** is not yet compliant: the system currently predicts a reanalysis
from itself, and has never been compared against an observation.

Both gaps are known, neither is hard, and there are three weeks. But nothing in
the current results can be presented as a scientific result until Gap 1 and
Gap 2 close.
