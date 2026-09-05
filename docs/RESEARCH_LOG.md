# Research log

A running record of what was tried, what was found, and why each decision was
made. Written to be read later by someone assembling a report or paper: numbers
here are measured, not estimated, and where something was assumed it says so.

Chronological within each section. Entries dated by UTC.

---

## 1. Problem and framing

**Task.** Reconstruct the three-dimensional temperature field of the North
Indian Ocean from surface observations alone.

| | |
|---|---|
| Domain | 5–30 °N, 45–105 °E |
| Resolution | 0.25°, daily |
| Grid | 101 × 241 = **24,341 cells** |
| Targets | 15 depth levels, 0 → 1000 m |
| Inputs | 5 surface channels (Stage A); 7 planned (Stage B, adds winds) |
| Training target | GLORYS12V1 reanalysis |
| Splits | train 2010–19 · val 2020–21 · test 2022 |

**Why the problem exists.** Subsurface temperature is measured almost entirely
by ARGO floats — sparse in space and time. Satellites observe continuously but
only the surface. The premise is that surface fields carry subsurface
signatures through thermocline displacement, mesoscale eddies and vertical
mixing, and that a network can learn that mapping.

**Stage A vs Stage B.** GLORYS contains both the surface fields and the depth
profile, so one download yields inputs and targets together. That is *Stage A* —
scaffolding, and **scientifically circular**, because a model reanalysis is
predicting itself. *Stage B* replaces the inputs with genuine satellite products
(OSTIA, SMAP/SMOS, DUACS, OSCAR, CCMP - named by the PS as revised on
1 September 2026), keeping GLORYS only as the target. **Only Stage B is
presentable.** Everything below is Stage A unless stated.

---

## 2. Findings

### 2.1 The 0 m target is the SST input (2026-08-28)

Ridge regression scored **RMSE exactly 0.000 and correlation exactly 1.000 at
0 m**. That is not skill.

Verified directly: `X[:, 0]` (SST) is **bit-identical** to `Y[:, 0]` (0 m
temperature), `max|difference| = 0.0`. Both come from GLORYS `thetao` at its
shallowest level (0.494 m) — the SST channel is `thetao.isel(depth=0)`, and the
0 m target selects the nearest level, which is the same one.

**Consequence.** Every model is handed one of fifteen levels for free, and any
mean across depths is inflated by it. A model perfect at the surface and useless
everywhere else would still post a respectable aggregate.

**Handling.** Metrics now report three aggregates: all-levels (retained for
completeness), **below-surface** (excludes 0 m — use this for comparison), and
**thermocline** (50–200 m). A regression test asserts a model correct only at
the surface scores as useless.

**Carries into Stage B.** SST will come from OSTIA, a separate product, so the
identity breaks — but OSTIA and GLORYS SST remain very highly correlated
(GLORYS assimilates satellite SST), so the 0 m level stays near-trivial. Report
it separately there too.

### 2.2 Validity is depth-dependent (2026-08-28)

The surface land mask marks **12,038 of 24,341 cells (49.5%) as ocean**. But
data availability falls with depth as the sea floor rises:

| Depth | Valid ocean cells |
|---:|---:|
| 0 m | 100% |
| 100 m | 83.3% |
| 500 m | 78.8% |
| 1000 m | 75.9% |

**Consequence.** A two-dimensional mask is insufficient. Roughly a quarter of
surface-ocean cells have no target at 1000 m. Any loss or metric that masks only
in (lat, lon) silently trains on and scores against absent data.

**Handling.** The loss and all metrics test validity per level, not once in 2-D.

### 2.3 Variability peaks in the thermocline — and so does error

From the processed archive (2010, ocean cells only, 40 days sampled across the
year):

| Depth | Mean (°C) | s.d. (°C) |
|---:|---:|---:|
| 0 m | 28.69 | 1.81 |
| 30 m | 28.21 | 1.80 |
| 50 m | 27.46 | 2.04 |
| **75 m** | 24.88 | **2.44** |
| **100 m** | 23.36 | **2.49** ← peak |
| 125 m | 19.43 | 2.19 |
| 200 m | 15.77 | 1.70 |
| 500 m | 10.86 | 1.18 |
| 1000 m | 7.21 | 0.98 |

Temperature falls monotonically 28.7 → 7.2 °C, with the sharp gradient between
75 and 200 m. **Variability peaks at 100 m (s.d. 2.49 °C) and decays to
0.98 °C at 1000 m** — a 2.5× range across the column.

Compare against §2.4: every model's error also peaks at 100–125 m. The models
are not failing at some arbitrary depth; they are failing where the variance
is. This is why deep-level RMSE looks flattering — see the open question in §5.

**This is the core scientific result so far:** the thermocline is simultaneously
where the signal lives, where every model is weakest, and where the operational
value sits (upper-ocean heat content for cyclone intensification; thermal
structure driving fish aggregation). Surface levels are near-trivial because SST
gives them away; deep levels are easy because they barely vary.

### 2.4 Baseline ladder (2026-08-29, train 2010–19 · val 2020–21)

Final scoring, on the complete archive. All three models were re-run together
after the last year landed, so nothing here mixes evaluation sets.

| Model | Below-surface RMSE | r | Thermocline RMSE | r | vs climatology |
|---|---:|---:|---:|---:|---:|
| Climatology | 0.962 | 0.858 | 1.473 | 0.763 | — |
| Ridge | 0.829 | 0.872 | 1.252 | 0.808 | +13.7% |
| Gradient boosting | **0.606** | **0.935** | **0.933** | **0.900** | **+37.0%** |

**Why ridge and GBM get lat/lon/day-of-year.** Climatology has location and
day-of-year for free. Giving the regressors only the surface channels would have
handicapped them and flattered whatever came next. Both receive the same five
surface channels *plus* latitude, longitude and annual harmonics.

**The bar for the network is 0.606, not 0.962.** Beating climatology proves
little — it uses no surface information at all. Beating gradient boosting on
identical inputs is the claim that matters.

### 2.5 Baselines strengthen as the archive grows, and ridge stops learning

Two things fall out of scoring the whole ladder at every archive size rather
than only at the end. Every figure below is one line of `results/history.jsonl`,
all against the same held-out val 2020–21.

| Train years | Climatology | Ridge | Gradient boosting | GBM vs climatology |
|---:|---:|---:|---:|---:|
| 4 (2010–13) | 1.042 | 0.838 | 0.637 | +38.9% |
| 5 (2010–14) | 1.019 | 0.834 | 0.626 | +38.5% |
| 8 (2010–17) | 0.969 | 0.831 | 0.613 | +36.7% |
| 10 (2010–19) | 0.962 | 0.829 | 0.606 | +37.0% |

*(Below-surface RMSE, °C. Thermocline follows the same shape:
1.590 → 1.550 → 1.480 → 1.473 for climatology, 0.984 → 0.964 → 0.942 → 0.933
for GBM.)*

**A climatology built from more years is a harder baseline**, so the headline
improvement *shrank* as the archive grew — +38.9% at four training years,
+37.0% at ten — even though the model itself got better at every step. The
ten-year figure is the honest one, and it is why every model is re-scored
together before any number is quoted: a percentage measured against an early
baseline flatters the model by roughly two points.

**Ridge converged; gradient boosting did not.** Ridge moved 0.838 → 0.834 →
0.831 → 0.829, a total of 0.009 °C across six additional years. It saturated
long before the data ran out. Gradient boosting kept improving on *identical*
inputs (0.637 → 0.606, and still falling at the last step). More data does not
help a linear map because the residual it leaves is not linear — which locates
the remaining signal in the non-linearity rather than in sample size.

**What neither baseline can see.** Both predict every cell independently from
that cell's own surface values. Neither has any access to spatial structure, so
eddies, fronts and the horizontal shape of a thermocline displacement — the
mechanisms the problem statement names — are invisible to them by construction.
That is the specific gap a convolutional model exists to exploit, and it is now
an empirical argument rather than an assumption: the non-linear per-cell model
found real signal the linear one could not, and a spatial model has a further
class of structure available that neither of them could use.

*(An earlier two-year measurement, climatology 1.146 / 1.769, is recorded here
from before `results/history.jsonl` existed. It is consistent with the trend but
cannot be regenerated, so nothing is quoted from it.)*

### 2.6 Sea-level anomaly is the second most informative input

Gradient-boosting feature importance, averaged over depth levels:

| Feature | Importance |
|---|---:|
| sst | 0.327 |
| **sla** | **0.221** |
| lon | 0.182 |
| sss | 0.100 |
| lat | 0.099 |

SLA ranking second is physically meaningful rather than incidental: sea-surface
height responds to thermocline displacement, which is exactly the mechanism the
project claims to exploit. This is empirical support for the premise, from a
model that was given no physics.

### 2.7 The target grid is an exact subset of the source (2026-08-28)

GLORYS is 1/12°; the target is 0.25° — exactly 3×. Measured on the real file:
`max|source[::3] − target| = 0.0` on **both** axes; source and target share
endpoints.

**Consequence.** Linear interpolation at points that coincide with source points
returns those values unchanged: `.interp()` was computing an identity at great
cost. Replacing it with integer indexing is numerically identical, and took the
build from *exhausting 7.3 GB of RAM* to **15 seconds**.

A second reason to prefer indexing emerged while testing: when a source axis
ends a hair below its target endpoint through accumulated float error,
`.interp()` emits NaN along the domain edge. Indexing does not.

---

### 2.8 ARGO is on both sides of the experiment (2026-09-01)

Reading the salinity product's methodology to settle the training-window
question turned up something larger, which has nothing to do with the window.

**The recommended SSS input assimilates in-situ salinity.** Not only before
2010 — in every year. The optimal interpolation blends SMOS and SMAP retrievals
with *"in situ salinity measurements"*, which for this era means Argo floats and
thermosalinographs. So Argo is inside one of our input channels.

**And the training target assimilates Argo too.** GLORYS12V1's own description:
*"Along track altimeter data (Sea Level Anomaly), Satellite Sea Surface
Temperature, Sea Ice Concentration and In situ Temperature and Salinity vertical
Profiles are jointly assimilated."* From 2004 onward, in-situ T/S profiles are
overwhelmingly Argo.

**Consequence for Gap 2.** The problem statement asks twice for validation
against *independent ARGO observations*, and names GLORYS as the training
target. Those two recommendations are in tension with each other: a model
trained on an Argo-assimilating reanalysis, using an Argo-assimilating salinity
input, cannot be *fully* independent of Argo when scored against Argo.

**How much does this actually matter?** Less than it first sounds, and the
honest framing is a gradient rather than a binary:

- Held-out GLORYS years are **not independent at all** — same product, same
  assimilation, target predicting itself.
- ARGO validation is **substantially more independent** — a different
  instrument, different processing, different error structure, and the model
  never sees a profile directly.
- It is **not fully independent**, because both the target and one input carry
  Argo information that has been through an assimilation system.

That is still a large improvement and worth building. What it forbids is the
sentence "validated against fully independent observations" without
qualification.

**This is not our error to fix — it is the PS's own recommendation set — but it
is ours to disclose.** Saying it first is the difference between a submission
that looks rigorous and one that looks naive when a reviewer asks what GLORYS
assimilates.

**Worth investigating for Track E:** whether a genuinely independent subset
exists — Argo profiles outside the reanalysis assimilation window, or delayed-
mode profiles that post-date the GLORYS production cut-off. If one does, it
gives a clean number to quote alongside the qualified one.

---

### 2.9 Two grid conventions, and why the target grid is 101 x 241 (2026-09-01)

The problem statement fixes the domain (5-30 N, 45-105 E) and the resolution
(0.25 deg). **It does not fix the grid.** Two readings satisfy it:

| | points | first latitude | reading |
|---|---:|---:|---|
| **Node** | 101 x 241 | 5.000 | the domain bounds, inclusive, every 0.25 deg |
| **Cell** | 100 x 240 | 5.125 | 0.25 deg *cells* tiling the domain, labelled by centre |

`grid.py` has used the node reading since the beginning, inherited from GLORYS
without anyone recording that a choice had been made. `CLAUDE.md` even called
the result "24,341 cells", which is the wrong noun - they are nodes.

#### What the products actually do

Every source was opened and its axes read, rather than inferred from its stated
resolution. That distinction earned its keep: DUACS is 0.25 deg, the same step
as our grid, and still does not land on it.

| product | native step | convention | on the node grid |
|---|---:|---|---|
| GLORYS (target) | 1/12 deg | **node** | exact, stride 3 |
| OSCAR (currents) | 0.25 deg | **node** | **exactly 101 x 241** |
| CCMP (winds) | 0.25 deg | cell | half-cell offset |
| DUACS (SLA) | 0.25 deg | cell | half-cell offset |
| OSTIA (SST) | 0.05 deg | cell | half-cell offset |
| SSS | 0.125 deg | cell | half-cell offset |

**Two node, four cell.** The split is not arbitrary: an L4 satellite analysis
reports the *mean over a cell*, so labelling it by the cell centre is the honest
thing to do, while GLORYS and OSCAR carry values at grid points. A global check
makes the offset concrete - solving `-89.875 + 0.25k = 5.00` gives k = 379.5, so
the latitude 5.00 does not exist anywhere in the DUACS product.

**Every offset is exactly half a cell**, which matters more than the count. No
source needs irregular resampling onto either candidate: each is an identity, an
exact stride, or an equal-weight midpoint average. The gap between the two
options is therefore much narrower than "two versus four" suggests.

#### The measurement that settled the target question

The standing worry against the cell grid was that GLORYS would have to be
averaged rather than subsampled, and that smoothing the *target* would remove
variance and inflate every skill number. Measured on five real days, 1.5 M
cells, comparing decimation against a 3 x 3 block mean:

| | |
|---|---:|
| RMS difference | 0.065 degC |
| mean absolute difference | 0.028 degC |
| 99th percentile | 0.266 degC |
| maximum | 2.55 degC |
| **variance retained under averaging** | **0.9987** |

**The worry was wrong.** Averaging removes 0.13% of the variance - far too
little to flatter a model whose below-surface RMSE is 0.599 degC. That argument
is retired, and it had been the main one carrying the node grid.

#### The decision, and what actually carried it

**Node, 101 x 241.** Two reasons survive scrutiny:

- **OSCAR lands on it exactly.** This was the surprise. Every other satellite
  input is cell-centred and the assumption was that OSCAR would be too; opening
  it showed a subset of precisely 101 x 241. Assuming would have got it wrong.
- **The target gets a symmetric stencil.** On the node grid, GLORYS coarsens by
  a 3 x 3 block centred on the target point. On the cell grid the block is
  asymmetric, because 1/12 deg does not divide a 0.25 deg cell into a
  centre-aligned set. For the field every metric is computed against, symmetry
  is worth more than it is for an input.

**What the cell grid would have bought**, recorded so the trade is legible
later: DUACS and CCMP would pass through as *identity* - native values,
untouched - and SLA is the second most informative feature we have. That is a
real advantage and this was a close decision, not an obvious one.

**What did not decide it:** that the code already used 101 x 241. Thirteen
ingested years and a trained model are a cost, not an argument, and the cost was
explicitly set aside before choosing.

#### Confirmed on full years (2026-09-02)

The decision above rested on five consecutive days in June. The rebuild lets it
be checked against complete years, comparing `data/processed` against the
retained `data/processed_v1_decimated` on twelve days spread across each year:

| | 5-day sample (June) | 2010, full year | 2013, full year |
|---|---:|---:|---:|
| RMS difference | 0.065 | **0.055** | **0.055** |
| mean absolute | 0.028 | **0.026** | **0.025** |
| maximum | 2.55 | 3.14 | 3.40 |
| variance retained | 0.9987 | **0.9996** | **0.9996** |

The sample slightly *overstated* the difference, which is what you would expect:
June is peak stratification and eddy season in this basin, and a full year
averages quieter months in. The maximum is larger simply because twelve days
spread across a year sample more fronts than five consecutive ones.

**Variance retained is 0.9996 on real years.** The concern that averaging the
target would flatter the model by removing variance is now closed at four
decimal places rather than three.

#### Choosing the coverage threshold (2026-09-02)

Block averaging makes any cell with one wet source point finite, which would be
decimation again for exactly the coastal cells where it is least defensible. The
threshold was chosen by measuring, on one real day, what each rule does to the
ocean mask:

| rule | ocean | vs the old centre-point mask |
|---|---:|---:|
| centre point only (the old rule) | 49.46% | — |
| >= 1 of 9 | 50.97% | +368 cells |
| >= 3 of 9 | 50.29% | +204 cells |
| **>= 5 of 9 (adopted)** | **49.58%** | **+30 cells** |
| >= 7 of 9 | 48.77% | -166 cells |
| >= 9 of 9 | 47.72% | -423 cells |

A majority rule is the one with a physical argument behind it - a cell's value
should be the mean of a majority of its own area - and it happens to land within
30 cells of 24,341 (0.12%) of the mask we already had. So the better-justified
rule costs nothing in comparability: the evaluation denominator is effectively
unchanged.

Those distinctive values are also the diagnostic. `scripts/ingest_watch.py`
checks the ocean fraction on every cycle, because each way this can go wrong
produces perfectly plausible arrays and the percentage is the only cheap signal
that separates them. Confirmed at 49.58% on the first rebuilt year.

#### A separate decision the measurement forced

The same numbers condemn *decimation*. Taking every third GLORYS point discards
eight of every nine cells and aliases sub-grid structure - at fronts it picks a
value that is not representative of the cell, which is where the 2.55 degC
maximum comes from. A 3 x 3 block mean is the correct coarsening and is cheap;
the original memory blow-up came from `.interp()` materialising a year, not from
block means.

**Coarsening moves to block averaging.** This changes the target by 0.065 degC
RMS, so every model must be re-scored together afterwards - the numbers before
and after are not comparable, exactly as when a new year of data landed.

#### The general lesson, twice paid for

Both errors corrected today came from reasoning about a dataset instead of
opening it: asserting DUACS no longer published 0.25 deg (true of a different
product), and assuming resolution parity implied grid alignment (false for four
of six sources). A test had even pinned the first error in place by asserting
the wrong thing about a synthetic axis.

**Open the dataset. Resolve the DOI. Read the axes.** Each check cost under a
minute and each overturned a conclusion.

---

### 2.10 What the skip connections carry, and what the embedding alone supports (2026-09-02)

The problem statement is named for "compact satellite embeddings". A U-Net has
a bottleneck, so the word is available for free — which is exactly why it is
worth checking whether it is earned.

Two facts made the naive experiment unsound, and both were established before
any GPU time was spent.

**The bottleneck was not compact.** 5 × 101 × 241 = 121,705 input floats
against 768 × 7 × 16 = 86,016 at the bottleneck is **1.41×**. Level 0 is
actually 11× *larger* than the input — the network expands before it contracts,
which is ordinary for a U-Net and fatal to the word "compact". A 32-channel
projection gives 3,584 floats, or **34×**.

**And the bottleneck is not the only path.** Skip connections carry
full-resolution encoder features straight to the decoder, so a narrow
bottleneck can simply be routed around. The overfit-one-batch gate showed this
in six minutes:

| arm | latent | skips | overfit | drop |
|---|---|---|---|---|
| A | 768 ch | on | passed | 12.0× |
| B | 32 ch | on | **passed** | 12.3× |
| C | 32 ch | **off** | **failed** | 3.9× |

Arm B memorises as well as the full-width control through a bottleneck 24×
narrower. So "no skill lost" from arm B would have been ambiguous between *the
state compresses* and *the bottleneck was never load-bearing* — and the second
is what the gate says.

Note also that `latent_channels` **adds** parameters, 16.34M against 16.29M:
the projection is two 1×1 convolutions laid on top. It is an information
constriction, not a capacity cut, and describing the run as a regularisation
experiment would have recorded the wrong mechanism.

#### The full runs

60 epochs each, T4, everything but the bottleneck frozen, scored from `best.pt`:

| arm | latent | skips | below-surface | thermocline | best epoch | val |
|---|---|---|---:|---:|---:|---:|
| A | 768 ch | on | 0.589 | 0.884 | 8 | 0.11333 |
| B | 32 ch | on | 0.593 | 0.888 | 5 | 0.11409 |
| C | 32 ch | **off** | 0.709 | 1.049 | 24 | 0.15483 |

Arm B costs 0.7%, inside the epoch-selection noise, confirming the gate's
prediction on the full problem.

**Arm C places the embedding on the baseline ladder**, which is the sentence
this project could not previously say:

| | below-surface |
|---|---:|
| climatology | 0.951 |
| ridge | 0.819 |
| **embedding alone (arm C)** | **0.709** |
| gradient boosting | 0.592 |
| full U-Net | 0.589 |

3,584 floats per day, 34× compression, no path to the decoder except through
the latent — better than a linear model, worse than gradient boosting. **The
A−C gap of 20% is a direct measurement of how much the skip connections
carry**, a quantity we had never measured.

#### An unplanned finding about overfitting

Arm C's validation bottoms at **epoch 24**; the control at 8, arm B at **5**.
The information constriction genuinely delays overfitting — but only in the arm
where it is load-bearing. Arm B overfits *faster* than the control, which is a
tidy independent confirmation that its bottleneck does nothing.

This matters for §6.4: the model is not merely training too long, it is
overfitting from very early, and the one intervention that measurably delayed
it was constraining information flow rather than adding dropout or decay
(which moved the floor ~1%).

#### The caveat that must travel with the structure analysis

`okeanos.embedding` finds, in both arms, a principal component whose annual
harmonic explains r² > 0.8, and components correlating with basin-mean D20 at
0.54–0.65. That is real ocean structure in the latent.

**It does not show the model uses it.** Arm B's latent carries the same
structure and is provably ignored — the decoder reaches the same answer through
the skips. Correlating a latent with the thermocline shows the latent
*contains* thermocline information; only arm C's reconstruction shows the
information is *used*. Any claim built on the structure analysis alone is
weaker than it sounds.

## 3. Method and engineering decisions

### 3.1 Split the download by variable role

Only `thetao` needs the full water column; the other four are *surface* inputs.
Requesting all five at all depths fetched 145 field-slices per day where 40
would do. Measured on a 3-day probe over the full domain:

| | slices/day | 3-day probe | per year |
|---|---:|---:|---:|
| Combined request | 145 | 189 MB / 399 s | 23.0 GB, 13.5 h |
| Split request | 40 | 52 MB / 101 s | **6.3 GB, 3.4 h** |

3.6× less data, 4× less wall time.

### 3.2 Stream the ingest

Holding thirteen raw years at once needs ~82 GB. Processing each year as it
lands — download, build, free the raw — keeps peak usage to one raw year
(~5.9 GB) plus the processed arrays (678 MB/year). Also means an interrupted run
keeps everything already finished.

### 3.3 Block the build in time

After depth selection a year is 365 × 15 × 301 × 721 float32 ≈ **4.75 GB**, and
`xarray.interp()` materialises it. On a 7.3 GB machine with ~1.5 GB free that is
fatal. Processing 30 days at a time into a memory-mapped `.npy` bounds peak
memory at ~391 MB.

### 3.4 One process per year

A single long-lived ingest grew to **~5.9 GB committed**, drove free memory to
**0.2 GB**, and thrashed. The allocations are inside the download toolbox, so
freeing them directly is not available; ending the process with the year is.
Each year now runs in a child process.

**Correction (2026-08-29).** The first diagnosis said the growth was *across*
years rather than within one. That was wrong. A single isolated worker reached
**5.5 GB committed at 49% through one year** — comparable to what the shared
process reached across roughly two and a half. The accumulation is dominated by
within-year growth.

Isolation is still correct: it caps the ceiling at one year's worth instead of
thirteen. But it treats the symptom. If a single year ever exhausts the commit
limit, the real fix is requesting each year in monthly chunks, which would bound
memory within the year as well as between years.

### 3.5 Front-load a validation year

`--all` runs chronologically, which puts the validation years last — meaning no
out-of-sample score until the entire span finishes. Ordering the ingest
`2010, 2020, 2011, 2012, 2021, …` made a scoreable baseline available in hours
instead of a day.

### 3.6 Measured throughput

| | |
|---|---|
| Per year | ~45 m (profile ~37 m + surface ~7 m + build ~3 m) |
| Raw per year | 5.9 GB (5.3 GB profile + 0.6 GB surface) |
| Processed per year | 678 MB |
| CMEMS delivery | 1.6-2.5 MB/s |
| Link capacity | **>= 11.3 MB/s** |

**Correction, 2026-09-02.** This section previously recorded the link as
~1.3 MB/s and concluded: *"Parallel downloads would not help: the connection,
not the server, is the limit."* That was wrong, and it shaped planning for
several days - it is why the ingest was run strictly serially and why the
PODAAC fetcher (SS3.9) was given a deliberately timid four workers.

The measurement that settled it was incidental. Uploading the 7.9 GB Kaggle
dataset sustained **11.3 MB/s** across twelve 508 MB files, in the same session
in which Copernicus was delivering GLORYS at 1.6-2.5 MB/s. The connection was
never saturated; the provider was simply slower than it.

The cost of the error was mostly in estimates. The upload was predicted at
1.5-2 hours from the 1.3 MB/s figure and took **12 minutes** - an 8x
overestimate. The 300 GB PODAAC figure in SS3.9 was likewise quoted at ~64
hours; at true link speed it would be nearer 8, which weakens the *timing*
argument for OPeNDAP while leaving the real one untouched: 300 GB transferred
to keep 150 MB is wasteful however fast the pipe is, and the domain is 2.3% of
each granule.

What is still unmeasured is raw download capacity against a fast server, so the
defensible claim is "the link does at least 11.3 MB/s in one direction and
CMEMS is slower than that", not a download ceiling. The practical consequence
is that **concurrency is worth testing** wherever a provider serves many small
objects - which is exactly the Stage B OPeNDAP path, 4,749 requests of a few
hundred KB each.

### 3.7 Why the record starts in 2010, and how the split is drawn

The obvious question a judge asks: GLORYS runs from 1993 and OSTIA from 1982, so
why train on only ten years (2010–2019) when far more history exists?

**Because Stage B — the presentable configuration — can only exist where every
satellite input exists simultaneously, and satellite salinity is the binding
constraint.** Input-product start dates:

| Input | Product | Record starts |
|---|---|---:|
| SST | OSTIA | 1982 |
| SLA | DUACS altimetry | 1993 |
| Currents | OSCAR L4 v2.0 | 1993 |
| Winds | CCMP v3.1 | 1993 |
| **SSS** | **SMOS / SMAP** | **2010 / 2015** |

A complete Stage-B input day requires all five products. SST reaching back to
1982 buys nothing without a salinity field to pair with it, so the earliest the
full stack can begin is set by salinity: **SMOS, ~2010**. Starting the record in
2010 is therefore not a convenience — it is the first year Stage B is even
constructible.

> **Checked, and the answer closes the question (2026-09-01).** The salinity
> product the revised PS recommends —
> `cmems_obs-mob_glo_phy-sss_my_multi_P1D`, from
> `MULTIOBS_GLO_PHY_S_SURFACE_MYNRT_015_013` — does report 11,672 daily steps
> from 1993-01-01, seventeen years before SMOS existed. Its own description
> explains how: a *"multivariate optimal interpolation algorithm that combines
> sea surface salinity images from ... SMAP and ... SMOS ... **with in situ
> salinity measurements** and satellite SST information."*
>
> So the pre-2010 years contain **no satellite salinity at all** — there was
> none to contain. They are an in-situ-and-SST reconstruction wearing the name
> of a satellite product. Feeding them to a model as the "satellite SSS"
> channel would be precisely the silent compliance loss this project keeps
> guarding against, and on a far larger scale than ERA5 would have been.
>
> **The window stays at 2010.** The original reasoning — SMOS is the binding
> constraint — turns out to be right, but it was right by luck: it reasoned
> from instrument launch dates without checking what the product does with the
> years before them.

Two secondary reasons reinforce the choice rather than drive it:

- **The target caps the span below the premise anyway.** GLORYS12V1 is ~1993 on,
  not forty years — the "decades of data" intuition overshoots what the *target*
  offers regardless of inputs.
- **Ingest is bandwidth-bound (§3.6).** Ten training years is ~18 h of download
  on this link; the full GLORYS span would be days. A faster connection scales
  this down almost linearly — the limit is local, not server-side — so the
  window could be widened cheaply once salinity coverage, not bandwidth, is the
  question.

**How the boundaries are drawn** (`grid.SPLITS`): train 2010–2019, val 2020–2021,
test 2022 — chronological, no overlap. The split is by time because adjacent days
are near-identical and a shuffled split leaks (§1). The most recent year is held
out as the test set so the reported number answers the operational question —
predict the ocean state we have *not* seen yet — rather than interpolating within
seen years.

---

### 3.8 The rebuild run, and what a provider outage costs (2026-09-02)

Recorded because the first ingest's "13 years in 10h 17m" is the number people
quote, and it was a run where nothing went wrong.

**Per-year timing**, block-averaged rebuild, unattended:

| year | wall time |
|---|---:|
| 2010 | 62 min |
| 2011 | 62 min |
| 2012 | 70 min (leap year, 366 days) |
| 2013 | 63 min |

So ~63 min a year against the first ingest's ~47. The 0.2 deg edge margin adds
about 2% more cells and cannot explain it; the difference is download
throughput on the day, which is the binding constraint (§3.6).

**The outage.** From 05:44 to roughly 06:18 UTC the Copernicus authentication
service was unreachable. Every request failed with
`CouldNotConnectToAuthenticationSystem`, and it was demonstrably their side:
GitHub, the auth endpoint and the CloudFerro S3 bucket all answered normally on
direct test minutes later.

**It cost two years and about 90 minutes.** 2014 and 2015 exhausted their
retries and were abandoned mid-pass. Nothing was corrupted - a year is complete
and verified or it does not exist, because downloads rename only after
verification and `X_<year>.npy` is written last - but the pass has to be run
twice.

**The retry policy was the wrong size and nobody had checked.** Five attempts on
a 30-second doubling base spans about seven and a half minutes of waiting. That
is fine for a dropped connection and useless against a service outage, which is
the failure mode that actually happens on a multi-hour unattended job. Widened
to seven attempts with the delay capped at ten minutes: ~26 minutes of waiting,
which covers what was observed. The cap matters as much as the count - uncapped
doubling makes the last gaps hours long, which is its own kind of hang.

**Worth knowing for planning:** an abandoned year is cheap to retry only if its
raw files survived. 2014 lost only its *surface* file, and its 5.8 GB profile
was already downloaded and renamed, so the retry costs ~0.9 GB rather than
~6.3 GB. `fetch()` verifies and skips what is already on disk.

---

### 3.9 PODAAC has no subsetting, so Stage B goes through OPeNDAP (2026-09-02)

The three Copernicus products subset server-side: `copernicusmarine.subset`
takes a bounding box and sends back only the North Indian Ocean. **PODAAC does
not.** OSCAR and CCMP are published as global daily granules and the only
advertised download is the whole file.

Measured on 2026-09-02, one granule of each:

| | per granule | 13 years | at ~1.3 MB/s |
|---|---:|---:|---:|
| OSCAR L4 v2.0 | 31.71 MB | ~150 GB | ~32 h |
| CCMP v3.1 | 31.91 MB | ~151 GB | ~32 h |
| **both** | | **~300 GB** | **~64 h** |

The domain is 24,341 cells of a 1,036,800-cell global grid — **2.3%** — so that
is 300 GB transferred to keep about 150 MB, and longer than the entire GLORYS
ingest for two of seven channels.

Both collections advertise an **OPeNDAP** endpoint, and Hyrax applies an index
constraint before sending anything:

| | whole granule | constrained | ratio |
|---|---:|---:|---:|
| OSCAR, `u` + `v`, our box | 31.71 MB | 332 KB | **96×** |

That puts the PODAAC half of Stage B at roughly **5 GB rather than 300 GB**.
The transfer is then no longer bandwidth-bound — each request is a few hundred
KB and the link sits idle between round trips — so the fetcher uses a small
thread pool rather than more bandwidth.

**Three properties of the endpoint**, recorded because each cost time:

- The response form is `.dap.nc4` with a `dap4.ce` parameter. DAP2 (`.nc`,
  `.dods`) returns 400 — these collections are served DAP4-only.
- Naming a coordinate array beside the variable it indexes returns **500**.
  `/u[0][379:479][180:420]` is fine; adding `;/lat[379:479]` is not.
- Consequently **the response carries no coordinates at all**. The axes are
  fetched once per product in a separate request, and the index window is
  computed from them and checked.

#### The grids

| product | latitude | longitude | on our grid? |
|---|---|---|---|
| OSCAR | −89.75 … 89.75, step 0.25 | 0 … 359.75, step 0.25 | **yes — 101/101 and 241/241** |
| CCMP | −89.875 … 89.875, step 0.25 | 0.125 … 359.875, step 0.25 | no — half-cell offset |

OSCAR is node-registered exactly as GLORYS is, and is **the only satellite
input that needs no interpolation**. That makes it the natural place to catch a
harmonisation bug: if OSCAR comes out shifted, the fault is in the code and not
in a regridding choice.

CCMP repeats the half-cell story of OSTIA, SSS and DUACS (§2.9), with a useful
corollary: every node of our grid sits on the corner shared by four CCMP cells,
so bilinear interpolation **degenerates to the mean of those four** — exact
rather than approximate, and the same kind of operation as the 3×3 block mean
that coarsens GLORYS. One cell of margin is fetched on each side so the mean
exists along the domain edge.

#### The trap: dimension order is not (time, lat, lon)

The first version of the fetcher assumed it. It is wrong for OSCAR:

```
OSCAR   u, v        -> (time, longitude, latitude)
CCMP    uwnd, vwnd  -> (time, latitude, longitude)
```

Our window is 103 × 243. Indexing the wrong way round returns an array of
**exactly the expected shape**, holding a different part of the world, with no
error raised — the same failure class as every other trap in `CLAUDE.md`.

It was caught by correlating against GLORYS surface currents for the same day,
which are already on the exact target grid:

| | OSCAR `u` vs GLORYS `uo` | OSCAR `v` vs GLORYS `vo` |
|---|---:|---:|
| assumed order | **−0.048** | +0.012 |
| order read from the DMR | **+0.837** | **+0.743** |
| control: latitude flipped | −0.078 | |
| control: longitude flipped | −0.071 | |

Land agreement is the second, independent confirmation: with the order read
correctly, **OSCAR reports a finite current in zero of our land cells**, and its
ocean coverage matches our mask on 98.1% of the domain. The 469 disagreeing
cells are all coastal, where an altimetry-derived product masks more
aggressively than GLORYS.

Note what did *not* catch it. The axes were fetched and verified against
`grid.LAT`/`grid.LON`; the interior was asserted to land on our grid exactly;
the array shape was right. All three passed while the data was from the wrong
ocean. **Verifying an axis says nothing about which axis a variable's index
refers to.** The fetcher now reads each variable's dimension order from the
DMR, orders the constraint spans accordingly, transposes when needed, and
asserts the resulting shape.

### 3.10 Stage B, validated against a real year (2026-09-02)

The harmoniser was written and tested against synthetic products on the real
axes. That is the right kind of test and not a substitute for data. One year —
2016, all five products — found three faults, one of them substantive.

**OSTIA's longitude is float32.** The uniformity check rejected it outright.
Near 105° the gap between representable float32 values is ~1.3e-5, so a 0.05°
step cannot be held exactly and consecutive differences wobble by ~4e-6 —
against a flat `atol=1e-6`. The tolerance was tighter than the file's own
precision, and a perfectly regular axis was being called irregular. It now
scales with the coordinate magnitude.

**The salinity product carries a vestigial depth axis.** `sos` ships as
(time, depth, latitude, longitude) with depth of length 1. Singleton
non-spatial axes are now dropped, and an axis longer than 1 raises instead of
silently taking the first level.

#### The substantive one: SLA is not what Stage A fed

Stage A's third channel is GLORYS `zos`, an **absolute** sea surface height.
The obvious Stage B counterpart is DUACS `sla`, which is an **anomaly** about a
twenty-year mean. Those are different physical quantities occupying the same
channel, and per-channel normalisation cannot absorb the difference, because
the two differ by the **mean dynamic topography** — a spatially varying field,
not a constant.

Measured on 2016 against GLORYS `zos`:

| DUACS variable | r vs `zos` | bias |
|---|---:|---:|
| `sla` | 0.571 | −0.362 m |
| **`adt`** | **0.972** | +0.420 m |
| either, as per-cell anomalies | 0.720 | — |

The anomaly comparison being *identical* for both is the confirmation: they
carry the same time-varying signal and differ only by the static MDT.

**The channel now takes `adt`.** The PS permits either — it says "Sea Surface
Height (SSH) / Sea Level Anomaly (SLA)" — and there are two reasons to prefer
it. It keeps the Stage A and Stage B channel comparable, so switching stages
changes where a channel comes from without changing what it means. And the
mean circulation it carries is real information about where the thermocline
sits climatologically, which matters for a network that receives no
coordinates as input.

**A naming debt this creates:** the channel is called `sla` in
`grid.INPUT_VARS` and now carries ADT. The name was already inaccurate for
Stage A, which fed `zos`. `ssh` would be correct for both. Renaming touches the
single source of truth and every checkpoint's recorded channel list, so it is
recorded here rather than done silently.

#### The edge margin

The CMEMS fetchers requested the domain exactly. Our target cells are 0.25°
wide and *centred* on the nodes, so the cell at 5.00 spans 4.875–5.125 and the
boundary row and column were half covered — computed from half a footprint, on
2 of 101 rows and 2 of 241 columns. `download_glorys` already carried an
`EDGE_MARGIN` for this reason; the satellite fetchers now do too. The
harmoniser's coverage warning is what surfaced it, and went quiet afterwards.

#### Verification

Four of the seven channels have a GLORYS counterpart already on the target
grid, which makes them checkable directly. 2016, ocean cells only:

| channel | r vs Stage A | bias | rms |
|---|---:|---:|---:|
| sst | 0.952 | −0.293 °C | 0.647 |
| sss | 0.864 | +0.250 | 1.367 |
| sla (adt) | **0.976** | +0.420 m | 0.422 |
| ucur | 0.812 | −0.008 m/s | 0.153 |
| vcur | 0.752 | +0.011 | 0.159 |

Winds have no GLORYS counterpart and are checked only for coverage.

These are *different products measuring the same ocean*, so the bar is "clearly
the same field", not agreement. The controls are what make it positional rather
than an artefact of both fields being smooth: a latitude flip scores −0.410 and
a longitude flip +0.407, against +0.979 at zero offset.

A one-cell shift only drops SST from 0.979 to 0.965, so the shift control is
weak at 0.25° for a smooth field — the flips carry the discrimination. Same
property as the OSCAR check in §3.9.

## 4. Bugs found, and what they teach

Recorded because several are the kind that produce *plausible wrong numbers*
rather than crashes.

| # | Bug | How it would have shown up |
|---|---|---|
| 1 | `np.save` appends `.npy` to any path lacking it, so the atomic temp file was written as `x.npy.part.npy` and the rename failed | Would have killed the ingest on year one |
| 2 | `copernicusmarine` appends `.nc` identically | Would have failed **after** each multi-GB download completed, burning all retries |
| 3 | `.gitignore` pattern `data/` also matched `src/okeanos/data/` | Source files silently excluded from a commit |
| 4 | `resolve_years` sorted an explicit year list | Front-loading a validation year silently had no effect |
| 5 | `.interp()` materialised a whole year | MemoryError two hours into a download |
| 6 | `--resume` discarded loss history | A run across three Colab sessions would keep only the last session's curve |
| 7 | Overfit test asserted only `isfinite(loss)` | A loop with no gradient flow would have passed the check meant to catch exactly that |
| 8 | Baselines scored on different eval sets after a year landed | A comparison table that looked clean and compared nothing |
| 9 | A cached `norm_stats.npz` built from **one** year was still in `checkpoints/` after all ten training years landed, and would have been reused in silence | A decade of data scaled by 2010 alone; no error anywhere |
| 10 | cuDNN 9.10 returns a partly-NaN result from an fp16 convolution on this GTX 1650 | Every prediction NaN — see §4.1 |
| 11 | `--overfit-batches` ran 200 epochs of NaN loss and exited **0** | The check that exists to catch a broken loop certified a broken loop |

### 4.1 Mixed precision is silently wrong on this GPU (2026-08-30)

Installing CUDA-enabled torch and running the ground-rule-5 check on real data
produced `loss nan` at epoch 0 and every epoch after. The cause is not in this
repository. Reduced to five lines:

```python
x = torch.randn(4, 192, 28, 64, device="cuda", dtype=torch.float16) * 3
w = torch.randn(192, 192, 3, 3, device="cuda", dtype=torch.float16) * 0.01
torch.nn.functional.conv2d(x, w, None, 1, 1)   # 344,182 NaN of 1,376,256
```

Inputs finite, weights finite, largest possible product ~0.5 — six orders of
magnitude short of the fp16 limit, so overflow cannot explain it. `fp32` is
clean. `torch.backends.cudnn.enabled = False` is clean. It is a cuDNN kernel
defect on this die.

**GTX 1650, SM 7.5 (TU117), cuDNN 9.10.2, torch 2.13.0+cu126.**

Two properties make it dangerous rather than merely annoying:

- **It is shape-dependent.** At that layer, batch sizes 1, 2, 3 and 8 are
  clean; 4 and 16 are corrupt. cuDNN picks an algorithm per shape and only some
  are affected. A first attempt at a guard probed a two-sample slice, passed,
  and the real batch-of-four run still produced NaN. **A precision probe must
  use the exact shape training will use.**
- **We were lucky it was NaN.** NaN propagates and is loud. The same defect
  returning finite garbage would have trained a plausible model on corrupt
  arithmetic and reported a believable RMSE.

`train.amp_is_usable` now runs one forward pass in fp32 and one under autocast
on the real batch before training, and falls back to fp32 if they disagree.
Local runs are ~3.7 min/epoch in fp32 at batch 4, which is acceptable for the
debugging role this GPU has.

**This says nothing about the T4.** The T4 is also SM 7.5 but a different die
(TU104) with the tensor-core path this card lacks, and fp16 there is heavily
exercised by everyone. The probe runs on Kaggle too and will say so either way
— which is the point of having it rather than assuming.

### 4.2 Themes

Two independent libraries silently append file extensions. Progress
and completion are not the same thing — `copernicusmarine` preallocates output
at full size, so file size says nothing about progress (this produced a wrong
timing estimate before it was understood). And a test that asserts something
weaker than its name implies is worse than no test — bug 11 is the same
lesson arriving a second time, at the level of the CLI rather than the unit
test: `--overfit-batches` printed NaN two hundred times and exited 0, so the
tool for proving the loop could not fail. It now asserts the loss fell below a
fifth of where it started, and `test_overfit_mode_fails_when_the_loss_does_not_move`
pins that the assertion can fail by running it at `lr=0`.

Bug 9 belongs to the same family as 8: a cached artefact carries no record of
what produced it, so reuse is indistinguishable from correctness. Both are now
checked rather than trusted — day count for normalisation statistics, evaluation
years for scored runs.

---

## 5. Open questions

- **Does the U-Net beat gradient boosting?** Untested. If it does not, the
  honest conclusion is that this problem does not need deep learning at these
  inputs and resolution — which is a publishable finding, not a failure.
- **How much does Stage B cost in skill?** Real satellite inputs are noisier and
  coarser than GLORYS surface fields. The drop from Stage A to Stage B is the
  single most important unmeasured number in the project.
- **Is SSS worth including?** Satellite salinity is coarse and noisy. An
  ablation should decide it; feature importance already puts it fourth.
- **Does spatial context help?** Ridge and GBM are per-cell. A convolutional
  model sees neighbourhoods, and eddies are spatial structures — this is the
  mechanism by which the network *should* win.
- **Deep-level skill.** Below 500 m variance is low and all models look good in
  RMSE terms. Whether that reflects skill or just low variance needs a
  variance-normalised score.

---

## 6. Reproducing any number here

```bash
python -m okeanos.data.ingest --all --check    # what is on disk
python -m okeanos.baselines.climatology
python -m okeanos.baselines.regression --model ridge
python -m okeanos.baselines.regression --model gbm
python -m okeanos.report                       # rebuilds every figure and table
```

Artifacts land in `reports/`: `baseline_comparison.{png,md,csv}`,
`dataset_characterisation.{png,md,csv}`, `run_history.md`,
`skill_progression.png`. Raw per-run arrays and the append-only run history are
in `results/`.

## Track E Validation Decisions

1. Why pressure must be converted using `gsw.z_from_p()` instead of renaming PRESSURE→DEPTH.
2. Why model predictions are aggregated down to the native ARGO grid instead of interpolating ARGO upward.
3. Why extrapolation beyond observed ARGO depths is disabled.
