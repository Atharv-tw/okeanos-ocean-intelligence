# References — for the closing "Research & Data Sources" slide

Every entry here was checked against the publisher's own page in September 2026.
Where a DOI could not be verified, the entry says so and gives the link instead
of a made-up number. **Do not add a citation to the deck that is not in this
file** — a fabricated DOI on a research slide is the one error a judge from
MoES/INCOIS will catch instantly.

Two things to keep straight when you write the slide:

- **Cite the product we used, not the sensor family.** "SST from satellites" is
  not checkable; `METOFFICE-GLO-SST-L4-REP-OBS-SST` is. The dataset IDs below
  are the exact strings in `src/okeanos/data/download_satellite.py`.
- **The paper behind a product is not the product.** Donlon 2012 describes
  OSTIA; the data itself is a Copernicus Marine product with its own DOI page.
  For a slide, the paper is the right thing to show.

---

## 1. Data we actually used

### Inputs — the 7 Stage B surface channels

| channel | product | dataset ID in our code | citation |
|---|---|---|---|
| `sst` | OSTIA L4 reprocessed, 0.05°, daily (CMEMS) | `METOFFICE-GLO-SST-L4-REP-OBS-SST` | Donlon et al. (2012) |
| `sss` | Multi-observation SMOS/SMAP sea surface salinity, 0.125°, daily (CMEMS) | `cmems_obs-mob_glo_phy-sss_my_multi_P1D` | Boutin et al. (2021) |
| `sla` (carries ADT) | C3S DUACS two-satellite L4 sea level, 0.25°, daily | `c3s_obs-sl_glo_phy-ssh_my_twosat-l4-duacs-0.25deg_P1D` | Taburet et al. (2019) |
| `ucur`, `vcur` | OSCAR L4 OC FINAL v2.0, 0.25°, daily (PO.DAAC) | `OSCAR_L4_OC_FINAL_V2.0` | Bonjean & Lagerloef (2002) |
| `uwnd`, `vwnd` | CCMP v3.1, 0.25°, 6-hourly, averaged to daily (PO.DAAC) | `CCMP_WINDS_10M6HR_L4_V3.1` | Mears et al. (2022) |

- **Donlon, C. J., Martin, M., Stark, J., Roberts-Jones, J., Fiedler, E. & Wimmer, W. (2012).**
  The Operational Sea Surface Temperature and Sea Ice Analysis (OSTIA) system.
  *Remote Sensing of Environment*, 116, 140–158.
  <https://doi.org/10.1016/j.rse.2010.10.017>
- **Boutin, J. et al. (2021).** Satellite-Based Sea Surface Salinity Designed for
  Ocean and Climate Studies. *Journal of Geophysical Research: Oceans*, 126,
  e2021JC017676. <https://doi.org/10.1029/2021JC017676>
- **Taburet, G. et al. (2019).** DUACS DT2018: 25 years of reprocessed sea level
  altimetry products. *Ocean Science*, 15, 1207–1224.
  <https://doi.org/10.5194/os-15-1207-2019>
- **Bonjean, F. & Lagerloef, G. S. E. (2002).** Diagnostic Model and Analysis of
  the Surface Currents in the Tropical Pacific Ocean. *Journal of Physical
  Oceanography*, 32(10), 2938–2954.
  <https://doi.org/10.1175/1520-0485(2002)032%3C2938:DMAAOT%3E2.0.CO;2>
- **Mears, C., Lee, T., Ricciardulli, L., Wang, X. & Wentz, F. (2022).** Improving
  the Accuracy of the Cross-Calibrated Multi-Platform (CCMP) Ocean Vector Winds.
  *Remote Sensing*, 14(17), 4230. <https://doi.org/10.3390/rs14174230>

### Training target

- **Lellouche, J.-M. et al. (2021).** The Copernicus Global 1/12° Oceanic and Sea
  Ice GLORYS12 Reanalysis. *Frontiers in Earth Science*, 9, 698876.
  <https://doi.org/10.3389/feart.2021.698876>
  — dataset ID `cmems_mod_glo_phy_my_0.083deg_P1D-m`; supplies both the 15-level
  temperature target and (Stage A only) the surface channels.

### Independent validation

- **INCOIS gridded ARGO** — `incois_argo_mnt_VAM` on the INCOIS ERDDAP /
  Live Access Server, 1° monthly variational analysis of Argo profiles,
  2004-01 onward. This is the in-situ product the problem statement names.
  <https://erddap.incois.gov.in/erddap/griddap/incois_argo_mnt_VAM.html>
  Method: **Udaya Bhaskar, T. V. S., Ravichandran, M. & Devender, R.**,
  *An operational Objective Analysis system at INCOIS for generation of Argo
  value added products* (INCOIS technical report, v2.0).
  <https://argo.ucsd.edu/wp-content/uploads/sites/361/2020/05/Incois_Argo_ObjectiveAnalysis_Ver2.0.pdf>
  *(Technical report, not a journal article — cite it as such.)*
- **Argo (2000).** Argo float data and metadata from Global Data Assembly Centre
  (Argo GDAC). SEANOE. <https://doi.org/10.17882/42182>
  The programme's standard acknowledgement is worth one line on the slide:
  these data are collected and made freely available by the international Argo
  project and the national programmes that contribute to it.
- **Roemmich, D. & Gilson, J. (2009).** The 2004–2008 mean and annual cycle of
  temperature, salinity, and steric height in the global ocean from the Argo
  Program. *Progress in Oceanography*, 82(2), 81–100.
  <https://doi.org/10.1016/j.pocean.2009.03.004>
  — our cross-check product, not the headline reference.
- **Troupin, C. et al. (2012).** Generation of analysis and consistent error
  fields using the Data Interpolating Variational Analysis (DIVA).
  *Ocean Modelling*, 52–53, 90–101.
  <https://doi.org/10.1016/j.ocemod.2012.05.002>
  — this is the citation behind **why we mask INCOIS at relative error ≤ 0.5**.
  DIVA's two published thresholds are 0.3 and 0.5, and SeaDataNet/EMODnet
  publish climatologies masked at them so that extrapolated cells are not
  displayed as observations. If anyone asks why we threw away the Persian Gulf
  and the Andaman Sea, this is the answer.

---

## 2. Method precedent — the "this has been done, here is how, here is what we add" slide

- **Ronneberger, O., Fischer, P. & Brox, T. (2015).** U-Net: Convolutional
  Networks for Biomedical Image Segmentation. *MICCAI 2015*, LNCS 9351, 234–241.
  <https://doi.org/10.1007/978-3-319-24574-4_28> (arXiv:1505.04597)
- **Su, H., Li, W. & Yan, X.-H. (2019).** Estimating Subsurface Thermohaline
  Structure of the Global Ocean Using Surface Remote Sensing Observations.
  *Remote Sensing*, 11(13), 1598. <https://doi.org/10.3390/rs11131598>
  — XGBoost on surface fields. The direct ancestor of **our gradient-boosting
  baseline**, which is the model our network has to beat and currently only ties.
- **Su, H., Jiang, J., Wang, A., Zhuang, W. & Yan, X.-H. (2022).** Subsurface
  Temperature Reconstruction for the Global Ocean from 1993 to 2020 Using
  Satellite Observations and Deep Learning. *Remote Sensing*, 14(13), 3198.
  <https://doi.org/10.3390/rs14133198>
  — ConvLSTM, i.e. the **temporal** answer to the same problem. Cite this on the
  future-work line, because it is exactly the axis we do not yet use.
- **Su, H. et al. (2021).** Predicting subsurface thermohaline structure from
  remote sensing data based on long short-term memory neural networks.
  *Remote Sensing of Environment*, 260, 112465.
  <https://www.sciencedirect.com/science/article/abs/pii/S0034425721001838>
  *(DOI not verified from the publisher page — link, or drop it and keep the
  2022 ConvLSTM paper, which makes the same point.)*
- **Feng, Z., Qi, J., Li, D., Xie, B., Sun, G., Yin, B. & Yang, S. (2025).**
  Attention-enhanced deep learning model for reconstruction and downscaling of
  thermocline depth in the tropical Indian Ocean. *Ocean Modelling*, 196, 102537.
  <https://doi.org/10.1016/j.ocemod.2025.102537>
  — **the closest regional precedent.** Same basin, same inputs (ADT, SST, wind),
  CNN with attention, thermocline depth rather than the full profile.
- **Estimating thermohaline structures in the tropical Indian Ocean from surface
  parameters using an improved CNN model (2023).** *Frontiers in Marine Science*,
  10, 1181182. <https://doi.org/10.3389/fmars.2023.1181182>
  *(Author list not verified — check the page before putting names on a slide.)*

---

## 3. Why it matters — the Disaster Management framing

The PS moved to the Disaster Management theme on 1 September 2026, so the
closing slide should connect the thermocline to cyclones rather than to
oceanography in the abstract.

- **Maneesha, K., Patnaik, K. V. K. R. K., Ganapathi, P. & Ratna, S. B. (2025).**
  Pre-requisite conditions for the intensification of pre-monsoon cyclones over
  the Bay of Bengal. *Scientific Reports*, 15, 33049.
  <https://doi.org/10.1038/s41598-025-05121-x>
  — upper-ocean heat content and the freshwater-stratified layer, not SST alone,
  set the intensification potential. That is the one-sentence case for why a
  *subsurface* product is a disaster-management product.

---

## 4. A slide that fits

Six lines, and nothing on it that we cannot defend:

> **Data** — OSTIA SST · CMEMS SMOS/SMAP SSS · C3S DUACS sea level · OSCAR
> currents · CCMP winds → GLORYS12V1 target (Lellouche et al. 2021)
> **Validation** — INCOIS gridded ARGO (Live Access Server), 24 matched months,
> masked at DIVA relative error ≤ 0.5 (Troupin et al. 2012); Roemmich & Gilson
> (2009) as cross-check
> **Method** — U-Net (Ronneberger et al. 2015); baselines after Su et al. (2019)
> **Regional precedent** — Feng et al. (2025), tropical Indian Ocean thermocline
> **Why subsurface** — Maneesha et al. (2025): heat content, not SST, gates
> Bay of Bengal intensification
> **Next** — temporal context, after Su et al. (2022)

---

## 5. What this slide must not say

`reports/CLAIMS.md` is the authority and it is stricter than this list. Two
traps specific to a references slide:

- Citing Su et al. or Feng et al. next to our numbers implies a comparison we
  have not run. Different basins, grids, depths and reference products —
  say "same problem, different setup", never "we outperform".
- Our own headline is the **held-out 2022 year**, and against the float
  products a day-of-year climatology is still closest. The references make the
  problem credible; they do not upgrade our result.
