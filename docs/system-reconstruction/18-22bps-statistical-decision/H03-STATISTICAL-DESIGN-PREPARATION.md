# H03 Statistical Design — Preparation

> **Type:** read-only design preparation (`AUDIT ONLY — NON-CANONICAL`).
> No code, contract, governance, threshold, CI, inference or research change.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Frozen inputs (this phase does not change them):**
> `H1 = EVENT`, `H2 = EVENT_OPPORTUNITY`, `H3 = UNDEFINED`, `H4 = ALLOW`,
> `H5 = E1`, `HORIZON = 9` (semantic type: forward measurement window).
> **This document does not:** select an inference method, implement a CI, run a
> research evaluation, or touch 22 bps / 17 bps / `n >= 50` / `net > 0`.
> Companion artefact (unchanged, produced in the preceding phase):
> `audit-h03-h9-dependency-map.json`.

---

## 0. Executive Summary

1. The H=9 structure was **recomputed from the committed code path** (event
   detection on the frozen VS-02B dataset) using **structure only** — indices and
   timestamps, no returns. It matches the value the phase declared as expected
   (`usable n = 26`, `overlap pairs = 2`, `max concurrency = 2`,
   `overlap rate = 7.7%`). **No STOP condition was triggered.**
2. `E1(h=9)` is a **mean** over a declared, **irregularly spaced**, weakly
   dependent population of 26 events, carrying **2 known overlap pairs** and an
   **unknown** amount of residual dependence. This is the inference problem.
3. Four inference families are technically live: **HAC / Newey-West**,
   **moving block bootstrap**, **stationary bootstrap**, and an
   **overlap-specific analytic variance**. Two of the first three have committed
   implementations in adjacent planes; the fourth has neither implementation nor
   formulation and **may not be authored in this phase**.
4. Every family needs parameters that **must be fixed before measurement**
   (bandwidth / block length / mean block length / R / seed / kernel). At
   `n = 26` all four are statistically fragile, and the fragility cannot be
   tuned away.
5. **No method is selected here.** The phase ends with a candidate set, a
   parameterization checklist, and a Human decision surface.

---

## 1. H=9 Contract Restatement

```text
horizon = 9
```

means exactly one thing in this design:

```text
forward measurement window

signal bar  = t
entry       = close of bar t + 1
exit        = close of bar t + 1 + 9
observation = one crossover event, one forward return over that window
```

It must **not** be read as, or derived from, any of:

```text
holding period · position duration · capital exposure duration
production trade duration · economic opportunity duration
```

`H3` remains `UNDEFINED`. There is no position, capital, notional, exposure or
holding semantics anywhere in the measurement layer, so the window is a
**measurement** window and nothing else. Every statement below inherits that
boundary.

Two consequences carried into the rest of this document:

```text
EVENT            != independent opportunity
EVENT_OPPORTUNITY = one crossover event -> one research observation
                    (a naming convention for the observation unit,
                     NOT an economic claim)
ALLOW            != INDEPENDENT
```

---

## 2. Observation Structure (recomputed, structure only)

**Method.** Read-only, on the frozen dataset of run root
`data/foundation_runs/vs02b-h03` (BTC/USDT 1h, 1000 bars):

```text
events  = detect_crossover_events(closes, fast=20, slow=50)   # committed code path
usable  = event where (index + 1 + 9) < len(closes)           # fail-closed tail drop
entry   = index + 1        exit = index + 1 + 9
overlap = two observations share at least one bar in [entry, exit]
```

Only indices and timestamps were used. **No return value informed any statement
in this section** (they were not read into the computation).

**Result — matches the expected values, so no STOP:**

| Quantity | Recomputed value | Expected | Match |
|---|---|---|---|
| events detected | 27 | — | — |
| usable n | 26 | 26 | YES |
| tail exclusions | 1 | 1 | YES |
| LONG / SHORT | 13 / 13 | 13 / 13 | YES |
| overlap pairs | 2 | 2 | YES |
| max concurrency | 2 | 2 | YES |
| overlap rate | 7.69% (2/26) | 7.7% | YES |
| first signal ts | `2026-08-23T02:00Z` | — | — |
| last signal ts | `2026-09-27T01:00Z` | — | — |
| event spacing (bars) | min 8 · mean 33.4 · max 75 · median 30–31 | — | — |

Two structural facts follow, and they are the whole structural story:

```text
min gap = 8 bars  ->  any window h <= 8 cannot reach the next event's entry bar
                      => zero overlap for h <= 8
                      => overlap starts EXACTLY at h = 9
```

The two overlapping pairs (both with `gap_bars = 8`, the minimum):

```text
pair 1  signal_bar 328 (SHORT, entry 329, exit 338)
     ↔  signal_bar 336 (LONG,  entry 337, exit 346)   shared bars 337-338

pair 2  signal_bar 605 (LONG,  entry 606, exit 615)
     ↔  signal_bar 613 (SHORT, entry 614, exit 623)   shared bars 614-615
```

Both pairs are **adjacent in event order**. `H4 = ALLOW` means the overlap is
permitted; it does not mean it is absent, and it does not mean the rest of the
set is independent (section 4).

---

## 3. Estimand

```text
E1(h=9) = the mean net edge of the DECLARED H03 EVENT observation population
          at a 9-bar forward measurement window
```

where

```text
population   = the 26 usable crossover events of the declared run
observation  = one event's direction-adjusted forward return over 9 bars
net          = gross observation return minus the frozen research cost basis
               (17 bps, CONSERVATIVE_MODEL, never realized execution cost)
```

Explicitly **not** any of:

```text
E1(h=9)  !=  ExecutionTruth            (no realized fills, no real orders)
E1(h=9)  !=  EconomicSample            (no realized economic sample exists)
E1(h=9)  !=  realized P&L              (never measured, never claimed)
E1(h=9)  !=  independent opportunity mean
                                       (H3 = UNDEFINED: no opportunity semantics)
E1(h=9)  !=  long-run strategy-cell mean
                                       (no stationarity / dependence model declared)
```

`E1` is **not redefined here**. It is: a mean over a declared historical
observation population, with the uncertainty around that mean handled by
inference. That is the entire statistical object.

---

## 4. Dependence Structure

### 4.1 What is known (structural, exact)

```text
dependency map (event_i <-> event_j, by shared forward window)

  i=6  signal 328, entry 329, exit 338
  j=7  signal 336, entry 337, exit 346      gap 8   shared bars 337-338

  i=15 signal 605, entry 606, exit 615
  j=16 signal 613, entry 614, exit 623      gap 8   shared bars 614-615

all other 24 observations: no shared bar with any other observation
```

So the overlap component of the dependence is **fully accounted for**: it comes
only from the forward measurement window, and only for the two pairs whose event
spacing (8 bars) is strictly shorter than the window (9 bars). Verified by
interval comparison, not assumed.

### 4.2 What is NOT known — and must not be assumed away

```text
2 overlapping pairs  DOES NOT IMPLY  "the remaining 24 observations are
                                       independent"
```

Three reasons, in order of importance:

1. **H3 = UNDEFINED.** With no opportunity semantics there is no basis for an
   independence claim about the observation population. The contract cannot
   assert independence it never declared.
2. **Non-overlapping forward windows can still be dependent.** The underlying
   bar-return process shows volatility/regime clustering; two events 30 bars
   apart can still sit in the same market state (`trending`), and the H03
   registry itself conditions on a regime label. Disjoint windows are not
   automatically independent draws.
3. **The prior dependence evidence does not transfer.** The recorded
   `ACF(1) = 0.815 / 0.711` and `N_eff ≈ 61-73 / 123-143` were measured on the
   **STATE bar-level** series (`n = 497 / 447`) produced by `measure_oos`. That
   is a different observation population with a different construction. Quoting
   those numbers as if they described the 26-event series would be an error.

```text
status of the EVENT-series dependence diagnostic = NOT MEASURED (this phase)
```

It is not measured here deliberately: the phase restricts itself to method
preparation and permits no new evidence production. It is listed as a required
input to the *next* phase (section 8), to be computed before the method is
locked.

### 4.3 The shape of the problem

```text
inference must be valid for:
    an IRREGULARLY SPACED series (event index != bar index; gaps 8..75 bars)
    with a KNOWN 2-pair overlap at lag 1 in event order
    and an UNKNOWN residual dependence that may not be set to zero by assumption
```

That combination — small `n`, irregular spacing, partial known overlap, unknown
residual dependence — is what every candidate family below has to survive.

---

## 5. Candidate Inference Methods

Candidate set is **closed** by this command:

```text
HAC / Newey-West
Moving Block Bootstrap
Stationary Bootstrap
Overlap-specific analytic variance
```

No other family may be introduced. In particular, the non-overlap-sampling
option that appears in earlier decision documents is **not** in this set: it
changes the declared observation population and is therefore an H2/H4 contract
decision that `H4 = ALLOW` has already settled — not an inference family.

Each family below answers the same twelve questions.

### 5.1 HAC / Newey-West

| # | Question | Answer |
|---|---|---|
| 1 | variance / distribution estimated | the kernel-weighted **long-run variance** of the observation series; `se(mean) = sqrt(LRV / n)`; asymptotically normal mean |
| 2 | applicable to `E1(h=9)`? | **partially** — it is the canonical variance estimator for a mean under serial dependence, and E1 is a mean; but its derivation assumes a **regularly indexed** series whose autocovariance depends on the lag *index*, while the event series is irregularly spaced (gaps 8-75 bars). It treats "lag 1" as "the next event", not "the next bar" |
| 3 | event-level dependence | absorbed **in event order**: the two overlap pairs (lag 1) plus any residual dependence among later-separated events. It cannot see the bar spacing, so a gap of 8 and a gap of 75 look the same at lag 1 |
| 4 | the 2 overlap pairs | both are **lag-1 in event order** (verified above), so they are inside the kernel's support as soon as bandwidth >= 1; the open question is only the bandwidth value, which is the researcher degree of freedom |
| 5 | problems at n=26 | the standard automatic rule `4(n/100)^(2/9)` gives **~3** at n=26 — below the physical dependence length implied by a 9-bar window; raising it to >= 8 leaves more autocovariance terms than a robust fraction of 26 points, and the LRV estimate becomes unstable. Asymptotic justification is weak at this `n` |
| 6 | C1 tail mapping | lower endpoint `= mean_net - 1.96 * sqrt(LRV/n)`; tail semantics unchanged (two-sided central 95%, effective alpha = 2.5%) |
| 7 | lower endpoint | exactly the line above |
| 8 | parameters required | kernel (e.g. Bartlett) · bandwidth, or a bandwidth **rule** · small-sample/df correction · whether the bandwidth is fixed a priori |
| 9 | contract declaration | `inference_family: HAC_NW`, `hac_kernel`, `hac_bandwidth` (or `hac_bandwidth_rule`), `hac_small_sample_correction` |
| 10 | existing implementation | **none in `src/`** — a repository search for HAC/Newey-West/statsmodels usage in `src/` and `scripts/` returns nothing. The prior audit's HAC numbers came from audit-only code that is not part of the product. Adoption means **new** production code and either a new dependency or a hand-rolled kernel estimator |
| 11 | prior evidence | at `n = 497` HAC covered 0.83-0.95 across the simulated DGPs (best-behaved alongside non-overlap sampling). **Support exists only at large n; there is no evidence at n = 26** |
| 12 | new researcher DoF | bandwidth (dominant) · kernel · small-sample correction · the "HAC on irregularly spaced events" modelling assumption |

### 5.2 Moving Block Bootstrap (MBB)

| # | Question | Answer |
|---|---|---|
| 1 | variance / distribution estimated | the **sampling distribution of the sample mean**, by resampling contiguous blocks of the event-ordered series with replacement; the CI is a percentile interval of the resampled means |
| 2 | applicable to `E1(h=9)`? | **partially** — same indexing caveat as HAC: a fixed block length is expressed in *event count*, which is not a fixed physical window when spacing is irregular |
| 3 | event-level dependence | preserved only **up to the block length** `L` events; dependence between events more than `L` apart is destroyed by resampling, so `L` *is* the dependence model |
| 4 | the 2 overlap pairs | adjacent in event order, so any `L >= 2` preserves them; expressing the physical 9-bar window in event units requires `L` of about 9 events (the first lag whose bar gap exceeds 9) |
| 5 | problems at n=26 | `L = 9` leaves only `26 - 9 + 1 = 18` distinct blocks; the resampled means take few distinct values, the 2.5% quantile is a coarse, unstable statistic, and increasing R makes the interval *more precisely computed*, not more accurate |
| 6 | C1 tail mapping | lower endpoint `= 2.5th percentile of resampled means - cost` — the same convention the existing event statistics module already uses |
| 7 | lower endpoint | exactly the line above |
| 8 | parameters required | block length `L` (fixed value or a data-based rule) · replication count `R` · seed (reproducibility, not expectation) |
| 9 | contract declaration | `inference_family: MBB`, `block_length` (or rule), `bootstrap_r`, `bootstrap_seed`, `ci_tail: percentile-two-sided-95` |
| 10 | existing implementation | **yes, adjacent**: `claim_stats.circular_block_bootstrap_means` (committed; circular; block `= max(1, floor(sqrt(n)))`) and it is already reused by `application/event_qualification_statistics.py`; `research/wave2b.time_block_bootstrap_mean_ci` (committed; timestamp blocks, adaptive shrink) also exists. A true *moving* (non-circular) block variant does not |
| 11 | prior evidence | at `n = 497` MBB covered 0.83-0.89 (i.i.d. 0.867) — a modest under-coverage even at large n, driven by the block choice. **No evidence at n = 26** |
| 12 | new researcher DoF | block length (dominant; the audit measured interval width 18.2 -> 45.2 bps across block 1..22 on the STATE series) · `R` · seed |

### 5.3 Stationary Bootstrap

| # | Question | Answer |
|---|---|---|
| 1 | variance / distribution estimated | the same target as MBB (distribution of the mean), but with **geometrically distributed random block lengths** with mean `L`, which removes fixed-block boundary artefacts |
| 2 | applicable to `E1(h=9)`? | **partially** — identical indexing caveat as MBB: the mean block length is in event units, not bars |
| 3 | event-level dependence | preserved only up to the mean block length; same "the block length is the model" property |
| 4 | the 2 overlap pairs | preserved for any mean block length >= 2, but the physical 9-bar window again needs a mean of ~9 event steps |
| 5 | problems at n=26 | with mean block ~9 over 26 events, the expected number of independent blocks is roughly 3; fewer blocks means the resampled-mean distribution is close to a handful of averages. Smoother than MBB, not more informative |
| 6 | C1 tail mapping | same percentile convention as MBB |
| 7 | lower endpoint | 2.5th percentile of resampled means minus cost |
| 8 | parameters required | mean block length `L` (and its rule) · `R` · seed |
| 9 | contract declaration | `inference_family: STATIONARY_BB`, `mean_block_length`, `bootstrap_r`, `bootstrap_seed` |
| 10 | existing implementation | **none in `src/`** (repository search). The prior audit's stationary-bootstrap numbers were produced by audit-only code |
| 11 | prior evidence | audit-only, at `n = 497`, comparable to MBB. **No evidence at n = 26** |
| 12 | new researcher DoF | mean block length · `R` · seed |

### 5.4 Overlap-specific analytic variance

| # | Question | Answer |
|---|---|---|
| 1 | variance / distribution estimated | an **analytic** variance for the mean of the declared population that models the `h`-bar forward-window overlap directly instead of estimating a generic long-run variance |
| 2 | applicable to `E1(h=9)`? | conceptually the best **fit** to the stated structure (the overlap has a known, declared cause), but its validity requires an assumption about the within-window return process — for example an MA(`h-1`)-like representation of the overlapping sums. **No such formulation exists in the repository** |
| 3 | event-level dependence | only the overlap component is modelled; dependence among underlying bar returns would still need its own assumption |
| 4 | the 2 overlap pairs | modelled explicitly — this is the only family that names the overlap as the object of interest rather than as a nuisance |
| 5 | problems at n=26 | the estimator's error is dominated by its **assumptions**, not by the asymptotic `n`; the sample autocovariances it feeds on are still estimated from 26 points, so the fragility is not removed, only relocated |
| 6 | C1 tail mapping | lower endpoint `= mean_net - 1.96 * se_overlap` |
| 7 | lower endpoint | exactly the line above |
| 8 | parameters required | the formulation itself (its structure), plus any parameters it introduces |
| 9 | contract declaration | `inference_family: OVERLAP_ANALYTIC`, the formulation identity, and its parameters — none of which can be named until a formulation exists |
| 10 | existing implementation | **none** |
| 11 | prior evidence | **none** — no overlap-specific estimator appears in the prior audit |
| 12 | new researcher DoF | the **largest** of the four: the formulation is itself a modelling choice with no repository precedent |

```text
Consequence for the candidate set:
  the family NAME belongs to the set, but it is NOT ADOPTABLE in this phase,
  because adopting it requires authoring a formulation that this phase is
  explicitly forbidden to invent. It is recorded as a live candidate whose
  blocker is "no formulation exists in the repository".
```

### 5.5 Reading of the candidate set (no winner)

```text
existing implementation + large-n evidence, no n=26 evidence : HAC, MBB (both adjacent)
no implementation, no evidence, needs an authored formulation : stationary BB, overlap-analytic
excluded by prior evidence (unchanged)                        : plain IID normal
                                                                Student-t
excluded as a rule (option, not family)                       : non-overlap sampling
not inheritable by default                                    : Claim Plane circular BB
                                                                with block = floor(sqrt(n))
```

The Claim Plane rule (`floor(sqrt(n))` = 5 at n=26) is neither adopted nor
rejected here; it retains the status the prior audit gave it: *no recorded
rationale, and it under-covered even i.i.d. data*. It may only be adopted if the
design justifies the rule for **this** estimand and this observation structure.

---

## 6. Small-sample Analysis (`n = 26`)

```text
n = 26   vs   n >= 50
```

`n >= 50` is an **existing Certification parameter and is not changed by this
phase**. It is also **structurally unreachable** on this dataset: 27 events
exist, 26 survive the fail-closed tail rule, and no horizon in the repository's
provenance set produces 50 usable events. The honest statement is that the
threshold cannot be met here — not that it should be adjusted.

The only question this phase answers is:

> at `n = 26`, what are each candidate method's statistical usability,
> stability and coverage risk?

| Family | Usability at n=26 | Stability | Coverage risk |
|---|---|---|---|
| HAC / NW | usable with a declared bandwidth | bandwidth-dependent; automatic rule (~3) is below the 9-bar dependence length, a large bandwidth is unstable at this `n` | unknown — never measured at this `n`; large-`n` coverage was 0.83-0.95 |
| MBB | usable only with a declared block length; `L >= 9` leaves 18 blocks | low: the resampled-mean distribution is coarse and its 2.5% quantile is dominated by a few order statistics | unknown and likely below nominal; large-`n` coverage 0.83-0.89 |
| Stationary BB | usable with a declared mean block length | low: ~3 effective independent blocks at mean length ~9 | unknown; large-`n` comparable to MBB |
| Overlap-analytic | not usable — no formulation exists | n/a | n/a |

Cross-cutting small-sample risks that no family removes:

```text
1. the observation distribution is heavy-tailed (recorded in the prior
   audit-only horizon table: at h=9, mean gross +67.8 bps vs median +12.1 bps,
   stdev ~153 bps). The mean of 26 observations is therefore dominated by a
   few extreme events, and every interval above is correspondingly fragile.
   NOTE: this is recorded as a LIMITATION, and it was NOT used to select or
   deselect any method in section 5.
2. effective alpha = 2.5% (C1) with n = 26 means the decision rests on a
   single lower order statistic of whatever uncertainty model is used.
3. bootstrap-based intervals do not become more accurate with a larger R;
   R only reduces Monte Carlo noise, not estimation error.
```

```text
CONCLUSION: no candidate becomes "usable because n is small". All four are
fragile at n = 26, the fragility is a property of the evidence, and it must be
DECLARED in the contract rather than hidden behind parameter tuning.
```

---

## 7. C1 Tail Compatibility

```text
C1 = two-sided central 95%, LOWER endpoint compared against the 22 bps hurdle,
     effective alpha = 2.5%.  UNCHANGED by this phase.
```

Mapping each family to C1:

| Family | Lower endpoint under C1 | Tail convention |
|---|---|---|
| HAC / NW | `mean_net - 1.96 * se_LRV` | two-sided central 95% (lower tail 2.5%) |
| MBB | `2.5th percentile of resampled means - cost` | percentile two-sided central 95% |
| Stationary BB | `2.5th percentile of resampled means - cost` | percentile two-sided central 95% |
| Overlap-analytic | `mean_net - 1.96 * se_overlap` | two-sided central 95% |

```text
Two facts worth stating explicitly:
  - the tail CONVENTION is C1 in all four rows; what differs is how the
    uncertainty is estimated, not which tail is used;
  - the committed event-statistics module already takes the 2.5% / 97.5%
    bootstrap percentiles, and the committed Certification CI already takes the
    1.96 normal lower endpoint. Both are C1-compatible; the contract must state
    WHICH construction applies, because a percentile interval and a
    normal-approximation interval are different objects even though they share
    the same nominal tail.
```

Not permitted, and not considered here: switching to a one-sided 95% lower
bound (critical value 1.645, effective alpha 5%) or any other tail convention.
That is a loosening of the gate and would be a separate governance decision.

---

## 8. Parameterization Requirements (must be fixed BEFORE measurement)

```text
ORDERING IS BINDING:
    declare contract fields  ->  LOCK  ->  measure  ->  infer  ->  read vs 22 bps
NEVER:
    measure  ->  try methods  ->  pick the favourable result
```

| # | Item | Value / requirement | Who fixes it |
|---|---|---|---|
| 1 | `signal_semantics` | `EVENT` (MA20/MA50, re-cross required) | frozen |
| 2 | `observation_unit` | `EVENT_OPPORTUNITY` (naming only, not economic) | frozen |
| 3 | `horizon` | `9` — forward measurement window | frozen |
| 4 | `entry` / `exit` | `t + 1` close / `t + 1 + 9` close | frozen |
| 5 | `estimand` | `E1(h=9)` | frozen |
| 6 | `economic_opportunity` | `UNDEFINED` | fixed by evidence |
| 7 | `overlap_policy` | `ALLOW` | frozen |
| 8 | `tail_semantics` | `C1` (two-sided central 95%, lower endpoint, alpha 2.5%) | frozen |
| 9 | `cost_basis` | 17 bps research `CONSERVATIVE_MODEL` (never realized) | frozen |
| 10 | `hurdle_reference` | 22 bps, referenced only at the final reading | frozen |
| 11 | **population scope** | pooled 26 observations, or per-direction (13 LONG / 13 SHORT)? | **OPEN — Human** |
| 12 | **inference family** | one of the four candidates | **OPEN — Human** |
| 13 | **tuning parameters** | kernel + bandwidth (or rule) · block length, or mean block length · `R` · seed · small-sample correction | **OPEN — fixed after #12, before measurement** |
| 14 | dependence diagnostic of the EVENT series | `ACF(1..k)` and an effective-sample-size estimate on the 26-event series (not the STATE series) | **required input before LOCK** |
| 15 | LOCK-time freezing | the evaluation contract must freeze #1-#14 (the D7 gap: no such enumeration exists today) | **OPEN — Human** |

```text
Item #11 is a genuine, easily-missed decision: the existing event statistics
module computes LONG and SHORT separately (n = 13 each), while "E1 over the
declared population" would be the pooled 26. Choosing both directions means the
existing multiplicity semantics (tests > 1 -> correction required) apply to this
unit — a fact, not a recommendation.
```

```text
Determinism requirement that already exists and should be reused:
    application/event_qualification_statistics.derive_event_seed(...)
derives a canonical seed from the input identity parts, so a bootstrap seed can
be reproducible rather than chosen. Reusing it is preferable to inventing a new
seed discipline.
```

---

## 9. Researcher-Degree-of-Freedom Risks

| DoF | Where it enters | Bounded by |
|---|---|---|
| bandwidth choice (HAC) | after seeing the result, a wider bandwidth widens the interval | a declared rule + LOCK |
| block length / mean block length (MBB / stationary) | interval width varied 18.2 -> 45.2 bps across blocks in the prior audit | a declared rule + LOCK |
| bootstrap `R` | Monte Carlo noise only (not accuracy) | declare `R` |
| seed | reproducibility only (not expectation) | reuse `derive_event_seed` |
| kernel | LRV weighting | declare kernel |
| population scope (pooled vs per-direction) | changes both the estimate and `n` | Human decision (#11) |
| method choice (HAC vs MBB vs stationary vs analytic) | choosing after seeing which yields a lower bound above 22 bps | method selection strictly precedes measurement; LOCK-time freeze |
| small-sample correction | a correction changes the effective critical value | declare it explicitly if used |

```text
The single most dangerous freedom is not any parameter: it is the ORDER of
operations. Every parameter above is harmless if fixed before measurement and
fatal if chosen afterwards, because the entire design exists to prevent
"measure, then pick".
```

Explicitly not a lever in this design:

```text
H4 = ALLOW  does NOT choose an inference method.
            It fixes the observation structure (overlap stays).
h = 9       does NOT imply HAC.
overlap = 2 does NOT imply a bootstrap.
```

---

## 10. Recommended Design Boundary

What the statistical design **may** contain, when it is eventually authored:

```text
- exactly one inference family, chosen from the closed candidate set
- its full parameter set, declared with the rule that produced each number
- an explicit statement of what dependence the family is assumed to capture
- an explicit statement that residual dependence beyond the overlap is
  UNKNOWN, not zero
- the C1 lower endpoint as the decision statistic
- a statement of what the method does NOT claim (H3 = UNDEFINED)
```

What the design **may not** contain:

```text
- any new inference family
- any new horizon value, or any horizon family
- any change to 22 bps / 17 bps / n >= 50 / net > 0
- any change to Certification or Claim governance
- any new Human Gate or identity namespace
- any economic/position/capital semantics (H3 stays UNDEFINED)
- any parameter chosen with knowledge of the H03 measurement result
```

```text
Blocking prerequisites before a design can be locked:
  1. Human choice of inference family (#12)
  2. Human choice of population scope (#11)
  3. the EVENT-series dependence diagnostic (#14)
  4. the parameter set (#13), declared before measurement
```

---

## 11. Human Decisions Still Required

```text
HD-1  Inference family
      HAC / Newey-West | Moving Block Bootstrap | Stationary Bootstrap |
      Overlap-specific analytic variance

HD-2  Population scope of E1(h=9)
      pooled 26 observations | per direction (13 LONG / 13 SHORT)
      (if per direction: the existing multiplicity semantics apply — m >= 2)

HD-3  If HD-1 = overlap-specific analytic variance: a formulation must exist
      before it can be adopted. This phase may not author one.

HD-4  Tuning parameters (reportable, but Human-approvable):
      kernel + bandwidth (or rule) | block length or mean block length |
      R | seed discipline | small-sample correction

HD-5  Whether the LOCK-time evaluation contract must freeze the full inference
      contract (the recorded D7 gap), so that "method chosen after the result"
      is structurally impossible rather than merely forbidden

HD-6  Confirmation that C1 stays as the tail convention, and that it is
      satisfied by whichever construction HD-1 selects
```

```text
None of these is decided here. This phase reports the surface and stops.
```

---

## 12. STOP / Boundary

### 12.1 Direct answers to the phase's five questions

**Q: For H03 with HORIZON=9, what inference problem are we actually solving?**

```text
Estimating the mean (E1(h=9)) of a declared population of 26 crossover-event
observations, each carrying a 9-bar forward measurement return net of the frozen
17 bps research cost, and placing a C1 two-sided 95% lower endpoint on that mean
to compare against the frozen 22 bps hurdle.

The population is irregularly spaced (gaps 8-75 bars), contains 2 known
overlap pairs at lag 1 in event order, and has UNKNOWN residual dependence.
The problem is therefore: a mean of a small, irregularly spaced, weakly and
partially dependent sample, with a heavy-tailed observation distribution.
```

**Q: Which existing inference families are technically admissible?**

```text
admissible and implementable today (adjacent committed code):
    HAC / Newey-West                  (new production code needed)
    Moving Block Bootstrap            (claim_stats core + event statistics exist;
                                       block rule must be justified)
    Stationary Bootstrap              (new production code needed)

admissible by name only, blocked on a missing formulation:
    Overlap-specific analytic variance

excluded (unchanged prior evidence / status):
    plain IID normal          EXCLUDED
    Student-t                 EXCLUDED
    Claim Plane circular BB   NOT INHERITED
    non-overlap sampling      not an inference family (an H2/H4 contract change)
```

**Q: What parameters must be locked BEFORE measurement?**

```text
inference family · kernel and bandwidth (or bandwidth rule) · block length or
mean block length (or rule) · bootstrap R · seed discipline · small-sample
correction · population scope (pooled vs per direction) · tail convention (C1)
· cost basis (17 bps) · hurdle reference (22 bps)
```

**Q: Which choices require Human approval?**

```text
HD-1 inference family · HD-2 population scope · HD-3 acceptability of an
overlap-analytic formulation (if that family is wanted) · HD-4 the parameter set
· HD-5 whether the LOCK-time contract freezes the inference contract ·
HD-6 confirmation that C1 stays the tail convention
```

**Q: What must NOT be chosen after seeing the H03 result?**

```text
the inference family · the bandwidth / block length / R / seed · the kernel ·
the small-sample correction · the population scope (pooled vs per direction) ·
the tail convention · any of 22 bps / 17 bps / n >= 50 / net > 0
```

### 12.2 Phase boundary

```text
Code changes            : NONE
Research changes        : NONE
Contract changes        : NONE
Governance changes      : NONE
Threshold changes       : NONE (22 / 17 / n>=50 / net>0)
CI implemented          : NO
Inference method chosen : NO
Horizon family created  : NO
Identity created        : NONE
Human Gate created      : NONE
Economic semantics      : NONE (H3 stays UNDEFINED)
Claim / Qualification / Candidate / Certification created : NONE
New research run        : NONE (no new evidence produced)
Orders                  : ZERO (real / demo / testnet / mainnet)
Frozen Zone             : ZERO-DIFF
Commit                  : NOT DONE
Push                    : NOT DONE
```

### 12.3 Final state

```text
HORIZON = 9
HORIZON SEMANTICS = FORWARD MEASUREMENT WINDOW

STATISTICAL DESIGN = PREPARATION COMPLETE
INFERENCE METHOD = UNRESOLVED
CI = NOT IMPLEMENTED
RESEARCH = UNCHANGED
CODE = UNCHANGED
GOVERNANCE = UNCHANGED
THRESHOLDS = UNCHANGED
FROZEN ZONE = ZERO-DIFF
ORDERS = ZERO
COMMIT = NOT DONE
PUSH = NOT DONE
```

```text
STOP. No formal Statistical Implementation is entered.

Artefacts added    : H03-STATISTICAL-DESIGN-PREPARATION.md (this file)
Artefacts unchanged: audit-h03-h9-dependency-map.json and every prior audit /
                     draft in 18-22bps-statistical-decision/
```
