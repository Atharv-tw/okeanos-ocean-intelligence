# Track E — validation against independent ARGO observations

**Owner: Yash.** Branch `track-e-argo`. Nothing blocks this — no account, no
approval, no waiting on anyone else.

---

## Why this is the highest-value thing left

The problem statement asks for this **twice**:

> Requirement 7 — *"Evaluate the reconstruction using **independent
> observations** and standard skill metrics like correlation, RMSE, Bias etc."*
>
> Expected Solution — *"**Validation framework using independent ARGO
> observations.**"*

Right now we have neither. We validate on held-out GLORYS years (2020–21). That
is a legitimate train/test split, but GLORYS is the *same product* we train
against — so the model has never once been compared to a real measurement.

A reviewer who knows ocean data will ask about this in the first two minutes. As
things stand the honest answer is "we haven't." Your job is to change that.

**It is also the only one of our three gaps that is not waiting on anything.**
Stage B needs data downloads; the embedding work needs the model settled. This
needs a laptop and the will to start.

---

## What you are building

`src/okeanos/validate_argo.py` — a module that scores our reconstruction against
real float observations, per depth level, and records the result the same way
every other model in the project does.

**Done when** `python -m okeanos.validate_argo` prints RMSE, bias and
correlation per depth against ARGO, writes its figures into `reports/`, and its
run appears in `results/history.jsonl`.

---

## Start with the number that isn't ours

**Do not begin by scoring our model.** Begin by scoring **GLORYS itself against
ARGO.**

That sounds like a detour. It is the most valuable single number in the project,
for this reason: our model is trained to reproduce GLORYS. If GLORYS is 0.4 °C
away from what floats actually measured at 100 m, then no model trained on
GLORYS can be closer to reality than 0.4 °C at 100 m, however good it gets.

**That number is the ceiling.** It converts our headline from a free-floating
"0.599 °C" into "0.599 °C against a target that is itself X from reality" — which
is what a scientific claim looks like. It is also nearly free: same regridding,
same metric code, you just skip the model.

Three rows is the deliverable:

| scored against ARGO | what it tells you |
|---|---|
| **GLORYS** | the ceiling — how close the target is to reality |
| **Climatology** | the floor — what you get with no surface information |
| **U-Net** | the actual result, read between those two |

---

## The honesty problem you need to know about before you start

"Independent" is not as clean as the PS implies, and **we want to be the ones who
point that out**, not the reviewer.

- **GLORYS assimilates ARGO.** From its own documentation: *"Along track
  altimeter data, Satellite Sea Surface Temperature, Sea Ice Concentration and
  In situ Temperature and Salinity vertical Profiles are jointly assimilated."*
  Since about 2004, those in-situ profiles are overwhelmingly ARGO.
- **The salinity input assimilates ARGO too** — the SSS product the PS
  recommends blends satellite retrievals with *"in situ salinity
  measurements"*.

So ARGO information sits on both the target side and one input side. This does
**not** make the work pointless — the honest framing is a gradient:

- Held-out GLORYS years — **not independent at all**, same product.
- ARGO — **substantially more independent**: different instrument, different
  processing, different error structure, and the model never sees a profile.
- But **not fully independent**, because both target and one input carry ARGO
  through an assimilation system.

All three clauses go in the write-up. What is now off the table is the
unqualified sentence *"validated against fully independent observations."*

**A question worth chasing if you have time:** is there a genuinely independent
subset — ARGO profiles outside the reanalysis assimilation window, or
delayed-mode profiles postdating the GLORYS production cut-off? If one exists it
gives a clean number to quote beside the qualified one, and turns a caveat into
a contribution. Background in `RESEARCH_LOG.md` §2.8.

---

## The data

**INCOIS gridded ARGO — the product the PS names, and the headline since 11
September 2026.** `incois_argo_mnt_VAM` on `erddap.incois.gov.in`: 1° monthly,
2004 to the present, on metre levels that include all 14 of ours below the
surface. `okeanos.argo_incois` fetches and cleans it. Score it only where its
own relative error (`TERR`) is at most 0.5 — it fills cells no float reaches,
and scored there it disagrees with GLORYS at r = 0.58. `DECISIONS.md` §6.15.

**Roemmich-Gilson gridded ARGO** —
<https://sio-argo.ucsd.edu/RG_Climatology.html>. 1° monthly, 2004–2022, 58
pressure levels. What this track started with; now the cross-check
(`--source rg`).

---

## The three reconciliations, and why they are the actual work

Downloading is easy. These are not, and how you resolve them is what a reviewer
will actually probe. **Whichever way you choose, write down why** — that
reasoning belongs in `RESEARCH_LOG.md`, not just in the code.

**1. Space.** ARGO is 1°, we are 0.25°. Either aggregate our output to 1° (4×4
block mean, consistent with how we coarsen GLORYS — see §2.9), or interpolate
ARGO to 0.25°. Aggregating ours is the more honest direction: it never invents
resolution that the observations do not have.

**2. Time.** ARGO is monthly, we are daily. Average our daily fields over each
calendar month before comparing. Be careful to average only days that exist.

**3. Depth.** ARGO reports on **pressure** levels, not our 15 metre levels. You
need a pressure-to-depth conversion (the standard is the TEOS-10 / Saunders
relation; `gsw` is the usual library) and then interpolation onto `grid.DEPTHS`.
State the method. This is the step most likely to introduce a silent error,
because a wrong conversion produces a plausible profile rather than a crash.

---

## House rules that apply here

These are not bureaucracy — each one exists because it was violated once and
cost real time. `CLAUDE.md` has the full list; these are the ones you will hit.

- **Use the venv.** `.venv\Scripts\python.exe`, never bare `python`.
- **Reuse `okeanos.evaluate`.** Do not write new metric code. It already does
  RMSE, bias and correlation per depth, plus the below-surface and thermocline
  aggregates, and it handles the land mask.
- **Mask over land.** `data/processed/mask.npy`, `True` = ocean. An unmasked
  metric is meaningless.
- **Record runs through `okeanos.history.record`** so they appear in
  `reports/`. Note it now *refuses* to write from inside a test — that is
  deliberate.
- **Never quote the all-levels mean.** The 0 m level is the SST input restated,
  so every model scores near-perfectly there and any overall average is
  inflated. Quote below-surface and thermocline.
- **Do not touch 2022.** It is the test split, scored exactly once, from a
  frozen checkpoint, at the very end. `okeanos.score` enforces this.
- **Don't touch** `grid.py`, `train.py`, `dataset.py`, `evaluate.py`,
  `models/`, `baselines/`, `data/` — those are the ML track and change often.
  Your work lives in `validate_argo.py` and its tests.
- **No mention of Claude or any AI co-author in commit messages.**
- `pytest tests -q` and `ruff check src tests` must pass before a PR.

---

## Heads-up on the data underneath you

The processed arrays are being **rebuilt right now**. We switched the 1/12° →
0.25° coarsening from taking the middle cell to averaging the 3×3 block, which
changes every target value by ~0.065 °C RMS. `data/processed/BUILD.json` records
which version is on disk, and the loader warns if it is stale.

**This does not block you** — the grid, the depths, the mask and the file
contract are all unchanged. But don't quote a model number until the rebuild
lands, because the pre- and post-rebuild figures are not comparable.

---

## Suggested order

1. Download RG ARGO, get it open in xarray, understand its axes and units.
2. Convert pressure → depth, interpolate onto `grid.DEPTHS`. Sanity-check one
   profile by eye against a GLORYS profile at the same place and month; they
   should look like the same ocean.
3. Score **GLORYS vs ARGO**. This is the ceiling, and the first real deliverable.
4. Score **climatology vs ARGO**. The floor.
5. Score **the model vs ARGO** once the rebuild lands.
6. Write it up: the three rows, the reconciliation choices and their reasons, and
   the independence caveat stated plainly.

Steps 1–3 are the bulk of the value. If you get only that far, Track E has still
moved the project from "never compared against an observation" to "here is how
far the target itself is from reality" — which is the sentence the submission
currently cannot say.
