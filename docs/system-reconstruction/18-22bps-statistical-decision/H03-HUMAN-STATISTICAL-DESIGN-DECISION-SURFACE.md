# H03 — Human Statistical Design Decision Surface

> **Type:** read-only decision preparation (`AUDIT ONLY — NON-CANONICAL`).
> Consolidates the Human decision surface that
> `H03-HORIZON-FAMILY-DECISION-ANALYSIS.md` and
> `H03-STATISTICAL-DESIGN-PREPARATION.md` already established.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **No new evidence, no measurement, no inference, no CI, no code change.**
> Only existing documents and existing source were read.

```text
Frozen inputs (unchanged):
    H1 = EVENT · H2 = EVENT_OPPORTUNITY · H3 = UNDEFINED · H4 = ALLOW · H5 = E1
    HORIZON = 9  (semantic type: forward measurement window)
    observation population = 26 usable crossover events of run 50ce0726…
    known overlap = 2 pairs (both gap 8 < h 9), max concurrency 2, rate 7.69%
    cost basis = 17 bps research CONSERVATIVE_MODEL (never realized)
    hurdle = 22 bps (referenced only at the final reading)
    tail semantics = C1 (two-sided central 95%, lower endpoint, effective alpha 2.5%)
```

This document presents decisions only. It declares no winner, no ranking and no
default.

---

## 1. Population Scope

```text
HD-1  Is E1(h=9) the mean over POOLED 26 observations, or over each DIRECTION
      separately (LONG 13 / SHORT 13)?
```

| Aspect | **A — pooled 26** | **B — LONG / SHORT separately** |
|---|---|---|
| estimand | one E1 over the declared event population | two direction-conditional means (`E1_LONG`, `E1_SHORT`), each over 13 observations |
| `n` for the sample gate | 26 | 13 each |
| what it asserts | "the average edge of the declared event population" | "the average edge of the declared population, per direction" |
| `H3` | still `UNDEFINED` — no opportunity semantics either way | still `UNDEFINED` |
| interface with the existing event plane | **no corresponding shape** — see below | matches the existing directional event-plane shape |

### 1.1 Existing multiplicity semantics each option triggers

These are **existing** behaviours, quoted from source. Neither was created or
changed here.

**Claim-plane multiplicity governance** (`src/sigforge/application/multiplicity_governance.py`):

```text
tests_conducted <= 1                        -> NOT_REQUIRED, correction_required = False
tests_conducted  > 1, no declared method    -> BLOCKED,      correction_required = True
tests_conducted  > 1, method declared       -> DECLARED (then COMPUTED / VERIFIED)
the correction METHOD itself is OPEN — code never chooses it
```

```text
A (pooled 26)             : tests_conducted = 1 -> NOT_REQUIRED. No correction.
B (per direction)         : tests_conducted = 2 -> correction_required = True.
                            Without a Human-declared method the status is
                            BLOCKED (fail-closed), exactly as the existing
                            semantics prescribe.
```

**Existing directional-family precedent** (`src/sigforge/application/directional_claim.py` → `directional_family_multiplicity`, decision M1-A):

```text
both directions of ONE hypothesis share ONE multiplicity family
    tests_conducted        = 2   (attempt x direction, claim-level counting)
    enumerated_attempt_count = 1
    correction_method      = "holm-bonferroni"      (a declared method, not invented here)
    p-values               = existing one_sided_p_value(...) per direction
LONG + SHORT are NOT two independent experiments.
No direction axis is minted on the attempt identity.
```

**Event-plane criterion mapping** (`src/sigforge/application/event_qualification_verdict.py`; contract requires exactly `oos / robustness / replication / multiplicity`):

```text
oos          <- Long directional gate
replication  <- Short directional gate (the directional replication)
robustness   <- stability diagnostic availability (never FAIL)
multiplicity <- aggregation completeness (PASS when both directions ran)

This is a DIFFERENT meaning of "multiplicity" from the claim plane's
multiple-testing correction above. Both meanings already exist in the repository;
neither is changed here.
```

```text
Direct consequence for HD-1:
    A (pooled)        fits the claim-plane multiplicity model (m = 1) but has no
                      counterpart in the directional event plane's four-slot
                      criterion mapping.
    B (per direction) fits the event plane's mapping exactly, and activates the
                      multiplicity correction requirement (method OPEN ->
                      BLOCKED until the Human declares one).
```

Neither consequence is a recommendation. It is what the existing code does.

---

## 2. Inference Family

```text
HD-2  Which family is adopted?  No ranking, no winner, no elimination below.
```

### 2.1 HAC / Newey-West

- **已有实现情况** — no implementation exists in `src/` or `scripts/` (searched for Newey-West / HAC / statsmodels usage: none). Adoption requires new production code plus either a new dependency or a hand-rolled kernel estimator. The prior audit's HAC numbers came from audit-only code that is not part of the product.
- **当前适用性约束** — estimates a long-run variance and assumes a **regularly indexed** series; the event series is irregularly spaced (gaps 8-75 bars), so "lag 1" means "the next event", not "the next bar". Both known overlap pairs are lag-1 in event order, so they are inside the kernel support as soon as bandwidth >= 1. The standard automatic bandwidth rule gives ~3 at n=26, below the 9-bar dependence length; a large bandwidth leaves an unstable estimator at n=26. No coverage evidence exists at this `n`.
- **需要锁定的参数** — kernel · bandwidth (fixed value or a declared rule) · small-sample/df correction · whether the bandwidth is fixed a priori.
- **不能由 Codex 自行决定的事项** — the bandwidth (or its rule), the kernel, any small-sample correction, whether to apply HAC at all, and the assumption that HAC is legitimate on irregularly spaced observations.

### 2.2 Moving Block Bootstrap

- **已有实现情况** — adjacent implementations exist and are committed: `claim_stats.circular_block_bootstrap_means` (circular; block `= max(1, floor(sqrt(n)))`), already reused by `application/event_qualification_statistics.py` (commit `660f12e`); and `research/wave2b.time_block_bootstrap_mean_ci` (timestamp blocks, adaptive shrink). A true non-circular moving-block variant does not exist.
- **当前适用性约束** — block length is expressed in **event count**, not bars; the block length *is* the dependence model. `L >= 2` preserves the two known overlap pairs, but expressing the physical 9-bar window in event units needs `L` around 9 events. At n=26 `L = 9` leaves 18 distinct blocks, so the 2.5% quantile of the resampled means is coarse and unstable. Prior coverage at `n = 497` was 0.83-0.89 (i.i.d. 0.867); no evidence at n=26.
- **需要锁定的参数** — block length `L` (or a declared rule) · replication count `R` · seed discipline · the tail convention (C1 percentile form).
- **不能由 Codex 自行决定的事项** — the block length or its rule, `R`, the seed discipline, whether the existing `floor(sqrt(n))` rule is acceptable for this estimand, and whether a circular or moving variant is used.

### 2.3 Stationary Bootstrap

- **已有实现情况** — none in `src/` (searched). The prior audit's stationary-bootstrap numbers were produced by audit-only code.
- **当前适用性约束** — same target as MBB with geometrically distributed random block lengths (mean `L`), which removes fixed-block boundary artefacts but not the indexing caveat. With mean block ~9 over 26 events, the expected number of independent blocks is about 3. No coverage evidence at n=26.
- **需要锁定的参数** — mean block length `L` (and its rule) · `R` · seed discipline · tail convention.
- **不能由 Codex 自行决定的事项** — the mean block length or its rule, `R`, the seed discipline, and the choice of this family rather than another.

### 2.4 Overlap-specific analytic variance

- **已有实现情况** — none. No overlap-specific estimator appears anywhere in the repository or in the prior audit.
- **当前适用性约束** — the only family that models the `h = 9` overlap explicitly, but its validity depends on a stated assumption about the within-window return process (e.g. an MA(`h-1`)-like representation of the overlapping sums). **No such formulation exists**, and it may not be invented in this phase or by Codex at any point. Its error is dominated by its assumptions, not by `n`.
- **需要锁定的参数** — the formulation itself, plus any parameters it introduces (cannot be named until a formulation exists).
- **不能由 Codex 自行决定的事项** — the entire formulation, and therefore whether this family is usable at all.

```text
The candidate set is CLOSED. No other family may be introduced.
Excluded and unchanged: plain IID normal, Student-t, Claim-Plane sqrt(n)
circular BB (not inherited), and non-overlap sampling (a contract change, not
a family).
```

---

## 3. Parameter Lock Surface

```text
Every item below must be fixed BEFORE measurement, once HD-2 selects a family.
```

| # | Item | Requirement | Fixed by |
|---|---|---|---|
| 1 | `kernel` | name the kernel (only if HAC is selected) | Human (HD-3) |
| 2 | `bandwidth` / rule | fixed integer or a declared rule, stated with its justification | Human (HD-3) |
| 3 | `block_length` / `mean_block_length` / rule | only if a block bootstrap is selected; block rule must be justified for this estimand | Human (HD-3) |
| 4 | `bootstrap_R` | declared integer | Human (HD-3) |
| 5 | seed discipline | deterministic derivation from identity, not a chosen number | Human (HD-4) |
| 6 | small-sample correction | declared explicitly, with its effect on the critical value | Human (HD-5) |
| 7 | population scope | pooled 26 or per direction | Human (HD-1) |
| 8 | `C1 tail` | two-sided central 95%, lower endpoint, alpha 2.5% | Human (HD-7) |
| 9 | `cost_basis` = 17 bps | research `CONSERVATIVE_MODEL`, never realized | frozen |
| 10 | `hurdle_reference` = 22 bps | referenced only, never derived from the result | frozen |

```text
Already-frozen fields that must travel with these:
    signal_semantics = EVENT · observation_unit = EVENT_OPPORTUNITY ·
    horizon = 9 (forward measurement window) · entry = t+1 close ·
    exit = t+1+9 close · estimand = E1(h=9) ·
    economic_opportunity = UNDEFINED · overlap_policy = ALLOW
```

---

## 4. LOCK Semantics

### 4.1 What must enter the Statistical Contract

```text
signal_semantics · observation_unit · horizon · entry_semantics · exit_semantics
estimand · economic_opportunity (UNDEFINED) · overlap_policy
population_scope · inference_family
kernel · bandwidth (or rule) · block_length / mean_block_length (or rule)
bootstrap_R · seed discipline · small_sample_correction
tail_semantics (C1) · cost_basis (17 bps) · hurdle_reference (22 bps)
PIT policy · reproducibility statement
```

### 4.2 What must not change after LOCK

```text
every field listed in 4.1 — in particular the inference family and every tuning
parameter. A post-LOCK change to any of them is not an edit; it is a new
evaluation with a new contract and therefore new evidence.
```

### 4.3 Carrier gap that the Human is being asked about

```text
observed today (read-only, run 50ce0726…):
    evaluation_contract.json  = a RUN ARTEFACT with {cert_bar_bps, cost_bps,
                                horizon_bars, min_samples} only — no estimand, no
                                observation unit, no inference family, no
                                parameters
    no_unit_lock.json         = states explicitly that NO unit LOCK exists and
                                that its sha256 "MUST NOT be interpreted as a
                                unit LOCK or admission"
=> nothing today can carry 4.1. The Statistical Contract has no existing
   carrier; whether one is created, and how, is a Human decision (HD-6).
   This document does not create one.
```

### 4.4 If a diagnostic shows the method does not apply

```text
STOP — fail closed, and do not silently substitute.

    the design is NOT adjusted to fit the result
    the family is NOT swapped for another candidate
    the parameter is NOT re-tuned
    the measurement is NOT re-run with a new method

    the diagnostic outcome is reported, the contract is marked unusable,
    and the decision returns to HD-1 / HD-2 / HD-3.

Two stop conditions are already known and must be honoured:
    - the EVENT-series dependence diagnostic contradicts the selected family's
      assumed dependence structure;
    - the selected family requires a formulation or a parameter rule that does
      not exist at LOCK time.
```

### 4.5 Prohibition on result-driven selection

```text
BINDING ORDER:
    declare contract fields  ->  LOCK  ->  measure  ->  infer  ->  read vs 22 bps

FORBIDDEN:
    measure  ->  try methods  ->  pick the favourable one

The family, every parameter, the population scope and the tail convention must
all predate the measurement. This is the only structural defence, because the
contract carrier does not exist yet (4.3).
```

---

## 5. Pre-LOCK Inputs

Facts that must exist before the contract can be locked. **None is produced
here**; this phase generates no evidence.

| # | Input | Status |
|---|---|---|
| 1 | Human decisions HD-1 .. HD-7 | **OPEN** |
| 2 | EVENT-series dependence diagnostic (`ACF(1..k)`, effective sample size) computed on the **26-event** series — not the STATE bar-level series | **PRODUCED** — see Appendix A (ACF measured; effective sample size not stable at n=26) |
| 3 | Confirmation that prior dependence evidence (ACF 0.815 / 0.711; N_eff 61-73 / 123-143) is **not** evidence about the event series | recorded in `H03-STATISTICAL-DESIGN-PREPARATION.md` §4.2 |
| 4 | Detector parameters and run identity (`fast=20`, `slow=50`, run `50ce0726…`, dataset identity) | available |
| 5 | Confirmation that the existing H03 evidence is `REINTERPRETATION_REQUIRED` (it was produced with STATE semantics) | recorded in `H03-STATISTICAL-CONTRACT-DRAFT.md` §9 |
| 6 | The `min_n` value that will apply to the event measurement | existing parameter; **not changed here** |
| 7 | Cost-basis provenance (17 bps, `CONSERVATIVE_MODEL`) and hurdle reference (22 bps) as declared contract fields | available |
| 8 | The contract carrier that can hold §4.1 | **§4.3 gap — no carrier exists** |
| 9 | If B (per direction): a Human-declared multiplicity correction method | **OPEN** — otherwise status is `BLOCKED` by existing semantics |
| 10 | If the overlap-analytic family is wanted: an existing formulation | **DOES NOT EXIST** |

---

## 6. Human Decision Form

```text
HD-1  Population Scope        :  [ ] A pooled 26        [ ] B LONG/SHORT separately
HD-2  Inference Family        :  [ ] HAC/Newey-West  [ ] Moving Block Bootstrap
                                  [ ] Stationary Bootstrap
                                  [ ] Overlap-specific analytic variance
HD-3  Parameters              :  kernel=____  bandwidth/rule=____
                                  block_length / mean_block_length / rule=____
                                  bootstrap_R=____
HD-4  Seed                    :  [ ] reuse deterministic identity-derived seed
                                  [ ] other (state it) : ____
HD-5  Small-sample correction :  [ ] none declared   [ ] declared : ____
HD-6  LOCK semantics          :  must §4.1 fields be frozen in a Statistical
                                  Contract before measurement?
                                  [ ] yes  [ ] no   carrier : ____
HD-7  C1 confirmation         :  [ ] confirm C1 (two-sided central 95%, lower
                                  endpoint, alpha 2.5%) stays the tail convention
```

```text
A single question with no default, in one line:

    "pooled 26 or per direction; which family; which parameters; which seed
     discipline; which correction; frozen how; C1 confirmed?"

Answering the form does not by itself lock anything: the lock is a separate,
explicit action performed only after every Pre-LOCK input in section 5 exists.
```

---

## 7. Boundary and Final State

```text
Code changes            : NONE
Research changes        : NONE
Contract changes        : NONE
Governance changes      : NONE
Threshold changes       : NONE (22 / 17 / n>=50 / net>0)
New research evidence   : NONE
Measurement run         : NO
Inference run           : NO
CI generated            : NO
Claim / Qualification   : NOT ENTERED
Horizon family created  : NO
Identity created        : NONE
Human Gate created      : NONE
Economic semantics      : NONE (H3 stays UNDEFINED)
Orders                  : ZERO (real / demo / testnet / mainnet)
Frozen Zone             : ZERO-DIFF
Commit                  : NOT DONE
Push                    : NOT DONE
```

```text
INFERENCE METHOD   = UNRESOLVED
POPULATION SCOPE   = UNRESOLVED
STATISTICAL CONTRACT = NOT LOCKED
MEASUREMENT        = NOT STARTED
CI                 = NOT IMPLEMENTED
CODE               = UNCHANGED
RESEARCH           = UNCHANGED
FROZEN ZONE        = ZERO-DIFF
ORDERS             = ZERO
COMMIT             = NOT DONE
PUSH               = NOT DONE
```

```text
STOP.

Artefact added     : H03-HUMAN-STATISTICAL-DESIGN-DECISION-SURFACE.md (this file)
Left unchanged     : H03-STATISTICAL-DESIGN-PREPARATION.md,
                     H03-HORIZON-FAMILY-DECISION-ANALYSIS.md and all prior
                     audits / drafts in 18-22bps-statistical-decision/
```

---

# Appendix A — EVENT-Series Dependence Diagnostic

> **Status:** `AUDIT ONLY — NON-CANONICAL`. This appendix is the Pre-LOCK input
> #2 of section 5. It is a descriptive diagnostic, not a hypothesis test, not
> evidence, and not a method selection.
> **Baseline:** `master` @ `26130fa` (`git rev-parse HEAD`), branch `master` ·
> Frozen Zone ZERO-DIFF. Both H03 documents present and unmodified.

## A.1 Method (exact, reproducible)

```text
dataset      data/foundation_runs/vs02b-h03/dataset   (BTC/USDT 1h, 1000 bars)
run          research_run_id 50ce0726… (frozen H03 run)
code path    detect_crossover_events(closes, fast=20, slow=50)   (committed)
window       signal_bar t · entry = t+1 close · exit = t+1+9 close
tail rule    fail-closed drop when exit >= len(closes)
observation  direction * (closes[exit]/closes[entry] - 1) * 10000 bps
ordering     SERIES 1 = event order (event index), NOT bar order
             SERIES 2 = bar-time order (reported for structure only, A.6)
```

Integrity check performed before anything was computed:

```text
the 26 reconstructed observation values reproduce the frozen values recorded in
audit-h03-h9-dependency-map.json EXACTLY
    max |reconstructed - frozen| = 0.0
=> the series used below is the frozen H03 observation series, not a new one.
```

Estimators (documented because the repository has no canonical implementation —
searched `src/` and `scripts/` for ACF / autocorrelation / effective sample size:
**none found**). Both were used only in a temporary read-only calculation; **no
production code, no `src/` function and no contract was added**.

```text
ACF        rho_k = SUM_{i=1..n-k} (x_i - xbar)(x_{i+k} - xbar)
                   / SUM_{i=1..n}   (x_i - xbar)^2          (k = 1..K)

N_eff      N_eff = n / ( 1 + 2 * SUM_{k=1..K} (1 - k/n) * rho_k )
           (Bartlett-weighted; the SAME estimator convention the preceding H03
            audit used — verified by reproducing its STATE-series values)

k used     k = min(10, n-1) = 10          (as prescribed)
```

```text
ACF is invariant to an additive constant, so applying or not applying the 17 bps
cost basis cannot change any value below. Cost was not applied and was not tuned.
No observation value was modified, reordered, trimmed or sorted by return.
```

## A.2 Event ordering (26 usable events)

```text
idx  signal timestamp (UTC)     signal bar  direction  gap from previous (bars)
  0  2026-08-23T02:00:00Z            125    SHORT      (first)
  1  2026-08-24T03:00:00Z            150    LONG        25
  2  2026-08-26T06:00:00Z            201    SHORT       51
  3  2026-08-27T11:00:00Z            230    LONG        29
  4  2026-08-28T19:00:00Z            262    SHORT       32
  5  2026-08-30T09:00:00Z            300    LONG        38
  6  2026-08-31T13:00:00Z            328    SHORT       28   <- overlap pair 1
  7  2026-08-31T21:00:00Z            336    LONG         8   <- overlap pair 1
  8  2026-09-01T16:00:00Z            355    SHORT       19
  9  2026-09-03T09:00:00Z            396    LONG        41
 10  2026-09-05T04:00:00Z            439    SHORT       43
 11  2026-09-06T07:00:00Z            466    LONG        27
 12  2026-09-07T08:00:00Z            491    SHORT       25
 13  2026-09-09T13:00:00Z            544    LONG        53
 14  2026-09-10T03:00:00Z            558    SHORT       14
 15  2026-09-12T02:00:00Z            605    LONG        47   <- overlap pair 2
 16  2026-09-12T10:00:00Z            613    SHORT        8   <- overlap pair 2
 17  2026-09-14T07:00:00Z            658    LONG        45
 18  2026-09-15T14:00:00Z            689    SHORT       31
 19  2026-09-17T09:00:00Z            732    LONG        43
 20  2026-09-20T12:00:00Z            807    SHORT       75
 21  2026-09-21T06:00:00Z            825    LONG        18
 22  2026-09-23T15:00:00Z            882    SHORT       57
 23  2026-09-25T11:00:00Z            926    LONG        44
 24  2026-09-25T21:00:00Z            936    SHORT       10
 25  2026-09-27T01:00:00Z            964    LONG        28
```

```text
The event sequence index is NOT a bar lag:
    event index 6 -> 7   is event-order lag 1 but a bar gap of 8
    event index 20 -> 21 is event-order lag 1 but a bar gap of 18
Every statistic in A.3-A.5 is computed in EVENT ORDER; bar-time structure is
reported separately in A.6 and is never substituted for it.
```

## A.3 ACF — pooled 26-event series

```text
n = 26    k = 10

lag  1 : -0.2552
lag  2 : -0.1953
lag  3 : -0.0706
lag  4 : +0.0305
lag  5 : -0.0441
lag  6 : -0.0832
lag  7 : +0.1164
lag  8 : +0.0953
lag  9 : -0.0717
lag 10 : -0.0835
```

## A.4 Effective sample size — computed, and NOT STABLE at n=26

```text
n = 26      estimator: Bartlett-weighted, N_eff = n / (1 + 2*SUM (1-k/n) rho_k)

K = 5        N_eff =  6348.798      N_eff / n = 244.1845
K = 10       N_eff = -1413.707      N_eff / n = -54.3734
K = 20       N_eff =   234.819      N_eff / n =   9.0315
K = 25 (=n-1) N_eff =  439.628      N_eff / n =  16.9088
```

```text
Reading (descriptive, not a selection):
  - the estimate is non-monotone in K, changes sign, and exceeds n whenever the
    weighted autocovariance sum is negative or near -1/2 (at K = 10 the
    denominator itself goes negative);
  - this is intrinsic ill-conditioning at n = 26 with no dominant positive
    dependence, not a consequence of a bad cutoff: the parameter-free case
    (K = n-1, which requires no truncation choice at all) is equally
    implausible as an "effective sample size" (16.9 x n);
  - therefore NO N_eff VALUE IS OFFERED AS A GOVERNING QUANTITY, no truncation
    rule is selected, the favourable case is not preferred, and no N_eff
    threshold, gate or minimum-sample rule is created. N_eff remains a
    diagnostic only.
  - the choice-free, stable output of this diagnostic is the ACF in A.3.
```

## A.5 Supplement — LONG (n=13) and SHORT (n=13)

Reported because the computation is nearly free. **Non-informative at this size**
and explicitly unable to resolve the population-scope question.

```text
LONG  n=13   ACF 1..10: -0.3381 -0.1166 -0.1324 +0.0539 -0.1198
                        +0.4030 -0.2678 -0.0216 +0.0030 +0.0942
             N_eff: K=5 -132.502 | K=10 110.854 | K=12 (=n-1) 127.750

SHORT n=13   ACF 1..10: -0.2180 +0.1543 -0.3664 -0.1954 -0.1184
                        +0.2996 -0.1403 +0.2448 -0.2365 +0.0699
             N_eff: K=5 -107.130 | K=10  88.556 | K=12 (=n-1)  89.354
```

```text
Both per-direction series show the same instability. With n = 13, lags beyond
roughly n/4 are not meaningfully estimable, and the values above are reported
for completeness only. Seeing two directional ACFs does NOT decide population
scope: POPULATION SCOPE = UNRESOLVED, unchanged.
```

## A.6 Structural overlap (exact) vs dependence diagnostic (measured)

These are two different objects and are kept apart deliberately.

```text
STRUCTURAL (exact, no estimation):
  overlap pairs = 2   (event 6-7, event 15-16)
  both at event-order lag 1, both with a bar gap of 8 < horizon 9
  shared bars 337-338 and 614-615
  of the 25 adjacent-in-event-order pairs, exactly 2 share any bar;
  the other 23 adjacent pairs have a bar gap strictly greater than 9
  max concurrency 2 · overlap rate 7.69%

MEASURED (pooled, n=26):
  ACF(1) = -0.2552  (negative)
  ACF(2..10) all within +/-0.20

Ordering fact reported for completeness (no causal claim):
  the observed event set alternates direction perfectly: 25 of 25 transitions
  flip direction (S,L,S,L,...,L). Any lag-k statistic on the pooled series is
  therefore computed across two sign conventions; the per-direction series are
  the direction-homogeneous view (A.5).
```

```text
Two statements this appendix is explicitly NOT allowed to make, and does not:
  - that the measured lag-1 value is caused by the known overlap
    (ACF(1) != 0 does not identify its source);
  - that residual dependence beyond the overlap is zero
    (2 structural pairs do not imply independence for the remaining 24,
     and H3 = UNDEFINED forbids an independence claim in any case).
RESIDUAL DEPENDENCE REMAINS UNKNOWN.
```

## A.7 Evidence integrity

```text
no returns used to choose diagnostic parameters (k is prescribed; the estimator
  convention is the preceding audit's; no cutoff was chosen)
no 22 bps comparison performed
no 17 bps tuning performed
no method tuning performed
no result-driven parameter choice
no observation value modified (reconstruction reproduces the frozen values)
no confidence interval, p-value or significance test computed
no winner, no ranking, no recommendation produced
no production code, contract, identity, Horizon family or Human Gate created
```

## A.8 Result

```text
EVENT-SERIES DEPENDENCE DIAGNOSTIC = PASS

  (ACF measured and stable; N_eff computed but NOT STABLE at n = 26 and is
   therefore reported as a range, not as a governing value.)
```

```text
Diagnostic
    n:            26   (pooled)            | 13 LONG / 13 SHORT (supplement)
    k:            10   (= min(10, n-1))

    ACF (pooled): lag 1 -0.2552 | lag 2 -0.1953 | lag 3 -0.0706 | lag 4 +0.0305
                  lag 5 -0.0441 | lag 6 -0.0832 | lag 7 +0.1164 | lag 8 +0.0953
                  lag 9 -0.0717 | lag 10 -0.0835

    N_eff:        NOT STABLE at n=26 — K=5 6348.798 | K=10 -1413.707 |
                  K=20 234.819 | K=25 439.628       (no cutoff selected)
    N_eff / n:    244.18 | -54.37 | 9.03 | 16.91    (reported as a range only)

    Known overlap: 2 pairs (event 6-7, event 15-16), event-order lag 1,
                  bar gap 8 < horizon 9, max concurrency 2, rate 7.69%

    LONG:   n=13, ACF(1) -0.3381, N_eff not stable (K=5 -132.502,
            K=10 110.854, K=12 127.750)
    SHORT:  n=13, ACF(1) -0.2180, N_eff not stable (K=5 -107.130,
            K=10 88.556, K=12 89.354)

Interpretation (no method recommendation)
    observed dependence   : in event order the pooled series shows a small
                            NEGATIVE lag-1 autocorrelation (-0.2552) and no
                            lag beyond 1 above 0.12 in magnitude.
    known overlap         : exact and separate — 2 pairs at event-order lag 1,
                            bar gap 8; the remaining 23 adjacent pairs share no
                            bar at all.
    residual uncertainty  : no stable effective-sample-size figure can be
                            extracted at n = 26, dependence beyond the 2 known
                            overlaps is UNKNOWN, and nothing here identifies the
                            source of the observed lag-1 value.

    EVENT ACF = measured in this appendix.
    STATE ACF = prior evidence (0.815 LONG / 0.711 SHORT, n 497 / 447) measured
                on the bar-level STATE series; the two are NOT interchangeable
                and the STATE values must not be copied onto the EVENT series.
```

```text
Boundary
    Inference method   : UNRESOLVED
    Population scope   : UNRESOLVED
    Statistical Contract : NOT LOCKED
    Measurement        : NOT STARTED
    CI                 : NOT IMPLEMENTED
    Research           : UNCHANGED
    Code               : UNCHANGED
    Frozen Zone        : ZERO-DIFF
    Orders             : ZERO
    Commit / Push      : NOT DONE / NOT DONE

Next Human Decision
    Human must now choose:
      1. population scope
      2. inference family
      3. parameterization
      4. lock semantics
    No measurement is entered.

STOP.
```
