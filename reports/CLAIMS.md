# What we can say, and what we cannot

Source material for the deck and the idea document. **Updated 5 September 2026,
after the held-out year was scored.** A slide built from anything older than
that is likely to be claiming at least one thing on the "cannot say" list — the
2022 result changed the headline.

Every number here regenerates: `python -m okeanos.report`,
`python -m okeanos.argo_final`, `python -m okeanos.variance`.

---

## The one-paragraph version

Seven surface channels from five satellite products reconstruct the temperature
profile at fifteen standard depths across the North Indian Ocean at 0.25°,
daily. **On a held-out year the reconstruction beats day-of-year climatology by
23% below the surface and 29% in the thermocline, and is level with gradient
boosting on both.** Its central latent representation compresses 24× — 768
channels to 32 — with no detectable penalty, under two different target
formulations. Against independent ARGO floats it scores at least as close as
the reanalysis it was trained on, though a roughness-matched control shows most
of that margin is its smoothness rather than skill.

---

## Numbers we can defend

### The held-out year — 2022, scored once, never tuned on

**This is the headline. Lead with it.**

| model | below-surface | thermocline |
|---|---:|---:|
| Climatology | 0.9040 | 1.3780 |
| Ridge | 0.8770 | 1.2570 |
| Gradient boosting | **0.6880** | 0.9920 |
| **U-Net, 3 seeds** | **0.6923 ± 0.0067** | **0.9788 ± 0.0166** |

- **vs climatology: +23.4% below-surface, +29.0% thermocline.** Safe, and the
  strongest thing we can say.
- **vs gradient boosting: level.** Below the surface GBM is ahead by 0.004
  (0.6 of the network's seed sd); in the thermocline the network is ahead by
  0.013 (0.8 sd). Neither is a difference. **Do not claim the network wins.**
- **It generalises**: validation 0.6830 → test 0.6923, a +1.4% gap. Small and
  in the expected direction, since the architecture was chosen on validation.

The thermocline advantage over gradient boosting was 3.5% on validation and is
1.3% here. It did not replicate at that size. Say so.

### The baseline ladder — Stage B, validation 2020–21, scored against GLORYS

| model | below-surface | thermocline |
|---|---:|---:|
| Climatology | 0.951 | 1.463 |
| Ridge | 0.871 | 1.245 |
| Gradient boosting | 0.689 | 1.009 |
| **U-Net (768)** | **0.6850 ± 0.0012** | **0.9762 ± 0.0093** |
| **U-Net (latent 32)** | **0.6830 ± 0.0018** | **0.9733 ± 0.0052** |

`±` is the standard deviation over three seeds. **The U-Net rows are the only
ones with a measured spread**; the baselines are single runs.

- vs climatology: **+27.6% below-surface, +33.2% thermocline**.
- vs gradient boosting: +3.5% thermocline — **but this is the number that did
  not replicate on 2022, where it fell to 1.3%.** Quote the held-out figure.
- These are *validation* numbers, kept for the architecture comparisons above.
  For any claim about how well the system works, use the held-out table.

### Against independent ARGO floats — 24 contemporaneous months, ARGO's 1° grid

| | below-surface | thermocline |
|---|---:|---:|
| Climatology | 0.965 | 1.326 |
| GLORYS (the training target) | 0.843 | 1.306 |
| GLORYS smoothed to the network's roughness | 0.800 | 1.247 |
| **U-Net (768), 3 seeds** | 0.7816 ± 0.0182 | 1.2017 ± 0.0243 |
| **U-Net (latent 32), 3 seeds** | **0.7764 ± 0.0095** | **1.1902 ± 0.0309** |

**Always show the smoothed row.** Under the roughness-matched control, about
73% of the below-surface gap and 54% of the thermocline gap closes. What
survives below the surface is 1.8 sem for the 768 model and 4.2 for latent-32;
the thermocline is 3.2–3.3 sem. Suggestive, not proven.

### The compact representation

- **768 → 32 channels, 24× narrower**, no detectable penalty under **both**
  absolute-temperature and anomaly targets. Architecture effect 0.3 sem,
  interaction 0.6–0.8 sem.
- **3,584 floats per day** against the input's 170,387 — **47.5×**.
- The skips are load-bearing: zeroing them at a **bit-identical parameter
  count** costs 8.0% (0.6850 → 0.741, 32 sd).

### Honest limitations, better said by us than found by a judge

- The reconstruction reproduces GLORYS's **basin-scale** variability (spatial
  sd ratio 0.86–1.05) but only **~half its grid-scale structure** (0.46–0.55 in
  the upper ocean, 0.20–0.33 below 300 m), and its day-to-day variability falls
  from 0.95 near the surface to **0.42 at 1000 m**.
- Skill is near-trivial at 0 m (the SST input nearly determines it), genuinely
  useful at 50–200 m, and looks good below 500 m partly because variance is low.
- The thermocline metric is **8× noisier across seeds** than the below-surface
  one (sd 0.0093 vs 0.0012).
- Scores against ARGO are **15× noisier across seeds** than scores against
  GLORYS (0.0179 vs 0.0012).

---

## Sentences that will not survive scrutiny

Each of these was true-looking at some point in the last week. None is
supportable now.

| do not say | why | say instead |
|---|---|---|
| "Beats the reanalysis against independent floats" | ~73% of the below-surface margin is smoothness; a roughness-matched GLORYS closes most of it | "Scores at least as close to the floats as the reanalysis, with part of that margin attributable to lower grid-scale variability" |
| "Average pooling improves the model" | **Withdrawn.** Measured against one control run that turned out to be the worst of three on the thermocline; against the mean the margin is 0.1 sd | nothing — the arm is not established |
| "Our U-Net beats gradient boosting" | On the **held-out year** GBM is ahead below the surface by 0.6 sd and the network ahead in the thermocline by 0.8 sd — neither is a difference | "Level with gradient boosting on the held-out year; both beat the baselines by a wide margin" |
| "The reconstruction resolves mesoscale features" | It produces about half GLORYS's grid-scale gradient | "Reconstructs basin-scale structure; does not resolve eddy-scale variability" |
| "Our 32-channel embedding contains the ocean state" | With the skips removed so the latent is the only path, it scores 0.709 and loses to gradient boosting | "Learns a 32-channel central latent while retaining high-resolution skip pathways for spatial detail" |
| "We compressed the ocean representation 24×" | Same reason — the skips carry information around the bottleneck | "Compressed the **central latent** representation 24×" |
| "The compact model is smaller" | latent-32 has **more** parameters — 16,339,487 vs 16,288,767; the 1×1 projections cost more than the narrowing saves | "Compressed the representation, not the parameter count" |
| "Deep learning is necessary for this problem" | On 2022 gradient boosting matches the network on both aggregates — and it receives latitude, longitude and annual harmonics the network never sees | "Both the convolutional model and gradient boosting beat the baselines substantially; on equal footing they are level, and the feature asymmetry favours the baseline" |
| "The limit is the information in the surface fields" | Not established. Five levers were tested; feature representation, temporal context and loss design were not | "Changing the target formulation alone is unlikely to address the current ceiling" |
| any single-run margin | seed spread is 0.0012 below-surface, 0.0093 thermocline, 0.0179 against ARGO | quote the mean and spread of three seeds |

---

## The experimental narrative

Worth telling in this order, because each step earns the next:

1. **Real satellite inputs, not the reanalysis.** Five products, seven channels,
   all 13 years. GLORYS is the training target only.
2. **The baseline ladder.** Climatology → ridge → gradient boosting → U-Net.
   A model that cannot beat day-of-year climatology has learned nothing.
3. **The compact latent.** 768 → 32 with no detectable penalty — and crossed
   with the target formulation, so it is not an artefact of predicting absolute
   temperature.
4. **What the latent does not do.** Removing the skips at identical parameter
   count costs 8%; the compact representation is not a complete description.
5. **Independent validation.** ARGO floats, 24 contemporaneous months.
6. **The control we ran on ourselves.** Roughness-matched GLORYS, to test
   whether our apparent advantage was smoothness. Most of it was.
7. **One held-out year, scored once.** 2022 — and it says the network and
   gradient boosting are level, which is reported rather than buried.

Steps 6 and 7 are what distinguish this from a project that reports a good
RMSE. Lead with them in questions.

---

## Provenance

| claim | file | regenerate |
|---|---|---|
| **held-out 2022** | **`reports/held_out_2022.md`** | `python -m okeanos.report` |
| baseline ladder (validation) | `reports/baseline_comparison.md` | `python -m okeanos.report` |
| ARGO + roughness control | `reports/argo_final_table.md` | `python -m okeanos.argo_final` |
| structure retained | `reports/variance_diagnostic.md` | `python -m okeanos.variance` |
| every scored run | `results/history.jsonl` | append-only |
| why each choice was made | `docs/DECISIONS.md` | — |
