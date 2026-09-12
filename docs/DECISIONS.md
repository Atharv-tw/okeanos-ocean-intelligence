# Decisions, and where everything lives

Every consequential choice this project has made, why it was made, what was
rejected, and where the detail is. **If you read one file before a review, a
meeting or a slide, read this one.**

It exists because the reasoning was spread across a research log, four other
documents, and a hundred commit messages — recoverable, but not in the time
anyone actually has.

Last updated **5 September 2026**.

---

## Where things live

| File | What it is | Read it when |
|---|---|---|
| **`DECISIONS.md`** (this) | Every choice, why, and status | Before quoting anything |
| [`PROBLEM_STATEMENT.md`](PROBLEM_STATEMENT.md) | The PS verbatim. **Source of truth** | A design argument needs settling |
| [`PS_COMPLIANCE.md`](PS_COMPLIANCE.md) | Per-requirement status, and the three gaps | "Are we done?" |
| [`RESEARCH_LOG.md`](RESEARCH_LOG.md) | Findings with their measurements | You need the numbers behind a claim |
| [`../CLAUDE.md`](../CLAUDE.md) | How to work here; traps already hit | Before writing code |
| [`TEAM_TASKS.md`](TEAM_TASKS.md) | Tracks and ownership | Assigning work |
| [`KAGGLE.md`](KAGGLE.md) | T4 runbook | Training |
| [`TRACK_E_ARGO.md`](TRACK_E_ARGO.md) | Yash's brief | Gap 2 |

**Numbers** live in `reports/` and regenerate from `python -m okeanos.report`.
**Every scored run** is in `results/history.jsonl`, append-only, with its
training years, variant and checkpoint fingerprint. Never quote a number you
cannot regenerate.

---

## 1. Data and grid

### 1.1 The grid is 101 × 241 **nodes**, not 100 × 240 cell centres
*1 September 2026 · settled · `RESEARCH_LOG.md` §2.9*

The PS fixes the domain (5–30°N, 45–105°E) and the resolution (0.25°) but
**not** the registration. Cell centres would satisfy it equally.

Node was chosen because GLORYS and OSCAR land on it exactly, giving integer
indexing and a symmetric coarsening stencil. The cost is that OSTIA, SSS,
DUACS and CCMP are all cell-centred at exactly half a cell offset, so all four
need interpolation.

This was re-examined under direct challenge ("are you saying 101×241 just
because we've done work?") and survived on the merits. **101 × 241 is not
something the PS mandates** — do not present it as such.

### 1.2 Coarsening averages each 3 × 3 block; it does not take the centre cell
*2 September 2026 · settled · `RESEARCH_LOG.md` §2.9*

GLORYS is 1/12°, the target 0.25°, so three source cells span one target cell
per axis. The original code took the middle one. Decimation discards eight of
nine cells and aliases everything below the target scale.

Measured difference: **0.065 °C RMS overall, up to 2.55 °C at fronts**, where
the centre cell is least representative. Variance retained 0.9996, so this is
a correctness fix and not a way of making the target easier.

**This forced a complete 13-year re-ingest and invalidated every number
measured before it.** That is the precedent for how seriously target changes
are treated here.

### 1.3 A target cell is ocean if 5 of its 9 source cells are
*2 September 2026 · settled*

Measured against alternatives: ≥1-of-9 gives 50.97% ocean, all-9 gives 47.72%,
5-of-9 gives **49.58%** against the old centre-point rule's 49.46% — a
disagreement of 30 cells in 24,341. The mask is effectively unchanged while
every value is now backed by a majority of its own area.

49.58% is the fingerprint that distinguishes the current build from the old
one. The Kaggle notebook asserts on it.

### 1.4 The record starts in 2010
*settled · `RESEARCH_LOG.md` §3.7*

The satellite SSS product publishes from 1993, but SMOS launched in 2009 and
SMAP in 2015 — earlier years blend *in situ* salinity and satellite SST with no
satellite salinity at all. Training on them would put an in-situ reconstruction
into a channel labelled satellite SSS.

### 1.5 Splits are by time, and the test split is scored once
*settled · enforced in `okeanos.score`*

Train 2010–19 · validate 2020–21 · **test 2022**. Adjacent days are
near-identical, so a shuffled split leaks and inflates every score.

`--split test` requires `--confirm-final` and refuses a second scoring.
**2022 was scored once, on 5 September 2026** — see §6.14. It was excluded from
the Kaggle upload until then, and the guard now refuses a second attempt.

---

## 2. Input products (Stage B)

The PS **recommends** these products — its own word — and its regridding clause
permits substitution. A different product is a choice needing a reason, not a
violation.

| Channel | Product | Note |
|---|---|---|
| sst | OSTIA 0.05° daily | kelvin — converted |
| sss | SMOS/SMAP multi-obs 0.125° | vestigial depth axis |
| sla | **DUACS C3S two-satellite, `adt`** | see 2.2 |
| ucur, vcur | OSCAR L4 v2.0 | only product already on our grid |
| uwnd, vwnd | CCMP v3.1 | see 2.3 |

### 2.1 DUACS C3S two-satellite, not "allsat"
*1 September 2026 · settled*

We first recorded that DUACS no longer published 0.25° daily. **That was
wrong** — true of `SEALEVEL_GLO_PHY_L4_MY_008_047`, false of
`SEALEVEL_GLO_PHY_CLIMATE_L4_MY_008_057`, where the PS's DOI resolves. A test
had pinned the error in place.

C3S is also better on merit: "allsat" uses every altimeter available at each
moment, so its effective resolution *improves* through the record — an
instrumental trend running through a decade of training data. The two-satellite
climate record holds the constellation stable.

**Lesson: resolve the DOI, don't infer the product from its name.**

### 2.2 The SSH channel carries **ADT**, not SLA
*2 September 2026 · settled · `RESEARCH_LOG.md` §3.10*

Stage A fed GLORYS `zos`, an **absolute** height. DUACS `sla` is an **anomaly**
about a 20-year mean. Same channel slot, different physical quantity — and
normalisation cannot absorb the difference, because they differ by the mean
dynamic topography, a *spatially varying* field.

| | r vs `zos` |
|---|---:|
| `sla` | 0.571 |
| **`adt`** | **0.972** |
| either, as per-cell anomalies | 0.720 — *identical* |

That last row is the proof: same time-varying signal, differing only by the
static field. The PS permits either ("SSH / SLA"). ADT keeps the Stage A and
Stage B channel comparable, and the mean circulation it carries is real
information for a network that gets no coordinates as input.

**Open debt:** the channel is still *named* `sla` in `grid.INPUT_VARS`. The name
was already wrong for Stage A. `ssh` is correct for both. See §6.1.

### 2.3 CCMP for winds, not ASCAT-C
*1 September 2026 · settled with a caveat*

The PS lists both. CCMP is L4, gridded, 0.25°, 6-hourly — daily-average it and
it lands on our grid. ASCAT-C L2 Coastal is swath data with real gaps, and
gridding it to daily 0.25° is a project in itself.

**The caveat must appear in the write-up:** CCMP is a blended analysis that
fills gaps using a *reanalysis background*. It is not a pure scatterometer
retrieval, and "satellite winds" must not be allowed to imply otherwise.

### 2.4 Winds are averaged to daily, and mean speed is kept separately
*2 September 2026 · settled*

Daily is the contract everywhere. But averaging the *vectors* discards
something real: stress goes roughly as the square of speed, so a day that blows
hard in two directions has a small mean vector and a large mean stress — and it
is stress that mixes the upper ocean. Mean speed is computed from the four
6-hourly steps *before* averaging and stored as `wspd`. Free to obtain,
impossible to recover later.

### 2.5 ERA5 is gone and stays gone
*1 September 2026 · settled*

It was the planned wind source and a *reanalysis* being used to satisfy a
satellite-observation requirement — the largest deviation this project would
have had to defend. The PS revision replaced it with scatterometer products.
**Do not reintroduce it.** ECMWF CDS is no longer needed.

### 2.6 PODAAC is fetched through OPeNDAP, not by the granule
*2 September 2026 · settled · `RESEARCH_LOG.md` §3.9*

PODAAC does no server-side subsetting. OSCAR and CCMP publish global daily
granules of ~32 MB and our domain is 2.3% of each: 13 years × 2 products =
**~300 GB transferred to keep ~150 MB**.

Both expose OPeNDAP, which constrains by index before sending. One OSCAR day
falls from **31.71 MB to 332 KB**. The PODAAC half of Stage B became ~5 GB.

### 2.7 One remapping rule, not five
*2 September 2026 · settled*

Every source is treated as cells of its own size; the target as 0.25° cells
centred on our nodes; a target value is the area-weighted mean of the
overlapping source cells. Conservative remapping.

It reduces *exactly* to what you would hand-write per product — verified, not
asserted: OSCAR one cell at weight 1; CCMP, DUACS and SSS two per axis at 0.5;
OSTIA six per axis at 0.2/0.1. Every weight row sums to 1.0.

It is also what `build_dataset` already does to GLORYS, so the whole pipeline
coarsens by **one definition a reviewer can check**.

Interpolation was the alternative and is wrong for OSTIA: bilinear reads 4 of
its 36 footprint cells and aliases the rest — the same mistake as decimating
GLORYS.

---

## 3. Model

### 3.1 U-Net, chosen as scaffolding and justified afterwards
*settled, but honestly*

U-Net was the plan's default from day one, picked to get an end-to-end system
working in days. It was **not** selected after a comparison — say that plainly
if asked.

The post-hoc justification is real: the problem has two regimes (near-surface
is nearly pointwise in SST; the thermocline needs basin context), a U-Net is
exactly that shape, and the measured advantage sits at **30–200 m**, losing in
the top 20 m and tying below 300 m.

**The open architectural question is temporal, not spatial** — see §6.3.

### 3.2 Stage A is scaffolding and can never be submitted
*settled*

Stage A feeds GLORYS surface fields to a model whose target is GLORYS at depth.
That is circular. It has **5 channels** — which is *not* the PS's five
variables: it is four of them, with winds absent entirely because GLORYS
carries none. The PS's five variables become **seven channels** because currents
and winds are each (u,v).

Infer the channel count from the data. `resolve_stage()` errors on a mismatch;
an earlier version inferred the stage *from* the channel count, which would have
labelled a 9-channel run "Stage B" on arithmetic alone.

### 3.3 The embedding is exposed, and measured
*2 September 2026 · settled · `PS_COMPLIANCE.md` Gap 3*

`UNet.encode()` returns the latent. `latent_channels` projects it through a 1×1
convolution; `use_skips` removes the alternative path.

The full-width bottleneck compresses **1.41×** (121,705 → 86,016 floats),
which does not deserve the word "compact". 32 channels gives **34×**.

Measured, three arms, everything else frozen:

| arm | latent | skips | below-surface | thermocline | best epoch |
|---|---|---|---:|---:|---:|
| A | 768 ch | on | 0.589 | 0.884 | 8 |
| B | 32 ch | on | 0.593 | 0.888 | 5 |
| C | 32 ch | **off** | 0.709 | 1.049 | 24 |

**Arm B is not evidence that the state compresses 34×.** It is evidence the
skips carry the information, so the latent can be throttled without the decoder
noticing. The overfit gate predicted this before any GPU time was spent: B
memorised as well as A through a bottleneck 24× narrower.

**Arm C is the measurement.** The A−C gap of **20%** is how much the skips
carry — a number this project never had. And it places the embedding honestly:
3,584 floats/day with no path but the latent reconstructs at **0.709 °C**,
beating ridge (0.819) and losing to gradient boosting (0.592).

Note `latent_channels` *adds* parameters (16.34M vs 16.29M) — two 1×1 convs on
top. It is an information constriction, **not** a capacity cut, and describing
it as regularisation would record the wrong mechanism.

### 3.4 Regularisation: AdamW decoupled decay, not L2
*settled*

`dropout 0.2` (below the top level only — full-resolution dropout throws away
the detail the skips exist to carry), `weight_decay 1e-3` via **AdamW**,
cosine LR, best-on-val checkpoint selection, GroupNorm. No augmentation —
horizontal flips are not physically valid here, since Coriolis and monsoon
geometry are not mirror-symmetric.

**"L2 regularisation" is the wrong name.** AdamW decouples the decay from the
loss; under Adam an L2 penalty gets divided by the adaptive step size and
evaporates for exactly the weights you meant to constrain.

Measured: raising dropout 0.1→0.2 and decay 1e-5→1e-3 moved the validation
floor by **~1%**. The regularisation is doing almost nothing.

---

### 3.4 The compact bottleneck survives the move to real inputs
*4 September 2026 · three seeds per arm · the strongest OceanEmbed result*

The 32-channel bottleneck had only ever been measured on Stage A, where it cost
0.004 below-surface (0.593 against 0.589) and where the inputs come from the
target's own model. Rebuilt on the Stage B satellite path, three seeds each:

| | below-surface | thermocline |
|---|---|---|
| full 768 ch | 0.6850 +- 0.0012 | 0.9762 +- 0.0093 |
| **latent 32 ch** | **0.6830 +- 0.0019** | **0.9733 +- 0.0052** |
| difference | **-0.0020**, t = -1.58 | **-0.0029**, t = -0.48 |

Welch on 3 v 3 needs |t| > 4.3 for p < 0.05, so neither is significant. The
ranges overlap: [0.6812, 0.6849] against [0.6837, 0.6861].

**State it as a bound, not as "no difference".** n = 3 has little power, so
"indistinguishable" would be hiding the width. The 95% interval on the
below-surface difference is about [-0.0060, +0.0020]: **the bottleneck costs at
most 0.002 (0.3%), and may well help.** That is the defensible sentence.

**The Stage A penalty did not carry across, and probably never existed.** It
was one seed against one seed, 0.004 apart, against a spread since measured at
sd 0.0012-0.0019 — around two standard deviations, which was never enough to
call. The Stage B measurement supersedes it.

**What is compressed, at Stage B:**

| | floats/day | vs input |
|---|---:|---:|
| input, 7 x 101 x 241 | 170,387 | 1x |
| full bottleneck, 768 ch | 86,016 | 1.98x |
| **latent 32** | **3,584** | **47.5x** |

Two things this does **not** say, and both belong next to the number wherever
it appears:

* **The model does not get smaller.** 16,339,487 parameters against the
  control's 16,288,767 — the two 1x1 projections cost more than the narrowing
  saves. The compression is of the representation, not of the network.
* **The latent is not sufficient.** The skips still carry full-resolution
  detail around the bottleneck, so this measures how narrow the central path
  can be while the shortcuts remain. What 3,584 floats can reconstruct *alone*
  is arm C, and that is 0.709 on Stage A — losing to gradient boosting. See
  §6.9's neighbouring claim split: "the U-Net learns a 32-channel central
  latent while retaining high-resolution skip pathways" is supported; "the
  32-channel embedding contains the ocean state" is not.

---

## 4. Protocol — the rules that keep numbers honest

These exist because each was violated once.

1. **Mask the loss and every metric over land.** Unmasked, the model spends
   capacity on land and the metrics are meaningless.
2. **Score `best.pt`, never the last epoch.** Validation bottomed at epoch 8 of
   60; scoring epoch 59 reported a worse model than the run had already saved.
3. **Score the full 731-day split.** A comment claimed the split was "~21 GB"
   and justified a 60-day subsample — it is 2.0 GiB, and the network was being
   scored on a different evaluation set from its baselines.
4. **Normalisation from the training split only, travelling with the
   checkpoint.** Recomputing at inference returns confidently wrong numbers with
   no error anywhere.
5. **Beat the baselines in order**: climatology → ridge → gradient boosting →
   network.
6. **Overfit one batch before a long run** — *and know its limits.* The gate
   asks the model to memorise, which assumes it can. Arm C fails it legitimately
   because a hard information bottleneck prevents memorisation. Arm B, sharing
   the loop exactly, is what establishes correctness there.
7. **Re-run every model together after a data change.** Not negotiable — see
   §1.2.

---

## 5. Infrastructure

### 5.1 The link is ~11 MB/s; downloads are provider-limited
*2 September 2026 · corrected*

`CLAUDE.md` recorded ~1.3 MB/s and concluded parallelism could not help. **That
was wrong by 8×.** The Kaggle upload sustained 11.3 MB/s while Copernicus was
delivering GLORYS at 1.6–2.5 MB/s. The 1.3 figure was never a measurement of
the link — it was how fast CMEMS serves, promoted to a property of the
connection. It shaped days of planning.

### 5.2 Kaggle: four platform behaviours, each of which cost a run
*2 September 2026*

- **Secrets cannot be attached through the API.** A notebook created with
  `kernels push` has none, so a private-repo clone can never work. Source is
  shipped as a dataset instead (`make_code_dataset.py`).
- **Which means git and Kaggle are separate distribution paths.** A notebook
  reading the code dataset does not see a `git push`; `make_code_dataset.py`
  has to be re-run. Nothing errors when this is forgotten - the run simply
  executes older code and produces a plausible, wrong-provenance result.
- **`datasets create` silently skips subdirectories** — reports success having
  uploaded nothing.
- **Kaggle extracts uploaded archives**, so the served shape is not the uploaded
  shape.
- **Pin the T4 — and it can only be pinned in the UI.** Kaggle also assigns
  P100s, and torch 2.10+cu128 dropped `sm_60`. `torch.cuda.is_available()`
  returns **True** on a GPU that cannot run a single kernel, so probe with an
  actual matmul. An `accelerator` field in `kernel-metadata.json` is accepted
  by `kernels push` and then **silently dropped**, so a fully automated run
  takes whatever it is given; a notebook set to T4 once in the UI keeps it.
- **`!cmd` failures do not fail a notebook.** A run whose every training command
  died reported COMPLETE.

### 5.3 Windows: the Kaggle CLI mangles forward-slash paths
*2 September 2026*

`-p data/kaggle` fails on the first file. The resumable-upload bookkeeping does
`path.replace(os.path.sep, '_')`, and on Windows `os.path.sep` is `\`, so a
forward slash survives into the temp filename as a directory that was never
created. **Use backslashes.**

---

## 6. Open questions and debts

### 6.1 The `sla` channel is misnamed
It carries ADT. The name was already wrong for Stage A (`zos`). `ssh` is correct
for both. Renaming touches `grid.py` — the single source of truth — and every
checkpoint's recorded channel list. **Flagged, not done. Your call.**

### 6.2 The noise floor — measured
*3 September 2026 · closed for the control; every comparison now has a width*

Three replicates of the 20-epoch Stage B control, identical but for the seed:

| seed | below-surface | thermocline | best epoch |
|---|---:|---:|---:|
| 42 | 0.6861 | 0.9868 | 5 |
| 43 | 0.6837 | 0.9697 | 6 |
| 44 | 0.6852 | 0.9721 | 6 |
| **mean** | **0.6850** | **0.9762** | |
| **sd** | **0.0012** | **0.0093** | |

**Seed 42 reproduced.** 0.686143 against the 0.686076 already on record — a
gap of 6.7e-5, some 18x smaller than the seed-to-seed sd. The runs are near
deterministic given a seed, so what follows is seed variance and not drift.

**The thermocline is 8x noisier than the below-surface aggregate** (sd 0.0093
against 0.0012, or 0.95% against 0.18%). It is also the headline metric. That
asymmetry is the single most useful thing here: a thermocline margin needs to
be roughly eight times larger than a below-surface one to mean the same thing,
and nothing in this repository was reading them that way.

Scoring every margin against the difference of two single runs (sd x sqrt 2 —
0.0017 below-surface, 0.0131 thermocline):

| comparison | below-surface | thermocline | verdict |
|---|---:|---:|---|
| zeroed skips | 32.3 sd | 6.8 sd | **overwhelming** |
| gradient boosting | 2.3 sd | 2.5 sd | suggestive, not settled |
| 60 epochs vs 20 | 1.8 sd | 0.0 sd | **null, as reported** |
| average pooling | 1.2 sd | **0.1 sd** | **not a result — see §6.9** |

**What this costs going forward.** An effect smaller than about 0.005
below-surface cannot be resolved by one run per arm. Stage A's latent-32 cost
0.004, which is exactly at that edge — so the Stage B latent-32 run must be
three seeds, not one, or it will answer nothing. Budget three seeds per arm
from here: 22 minutes each, about an hour per arm on a T4.

Still unmeasured: gradient boosting's own seed spread. The 2.3 sd above
accounts for the network's variance only, so the tie-or-win question against
GBM is narrower than it looks, not settled.

### 6.3 Does history help? — the unanswered architectural question
Thermocline depth integrates weeks of wind forcing. Our formulation is strictly
single-day: one map in, one profile out. **The cheap test is to stack the
previous *k* days as extra input channels** — a dataset change, no new
architecture. If skill improves, ConvLSTM or temporal attention is justified;
if not, it is not.

### 6.4 The schedule was *not* the limitation — hypothesis rejected
*resolved 3 September 2026 · `configs/run_d_short_schedule.yaml`*

Every run bottoms at epoch 5–8 of 60, so the hypothesis was that `epochs` is
also `T_max` for the cosine schedule and the model reaches its best point
before annealing has done anything. Tested on Stage B, T4, everything frozen
but `epochs`:

| | epochs | best epoch | LR there | below-surface | thermocline |
|---|---:|---:|---:|---:|---:|
| control | 60 | 6 | 2.90e-4 (97%) | 0.688 | 0.976 |
| short | 20 | 5 | 2.38e-4 (79%) | **0.686** | 0.987 |

A 3× shorter schedule puts the learning rate 18 points lower at the minimum and
reaches the same answer — 0.3% apart, inside the noise, thermocline moving the
other way. **The premise was right and the fix does not work:** the model does
reach its best point before annealing matters, but moving the annealing earlier
does not move the minimum.

**The useful finding is negative and practical.** This trains in ~6 epochs
rather than 60 at no cost in skill — 5 minutes instead of 55. Use the short
schedule for iteration; there is no reason to pay for 60.

### 6.9 Average pooling — the recommendation is withdrawn
*3 September 2026 · measured one seed, retracted the same day against §6.2*

The mechanism is still sound. Max pooling keeps the warmest cell of each 2x2
and discards three, at every one of four downsampling steps — the
classification question, *is the feature present anywhere here*, and the wrong
one when the answer being regressed is a smooth field whose mean is the
quantity of interest. Parameter count is identical at 16,288,767, so the
operation is genuinely all that changes.

**What was reported, and what it was measured against:**

| | vs GLORYS | vs ARGO |
|---|---|---|
| max, seed 42 alone | 0.686 / 0.987 | 0.784 / 1.200 |
| avg, one seed | 0.683 / 0.975 | 0.771 / 1.187 |

**The control it was compared against was a single seed, and it was the worst
of three on the thermocline.** With the spread now measured:

| | avg | control, 3 seeds | verdict |
|---|---:|---|---|
| below-surface | 0.6830 | 0.6850 +- 0.0012 | 1.2 sd — outside all three, barely |
| thermocline | 0.9750 | 0.9762 +- 0.0093 | **0.1 sd — dead centre** |

The thermocline gain was 0.987 against 0.975. The control's three seeds are
0.9868, 0.9697, 0.9721 — so 0.987 was the unluckiest of them, and the entire
advantage was the draw. Against the mean it is 0.0012, a tenth of one standard
deviation.

Below the surface avg does beat all three control seeds, but by 0.0007 —
smaller than the control's own range. That is where the evidence sits: a hint,
not a finding.

**The bias structure is the part still worth chasing.** The near-surface warm
bias roughly halves (+0.177 to +0.095 degC at 0 m) and the thermocline cold
bias deepens (-0.189 to -0.295 at 125 m). A systematic change in the *shape* of
the bias is less easily produced by seed noise than a change in a scalar RMSE,
and it is the direction the mechanism predicts. The ARGO comparison points the
same way, but both sides of it are one seed.

**Status: not established.** Three seeds of avgpool would settle it, about an
hour. Until then the control stays max pooling, and nothing in a slide should
say average pooling helps.

**The lesson is more valuable than the arm.** This recommendation was made,
written into the register, and committed, on a comparison against one control
run — and it did not survive the control being run twice more. Everything
compared against a single control before 2026-09-03 is under the same
suspicion.

### 6.4b Capacity and information flow — half decomposed
*measured 3 September 2026 · the information leg is closed, the capacity leg is not*

**Result: the skips' *information* is worth 8.0%, at bit-identical capacity.**
Stage B, 20 epochs, T4, everything held constant except that the skip tensors
are replaced with `torch.zeros_like(skip)` before concatenation:

| | params | skips | below-surface | thermocline |
|---|---:|---|---:|---:|
| control | 16,288,767 | on | **0.686** | 0.987 |
| zeroed | 16,288,767 | **zeroed** | **0.741** | 1.065 |

The parameter counts are equal to the digit — the concatenation still happens,
the decoder convolutions still take the same input width — so the 8.0% is
information and nothing else. The overfit gate says the same thing more
sharply: on one batch, the control drives the loss down about tenfold, the
zeroed model only 4.26× (1.267 → 0.297) and *fails* the gate. Two models with
identical parameter counts, one of which cannot memorise a single batch. That
is an information bottleneck by definition.

**The capacity leg is still open.** Completing it needs a Stage B run with
`use_skips: false` (params drop to 14,526,207). Then control → zeroed is pure
information and zeroed → no-skips is pure capacity, with information already
absent from both. Arm C cannot fill that slot: it is **Stage A**, so the
comparison below spans two different input sets and two different targets.

| | stage | params | bottleneck | skips | below-surface |
|---|---|---:|---|---|---:|
| A | A | 16,287,903 | 768 ch | yes | 0.589 |
| B | A | 16,338,623 | 32 ch | yes | 0.593 |
| C | A | 14,576,063 | 32 ch | **no** | 0.709 |

The original reasoning below is kept because it turned out to be right, and
because it is a worked example of an argument standing in for a measurement.

---

*Superseded reasoning, retained:*

It is tempting to conclude from arm C that information flow is the remaining
lever. **Arm C does not establish that**, because removing the skips also
removes 1.76M parameters (11%) — the decoder convolutions stop taking a
concatenated input:

| | params | bottleneck | skips | below-surface |
|---|---:|---|---|---:|
| A | 16,287,903 | 768 ch | yes | 0.589 |
| B | 16,338,623 | 32 ch | yes | 0.593 |
| C | 14,576,063 | 32 ch | **no** | 0.709 |

One argument narrows it: this model overfits hard (train 0.037 against val
0.15), so removing 11% of parameters should *help* validation. Arm C was 20%
worse, so the capacity change and the observed effect have opposite signs,
making information loss the likelier explanation. That is an argument, not a
measurement.

**The clean experiment:** keep arm A's architecture exactly — same parameter
count, same concatenation — and feed **zeros** into the skip tensors.
Information flow changes; capacity cannot, by construction. A vs A-zeroed
isolates information at fixed capacity; C vs A-zeroed isolates capacity at
fixed information. At 6 epochs each, this is minutes.

### 6.5 The Stage A → Stage B gap had a device confound — now closed
*resolved 3 September 2026 · measured at zero*

Stage B costs about 17% against Stage A on every model, and the natural reading
is that this is the price of inputs that do not come from the target's own
model. That is very probably right, but it is not the only thing that changed:

| | device | precision |
|---|---|---|
| Stage A U-Net, arms B and C | Kaggle T4 | fp16 (AMP usable) |
| **Stage B U-Net** | **GTX 1650** | **fp32** (AMP fell back) |
| every baseline, both stages | CPU | — |

**Measured, rather than argued.** The same configuration was trained on both:
below-surface 0.688 on the GTX 1650 in fp32 and 0.688 on the T4 in fp16 -
identical to three decimals - with the thermocline 0.988 against 0.976. The
fp32 fallback was worth essentially nothing, and the 17% is the inputs.

**The Stage B table itself is unaffected** — all four models ran on this
machine, and the three baselines are scikit-learn, where precision is not in
question. The comparison that matters for the submission is internally clean;
it is only the cross-stage number that carries the confound.

### 6.6 Winds cannot be cross-checked
GLORYS carries no winds, so `uwnd`/`vwnd` are the only Stage B channels with no
counterpart already on the target grid. They are verified for coverage and
plausibility only.

### 6.7 Gap 2 — ARGO validation — closed, and the reporting with it
*closed 3 September 2026*

> **Superseded by §6.15.** The climatology row below came from a floor fitted
> on the same 92 days-of-year every year; the correct floor scores 0.730, not
> 0.965, and beats the network. The reference is now INCOIS, the product the
> PS names. The two corrections described here still stand.

24 matched months, 2020-01 to 2021-12, on ARGO's own 1° grid:

| | below-surface | thermocline |
|---|---:|---:|
| Climatology (floor) | 0.965 | 1.326 |
| GLORYS (the training target) | 0.843 | 1.306 |
| **U-Net (Stage B)** | **0.784** | **1.200** |

Two corrections were needed along the way, both of which had produced numbers
that looked fine:

**The comparison was climatological, and the periods did not overlap.** Both
sides were collapsed to a 12-month climatology while the base RG file covered
2004-2018 and the validation split is 2020-21 — so our specific years were
scored against a fifteen-year mean from a different period, anything carrying
an interannual signal was penalised for having one, and day-of-year climatology
came out *ahead* of the reanalysis, 0.540 to 0.825. `scripts/argo_extend.py`
fetches the monthly updates that carry the record to 2021; `load_argo_series`
folds them in; and an empty month intersection now raises instead of falling
back. Nothing about this ever failed loudly.

**The numbers and the figures came from different code.** The correct
contemporaneous comparison lived in a script that wrote no report, while
`okeanos.validate_argo` — which wrote the three `reports/rmse_by_depth_*_argo.png`
figures — still ran the artefact version. So the retracted result was sitting
in the reports directory looking like a result, ready to be picked up by
anyone building a slide. The logic now lives in the module, the script is a
thin forwarder, and `okeanos.report` writes `reports/argo_validation.md`
alongside the figure so the ARGO table regenerates like every other number.

**On the network beating its own target** (0.784 against GLORYS's 0.843): this
was once called a ceiling, on the reasoning that a model trained on GLORYS
cannot be closer to the floats than GLORYS is. That is wrong. The model learns
the part of GLORYS predictable from surface fields and discards the rest, and
the discarded part is disproportionately GLORYS's own disagreement with the
floats; smoothing toward a 1° monthly reference pushes the same way. It is a
reference point, not a bound. See `reports/argo_validation.md`.

### 6.8 `docs/NEW PS.md` is a raw paste
Superseded by `PROBLEM_STATEMENT.md`. Harmless, but it is a second copy of the
PS and copies drift.

---

### 6.10 The network is half as rough as GLORYS, and the ARGO test is unresolved
*4 September 2026 · `okeanos.variance`, 731 days of the validation split*

**What the network reproduces, as a fraction of GLORYS:**

| | 0-30 m | thermocline | below 300 m |
|---|---:|---:|---:|
| total spatial sd | 0.86-0.97 | 0.92-1.05 | 0.95-0.98 |
| **grid-scale gradient** | **0.46-0.49** | **0.46-0.54** | **0.22-0.33** |
| temporal sd | 0.91-0.97 | 0.81-0.94 | 0.42-0.59 |

This is a finding in its own right and belongs in the write-up regardless of
the ARGO question. The reconstruction gets the **basin-scale field right** —
total spatial variability is within a few percent of the reanalysis at every
level — and captures day-to-day variability well near the surface. What it does
not do is **eddy-scale structure**: it produces about half of GLORYS's
grid-scale gradient in the upper ocean and about a quarter below 300 m, and its
temporal variability collapses to 0.42 at 1000 m.

That is what an MSE-trained model is supposed to do — regress the conditional
mean — but "our reconstruction resolves mesoscale features" is not a claim this
supports, and nothing in a slide should imply it.

**The ARGO smoothness test did not resolve.** The hypothesis was the double
penalty: a smooth field scored against a smooth 1 deg monthly reference beats
one carrying correct eddy variance, so the network's 0.784 against GLORYS's
0.843 might be an artefact rather than skill. The test was whether the
advantage concentrates at the depths where the model is smoothest.

| deficiency measure | vs absolute advantage | vs relative advantage |
|---|---:|---:|
| grid gradient | -0.185 | +0.236 |
| spatial sd | -0.625 | -0.514 |
| temporal sd | +0.047 | +0.385 |

r runs from -0.625 to +0.385 across six reasonable specifications, over 15
levels that are not independent. **That is the diagnostic failing, not the
hypothesis being refuted** — and it would have been easy to quote the -0.185
alone and call the model cleared.

**The decisive experiment, not yet run:** smooth GLORYS until its grid-scale
gradient matches the network's, then score *that* against ARGO. Smoothing
removes the double penalty GLORYS pays. If smoothed GLORYS then wins, the
advantage was smoothness and the claim shrinks to "competitive with the
reanalysis, with a variance caveat". If the network still wins against a GLORYS
matched to its own roughness, the advantage is skill and can be stated plainly.
A spatial filter and a re-score; no retraining.

**Until then, do not say the reconstruction beats the reanalysis.** Say it
scores closer to the floats than the reanalysis does on the tested 24 months,
and that whether this reflects skill or smoothing is not yet settled.

---

### 6.11 Most of the ARGO advantage was smoothness
*4 September 2026 · `okeanos.smooth_control`, three seeds*

> **Superseded by §6.15 for the headline.** These are RG numbers. Against
> INCOIS, the product the PS names, the roughness-matched control closes 92% of
> the network's below-surface margin over GLORYS and leaves +0.5 sem - the
> residual described here does not survive the change of reference.

The control the evaluator asked for. GLORYS is smoothed until its grid-scale
gradient matches the network's, then re-scored against the floats. **Sigma is
solved from the gradient diagnostic alone** — GLORYS and the network, ARGO
nowhere in it — because picking sigma by which value scores best would make the
external validation a tuning set. Matched to 0.4%: smoothed 0.0840 against the
network's 0.0843 at 0.25 degrees, and the match survives aggregation to 1
degree (0.2475 against 0.2482).

| | below-surface | thermocline |
|---|---:|---:|
| GLORYS | 0.843 | 1.306 |
| **GLORYS smoothed to match** | **0.800** | **1.248** |
| U-Net, 3 seeds | 0.7817 +- 0.0179 | 1.2020 +- 0.0243 |

**Smoothing GLORYS accounts for most of the gap:**

| | total advantage | explained by smoothness | survives |
|---|---:|---:|---:|
| below-surface | 0.059 | **0.043 (73%)** | 0.016 (27%) |
| thermocline | 0.106 | **0.057 (54%)** | 0.049 (46%) |

**What survives, and whether it is real.** All three seeds beat the smoothed
control on both aggregates. But below the surface the margin is 0.018 against a
seed sem of 0.010 — **1.8 standard errors, not significant**. The thermocline
is better at 3.3 sem, which is suggestive and still not conclusive at n = 3.

**So the claim does not survive in its strong form.** "The reconstruction is
closer to the floats than the reanalysis" is true of the raw comparison and
mostly explained by roughness. What is supportable:

> Against independent ARGO floats over 24 contemporaneous months, the
> reconstruction scored at least as close as the reanalysis. Roughly
> three-quarters of its apparent below-surface advantage is attributable to its
> lower grid-scale variability; a roughness-matched reanalysis closes most of
> the gap. A residual advantage remains in the thermocline that roughness does
> not explain, at the limit of what three seeds can resolve.

**A separate finding worth carrying: the ARGO score is 15x noisier across seeds
than the GLORYS score** — sd 0.0179 against 0.0012. Seed choice matters far more
when scoring against independent observations than against the training target,
which makes sense (disagreement with ARGO includes the part of GLORYS the model
fails to learn, and that part varies) and means **no single-seed ARGO number
should ever be quoted as a margin.** Every ARGO comparison in this repository
before today was single-seed.

### 6.11b The table that says which checkpoint every number came from
*4 September 2026 · `reports/argo_final_table.md`*

> **`argo_final_table.md` is now the INCOIS table** for the three frozen seeds;
> the RG version is `argo_final_table_rg.md` and reproduces the latent-32 row
> below exactly. §6.15.

Numbers quoted on 3-4 September came from at least three different
checkpoints - a 60-epoch full-width run, three 20-epoch full-width seeds, three
20-epoch latent-32 seeds - and the prose did not always say which. The 0.784
carried through most of that period is the *60-epoch* checkpoint; the
three-seed mean of the 20-epoch control is 0.7816. `okeanos.argo_final` now
emits one table with architecture, seed, scored epoch, training years, input
channels, data directory and a normalisation fingerprint beside every number,
and states whether the protocol columns agree rather than leaving it assumed.
They do: stage B, 7 channels, `data/processed_b`, 2010-2019 training, 20
epochs, fingerprint `7ed4e965`, 24 matched months.

| arch | n | below-surface | vs smoothed GLORYS | thermocline | vs smoothed |
|---|---:|---|---|---|---|
| full 768 | 3 | 0.7816 +- 0.0182 | 0.800 (+1.7 sem) | 1.2017 +- 0.0243 | 1.248 (+3.3 sem) |
| **latent 32** | 3 | **0.7764 +- 0.0095** | 0.800 (**+4.2 sem**) | **1.1902 +- 0.0309** | 1.246 (+3.2 sem) |

Latent-32 is not worse against the floats either, and its seed spread is half
the control's below the surface (0.0095 against 0.0182) - which is why its
margin over the roughness-matched control reaches 4.2 sem where the full-width
model reaches 1.7. Read that as the compact model being *more stable*, not as
it being better: the means differ by 0.005, well inside either spread.

### 6.12 `mask.npy` is the *surface* mask, and two diagnostics assumed otherwise
*4 September 2026 · found by an impossible number*

GLORYS is NaN below the sea floor: 277 cells at 10 m, **2,916 of 12,068 ocean
cells at 1000 m — 24%**. `data/processed/mask.npy` marks surface ocean and says
nothing about it.

Two consequences, both silent:

* `smooth_control.smooth_masked` ran `nan_to_num` before smoothing, putting
  0 degC holes into a 25 degC ocean. Smoothing then **raised** the grid-scale
  gradient — 0.2168 to 0.7022 at sigma 1 — which is impossible for a smoothing
  operator, and is the only reason the bug was noticed. Sigma saturated at its
  ceiling for 13 of 15 levels and the "matched" control was not matched. It now
  raises rather than returning an unmatched field;
* `variance.grid_gradient` and its neighbours evaluated the prediction (finite
  everywhere) and the truth (not) over **each field's own valid cells**, which
  are different sets, most different at depth — exactly where the ratio looked
  worst. Every statistic now uses one shared per-level mask built from the
  truth. The corrected ratios move by 0.02-0.03 at depth, so the conclusion
  held, but it held by luck.

The general lesson is in `CLAUDE.md`'s traps list already: a mask is a claim
about one surface, not about a volume. Check which.

---

### 6.13 The anomaly target is decisively worse, and the bottleneck is free under both
*4 September 2026 · 2x2, three seeds per cell, `configs/run_h_*`, `run_i_*`*

Crossed rather than sequenced, so that an architecture conclusion cannot turn
out to depend on the target formulation. All twelve runs share stage B, seven
channels, `data/processed_b`, 2010-2019 training, 20 epochs and normalisation
fingerprint `7ed4e965`; the six anomaly runs share climatology fingerprint
`c90873aa48`.

**Below-surface RMSE, absolute space:**

| | full 768 | latent 32 |
|---|---|---|
| absolute T | **0.6850 +- 0.0012** | **0.6830 +- 0.0019** |
| anomaly T | 0.7425 +- 0.0025 | 0.7434 +- 0.0083 |

**Thermocline:**

| | full 768 | latent 32 |
|---|---|---|
| absolute T | **0.9762 +- 0.0093** | **0.9733 +- 0.0052** |
| anomaly T | 1.0890 +- 0.0070 | 1.0898 +- 0.0092 |

| effect | below-surface | thermocline |
|---|---|---|
| **target** (anomaly - absolute) | **+0.0590, +8.6%, 32 sem** | **+0.1146, +11.8%, 36 sem** |
| architecture (latent32 - full) | -0.0005, -0.1%, 0.3 sem | -0.0011, -0.1%, 0.3 sem |
| interaction | +0.0030, 0.8 sem | +0.0037, 0.6 sem |

Three readings, in order of how well supported they are.

**The bottleneck is free under both targets.** The architecture effect is 0.3
sem in both columns and the interaction is under 1 sem. That is what the
crossed design was for: 768 -> 32 costs nothing whether the model regresses
absolute temperature or departures, so the compact-representation result does
not depend on the target formulation. This is the strongest thing in the table.

**The anomaly target hurts, and it is not close.** 32 and 36 sem. Nothing else
tested in this project has moved the metric by more than 1% except zeroing the
skips; this moves it by 9-12% in the wrong direction.

**Why is less certain, and two candidates are not separated.**

*Irreducible climatology noise.* The target is `absolute - clim`, and `clim`
carries sampling error from ten years of interannual variability. The +-5 day
window gives 110 samples per day-of-year but only about **ten independent
ones** - neighbouring days within a year are nearly the same field. That error
is a fixed function of day-of-year, and the network receives **no date input**,
so it cannot learn it. It becomes irreducible error in a way it never is for
the absolute target. This is the leading explanation and it predicts the
degradation shrinks with a longer record, which is testable and untested.

*Under-training.* The anomaly arm turns later - best epochs 7, 9, 9, 10, 10, 11
against the absolute arm's 4-9 - so 20 epochs, a budget chosen for the absolute
arm, may not be its budget. None hit the last epoch, so all six did turn, but
the comparison is not budget-matched in the sense of each arm getting its own
optimum. A 40-epoch anomaly run would close this and has not been done.

**What this does not license.** It says the target formulation tested here, at
this budget, with a ten-year climatology, is worse. It does not say anomaly
targets are a bad idea in general, and it says nothing about whether the
information in the surface fields is the ceiling. Feature representation,
temporal context, architecture and loss design are all untouched.

The defensible sentence: *the absence of improvement from anomaly targets,
together with the observed overfitting and the stability across architectures,
suggests that changing the target formulation alone is unlikely to address the
current performance ceiling.*

---

### 6.14 The held-out year: 2022, scored once
*5 September 2026 · scoring event `f2b52a5cee83` · this number does not change*

The frozen latent-32 configuration, three seeds, scored on 2022 in a single
invocation before any result was visible. All four models fitted on 2010-2019
only; the network's normalisation came from inside its checkpoints and was
never recomputed.

| model | below-surface | thermocline |
|---|---:|---:|
| Climatology | 0.9040 | 1.3780 |
| Ridge | 0.8770 | 1.2570 |
| Gradient boosting | **0.6880** | 0.9920 |
| **U-Net, 3 seeds** | **0.6923 +- 0.0067** | **0.9788 +- 0.0166** |

**It generalises.** Validation 0.6830 to test 0.6923 is +1.4% below-surface and
+0.6% in the thermocline. A small, healthy gap in the expected direction: the
architecture was chosen on validation, and it cost about a percent.

**It does not beat gradient boosting on the held-out year.**

| | validation | test |
|---|---|---|
| below-surface, vs GBM | U-Net ahead by 0.006 | **GBM ahead by 0.004** (0.6 sd) |
| thermocline, vs GBM | U-Net ahead by 0.036, **3.5%** | U-Net ahead by 0.013, **1.3%** (0.8 sd) |

Below the surface the sign flips; in the thermocline the margin shrinks to
under one standard deviation of the network's own seed spread. **On 2022 the
two are indistinguishable on both aggregates.**

The thermocline advantage was the network's headline claim and `CLAUDE.md`
called it "the network's real advantage - 3.5% then, 2.1% now", noting that two
independent input sets agreeing made it a finding rather than an anecdote. A
third evaluation on an unseen year does not reproduce it at that size. It is
still positive, on all three seeds, in the right direction - but 1.3% at 0.8 sd
is not a claim, and the honest statement is that the two methods are level.

**Both still beat the baselines convincingly**: 23.4% below-surface and 29.0%
in the thermocline over day-of-year climatology, and comfortably past ridge.
That part replicates.

**What this is not.** It is not evidence that the U-Net is the wrong
architecture, and not evidence that deep learning is unnecessary here - one
architecture at one resolution on one region, against a gradient-boosting model
that receives latitude, longitude and annual harmonics the network never sees
(`CLAUDE.md`, "compare models on equal information"). That asymmetry was never
resolved and it cuts in the baseline's favour. The feature-parity experiment
would have addressed it and was never run.

**Why it is reported anyway.** A negative result stated at the width it earns
is publishable; quietly reporting the validation margin instead is not. The
number is what the frozen model produced on a year it had never seen.

### 6.15 ARGO against the product the PS names — and the floor was broken
*11 September 2026 · `okeanos.argo_incois`, `reports/argo_validation.md`, the three frozen seeds*

**This supersedes the ARGO numbers in §6.7, §6.11 and §6.11b.** Four things
changed together, each for its own reason.

**1. The reference is INCOIS gridded ARGO.** SIH26066 names its in-situ dataset
as "Gridded ARGO, INCOIS Live Access Server". We had used Roemmich-Gilson and
recorded the choice as "the pragmatic start" (`TRACK_E_ARGO.md`). INCOIS serves
the same product through ERDDAP (`incois_argo_mnt_VAM`, 1° monthly variational
analysis, 2004-01 to 2026-07), no login, one 62 MB subset for our window. It is
the better reference as well as the compliant one: its depth levels are in
metres and **all 14 of our below-surface depths are exactly its levels**, so
there is no TEOS-10 conversion and no vertical interpolation; the record is
absolute temperature to the present, so `argo_extend.py`'s anomaly-plus-mean
reconstruction is not needed; and the grid is RG's, so the protocol is
unchanged. RG is kept as a cross-check.

**2. INCOIS is scored only where floats determine the value.** The first run
was refused by the orientation check: INCOIS agreed with GLORYS at r = 0.58 at
5 m where RG agrees at 0.957. It was not an axis — time shifts, flips and a
direct INCOIS-RG comparison (r = 0.83) all ruled that out. A variational
analysis fills every cell: **740 cells a month against RG's 592**, the extra
ones the Persian Gulf, the Andaman Sea and the shelves, where floats do not go
and INCOIS sat 4-5 °C from GLORYS. The product ships its own relative analysis
error (`TERR`, 0 = observed, 1 = first guess), which separates the two
populations without reference to GLORYS: median 0.33 on cells both products
map, 0.73 on cells only INCOIS fills. The headline masks at **0.5**, the relaxed
of DIVA's two default thresholds (0.3, 0.5) and the one SeaDataNet and EMODnet
publish climatologies at for this reason. It was fixed from that convention
before any model was scored; 0.3 and unmasked are reported beside it. With it,
the 5 m agreement is 0.914.

The orientation check itself was redesigned. A fixed floor assumed every
gridded product agrees closely at the surface; INCOIS showed that only holds
where it is observed. It now also requires the read to beat deliberate misreads
of itself — latitude reversed, longitude reversed, a month either way — which
does not depend on the product's quality.

Two more things in the file were not what its header said: **1,596 values of
magnitude 1e10-1e33** that `_FillValue` does not declare (133 inside the ocean
mask; one would make an RMSE 1e28), and **56 values above 36 °C** in open water
where nothing near that is observed. Both are removed and counted. And the
record is **regenerated by INCOIS** — the monthly file's history is stamped 17
August 2026 — so the download date is part of the provenance.

**3. The climatology row was broken, and the network's margin over it was the
bug.** `validate_argo` fitted its floor on `Y[::4]` per year — the stride bug
§6.13 found in `anomaly.py`, in a second place. On 365-day years that is the
same 92 days-of-year every year; the other 274 fell to a flat annual mean. It
scored **0.965** against RG. Fitted on every day, it scores **0.730**, and it
now reproduces the ladder's floor exactly (0.9511 / 1.4625 against GLORYS on
validation). **The 19% margin over climatology against floats, quoted since 3
September, is retracted.**

**4. The three frozen seeds, not one checkpoint.** The old headline 0.784 was a
single pre-freeze 60-epoch run (§6.11b). `validate_argo` also used to fall back
to *the newest checkpoint on disk* when the named one was missing; it now
refuses.

**Result.** 24 matched months, 2020-01 to 2021-12:

| | INCOIS below-surf | INCOIS thermo | RG below-surf | RG thermo |
|---|---:|---:|---:|---:|
| GLORYS (target) | 0.906 | 1.364 | 0.843 | 1.306 |
| **Climatology (floor)** | **0.821** | **1.203** | **0.730** | **1.102** |
| U-Net, 3 seeds | 0.854 ± 0.016 | 1.262 ± 0.038 | 0.776 ± 0.010 | 1.190 ± 0.031 |
| GLORYS, roughness-matched | 0.858 | 1.290 | 0.800 | 1.246 |

- **Both products give the same ordering on both aggregates: climatology, then
  the network, then GLORYS.** Against INCOIS the network trails climatology by
  2.1 seed standard deviations below the surface.
- **The network is closer to the floats than its own target** — 5.8% against
  INCOIS, 7.9% against RG. The roughness-matched control closes 92% of that
  against INCOIS (+0.5 sem left) but only 64% against RG (+4.2 sem). The
  residual that looked like evidence against RG does not survive the PS's
  product.
- **Where INCOIS is tightly constrained (relative error ≤ 0.3)** the network
  leads: 0.738 against climatology's 0.752 — **0.9 seed sd**. Climatology gains
  steadily as the mask admits more first-guess cells. That is what you would
  see if the analysis relaxes to a climatological first guess where floats are
  sparse. The product's metadata does not document its first guess, so this is
  a hypothesis.
- **On correlation the network beats climatology at every level from 5 to
  200 m** (0.73 against 0.64 at 100 m). It loses on RMSE largely through a warm
  thermocline bias inherited from its target: at 100 m, against INCOIS,
  GLORYS +1.57 °C, the network +1.50, climatology +1.03 — and +1.55 for GLORYS
  against RG, so it is not a depth-conversion artefact.

**What this means.** A monthly, 1°, gridded analysis of sparse floats rewards
smoothness, and a ten-year day-of-year mean is the smoothest field in the table.
**This comparison therefore cannot show that the network adds skill beyond
climatology.** What it does show: the network is consistent with independent
observations at least as well as the reanalysis it was trained on, it tracks
their spatial and seasonal pattern better than climatology does, and it
inherits GLORYS's thermocline bias. The skill-over-climatology claim rests on
the daily 0.25° comparison — 23% on the held-out 2022 year (§6.14) — which is
scored against the training target and says so.

**What would settle it** is validation against individual profiles rather than a
gridded analysis: no mapping, no first guess, daily. INCOIS publishes those on
the same server (`Indian_ARGO_Floats`, ERDDAP tabledap). It has not been done.

### 6.16 What the viewer was displaying
*12 September 2026 · branch `atharv-validation` off `main`*

The INCOIS validation (§6.15) was redone on `main`, and every data path the
live screens use was read at the same time. The interface is sound; the layer
under it was not. Eleven defects, each of which put something on screen that
was not what it said it was. In order of what a judge would have seen:

**The map drew no model data at all.** `FieldRaster` installs its image source
behind `if (gl.isStyleLoaded()) install(); else gl.once("load", install)`. Both
are false together: the component mounts only once a field has arrived, long
after the map's `load` has fired and while `isStyleLoaded()` is still false
waiting on basemap tiles. Neither branch ever ran, so every field was fetched,
decoded, coloured and dropped into a `pending` slot nothing drained. The
basemap, the legend, the units, the source line and the hover readout were all
correct — over an empty map.

**Skill varied with where you clicked.** `/validation` multiplied every RMSE,
bias and correlation by `1 + 0.2·sin(2·lat)·cos(2·lon)` — commented "to
simulate spatial variation" — and the panel retitled itself "Model vs
Observation" at that coordinate. Nothing here measures skill per cell.

**The panel's means counted a missing measurement as zero.** 0 m has no ARGO
comparison and the API serves `null` precisely so it cannot read as perfect;
JavaScript's `+` turned it back into 0.

**Two guards could not fail.** `/metadata` returned the constant `"B"`, so
both clients' Stage A refusals were checking a literal; and CORS did not expose
`X-Shape`, so the shape check read `null` and passed on any payload.

**The 3D view had no guards at all** — `lib/api.js` never checked
`model_loaded` or the stage, where `lib/okeanos.js` refuses both.

**A failed fetch left the previous day on screen.** Three `.catch(() => {})`
in `OceanScene`, and no cancel flag, so a slow response could also overwrite a
newer one.

**Colour meant a different temperature at every depth.** `VolumetricStack`
stretched each layer to its own min/max, scaling the vertical gradient — the
subject of the whole project — out of the picture, and leaving the HUD's
"Color Range" inputs inert.

**The isosurface drew land at the sea surface**: columns that never cross the
target temperature fell through with `crossDepth = 0`.

**The map swallowed its own refusal** into `console.error` and painted anyway.

**`/observations` returned `[]`** — "no floats reported this month", which is
false — against a test that had been asserting 501 and failing.

**Two endpoints answered with invented ocean** when no checkpoint was loaded:
generated input fields from a coordinate ramp plus seeded noise, and a
reference volume of zeros.

**And the generators were still one import away.** `demoApi.js` and
`dummyApi.js` — sine-wave temperature fields — plus `MapExplorer`, which chose
between real and generated data at runtime with `require()`. Unreachable from
`App.js`, and deleted rather than left for someone to wire back up.

Two things are worth separating out. The dataset toggle's GLORYS option (a 0 m
slice copied to all fifteen levels) and its "Satellite Input" option (the
reconstruction relabelled) are **not reachable**: `HUDLeftPanel` defines the
list and never renders it. They are fixed because the list is sitting there.
And the frontend CI job had been red on two node_modules warnings under
`CI=true`, which made the warnings-as-errors gate worthless; it now ignores
those two, and only from dependencies.

Verified against the running stack: the map paints January 2020 at 0 m with a
warm Bay of Bengal against a 23-24 °C northern Arabian Sea; the validation card
reads "Basin-wide skill, vs INCOIS gridded ARGO, 24 months" with mean RMSE 0.85
and mean r 0.87, matching `reports/argo_validation.md`; `/validation?lat&lon`
returns bytes identical to `/validation`; and killing the API mid-session
clears the ocean and shows "API error", instead of holding yesterday's.

---

## 7. What is currently void

Nothing, as of 3 September 2026 — but the rule that made things void is worth
keeping in view. **Any change to the targets, the grid, or the input channels
invalidates every number measured before it**, and all models must be re-run
together before any comparison is quoted again. That has happened once (§1.2)
and cost a full day.

The **Stage A → Stage B switch is the next such change.** Every number in
`reports/` today is Stage A — GLORYS predicting GLORYS — and cannot be
submitted. Stage B data now exists for all 13 years and verifies against
GLORYS; the models have not yet been trained on it.
