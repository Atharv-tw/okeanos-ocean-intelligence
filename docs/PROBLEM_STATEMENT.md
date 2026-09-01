# SIH26066 — problem statement (verbatim)

The authoritative text. **This file is the source of truth for what we are
required to build.** When a design decision and this document disagree, this
document wins, or the decision needs writing down as a deliberate deviation.

Compliance status against every requirement below:
[`PS_COMPLIANCE.md`](PS_COMPLIANCE.md).

> **Revised 1 September 2026.** INCOIS published an expanded version through a
> document linked from the dataset section of the portal. Two things changed and
> both matter — see [What changed](#what-changed-in-the-revision). The PS number,
> domain, depths, resolution and expected solution are unchanged.

| | |
|---|---|
| **PS number** | SIH26066 |
| **Title** | OceanEmbed - Satellite Embedding-Based Deep Learning Framework for Reconstruction of Subsurface Ocean Temperature from Surface Satellite Observations |
| **Organisation** | Indian National Centre for Ocean Information Services (INCOIS), Ministry of Earth Sciences |
| **Category** | Software |
| **Theme** | **Disaster Management** *(was Space Technology)* |
| **Idea submission deadline** | 20 September 2026 |

---

## About INCOIS

INCOIS, under the Ministry of Earth Sciences, delivers ocean information and
advisory services supporting coastal communities, maritime operations and
disaster risk reduction. Its services fall into two domains: **disaster-related
services** — early warning and risk mitigation for tsunamis, storm surges, high
waves, swell surges and coastal currents — and **ecosystem-based services**,
covering fisheries, coastal zone management and environmental conservation.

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

## Training input datasets

The PS calls these **"recommended for building the training and evaluation
pipeline"** — recommended, not mandated, and the regridding clause below permits
substitution. So an alternative product is a *choice with a reason*, not a
violation. Follow the table by default anyway: it is the safe position, and
where it has been checked the recommendations are well chosen.

**Every DOI below was resolved against the live Copernicus catalogue on
1 September 2026**, because the product a DOI points to is not always the one
you would guess from the name. That check corrected a real error — see
[the catalogue note](#one-catalogue-note).

| Variable | Product & resolution | Reference |
|---|---|---|
| SST | **OSTIA**, 0.05°, daily — `METOFFICE-GLO-SST-L4-REP-OBS-SST` | https://doi.org/10.48670/moi-00168 |
| SSS | **SMAP/SMOS multi-obs**, daily — `cmems_obs-mob_glo_phy-sss_my_multi_P1D` | https://doi.org/10.48670/moi-00051 |
| SSH | **DUACS C3S two-satellite**, 0.25°, daily — `c3s_obs-sl_glo_phy-ssh_my_twosat-l4-duacs-0.25deg_P1D` | https://doi.org/10.48670/moi-00145 |
| Currents | **OSCAR L4 OC FINAL V2.0**, 0.25°, daily | https://podaac.jpl.nasa.gov/dataset/OSCAR_L4_OC_FINAL_V2.0 |
| Winds | **ASCAT-C L2 Coastal** | https://podaac.jpl.nasa.gov/dataset/ASCATC-L2-Coastal |
| Winds | **CCMP_WINDS_10M6HR_L4_V3.1** | https://podaac.jpl.nasa.gov/dataset/CCMP_WINDS_10M6HR_L4_V3.1 |

## Training target dataset (subsurface temperature)

- **GLORYS Global Ocean Reanalysis** — https://doi.org/10.48670/moi-00021,
  variable: Temperature.
- **In-situ observations dataset** — Gridded ARGO, INCOIS Live Access Server
  (LAS) — Gridded ARGO.

## Expected solution

- End-to-end preprocessing pipeline for satellite and ocean datasets.
- **Satellite embedding engine** capable of learning latent ocean
  representations from surface observations.
- Deep learning reconstruction model for estimating subsurface temperature.
- Standardized output at daily temporal resolution and 0.25° spatial resolution.
- **Validation framework using independent ARGO observations.**
- Demonstration of a working Proof-of-Concept (PoC) over the Bay of Bengal /
  Arabian Sea.

---

## What changed in the revision

Two things, and the first has teeth.

**1. The input products are now named.** Previously we chose them. The table
above replaces those choices:

| Variable | We had planned | PS now names |
|---|---|---|
| SST | NOAA OISST | **OSTIA** |
| SSS | SMAP/SMOS | SMAP/SMOS — unchanged |
| SSH/SLA | CMEMS DUACS | DUACS — unchanged |
| Currents | DUACS `ugos`/`vgos` | **OSCAR L4** |
| Winds | **ERA5** | **ASCAT-C / CCMP** |

Dropping ERA5 removes this project's single largest compliance risk. ERA5 is a
reanalysis and the PS asks for satellite observations — a deviation we would
have had to declare and defend at every stage. The named replacements are
scatterometer products, so the problem disappears rather than being managed.

It also removes an account: **ECMWF CDS is no longer needed.** OSTIA, SSS and
DUACS are all Copernicus Marine, which already works here. Only OSCAR and the
winds need NASA Earthdata.

**2. The theme moved from Space Technology to Disaster Management.** No code
implication, but it changes who judges this and which framing lands. It also
happens to favour what has been measured: the network's skill advantage over the
baselines sits entirely in the 30–200 m band, and upper-ocean heat content there
is the dominant control on cyclone rapid intensification in the Bay of Bengal.

### One catalogue note

We initially recorded that DUACS no longer published a 0.25° dataset and that
0.125° would have to be subsampled. **That was wrong.** It was true of
`SEALEVEL_GLO_PHY_L4_MY_008_047` — the "allsat" product this project had picked
independently — and false of `SEALEVEL_GLO_PHY_CLIMATE_L4_MY_008_057`, which is
where the PS's DOI actually resolves. That one publishes 0.25° daily over the
full multi-year record.

The C3S product is also better on its merits. "Allsat" uses every altimeter
available at each moment, so its effective resolution *improves* as satellites
are added — an instrumental trend running through a decade of training data.
The two-satellite climate record holds the constellation stable for exactly that
reason. And 0.25° is our grid natively, so there is no regridding step at all.

**The lesson is cheap and general: resolve the DOI, do not infer the product
from its name.** One `curl` against `doi.org` settled a question we had answered
wrongly from memory.

---

## Reading notes

Three phrases decide whether a submission actually answers the question, and all
three are easy to drift away from:

- **"using only surface satellite observations"** — a reanalysis is not a
  satellite observation. Training on GLORYS surface fields and calling it done
  answers a different question. See Stage A vs Stage B in `CLAUDE.md`.
- **"independent observations"** and **"validation framework using independent
  ARGO observations"** — held-out years of the *training target* are not
  independent observations. ARGO is named explicitly, twice.
- **"satellite embeddings" / "embedding engine"** — the PS is named for this. A
  latent bottleneck satisfies it in substance, but it has to be visible as a
  deliberate component, not an incidental one.
