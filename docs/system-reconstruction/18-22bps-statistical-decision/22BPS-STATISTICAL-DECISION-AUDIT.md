# 22 bps — Statistical Decision Audit (CI / Inference Method)

> **Type:** read-only statistical audit. No code, contract, threshold, CI,
> governance or research change. Two audit artefacts
> (`audit-coverage-simulation.json`, `audit-h03-methods.json`), both marked
> `AUDIT ONLY — NON-CANONICAL`.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **22 bps is treated as FROZEN. This audit does not evaluate or change it.**

---

## 1. Executive Summary

```text
Final decision category : NEEDS-HUMAN-DECISION
(the audit evidence itself is complete / decision-ready)
```

1. **The estimand is fine; the variance estimator is not.** The Certification CI
   estimates the **mean research edge of the OOS observation population**
   (net of the modelled 17 bps cost). That is a legitimate, aligned quantity —
   the system does not claim it is a predictive interval for future P&L.
2. **The estimator used assumes independent observations, and the data are
   strongly dependent.** The canonical interval is
   `edge ± 1.96 · s/√n` with `s` = sample stdev (ddof = 1).
3. **The dependence is mechanical overlap, not (mainly) market serial
   correlation.** `measure_oos` emits one point per bar with a 6-bar forward
   window; the measured ACF profile of the LONG leg is
   `0.815, 0.659, 0.511, 0.376, 0.220, 0.082` for lags 1..6 — essentially the
   theoretical `(h−k)/h` profile of an overlapping 6-period return
   (`0.833, 0.667, 0.500, 0.333, 0.167, 0`).
4. **`n` is not an independent sample size.** Effective sample size
   `N_eff = n/(1+2Σρ_k)` ≈ **60–73 (LONG, n = 497)** and **123–143 (SHORT,
   n = 447)** — 12–32% of the nominal count.
5. **A coverage simulation (300 replications, nominal 95%) shows the current CI
   is badly anti-conservative on such data: empirical coverage 0.47–0.59** for
   overlap/AR processes, and only 0.94 on genuinely i.i.d. data. HAC recovers
   0.83–0.95; non-overlapping sampling recovers 0.87–0.94.
6. **Consequence for H03 today: none.** Every method agrees that the LONG net
   edge is negative and the SHORT interval is entirely negative, and no lower
   bound on any method approaches 22 bps. The audit changes the *strength of the
   uncertainty claim*, not the verdicts.
7. **Claim Plane and Certification use different CI semantics** (single-sided
   percentile block bootstrap at `q(0.05)/q(0.95)` vs two-sided analytic 95%),
   and both are reported as a "95% CI" without qualification.

## 2. Scope / Boundary

```text
IN : canonical CI reconstruction · estimand · observation construction ·
     dependence quantification (ACF 1-20, N_eff) · overlap attribution ·
     i.i.d. assumption audit · alternative methods (M1-M7) · block length ·
     audit-only coverage simulation · H03 recalculation under each method ·
     Claim-vs-Certification CI semantics · LOCK implications
OUT: 22 bps · 17 bps · n>=50 · net>0 · Certification semantics · AlphaEvidence
     contract · Claim semantics · Qualification · Candidate · any producer ·
     Research Unit semantics · any new gate or identity
```

```text
READ-ONLY · ZERO-WRITE · NO COMMIT · NO PUSH · no orders of any kind
```

## 3. Canonical CI Reconstruction

| Item | Value |
|---|---|
| file / symbol | `src/sigforge/layer7_evolution/alpha/evidence_pipeline.py` → `_edge_stats` |
| entered from | `compute_measured_edge(points, *, cost_bps, min_samples=10, min_edge_bps=22.0)`; `validate_alpha_evidence(...)` builds `AlphaEvidence` |
| point estimate | `mean = statistics.mean(returns_bps)`; `edge = mean − cost_bps` |
| sample variance | `std = statistics.stdev(returns_bps)` (**ddof = 1**) |
| standard error | `se = std / sqrt(n)` with `n = len(returns_bps)` |
| critical value | **hard-coded 1.96** |
| interval | `ci = {"low": round(edge − 1.96·se, 3), "high": round(edge + 1.96·se, 3)}` |
| CI level / tails | **two-sided central 95%** (2.5% each tail); no level parameter exists |
| `n` | number of included `window_returns` (LONG 497 / SHORT 447 for H03) |
| rounding | interval rounded to **3 decimals**; `AlphaEvidence.ci_low/ci_high` carry those rounded values |
| gate | `certified = ci["low"] >= min_edge_bps` (22.0) → `AlphaEvidence.certified` / `evidence_gate_passed` |
| consumers | `evidence_package_producer` → `numbers.net_ci_low_bps`; `research_certification` → criterion `ci_low_ge_22bps` |

```text
Confirmation: the implementation is exactly  ci = edge ± 1.96·stdev/√n  (ddof = 1).
No dependence correction, no level parameter, no pluggable estimator.
```

## 4. Estimand Definition

```text
E1  the mean edge of the OOS observation population produced by the measurement
    mechanism (one point per bar, 6-bar forward window)
E2  the mean edge of independent trade opportunities
E3  the long-run mean edge of the strategy cell
```

| Candidate | Does the system claim it? | Evidence |
|---|---|---|
| **E1** | **Yes — this is what the code computes and what the documents describe** | `_edge_stats` computes `mean(r_i) − cost`; `AlphaEvidence.derivation = "oos_aligned_forward_returns_ci_v1.0"` |
| E2 | no | nothing claims the points are independent opportunities |
| E3 | **partly, by implication** — a cell's long-run edge is inferred from this sample mean, but the system does not model the sampling scheme needed for that inference | STOP-7 FINDING-1: Certification certifies "the defined Research Statistical Evidence", explicitly **not** historical realized performance |

```text
Estimand alignment verdict: the POINT ESTIMATE is a defensible estimator of E1
(and, under a stationarity assumption, of E3's mean). The audit's complaint is
NOT about the estimand; it is that the VARIANCE/CI attached to it is computed
under an assumption the data violate.
```

## 5. Observation Construction

```text
producer : canonical_research_measurement.measure_oos(bars, ma_fast=20,
           ma_slow=50, horizon_bars=6)
loop     : for i in range(ma_slow, len(closes) - horizon_bars)
signal   : fast_ma[i] > slow_ma[i]  -> raw_prob = 1.0 (LONG) else 0.0 (SHORT)
forward  : forward_return = closes[i + horizon_bars] / closes[i] - 1.0
timestamp: bars[i] open time
entry    : bar i close (implied by the ratio's denominator)
exit     : bar i + 6 close
cost     : NOT applied per observation; the 17.0 bps model cost is subtracted
           once from the mean in _edge_stats
```

```text
MECHANICAL OVERLAP: observation i spans bars (i, i+6]; observation i+1 spans
(i+1, i+7]. They SHARE the future path bars i+1..i+6. Adjacent observations are
therefore dependent by construction, not by market behaviour.
For H03: 1000 bars -> 944 points (range(50, 994)), of which 497 LONG / 447 SHORT.
```

## 6. Dependence / Overlap Analysis

| Diagnostic | LONG (n = 497) | SHORT (n = 447) |
|---|---|---|
| ACF lag 1 | **0.815** | **0.711** |
| ACF lag 2 | 0.659 | 0.483 |
| ACF lag 3 | 0.511 | 0.271 |
| ACF lag 4 | 0.376 | 0.101 |
| ACF lag 5 | 0.220 | −0.028 |
| ACF lag 6 | 0.082 | −0.126 |
| ACF lag 10 | 0.050 (from the earlier audit) | −0.026 |
| `N_eff` (k = 5, 10, 20) | ≈ 61–73 | ≈ 123–143 |

**Overlap attribution (question A/B/C).**

```text
theoretical overlap-only ACF for h = 6 :  (h-k)/h = 0.833, 0.667, 0.500,
                                          0.333, 0.167, 0.000
measured LONG                          :  0.815, 0.659, 0.511, 0.376, 0.220, 0.082
measured SHORT                         :  0.711, 0.483, 0.271, 0.101, -0.028, -0.126

=> (A) mechanical overlap EXPLAINS ESSENTIALLY ALL of the observed dependence at
       short lags; (B) any genuine market serial dependence is a second-order
       addition at these lags; (C) the measured ACF is therefore dominated by the
       measurement construction, not by strategy behaviour.
```

```text
Corroboration: in the coverage simulation, on a pure-overlap DGP the
non-overlapping subsample (every 6th point) restored coverage to 0.940 while the
i.i.d. interval collapsed to 0.590 — i.e. the failure is construction-driven.
```

## 7. Current IID CI Audit

| Implicit assumption | Required by `±1.96·s/√n` | H03 satisfied? |
|---|---|---|
| independent observations | yes | **NO** — ACF(1) 0.71–0.82; mechanical overlap |
| identically distributed | yes | approximate (regime/volatility variation unmodelled) |
| finite variance | yes | yes (bounded bps returns); heavy tails present but finite |
| asymptotic normality of the mean | yes | plausible for the *point estimate*; irrelevant for a mis-specified SE |

```text
Estimator validity      : the sample mean is still a defensible (if not
                          efficient) estimator of the mean edge.
Variance validity       : INVALID as computed — the SE ignores a dependence
                          structure of order 0.7-0.8 at lag 1.
CI coverage validity    : INVALID at the nominal level — see section 9.
```

The three are separated deliberately: it is **not** true that "correlation ⇒ the
estimate is wrong"; what fails is the **standard error** and hence the interval's
coverage.

## 8. Alternative Inference Methods

| Method | Idea | Assumptions | Failure modes |
|---|---|---|---|
| **M1 i.i.d. normal (current)** | `±1.96·s/√n` | independence | severely anti-conservative under dependence (measured 0.47–0.62) |
| **M2 Student-t** | `±t_{n−1,0.975}·s/√n` | independence + normal | **not a fix**: at n = 497, `t = 1.9648 ≈ 1.96`; measured coverage identical to M1 |
| **M3 HAC / Newey-West** | long-run variance with Bartlett kernel | stationarity, bandwidth choice | bandwidth-sensitive; overlap is a *fixed-window* structure that HAC only approximates; measured 0.83–0.95 |
| **M4 non-overlapping design** | sample every `h`-th point | independence after spacing | changes the sampling scheme (n → ~83); discards information; measured 0.87–0.94 |
| **M5 moving block bootstrap** | resample contiguous blocks | block ≥ dependence length | block-length sensitivity; under-covers at long blocks in small samples (measured 0.84–0.91) |
| **M6 stationary bootstrap** | geometric block lengths | as M5, no fixed boundaries | same block-length issue; boundary artefacts removed |
| **M7 circular block bootstrap (claim plane)** | wrap-around blocks, `⌊√n⌋`, R = 5000 | as M5 | `√n` has **no recorded rationale**; measured 0.81–0.90 (under-covers even on i.i.d.) |

## 9. Simulation / Coverage Study

```text
AUDIT ONLY — NON-CANONICAL. 300 replications per DGP, n = 497, true mean = 0,
nominal two-sided 95% (bootstrap R = 400). Monte-Carlo standard error on a
coverage estimate is ≈ ±1.3 pp, so differences under ~3.5 pp are not decisive.
Artefact: audit-coverage-simulation.json
```

**Empirical coverage of the true mean (nominal 0.95):**

| DGP | i.i.d. (M1) | t (M2) | HAC (M3) | non-overlap (M4) | circular BB (M7) | MBB (M5) |
|---|---|---|---|---|---|---|
| i.i.d. normal | **0.943** | 0.943 | 0.940 | 0.970 | 0.860 | 0.867 |
| AR(1) ρ = 0.3 | 0.843 | 0.847 | 0.953 | 0.933 | 0.873 | 0.890 |
| AR(1) ρ = 0.5 | 0.747 | 0.747 | 0.917 | 0.930 | 0.883 | 0.867 |
| AR(1) ρ = 0.7 | 0.620 | 0.620 | 0.883 | 0.907 | 0.850 | 0.847 |
| AR(1) ρ = 0.8 | 0.487 | 0.487 | 0.797 | 0.877 | 0.810 | 0.817 |
| **overlap, h = 6** | **0.590** | 0.590 | 0.893 | **0.940** | 0.860 | 0.843 |
| heavy tails, t(3) | 0.967 | 0.967 | 0.963 | 0.953 | 0.903 | 0.907 |
| **AR(0.7) + overlap(6) + t(3)** | **0.473** | 0.477 | 0.830 | 0.870 | 0.847 | 0.830 |

**Type-I error at a hurdle (P[lower bound > true mean], nominal 2.5%):**

| DGP | i.i.d. (M1) | HAC (M3) | non-overlap (M4) | circular BB (M7) |
|---|---|---|---|---|
| i.i.d. normal | 0.017 | 0.017 | 0.017 | 0.057 |
| AR(1) ρ = 0.7 | **0.193** | 0.053 | 0.043 | 0.077 |
| overlap, h = 6 | **0.183** | 0.040 | 0.007 | 0.060 |
| AR(0.7) + overlap(6) + t(3) | **0.243** | 0.080 | 0.063 | 0.073 |

**Interpretation.**

```text
1. On data that satisfy i.i.d., the current interval is correct (0.943 ≈ 0.95).
   The method is not "wrong" in the abstract; it is mis-applied.
2. On the structures that actually occur here (mechanical 6-bar overlap, AR
   dependence, heavy tails), the current interval delivers 47-59% coverage and
   18-24% type-I error instead of 2.5%. The minimum economic meaning: a cell
   whose TRUE edge sits exactly at the hurdle would be judged "beats the hurdle"
   roughly one time in five, not one in forty.
3. HAC recovers most of the coverage (0.83-0.95) and brings type-I error to
   4-8%; non-overlapping sampling does best on pure overlap (0.940 coverage,
   0.7% type-I).
4. Block bootstrap at block = floor(sqrt(n)) UNDER-covers even on i.i.d. data
   (0.86) in this small-sample setup, i.e. the claim-plane's block length is not
   transferable to the certification question without a justified length.
5. Student-t is not a remedy: at n ≈ 500 it is numerically identical to the
   normal critical value (both 0.620 on AR(0.7)).
6. Stationary bootstrap: NOT TESTED in the coverage study (runtime); evaluated on
   the real H03 data only (section 10).
```

## 10. H03 Sensitivity

Real H03 data, net of the 17.0 bps model cost (`AUDIT ONLY — NON-CANONICAL`).
Artefact: `audit-h03-methods.json`.

**LONG (n = 497, mean gross = +13.067 bps, i.i.d. SE = 5.593 bps):**

| Method | net interval (bps) | width |
|---|---|---|
| canonical i.i.d. normal | **[−14.89, +7.03]** | 21.9 |
| HAC (Bartlett, 20 lags) | [−31.71, +23.84] | 55.6 |
| non-overlapping (every 6th; n = 83) | [−33.34, +19.35] | 52.7 |
| circular BB, block √n = 22 | [−25.41, +18.88] | 44.3 |
| stationary BB, mean block 22 | [−25.23, +19.02] | 44.3 |
| MBB, block 22 | ≈ [−25.3, +18.9] | ≈ 44 |

**SHORT (n = 447, mean gross = −10.574 bps):**

| Method | net interval (bps) | width |
|---|---|---|
| canonical i.i.d. normal | **[−34.10, −21.05]** | 13.1 |
| HAC (20 lags) | [−39.51, −15.63] | 23.9 |
| non-overlapping (every 6th; n = 75) | [−42.29, −10.81] | 31.5 |
| circular BB, block √n = 21 | [−37.34, −17.56] | 19.8 |
| stationary BB, mean block 22 | [−37.53, −17.99] | 19.5 |

```text
Robustness of the verdicts to the method:
  LONG  : every method keeps the interval straddling zero or negative and no
          lower bound comes anywhere near 22 -> NOT_CLAIMED under all of them.
  SHORT : every method gives a fully negative interval -> FALSIFIED under all of
          them (the claim plane's ci_upper < 0 rule holds for all six).
The method choice changes the WIDTH of the uncertainty claim by a factor of
~1.5-2.4x, not the verdicts.
```

```text
Block-length scan (circular BB, net, LONG): block 1 [−12.98,+5.19]; 5 [−21.14,+13.42];
10 [−23.45,+17.22]; 20 [−24.99,+19.63]; 22(√n) [−25.41,+18.88]; 30 [−25.59,+20.52];
50 [−25.17,+19.45]. Width grows 18 -> ~46 bps and then plateaus.
No sensitivity result was written back to any canonical artefact.
```

## 11. Claim-vs-Certification CI Semantics

| | Certification CI | Claim Plane CI (IC and A2 directional) |
|---|---|---|
| estimator | analytic `edge ± 1.96·stdev/√n` | circular block bootstrap means |
| level / tails | **two-sided central 95%** (2.5% each tail) | `q(0.05)` / `q(0.95)` → **5% each tail** = central 90%, i.e. a one-sided 95% lower bound |
| dependence | none (i.i.d. assumed) | block resampling (block = `⌊√n⌋`, unjustified) |
| R / seed | n/a (closed form) | `R = 5000`, `derive_window_seed(submission.seed, 0)` |
| statistic | net edge over bar-level observations | per-window IC mean, or directional net edge |

```text
SEMANTIC MISMATCH: two different quantities are both reported as a "95% CI".
  - Certification's is a two-sided 95% interval with an i.i.d. SE;
  - the Claim Plane's is a 90% central percentile interval built to tolerate
    dependence.
The Claim Plane's naming is defensible internally (the EP1 plan calls it
"单侧 95% CI"), but the unqualified label collides with Certification's.
This is a documentation/contract-level ambiguity, not an arithmetic error.
```

```text
Question Q7 (are they consistent?) -> NO, in two respects:
  (a) tail convention differs (2.5%/2.5% vs 5%/5%);
  (b) dependence treatment differs (none vs block resampling).
No governance document declares which convention owns the word "CI".
```

## 12. Research Unit LOCK Implications

```text
CURRENT
  H03 has no Research Unit Admission and no LOCK, so no unit-level contract
  freezes the inference method. The hurdle (22) lives in config/governance.yaml,
  the CI method lives in code defaults, and the run carries a run-level
  `evaluation_contract.json` (min_samples 10 / cost_bps 17.0 / cert_bar_bps 22.0
  / horizon_bars 6) that is a run artefact, not a LOCK.

GAP
  RUAC v1 requires an `evaluation_contract` at LOCK / immutable, but neither the
  specification nor any code enumerates CI method, CI level, dependence
  treatment, bandwidth/block length, or bootstrap R as LOCK-time elements.
  Consequently "look at the result, then choose the inference method" is not
  structurally prevented.

RECOMMENDATION (advisory only)
  When the next unit is admitted, the LOCK-time evaluation contract should name:
  inference method · CI level and tail convention · dependence treatment
  (incl. bandwidth / block length / R and seed) · cost basis · hurdle reference.
  This audit does not change LOCK semantics.
```

## 13. Human Decision Questions

**The ten required answers:**

| # | Question | Answer |
|---|---|---|
| Q1 | What is the CI's estimand? | the mean edge of the OOS observation population produced by `measure_oos` (net of the modelled 17 bps cost); **not** a predictive interval for future P&L |
| Q2 | What is its mathematical form? | `edge ± 1.96 · stdev(returns)/√n`, ddof = 1, two-sided central 95%, rounded to 3 decimals |
| Q3 | Does it assume independence? | **Yes** |
| Q4 | Are H03 observations mechanically overlapping? | **Yes** — one point per bar with a 6-bar forward window; the measured ACF profile matches `(h−k)/h` |
| Q5 | Can `n` be treated as an independent sample size? | **No** — `N_eff` ≈ 61–73 (LONG) / 123–143 (SHORT) |
| Q6 | What is the nominal coverage? | 95% two-sided; **empirical 47–59% on the relevant DGPs**, 94% on i.i.d. data |
| Q7 | Are Claim and Certification CI semantics consistent? | **No** — different tail conventions and different dependence treatment, both labelled "95% CI" |
| Q8 | Which methods have better theoretical grounding here? | **M4 non-overlapping sampling** for a *mechanical* overlap; **M3 HAC** for residual serial dependence; **M5/M6 block bootstraps** for general dependence *if* the block length is justified |
| Q9 | What does the coverage study support? | the current interval is anti-conservative on this data structure (18–24% type-I vs 2.5%); HAC/non-overlap restore 0.83–0.95 coverage |
| Q10 | What must the Human decide? | see below |

```text
Human decisions required (no implementation performed):
  D1  Which inference quantity does Certification require: a two-sided 95%
      interval, a one-sided 95% lower bound, or something else?
  D2  Which estimator must Certification use for that quantity
      (analytic i.i.d. / HAC / non-overlapping design / block bootstrap)?
  D3  If block-based: which block rule (and does the claim plane keep its own)?
  D4  Does the Claim Plane's "95% CI" get renamed or re-levelled so that the two
      planes are unambiguous?
  D5  Must the inference method be frozen in the unit LOCK-time evaluation
      contract?
  D6  Is the current H03 conclusion (NOT_CLAIMED / FALSIFIED) to be re-stated
      under a corrected interval, or left as recorded?
```

## 14. Recommendation

```text
RECOMMENDED NEXT DECISION — RECOMMENDATION ≠ APPROVAL
```

| Priority | Recommendation | Why |
|---|---|---|
| 1 | Decide **D1 + D2**: what quantity Certification needs and which estimator computes it | it is the single change that removes the measured 18–24% type-I inflation |
| 2 | Decide **D4**: disambiguate the two "95% CI" names | prevents a future reader from mixing a 90% percentile interval with a 95% analytic one |
| 3 | Decide **D3** only if a block method is chosen | block length is currently unjustified and materially changes width |
| 4 | Decide **D5** at the next unit admission | structural protection against post-hoc method choice |
| 5 | Decide **D6** separately | it is a record-keeping decision, not a statistics one |

```text
Explicitly NOT recommended: changing 22 bps; adopting HAC/non-overlap/bootstrap
merely because it changes H03's numbers; selecting the widest or narrowest
interval; any code change before the decision.
RECOMMENDATION ≠ APPROVAL. Nothing was implemented.
```

## 15. Final Decision Category

```text
NEEDS-HUMAN-DECISION
```

```text
Why not DECISION-READY alone: the estimand, the data structure, the candidate
methods, the coverage evidence and the trade-offs are all established — the
input IS decision-ready — but the choice among them carries different governance
meanings (it changes what "95%" means in a Certification criterion), so it is a
Human-owned statistical contract decision.
Why not BLOCKED: the canonical computation was fully reconstructed, the data are
available, and no contract contradiction prevents a decision.

Boundary of this audit
  Code changes        : NONE        Semantic changes : NONE
  Governance changes  : NONE        Identity changes : NONE
  Threshold changes   : NONE        CI changes       : NONE
  Research changes    : NONE (H03 untouched; no new cell)
  Real/Demo/Testnet orders : ZERO
  Frozen Zone         : ZERO-DIFF
  Commit              : NOT DONE    Push : NOT DONE

Artefacts created (AUDIT ONLY — NON-CANONICAL)
  docs/system-reconstruction/18-22bps-statistical-decision/22BPS-STATISTICAL-DECISION-AUDIT.md
  docs/system-reconstruction/18-22bps-statistical-decision/audit-coverage-simulation.json
  docs/system-reconstruction/18-22bps-statistical-decision/audit-h03-methods.json
```
