# H03 — HD-2 … HD-7 Decision Support

> **Type:** read-only audit / decision support (`AUDIT ONLY — NON-CANONICAL`).
> No measurement, no CI, no contract lock, no code change, no governance change.
> **Baseline:** `master` @ `26130fa`, branch `master`, 2026-09-30.
> `git status` → only the pre-existing WIP set; `git diff --check` → clean
> (exit 0); Frozen Zone → ZERO-DIFF.
> **This document chooses nothing.** It reports facts, statistical meaning,
> engineering consequences, implementation cost and fail-closed risk.

---

## 1. Executive Summary

### What is known

```text
HD-1 = B  (LONG / SHORT separately)  — fixed by the Human, not re-opened here
E1_LONG and E1_SHORT are two direction-conditional estimands over n = 13 each
horizon = 9 = forward measurement window (entry t+1 close -> exit t+1+9 close)
signal = EVENT crossover · overlap = ALLOW · economic opportunity = UNDEFINED
cost = 17 bps CONSERVATIVE_MODEL · hurdle = 22 bps (reference only)
EVENT ACF(1) = -0.2552 (pooled) · N_eff NOT STABLE · 2 overlap pairs at
event-order lag 1 with bar gap 8
one canonical CI shape exists today: edge +/- 1.96 * stdev / sqrt(n), ddof = 1,
lower endpoint compared against the hurdle (C1 convention)
```

### What is unknown

```text
whether any of the four candidate families can be implemented without new
  production code, and what each costs  (F1/F3: no code exists at all)
what a single numeric parameter rule should be (bandwidth, block length, R, seed)
whether a small-sample correction applies (no canonical precedent exists)
which artifact can carry the statistical contract at all (no carrier exists)
whether the claim-plane or event-plane meaning of "multiplicity" governs H03
residual dependence beyond the 2 known overlap pairs
```

### What decisions remain

```text
HD-2 inference family · HD-3 parameters · HD-4 seed discipline ·
HD-5 small-sample correction · HD-6 LOCK carrier · HD-7 C1 confirmation
```

### What engineering consequence follows from each option

```text
HAC (F1)            : no code exists -> new module + kernel/bandwidth rule;
                      must decide how an irregularly spaced event series is indexed
Moving Block (F2)   : no non-circular implementation; circular core exists but is
                      excluded as H03's method and hardcodes its block rule
Stationary (F3)     : no code exists; adds a distributional assumption over MBB
Overlap analytic (F4): requires a formulation that does not exist anywhere ->
                      a statistical DEFINITION gap, not a coding gap
any choice           : the carrier for the frozen contract does not exist, and
                      the existing event policy rejects unknown fields, so the
                      carrier decision is a prerequisite, not a detail
```

---

## 2. Fixed Inputs

```text
run_id       50ce0726…   dataset data/foundation_runs/vs02b-h03 (BTC/USDT 1h, 1000 bars)
              detector detect_crossover_events(closes, fast=20, slow=50)  (committed)
horizon      9           usable observations 26      LONG 13 / SHORT 13
overlap      2 pairs (event 6-7, 15-16), event-order lag 1, bar gap 8 < 9
             max concurrency 2 · overlap rate 7.69%

signal_semantics     EVENT
observation_unit     EVENT_OPPORTUNITY (naming only — not an economic claim)
estimand             E1(h=9), split per direction by HD-1 = B
entry / exit         t+1 close / t+1+9 close
overlap_policy       ALLOW
economic_opportunity UNDEFINED
cost_basis           17 bps, CONSERVATIVE_MODEL (never realized execution cost)
hurdle               22 bps = PRODUCTION_MIN_EDGE_BPS, governance-locked
tail convention      C1: two-sided central 95%, lower endpoint, effective alpha 2.5%

dependence diagnostic (previous phase, unchanged):
    ACF(1..10) = -0.2552 -0.1953 -0.0706 +0.0305 -0.0441 -0.0832 +0.1164
                 +0.0953 -0.0717 -0.0835
    N_eff = NOT STABLE at n = 26 -> not a governing quantity
    STATE-series ACF (0.815 / 0.711) is prior evidence for a different series
    and is never substituted here
```

**Closed list.** Only F1 HAC/Newey-West, F2 Moving Block Bootstrap, F3 Stationary
Bootstrap and F4 Overlap-specific analytic variance may be analysed. IID normal,
Student-t, the Claim-Plane `sqrt(n)` circular bootstrap and non-overlap sampling
are excluded; none of them is treated as an admissible H03 method here.

---

## 3. HD-2 — Inference Family Analysis

### 3.1 F1 — HAC / Newey-West

| # | Question | Fact |
|---|---|---|
| 1 | What does it actually estimate? | the **long-run variance (LRV)** of the observation series; `se(mean) = sqrt(LRV/n)`; it is an estimator of the asymptotic variance of a sample mean under weak serial dependence |
| 2 | What problem does it solve? | variance inflation of a **mean** caused by serial correlation |
| 3 | Problems at n = 13 per direction? | the LRV estimator consumes lagged autocovariances, so at `n = 13` the tuning parameter competes with the data. The standard automatic rule `4(n/100)^(2/9)` evaluates to **2.54** at n=13 (2.97 at n=26; 5.71 → recorded as 5 for the n=497 STATE series). A bandwidth large enough to span the 9-bar window is not expressible in this series at all (see #4/#5) |
| 4 | Effect of irregular event spacing? | HAC presumes the lag index is the time index. Here lag 1 = the next **event**, whose bar gap ranges 8-75 bars (mean 33.4). One autocovariance term therefore mixes spans that differ by up to ~10x |
| 5 | Does event-order lag vs bar-time lag affect legality? | yes — the series is not regularly indexed, so the "LRV" being estimated is a quantity defined on the event index, not on time. Nothing in the repository states that this is the intended dependence index |
| 6 | Can the 9-bar horizon overlap be expressed naturally? | no. Both overlap pairs are event-order lag 1, so `bandwidth >= 1` nominally covers them, but a bandwidth measured in events cannot express "9 bars", and the remaining 23 adjacent pairs (gap > 9) are treated as ordinary lag-1 neighbours |
| 7 | Directly reusable implementation in the repository? | **none.** A search of `src/` and `scripts/` for Newey-West / HAC / statsmodels returns no implementation |
| 8 | Parameters an implementation would need | kernel · bandwidth value or rule · small-sample / degrees-of-freedom treatment · (prewhitening would be an additional, unprecedented choice) |
| 9 | How bandwidth affects the result | monotone in practice: a larger bandwidth admits more autocovariance mass into the LRV, typically widening the interval and lowering the C1 lower endpoint; at n=13 a large bandwidth also destabilises the estimator. (The prior n=497 audit recorded HAC interval width changing across bandwidths 5/10/15/20 — that is where the knob's leverage was measured, not how it should be set) |
| 10 | Is a kernel needed? | yes, a kernel (or an explicit truncation weight) is what defines the LRV. The repository contains **no** kernel convention for research statistics |
| 11 | Is a small-sample / df correction needed? | a correction decision exists in principle (there is no canonical one — section 6) |
| 12 | Similar correction already in the repository? | **none found** |
| 13 | Implementation ambiguity? | yes: kernel choice, bandwidth rule, correction, and whether the dependence index is the event index or the bar index |
| 14 | Statistical interpretation ambiguity? | yes: the estimand is "the variance of the mean of an irregularly indexed event sequence". With H3 = UNDEFINED no process/stationarity semantics is declared for that sequence, so the LRV has no declared target beyond the sample |
| 15 | Easy to form a "choose bandwidth for the CI" degree of freedom? | yes. Because the lower endpoint moves with bandwidth, the bandwidth is a direct lever on the decision, which is exactly the freedom that section 10 forbids using after measurement |

```text
Existing bandwidth rule in the repository: NONE that is canonical.
The value 4*(n/100)^(2/9) appears only inside audit-only computation
(it reproduces the audit's recorded hac_auto_lag = 5 at n = 497).
It is reported here as provenance only and is NOT inherited by H03.
```

### 3.2 F2 — Moving Block Bootstrap

| # | Question | Fact |
|---|---|---|
| 1 | What does it estimate? | the **sampling distribution of the sample mean**, by resampling contiguous blocks of the (event-ordered) series with replacement; the interval is a percentile interval of the resampled means |
| 2 | Why do blocks handle dependence? | a contiguous block carries the within-block serial structure into the resample; the dependence *within* a block is preserved, dependence *across* the block boundary is destroyed |
| 3 | What does block length mean in this model? | the number of **consecutive events** resampled together — i.e. the assumed dependence span **in event-index units**. It is a model assumption, not a computation detail |
| 4 | Practical limits at n=13 per direction? | the resample space collapses. Non-circular, the number of distinct resamples (multisets of contiguous blocks) is 31,824 (L=2), 3,003 (L=3), 165 (L=5), 15 (L=9). Large `R` cannot create information the support does not contain |
| 5 | Meaning of L = 2 / 3 / 5 / 9? | see the block-length table below |

```text
block length as EVENT COUNT at n = 13 (non-circular)
  L=2  12 possible blocks · 7 blocks per resample · 31,824 distinct resamples
       -> preserves exactly one adjacent-pair dependence, nothing more
  L=3  11 possible blocks · 5 blocks per resample ·  3,003 distinct resamples
  L=5   9 possible blocks · 3 blocks per resample ·    165 distinct resamples
  L=9   5 possible blocks · 2 blocks per resample ·     15 distinct resamples

9 EVENTS IS NOT 9 BARS.
mean inter-event gap = 33.4 bars, so 9 consecutive events span roughly
8-9 gaps = about 270-300 bars: roughly 30x the 9-bar measurement window.
A block length chosen to "cover the horizon" therefore has NO event-unit
equivalent without inventing a bar-to-event conversion rule, and no such rule
exists in the repository.
```

| # | Question | Fact |
|---|---|---|
| 6 | Circular vs non-circular | circular wraps the end of the series to its start (C=n start positions, more possible blocks, and each observation appears in a wrap-around block); non-circular uses only genuine contiguous windows (n-L+1 blocks) and truncates the dependence at the series ends. At n=13 the circular variant's extra blocks are artefacts of the wrap |
| 7 | Is the existing circular bootstrap directly reusable? | the core exists (`claim_stats.circular_block_bootstrap_means`) and is already reused by `application/event_qualification_statistics.py`, but (a) it is excluded as H03's inference method by this command, and (b) it **hardcodes** `block = max(1, floor(sqrt(n)))` with no recorded rationale, so it cannot be parameterized without changing production code (STOP-6 territory) |
| 8 | Is `time_block_bootstrap_mean_ci` the same estimand? | **no.** It resamples **decision timestamps** of panel trades (all trades at a sampled timestamp move together) and returns a mean of per-trade net bps. H03's unit is one crossover event with one forward window. Different unit, different estimand, different grouping |
| 9 | Engineering meaning of R at n=13 | `R` controls how many draws are taken from a **finite** resample support. Beyond the support size it only reduces Monte Carlo noise for the same discrete distribution while increasing runtime. At L=9 the support is 15 distinct resamples, so any large `R` is redrawing the same handful of outcomes; the existing minima in the repository are 2,000 (`time_block_bootstrap_mean_ci`, `bootstrap_r_min` in the event policy) and 5,000 (`ClaimPolicy.bootstrap_r`) |
| 10 | How does seed affect reproducibility? | it determines which resamples are drawn. Deterministic derivation makes runs reproducible; at n=13 the *value* of the interval is sensitive to which few blocks are drawn, so the seed is not cosmetic |
| 11 | Is a percentile CI C1-compatible? | the tail convention is the same (2.5% lower tail → effective alpha 2.5%); the **construction** differs from `edge ± 1.96·se`. The existing event plane already emits `np.quantile(means, 0.025) − cost`, so a percentile lower endpoint is an existing, C1-convention-compatible object — but the contract must name which construction it means |
| 12 | Is a small-sample correction still needed? | the percentile bootstrap is the uncorrected member of the family. Any correction (BCa, studentized, bootstrap-t) would be an additional choice with no repository precedent (section 6) |
| 13 | Can it express the known overlap? | only indirectly, and only for adjacent pairs (`L >= 2`), and only in event units. It cannot represent that the shared resource is 2 **bars** out of a 9-bar window |
| 14 | Does UNKNOWN residual dependence force an extra assumption? | yes: the block length asserts that dependence vanishes beyond `L` events. That assertion is unverified here (H3 undefined; the prior n=497 audit measured MBB under-covering even i.i.d. data, i.e. the block choice itself is load-bearing) |

### 3.3 F3 — Stationary Bootstrap

| # | Question | Fact |
|---|---|---|
| 1 | What does it estimate? | the same target as MBB — the sampling distribution of the sample mean — with a percentile interval |
| 2 | Core difference from MBB | block lengths are **random** (geometric with mean `L`), instead of a fixed cut. The resample is a strictly stationary process in the bootstrap world |
| 3 | Statistical meaning of random block length | it removes the fixed-block artefact (arbitrary endpoints), at the cost of adding a **distributional** assumption on the block lengths |
| 4 | What does mean block length represent here? | the same event-index-unit quantity as MBB's `L`; no bar-unit conversion exists |
| 5 | Problems at n=13 | same support collapse; the expected number of blocks is `n/L`, so e.g. `L=3` gives about 4.3 blocks — the resample is a handful of segments |
| 6 | What does the expected number of blocks mean? | it is the effective number of independent pieces in each resample. About 3-5 at n=13, so the resampled-mean distribution is close to an average over a few segments |
| 7 | Production implementation in the repository? | **none** (search of `src/`) |
| 8 | Repository precedent? | none in product code; the prior audit computed stationary-bootstrap numbers in audit-only code |
| 9 | R / seed / tail parameters | the same three as MBB: resample count `R`, seed, and the quartile/tail convention |
| 10 | How is reproducibility guaranteed? | identically to MBB — by deterministic seed derivation. The mechanism is a separate decision (section 5) |
| 11 | Can it express the known overlap? | same limitation as MBB: only via the mean block length in event units |
| 12 | How does UNKNOWN residual dependence affect it? | the geometric mean block length asserts an exponential decay of dependence in the event index. That is a **stronger** statement than MBB's single cut, and it is unverified |
| 13 | Extra assumption / degree of freedom vs MBB | the geometric form of the block-length distribution and the mean-block-length rule. In exchange the fixed-block boundary artefact disappears |

### 3.4 F4 — Overlap-specific analytic variance

| # | Question | Fact |
|---|---|---|
| 1 | What mathematical model does it need? | a stated model of the **within-window return process** — e.g. writing each `h`-bar observation as an sum of `h` one-bar contributions and deriving `Var(mean)` from the cross-bar covariance structure (an MA(`h-1`)-type representation of overlapping sums) |
| 2 | How would `h = 9` overlap be represented explicitly? | by construction of that model: the 2 pairs' shared bars (337-338, 614-615) appear exactly, instead of being approximated by a lag |
| 3 | Does the model exist in the repository? | **no** |
| 4 | Existing formulation? | **no** |
| 5 | Existing estimator? | **no** |
| 6 | Existing tests? | **no** |
| 7 | Existing precedent? | **no** |
| 8 | What is missing? | **all three**: implementation, mathematical formulation, statistical contract |
| 9 | May Codex supply the formulation? | **no.** The phase explicitly forbids authoring it |

```text
This is a STATISTICAL DEFINITION GAP, not a normal engineering gap.
The family name belongs to the candidate set; the family is not adoptable until
a formulation exists from a source that is entitled to define it.
```

### 3.5 HD-2 Fact Matrix

No ordering, no scoring, no winner. The last column names the concrete
ambiguity rather than a rating.

| Family | Existing code | n=13 issue | Irregular event issue | Overlap representation | Parameters | Reproducibility | Implementation cost | Statistical ambiguity |
|---|---|---|---|---|---|---|---|---|
| **F1 HAC / Newey-West** | none in `src/` or `scripts/` | automatic bandwidth rule ≈2.54; LRV estimator competes with 13 points | lag index ≠ time index; 1 autocovariance term mixes 8–75-bar spans | only via `bandwidth >= 1` in event units; the 9-bar window is not expressible | kernel · bandwidth or rule · correction | deterministic by construction (no RNG) | new module + kernel + rule + tests; new dependency or hand-rolled estimator | which index defines the "series" whose long-run variance is estimated, when the observations are irregularly spaced events with no declared process semantics |
| **F2 Moving Block Bootstrap** | circular core exists (`claim_stats.circular_block_bootstrap_means`) but is excluded as H03's method and hardcodes `floor(sqrt(n))`; non-circular does not exist | support collapses: 31,824 / 3,003 / 165 / 15 distinct resamples for L=2/3/5/9 | block length is in events (gap mean 33.4 bars); no bar-unit equivalent | only for adjacent pairs; the 2-bar shared resource is not representable | block length or rule · R · seed · tail | deterministic only if the seed is derived; raw `numpy` seeding is otherwise free | new non-circular module (or a parameterisation of the existing core) + tests | what `L` asserts about dependence when nothing declares the dependence structure, and whether the circular core's blocks are meaningful at n=13 |
| **F3 Stationary Bootstrap** | none in `src/` | same collapse; expected blocks ≈ n/L ≈ 3–5 | same event-unit problem | same as MBB | mean block length or rule · R · seed · tail | same as MBB | new module + tests | whether an exponential dependence decay in the event index is a legitimate assumption for an event sequence with no declared process semantics |
| **F4 Overlap analytic** | none | not applicable — no estimator exists | would be the natural state if a formulation existed | exact by construction | UNAVAILABLE | UNAVAILABLE | blocked on formulation, not on engineering | the missing mathematical definition itself: which within-window process is assumed, and on what authority |

---

## 4. HD-3 — Parameterization

| Family | Must be locked | Optional | Must NOT be left to the implementation | What a parameter change changes statistically |
|---|---|---|---|---|
| F1 HAC | kernel · bandwidth value or bandwidth rule · small-sample/df treatment | (prewhitening would be a new, unprecedented choice) | kernel and bandwidth — never a hidden library default | the LRV → the standard error → the C1 lower endpoint; a lag-index change alters which dependence is captured at all |
| F2 MBB | block length or block rule · bootstrap R · seed discipline · tail convention | none material | block length, R and seed | the resample support and the preserved dependence span → the interval's position and width |
| F3 Stationary | mean block length or rule · bootstrap R · seed discipline · tail convention | none material | mean block length, R, seed | the expected number of independent segments and the assumed decay → interval width |
| F4 Overlap analytic | formulation-dependent parameters | none | — | **UNAVAILABLE** (no formulation exists) |

### 4.1 Why "try L = 2, 5, 9 and keep the favourable one" is not permitted

```text
1. the parameter is a direct lever on the decision.
   The C1 lower endpoint moves monotonically or near-monotonically with the
   dependence span, and the prior n=497 audit already measured interval width
   changing across block lengths (roughly 18 -> 45 bps over blocks 1..22).
   Trying several and keeping the best is choosing the answer, not estimating it.

2. the freedom is already recognised by existing governance.
   multiplicity_governance.evaluate_multiplicity classifies tests_conducted > 1
   without a declared method as BLOCKED and leaves the METHOD itself OPEN.
   The same principle applies to undeclared parameter search: the contract must
   declare it before it is executed, or it cannot be distinguished from a search.

3. the parameter is not identified by the data at this n.
   With 13 observations per direction and a 15-31,824-element resample support,
   several parameter values are equally defensible in-sample; the choice would
   be settled by the result, which is the prohibited direction of inference.
```

```text
Therefore the order is:
    declare parameters -> LOCK -> measure -> infer -> read against 22 bps
and never:
    measure -> try parameters -> keep the favourable one.
No parameter value is proposed here.
```

---

## 5. HD-4 — Seed Discipline

### 5.1 Existing precedents found

| # | Precedent | File / symbol | Identity source | Derivation |
|---|---|---|---|---|
| P1 | event-plane canonical seed | `application/event_qualification_statistics.py` → `derive_event_seed(*parts)` | explicit string identity parts | `sha256(canonical_json(parts))`, first 16 hex → int; raises if any part is empty |
| P2 | per-window seed stream | `layer7_evolution/alpha/claim_stats.py` → `derive_window_seed(base_seed, window_index)` | a base seed plus a window index | XOR with a golden-ratio multiplier, `base_seed ^ (0x9E37… * (window+1))` |
| P3 | event producer composition | `application/event_qualification_producer.py:157-171` | `{policy_ref, research_unit_ref, hypothesis_ref, dataset_ref, evidence_fingerprint, cost_bps, bootstrap_r, long_returns_bps, short_returns_bps}` | `derive_event_seed(seed_material, "long")` / `(…, "short")` — **per direction** |
| P4 | fixed-constant seed in the claim path | `application/directional_claim.py` (`seed: int = 0`), `application/claim_plane_adapter.py` (`seed=0`) | none | a literal constant passed by the caller |
| P5 | recorded (not derived) seed | `contracts/provenance.py` (`random_seed`), `layer4_decision/provenance.py` | caller-supplied | recorded as provenance only |

```text
Answer to "how does the project guarantee deterministic statistical
computation?": in two different, non-identical ways —
    (a) identity-derived seeds (P1/P2/P3), where the seed is a hash of the
        evidence identity and cannot be chosen;
    (b) a literal default constant (P4), where determinism comes from the value
        always being 0.
Both are deterministic; only (a) binds the seed to identity.
```

### 5.2 Which precedent matches H03's shape?

```text
P3 is the closest match by shape: it is per-direction, it operates on event
observation returns, it takes cost and bootstrap_r into the seed material, and it
uses the evidence fingerprint. P1 is its primitive.
```

### 5.3 Answers

```text
1. deterministic statistical computation: yes, precedent exists (P1-P3).
2. is the seed already bound to identity?  In the event plane, yes (P3).
   In the directional-claim path, no (P4 uses a constant).
3. if a precedent is reused: file = event_qualification_statistics.py,
   symbol = derive_event_seed; identity source = the explicit identity parts
   (policy/unit/hypothesis/dataset/evidence fingerprint/cost/R);
   derivation = sha256 of canonical JSON, first 16 hex digits.
4. what H03 would inherit by reusing it: determinism, per-direction separation,
   no human-chosen seed, and a reproducible link between the seed and the
   evidence identity. It introduces no new identity namespace and needs no new
   contract field beyond recording the seed material inputs.
5. if it were not reused: what would be missing is a declared seed-derivation
   rule. That would require a new contract field; it would NOT by itself require
   a new identity namespace, unless the seed were promoted into an identity-
   bearing object.
```

```text
This document does not create a seed scheme and does not select one.
Decision required: which precedent (if any) governs H03.
```

---

## 6. HD-5 — Small-Sample Correction

### 6.1 Search result

```text
searched `src/` for: ddof · student · t_critical · BCa · bias correction ·
studentized · finite-sample · small-sample · degrees of freedom

found (all unrelated to a mean's small-sample correction):
  layer7_evolution/signal_outcome.py → _bias_correct   (direction-bias correctness
                                                        check, not statistical bias)
  layer5_execution/ops/health.py     → heartbeat_critical_sec (matched "t_crit" text only)
  contracts/*_qualification_result.py → *_CRITERIA     (matched "crit" text only)
```

### 6.2 Precedent inventory (what the repository does instead)

| Precedent | File / symbol | Purpose | Estimand | Sample size | Same as H03? | Directly reusable? | Why / why not |
|---|---|---|---|---|---|---|---|
| `ddof = 1` sample standard deviation | `layer7_evolution/alpha/evidence_pipeline.py` `_edge_stats`; `application/directional_claim.py` (`statistics.stdev`) | variance input to the normal-approximation CI | mean net edge per direction | n = 497/447 (state), not 13 | partially — same estimand shape, different n | yes as a *variance* convention | it fixes `ddof`, it is not a small-sample correction: the multiplier stays 1.96 |
| normal quantile 1.96 | `evidence_pipeline._edge_stats`, `research_evaluation.py`, `research_pipeline.py`, `canonical_expected_economics` (documented) | two-sided central 95% interval | mean net edge | various | yes (same construction) | yes as the C1 convention | it is an asymptotic multiplier; it is the thing a correction would replace |
| percentile bootstrap 2.5% / 97.5% | `claim_stats._bootstrap_ci`, `event_qualification_statistics.compute_directional_stats` | interval by resampling | mean (IC / event return) | n ≈ 200+ / n ≥ 2 | same convention | yes as a construction | again a convention, not a correction |
| Holm step-down | `multiplicity_governance.holm_step_down` | multiple-testing correction | p-values from `one_sided_p_value` | any | different purpose | only for multiplicity | corrects for *multiple tests*, not for small n |
| confidence level 0.95 | `claim_policy.ci_level`, `event_qualification_policy.CONFIDENCE_LEVEL` | nominal level | various | various | yes | yes | fixes the nominal level, not the finite-sample behaviour |
| threshold n-gates | `has_sufficient_evidence(min_samples=50)`, event policy `MIN_N_PER_DIRECTION = 50` | sample adequacy gate | — | — | — | — | a gate, not a correction (see section 10) |

```text
ANSWER: NO EXISTING CANONICAL SMALL-SAMPLE CORRECTION FOR H03 (n = 13/direction).
Nothing in the repository adjusts a critical value for finite-sample error.
```

### 6.3 Impact on the Human decision

```text
Choosing "none" means the interval inherits the asymptotic multiplier 1.96
(normal) or the raw percentile bootstrap tails.

Choosing a t-quantile correction would, as a pure fact about the correction and
not as a recommendation, use a larger multiplier at this n:
    df = 12 (LONG n=13, SHORT n=13) -> t_0.975 = 2.1788   (vs normal 1.96, +11.2%)
    df = 25                          -> t_0.975 = 2.0595
    df = 49                          -> t_0.975 = 2.0096
so the lower endpoint would move DOWN, i.e. the gate becomes stricter, not looser.

Choosing BCa / studentized bootstrap would add an acceleration or second-order
estimation step with no repository precedent at all.

Choosing "none" is itself a decision and must be declared, because an undeclared
correction is indistinguishable from a post-hoc one.

NO CORRECTION IS SELECTED HERE. HD-5 stays OPEN.
```

---

## 7. HD-6 — Statistical Contract / LOCK Carrier

### 7.1 The gap, restated from artifacts

```text
data/foundation_runs/vs02b-h03/evaluation_contract.json
    kind  = vs02b-run-evaluation-contract-v1
    rules = { cert_bar_bps: 22.0, cost_bps: 17.0, horizon_bars: 6, min_samples: 10 }
    -> no estimand, no observation unit, no inference family, no parameters

data/foundation_runs/vs02b-h03/no_unit_lock.json
    "No research-unit LOCK exists for this direct registry-hypothesis run. The
     sha256 of THIS document is carried in lock_sha256 fields for mechanical
     identity completeness only and MUST NOT be interpreted as a unit LOCK or
     admission."
```

### 7.2 Option A — extend the existing `evaluation_contract.json`

| Question | Fact |
|---|---|
| Who owns it? | produced per run by the run-entry path (`application/canonical_research_entry.py`); a *sibling* variant is produced by `application/directional_claim.py` → `build_directional_evaluation_contract` |
| Does the schema allow extension? | there is no schema — it is a plain dict consumed by key lookup (`rules[...]`), so technically yes |
| Who consumes it? | `evaluation_contract_ref` is a **provenance/identity field** on `ResearchUnit`, `ResearchAttempt`, `QualificationResult` and `EvidencePackage`; the file's content is read by run builders and referenced (as sha256) by committed results |
| Does it affect other evaluations? | the file is per run, so no other run is affected — but the *ref* is part of attempt/qualification identity |
| Does it change existing contract semantics? | **yes, and this is decisive.** `directional_claim.build_directional_evaluation_contract` documents: *"The existing `evaluation_contract.json` is historical evidence whose sha256 is already referenced by a committed QualificationResult, so it is never rewritten; the directional boundary is carried by this sibling artifact instead."* Editing the existing file would break an existing committed binding — the precedent is a **versioned sibling artifact**, not an in-place extension |
| Does it violate the Frozen/CLOSED boundary? | the file's path is not in `config/governance.yaml: frozen_paths` (which covers `src/sigforge/layer5_execution`, `core/config/binance_env.py`, `core/secrets`, `application/live_preflight.py`, `config/small_live`, `config/soak_demo`), so the automated Frozen Zone check would not block it. The constraint is the existing committed sha256 binding, not the frozen list |

### 7.3 Option B — new standalone `statistical_contract.json`

| Question | Fact |
|---|---|
| What should the identity be? | a `kind` + version string plus a fingerprint of the payload; primitives already exist (`contracts/canonical_serialization.fingerprint`, `persistence/manifest.reproducible_hash`, `_sha256_file`) |
| Producer / consumer? | would both be new; no existing component reads such a file |
| Binding to ResearchRun | `run.research_run_id` + `run_fingerprint` are already carried into evidence identity |
| Binding to EvidenceIdentity | `EvidenceIdentityV1` already carries `lock_sha256` and `evaluation_contract_ref`, and `EvidencePackage` / `QualificationResult` carry `evaluation_contract_ref` — a new artifact's sha256 can ride in an existing field |
| Post-hoc modification protection | existing mechanisms exist: `research_evidence_builder.DECISION_ARTIFACT_ATTACHMENT_KEY` with `EVIDENCE_FINGERPRINT_CONFLICT` (refuses to overwrite an existing attachment), and `qualification_result_verifier(expected_evaluation_contract=…)` which compares an expected contract ref. The pattern of "fingerprint + refuse to overwrite" is already established |
| New identity namespace required? | **not necessarily** — if the new artifact's sha256 is carried in the existing `evaluation_contract_ref` / `lock_sha256` fields, no new namespace is created. It **would** become a new namespace if the artifact were promoted to an identity-bearing object with its own `*_ref` scheme; that would be a STOP-risk and is not proposed here |

### 7.4 Option C — reuse an existing canonical artifact

| Candidate | Fact |
|---|---|
| `ResearchUnit` (`contracts/research_unit.py`) | identity-bearing: it carries `research_unit_identity_sha256`, `research_unit_lock_sha256`, `evaluation_contract_ref` and an `identity_payload` whose fingerprint *is* the unit identity. Fields live in `identity_payload`, so **adding fields changes the identity** → a new unit, not an extended one. `application/research_unit_resolver.py` supports a versioned `identity_payload_basis` with `base_fields` / `extension_fields`, i.e. an existing extension mechanism — but using it changes the payload version and therefore the identity semantics |
| `event_qualification_policy` (`application/event_qualification_policy.py`) | the closest existing **statistical parameter carrier**: a frozen snapshot (`event-qualification-policy-v1`, Human Decision 2026-09-29) containing `min_n_per_direction = 50`, `min_net_bps = 0.0`, `confidence_level = 0.95`, `bootstrap_r_min = 2000`, `aggregation = AND`, `stability/regime = diagnostic-only`, `cost_basis = conservative_tca`. `validate_event_policy` performs an **exact-match** check and **rejects unknown keys** → it cannot be extended with `inference_family` / `kernel` / `bandwidth` without a new policy version and a new Human decision ref (a governance change) |
| `MeasurementQualificationThreshold` | its own contract marks it measurement-plane-only (docstring + `APPLIES_TO`); the policy module records that forcing event policy into it "would require modifying its semantics, which is an explicit STOP condition" |
| `EvidencePackage` / `QualificationResult` | carry `evaluation_contract_ref` and criterion slots as **references**, not as contract content |
| `RunManifest` (`persistence/manifest.py` → `build_run_manifest`) | records `git_head`, `git_dirty` and hashes of config/schema/model files — a reproducibility carrier, not a statistical-parameter carrier |

### 7.5 HD-6 Carrier Matrix

| Carrier | Existing? | Owner | Can hold all fields? | Consumer | Binding | Post-lock protection | Governance risk |
|---|---|---|---|---|---|---|---|
| `evaluation_contract.json` (in place) | yes (`vs02b-run-evaluation-contract-v1`) | run entry path | structurally yes (plain dict) | run builders; `evaluation_contract_ref` in ResearchUnit / ResearchAttempt / QualificationResult / EvidencePackage | sha256 ref stored in committed results | none beyond the existing binding — editing breaks a committed sha256 reference | rewrites already-referenced evidence; the established precedent is a versioned sibling instead |
| standalone `statistical_contract.json` | no | would be new | yes by design | would be new | `research_run_id` + `run_fingerprint`; sha256 into `evaluation_contract_ref` / `lock_sha256` | pattern exists: fingerprint + `EVIDENCE_FINGERPRINT_CONFLICT` refusal, `qualification_result_verifier` expected-ref check | becomes a new namespace only if promoted to an identity-bearing object; otherwise no new namespace |
| existing canonical artifact | partially — `event-qualification-policy-v1` is the closest | Human policy decision (2026-09-29) for the event plane | **no** — exact-match validation rejects unknown keys, so new fields require a new policy version + new decision ref | event qualification producer | `policy_ref` recorded in evidence refs | strong (literal snapshot + fail-closed mismatch) | extending it is a governance change; the measurement-plane threshold artifact explicitly cannot absorb it (STOP condition recorded) |
| `ResearchUnit` identity payload | yes | M2 research plane | only via `identity_payload_basis` extension fields | unit resolver / qualification | `research_unit_identity_sha256` + `research_unit_lock_sha256` | strong (identity replay on resolve) | changing the payload changes the identity → a new unit rather than an extension |

```text
No winner is declared. The facts the decision needs are: which carrier already
exists, which one already refuses mutation, and which one turns a parameter change
into an identity/governance change.
```

---

## 8. HD-7 — C1 Tail Semantics

### 8.1 Where the convention lives

```text
normal-approximation form (edge +/- 1.96 * se, ddof = 1):
    layer7_evolution/alpha/evidence_pipeline.py   _edge_stats
        std = statistics.stdev(returns_bps)      (ddof = 1)
        se  = std / sqrt(n)
        ci  = {low: edge - 1.96*se, high: edge + 1.96*se}
        certified = ci["low"] >= min_edge_bps    (min_edge default 22 = PRODUCTION_MIN_EDGE_BPS)
    layer7_evolution/alpha/research_evaluation.py  (mean -/+ 1.96*se, x10000)
    layer7_evolution/alpha/research_pipeline.py    (net -/+ 1.96*se)
    application/canonical_expected_economics.py    (documents "CI = net +/- 1.96 se")

percentile analogue with the same tail convention:
    layer7_evolution/alpha/claim_stats.py          _bootstrap_ci (alpha / 1-alpha)
    application/event_qualification_statistics.py  quantile 0.025 / 0.975 minus cost
    application/event_qualification_policy.py      CONFIDENCE_LEVEL = 0.95
```

### 8.2 Who consumes it

```text
Certification path  : application/canonical_certification_path.py,
                      application/candidate_authorization_adapter.py
                      (candidate.ci_low_bps >= min_edge_bps)
Evidence packaging  : contracts/evidence_package.py (net_ci_low_bps)
Decision economics  : application/canonical_expected_economics.py
                      (net_edge_ci_low_bps / high_bps)
Decision confidence : application/canonical_confidence.py
                      (strength = ci_low_bps / 22; scale_refs {"cert_bar_bps": "22", "cert_n": "50"})
```

### 8.3 Is it canonical / frozen?

```text
The THRESHOLD is governance-locked: config/governance.yaml holds
`production_min_edge_bps: 22.0` and `certification_min_samples: 50`, and the
`config_invariant` check (severity BLOCK) verifies by AST that
`PRODUCTION_MIN_EDGE_BPS` (= 22.0) in layer7_evolution/alpha/production_contract.py
and `has_sufficient_evidence(min_samples=...)` in
layer7_evolution/alpha/research_evaluation.py still match those values.

The TAIL CONVENTION (two-sided central 95%, lower endpoint, effective alpha 2.5%)
is consistent across at least four committed call sites, but it is NOT a single
named/frozen symbol: there is no `C1` constant, no shared helper, and the
multiplier appears inline each time. It is de-facto canonical by repetition,
not by declaration.
```

### 8.4 Compatibility with HAC and with a bootstrap

```text
HAC           : fully compatible — same lower endpoint `mean_net - 1.96 * se`,
                only the standard error source changes.
Bootstrap     : the percentile lower endpoint (2.5% quantile) has the SAME tail
                convention (2.5% lower tail) but a DIFFERENT construction from
                `mean - 1.96*se`. The existing event plane already emits exactly
                that percentile form, so it is compatible in convention; the
                contract must say which construction it names.
Mismatch risk : the only real mismatch would be a *different tail convention*
                (e.g. a one-sided 95% bound with 1.645, effective alpha 5%).
                That is a loosening and is not proposed or considered here.
```

```text
HD-7 = CONFIRM EXISTING SEMANTICS.
C1 is not redesigned here; the decision is to confirm the existing convention and
to state which construction (normal-approximation or percentile) carries it.
```

---

## 9. LONG / SHORT Multiplicity (HD-1 = B)

| # | Question | Fact |
|---|---|---|
| 1 | What should `tests_conducted` be? | **2** — one attempt × two directions (claim-level counting, exactly as the M1-A precedent defines it) |
| 2 | Is `correction_required` true? | **yes.** `multiplicity_governance.evaluate_multiplicity`: `tests_conducted <= 1 → NOT_REQUIRED`; `> 1` and no declared method → `correction_required = True` with status **BLOCKED**; the correction METHOD is Open and never chosen by code |
| 3 | Does the M1-A precedent apply as a repository precedent? | yes as a **precedent**: `application/directional_claim.py` → `directional_family_multiplicity` records `tests_conducted = 2`, `enumerated_attempt_count = 1`, `correction_method = "holm-bonferroni"`, p-values from `one_sided_p_value`, correction by `holm_step_down`. It also establishes that LONG and SHORT of one hypothesis share **one** family and that no direction axis is minted on the attempt identity |
| 4a | Is M1-A's Holm-Bonferroni already H03's contract? | **no.** It is the declared method for the DIRECTIONAL_RETURN (A2) claim family, recorded under decision M1-A. H03 is a different hypothesis with no H03-specific multiplicity declaration |
| 4b | Is it merely another family's precedent? | yes — that is exactly what the evidence shows |
| 5 | Can it be inherited directly? | **not automatically.** Existing semantics require a **declared** method per family; without one the status is BLOCKED. Precedent ≠ inheritance |

```text
An additional conflict the decision must resolve, found in source:

  claim plane  : "multiplicity" = multiple-testing correction over m tests
                 (multiplicity_governance + directional_claim M1-A)
  event plane  : "multiplicity" = AGGREGATION COMPLETENESS, i.e. PASS when both
                 directions were evaluated (event_qualification_verdict.py
                 criterion mapping: oos<-Long, replication<-Short,
                 robustness<-stability availability,
                 multiplicity<-aggregation completeness)

Both meanings already exist, apply to the same H03 LONG/SHORT pair, and answer
different questions. Under HD-1 = B the contract must state which one governs,
otherwise "multiplicity" carries two meanings in one evidence package.
```

---

## 10. n = 13 vs `n >= 50`

| # | Question | Fact |
|---|---|---|
| 1 | Is `n >= 50` a certification criterion, a research measurement gate, or another plane's threshold? | It is **primarily a certification criterion**, and it appears in several places that must not be conflated: `config/governance.yaml: certification_min_samples: 50` (governance-locked, verified by the BLOCK-severity `config_invariant` check against `research_evaluation.py: has_sufficient_evidence(self, min_samples: int = 50)`); `contracts/bootstrap_measurement_dataset.py` (`net_ci_low_bps_min: 22.0, min_samples: 50`); the event-plane policy `MIN_N_PER_DIRECTION = 50`; and a reference in `canonical_confidence.py` (`scale_refs {"cert_bar_bps": "22", "cert_n": "50"}`). The **measurement floor is a different number**: `compute_measured_edge(..., min_samples=10)` and the run's `evaluation_contract.json rules.min_samples = 10`. Separately, the IC plane has its own gate `ClaimPolicy.sample_n_min = 200` |
| 2 | Does n = 13 allow measurement? | **yes.** The measurement floor is 10, and the event statistics module computes with `n >= 2`. Nothing in the measurement path requires 50 |
| 3 | Will Claim / Qualification necessarily fail? | by the existing rules, yes: the event verdict maps `n < min_n → INSUFFICIENT` and never consults net or CI; aggregation is `AND`, so any INSUFFICIENT direction makes the aggregate INSUFFICIENT; and `has_sufficient_evidence(50)` is False. On this dataset the outcome is structurally INSUFFICIENT while the thresholds stay frozen |
| 4 | If measurement runs but qualification cannot pass, is that correct fail-closed behaviour or an implementation blocker? | **correct fail-closed behaviour.** The rule is explicit, implemented, and never bypassed: a large net or a good-looking interval can never override the sample gate. This is a designed outcome, not a defect |
| 5 | Is there a difference between "cannot measure" and "measured but cannot QUALIFY"? | **yes, and it matters here.** Measurement (observation series + statistics + recorded diagnostics) is permitted at n=13; qualification/claiming is not reachable at that n under the frozen thresholds. H03 therefore has an "expected INSUFFICIENT" path that is procedurally legal |

```text
n >= 50 is NOT modified. No threshold is modified. No measurement is run here.
```

---

## 11. Cross-cutting Engineering Consequences

```text
1. CODE DOES NOT EXIST FOR THREE OF FOUR FAMILIES.
   F1 (HAC) and F3 (stationary bootstrap) have no implementation anywhere.
   F2 needs a non-circular variant; the circular core exists but is excluded as
   H03's method and hardcodes `floor(sqrt(n))`. F4 needs a formulation first.
   => any of these touches `src/` and lands in STOP-6 territory for a later phase.

2. THE CARRIER IS A PREREQUISITE, NOT A DETAIL.
   The selected parameters have nowhere canonical to live: the run's
   evaluation contract holds only four rules, and the one existing frozen
   statistical policy (event plane) rejects unknown keys by design.

3. TWO DIFFERENT DETERMINISM DISCIPLINES EXIST.
   identity-derived seeds in the event plane; a literal `seed = 0` default in the
   directional-claim path. Choosing one for H03 also declares which precedent
   governs.

4. "MULTIPLICITY" CARRIES TWO EXISTING MEANINGS.
   correction (claim plane) vs aggregation completeness (event plane). Under
   HD-1 = B both are triggered by the same two directions.

5. THE ONLY EXISTING CI IS AN ASYMPTOTIC-PLUS-DEPENDENT-FREE CONSTRUCTION.
   `edge ± 1.96 * stdev / sqrt(n)` assumes i.i.d. observations; the prior audit
   measured its coverage at 0.47-0.59 on dependent/overlap designs versus a
   nominal 0.95. Any family in the candidate set changes exactly this assumption,
   which is why the family choice is the load-bearing decision.

6. n = 13 PER DIRECTION SITS BELOW BOTH FROZEN GATES (10 is fine, 50 is not).
   Measurement is legal; qualification is not reachable on this dataset.

7. NO RESULT MAY DRIVE ANY OF THIS.
   No CI was computed, no method was tried, no parameter was tested against an
   outcome, and 22 bps was not compared to anything in this phase.
```

---

## 12. Human Decision Form

```text
HD-2 = __________________    inference family
          ( ) F1 HAC / Newey-West
          ( ) F2 Moving Block Bootstrap
          ( ) F3 Stationary Bootstrap
          ( ) F4 Overlap-specific analytic variance   [requires a formulation
                                                       that does not exist]

HD-3 = __________________    parameters to lock before measurement
          ( ) kernel + bandwidth / bandwidth rule          [F1]
          ( ) block length / block rule + R + seed + tail   [F2]
          ( ) mean block length / rule + R + seed + tail    [F3]
          ( ) UNAVAILABLE until a formulation exists        [F4]

HD-4 = __________________    seed discipline
          ( ) reuse identity-derived seed precedent (P1/P3)
          ( ) other (state it)

HD-5 = __________________    small-sample correction
          ( ) none (declare it explicitly)
          ( ) t-quantile at df = n - 1
          ( ) other (state it)

HD-6 = __________________    Statistical Contract / LOCK carrier
          ( ) extend the existing evaluation contract   [breaks a committed ref]
          ( ) new standalone statistical contract artifact
          ( ) reuse an existing canonical artifact (which one)

HD-7 = __________________    C1 tail semantics
          ( ) confirm existing C1 and name the construction
              (normal-approximation | percentile)
```

```text
No answers are filled in. HD-2 … HD-7 all remain OPEN.
```

---

## 13. STOP / Boundary

### 13.1 STOP conditions checked

```text
STOP-1..9 equivalents from this phase's list:
  modify closed governance semantics      : NOT REQUIRED
  modify 22 bps / 17 bps / n>=50          : NOT REQUIRED
  new identity namespace                  : NOT REQUIRED (flagged as a risk only
                                            if a carrier is promoted to an
                                            identity-bearing object)
  new Human Gate                          : NOT CREATED
  change H03 frozen semantics             : NOT REQUIRED
  real orders                             : NONE
  final measurement                       : NOT EXECUTED
No STOP was triggered. Reported risks are recorded in sections 7 and 11, not acted on.
```

### 13.2 Verification performed

```text
git status            : only the pre-existing WIP set (12 modified tracked files,
                        unchanged by this phase); no new tracked modifications
git status (nosplit)  : Frozen Zone paths -> EMPTY  => ZERO-DIFF
git diff --check      : exit 0 (no whitespace/conflict errors introduced)
Code / Research / Contract / Governance / Thresholds : unchanged
Orders : ZERO      Commit : NOT DONE      Push : NOT DONE
```

### 13.3 Final state

```text
HD-1 = B  / LONG-SHORT separately   (unchanged, not re-opened)

HD-2 = OPEN
HD-3 = OPEN
HD-4 = OPEN
HD-5 = OPEN
HD-6 = OPEN
HD-7 = OPEN

Statistical Contract = NOT LOCKED
Measurement          = NOT STARTED
CI                   = NOT IMPLEMENTED
22 bps comparison    = NOT DONE

Code = ZERO-DIFF     Research = ZERO-DIFF     Frozen Zone = ZERO-DIFF
Orders = ZERO        Commit = NOT DONE        Push = NOT DONE
```

```text
STOP.

Artefact added   : H03-HD2-HD7-DECISION-SUPPORT.md (this file)
Left unchanged   : every other file in
                   docs/system-reconstruction/18-22bps-statistical-decision/
                   (H03-HUMAN-STATISTICAL-DESIGN-DECISION-SURFACE.md and
                    Appendix A untouched by this phase)
```
