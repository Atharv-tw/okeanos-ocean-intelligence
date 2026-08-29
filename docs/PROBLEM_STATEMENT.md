# SIH26066 — problem statement (verbatim)

The authoritative text, transcribed from
[sih.gov.in/sih2026PS](https://sih.gov.in/sih2026PS). **This file is the source
of truth for what we are required to build.** When a design decision and this
document disagree, this document wins, or the decision needs writing down as a
deliberate deviation.

Compliance status against every requirement below:
[`PS_COMPLIANCE.md`](PS_COMPLIANCE.md).

| | |
|---|---|
| **PS number** | SIH26066 |
| **Title** | OceanEmbed - Satellite Embedding-Based Deep Learning Framework for Reconstruction of Subsurface Ocean Temperature from Surface Satellite Observations |
| **Organisation** | Ministry of Earth Sciences (MoES) |
| **Category** | Software |
| **Theme** | Space Technology |
| **Idea submission deadline** | 20 September 2026 |

---

## Background

Subsurface ocean temperature is a fundamental variable for understanding ocean
circulation, upper-ocean heat content, stratification, climate variability,
air-sea interaction and marine ecosystems. Accurate representation of the
vertical ocean temperature is essential for applications such as marine heatwave
monitoring, fisheries, and data assimilation, etc.

However, direct measurements of subsurface temperature remain sparse because
they rely primarily on in-situ observing systems such as ARGO profiling floats,
moored buoys, gliders, and ship observations. While these observations provide
valuable vertical information, their spatial and temporal coverage is
insufficient for generating continuous, basin-scale subsurface fields.

In contrast, satellite observations provide continuous, large-scale monitoring
of surface ocean conditions at relatively high spatial and temporal resolution.
Surface variables such as Sea Surface Temperature (SST), Sea Surface Salinity
(SSS), Sea Surface Height (SSH) / Sea Level Anomaly (SLA), surface currents, and
surface winds contain indirect signatures of subsurface ocean processes through
physical mechanisms including thermocline displacement, mesoscale eddies,
vertical mixing, transport, and ocean-atmosphere coupling.

Recent advances in Artificial Intelligence (AI), Deep Learning (DL), and
representation learning enable the generation of **satellite embeddings**, where
multidimensional surface observations are transformed into compact latent
representations that capture hidden ocean dynamics. Such embeddings offer the
potential to learn nonlinear relationships between surface observations and
subsurface ocean structure more effectively than conventional machine learning
approaches.

## Detailed description

The current problem statement proposes the development of a Satellite
Embedding-Based Deep Learning Framework to reconstruct depth-wise subsurface
temperature from daily surface satellite observations at 0.25° spatial
resolution for the North Indian Ocean (**5°N to 30°N and 45°E to 105°E**). The
objective is to estimate the three-dimensional ocean temperature **using only
surface satellite observations**.

The proposed system shall:

1. Develop a preprocessing and harmonization pipeline for multi-source satellite
   and ocean datasets.
2. Standardize all datasets to:
   a. Spatial Resolution: 0.25° × 0.25°
   b. Temporal Resolution: Daily
3. Use surface observations as input variables:
   a. Sea Surface Temperature (SST)
   b. Sea Surface Salinity (SSS)
   c. Sea Surface Height (SSH) / Sea Level Anomaly (SLA)
   d. Surface ocean currents (U, V)
   e. Surface Winds (U, V)
4. Generate compact satellite embeddings using DL architectures such as:
   a. Convolutional Neural Networks (CNN)
   b. Vision Transformers (ViT)
   c. Autoencoders
   d. Graph Neural Networks (GNN)
   e. Attention-based hybrid architectures
5. Train reconstruction models that learn the relationship between surface ocean
   state to temperature profiles.
6. Reconstruct:
   a. Temperature at standard depth levels. Standard depths in meters:
      **(0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000)**
7. Evaluate the reconstruction using **independent observations** and standard
   skill metrics like correlation, RMSE, Bias etc.

> *(If a dataset is not available at required resolution, the team may select the
> openly available product and perform appropriate spatial and temporal
> interpolation / regridding.)*

## Training target dataset (subsurface temperature)

- **GLORYS Global Ocean Reanalysis** — <https://doi.org/10.48670/moi-00021>,
  variable: Temperature.
- **In-situ observations dataset** — Gridded ARGO, INCOIS Live Access Server
  (LAS).

## Expected solution

- End-to-end preprocessing pipeline for satellite and ocean datasets.
- **Satellite embedding engine** capable of learning latent ocean
  representations from surface observations.
- Deep learning reconstruction model for estimating subsurface temperature.
- Standardized output at daily temporal resolution and 0.25° spatial resolution.
- **Validation framework using independent ARGO observations.**
- Demonstration of a working PoC over the Bay of Bengal / Arabian Sea.

---

## Reading notes

Three phrases in the text above decide whether a submission actually answers the
question, and all three are easy to drift away from:

- **"using only surface satellite observations"** — a reanalysis is not a
  satellite observation. Training on GLORYS surface fields and calling it done
  answers a different question. See Stage A vs Stage B in `CLAUDE.md`.
- **"independent observations"** and **"validation framework using independent
  ARGO observations"** — held-out years of the *training target* are not
  independent observations. ARGO is named explicitly, twice.
- **"satellite embeddings" / "embedding engine"** — the PS is named for this. A
  latent bottleneck satisfies it in substance, but it has to be visible as a
  deliberate component, not an incidental one.
