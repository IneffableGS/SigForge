# 22 bps / Net Edge / CI — Statistical & Economic Audit

> **Type:** read-only audit. No code, contract, threshold, semantics, identity or
> research change. One audit artefact
> (`audit-recomputation.json`, marked `AUDIT ONLY — NOT CANONICAL`) plus this
> report.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Question answered:** is the `22 bps → net_edge → CI → Certification` decision
> system explicit, internally consistent, recomputable, explainable and
> traceable? (Not: how to make H03 pass.)

---

## 1. Executive Summary

```text
AUDIT = COMPLETE
```

1. **The arithmetic is sound and exactly reproducible.** Independent
   recomputation from the raw OOS points reproduces the canonical numbers:
   LONG gross `13.0665` → net `-3.93348` (canonical `-3.933`), SHORT gross
   `-10.5737` → net `-27.5737` (canonical `-27.5737`). Differences are display
   rounding only (≤ 5e-4 bps).
2. **`22 bps` has a concrete derivation**: `17.0 bps` conservative TCA **+ 5.0
   bps statistical buffer** (`cost_semantics` states it verbatim; `_edge_stats`
   applies it as `certified = ci_low >= 22.0`). The `5 bps` component has **no
   governance decision** behind it → `5 bps rationale = UNKNOWN`.
3. **Two different uncertainty methods coexist in one chain.** Certification
   consumes `AlphaEvidence.ci_low`, which is an **i.i.d. normal** interval
   (`edge ± 1.96·SE`) — verified: my independent i.i.d. CI reproduces the
   canonical `[-14.895, +7.028]` exactly. The **Claim Plane** uses a circular
   block bootstrap. On the same data the block bootstrap gives `≈ [-25.4, +19.6]`
   (net). **Statistical semantic inconsistency.**
4. **The observations are strongly dependent** (lag-1 autocorrelation `0.815`
   LONG / `0.711` SHORT, because `measure_oos` emits one point per bar with a
   6-bar forward window). The certification interval therefore **understates
   uncertainty**.
5. **H03's negative net edge is cost-dominated, not signal-free**: gross
   `+13.07 bps` on the LONG leg; net `-3.93 bps` only because the conservative
   cost `17.0` exceeds the gross. The SHORT leg is negative on both terms.
6. The H03 verdicts are **robust to the CI choice** (`edge < 0` on LONG; SHORT
   `ci_upper < 0` under both methods) — so no verdict here turns on the
   inconsistency. That is a property of this dataset, not a validation of the
   method.

## 2. Baseline

| Item | Value |
|---|---|
| Branch / HEAD | `master` / `26130fa` |
| Frozen Zone | **ZERO-DIFF** |
| Run | `data/foundation_runs/vs02b-h03` (BTC/USDT 1h, 1000 real klines) |
| run_id | `50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736` |
| Dataset byte identity | re-verified OK before recomputation |
| OOS points | 944 (LONG 497 / SHORT 447) |

## 3. Audit Scope

```text
IN : 22 bps provenance · 17 bps provenance · net-edge formula · raw OOS
     reconstruction · independent recomputation · CI implementation and
     mathematics · one/two-sided semantics · block bootstrap (size, R, seed) ·
     reproducibility · sensitivity · temporal dependence · certification
     decision rule · economic meaning · multiplicity/selection · LOCK relation
OUT: any change to code, contracts, thresholds, semantics, identity, research,
     Certification, execution or the H03 artifacts
```

## 4. 22 BPS Provenance

| Step | Evidence |
|---|---|
| Definition | `PRODUCTION_MIN_EDGE_BPS = 22.0`, documented as "net-edge CI-low certification/evidence threshold — NOT a cost threshold" (`layer7_evolution/alpha/production_contract.py:3`) |
| Derivation | `17.0 conservative TCA + 5.0 statistical buffer = 22.0 threshold` (`application/cost_semantics.py:387`) |
| Configuration source of truth | `config/governance.yaml` → `production_min_edge_bps: 22.0` |
| Governance record | `docs/governance/2026-09-16-certification-authority-consolidation.md` (threshold semantics frozen; "not a cost threshold"); roadmap PHASE D precondition "22 bps net-edge contract satisfied for the claimed cell" |
| Code consumers | `research_certification.evaluate_certification(min_net_ci_low_bps=PRODUCTION_MIN_EDGE_BPS)` → criterion `ci_low_ge_22bps`; `_edge_stats(min_edge_bps=22.0)` → `AlphaEvidence.certified` |
| Tests | `tests/test_threshold_semantics.py` and the certification threshold suites |
| Semantic type | **F — certification hurdle**, built as **B (conservative cost estimate) + E (fixed margin)**; explicitly *not* `A` realized cost and *not* `G` a confidence level |

```text
22 = 17 (conservative modelled cost) + 5 (fixed buffer)
```

## 5. 17 BPS Provenance

| Component | Value (bps) | Treatment |
|---|---|---|
| Fee (VIP0 taker 0.05% × 2 legs) | 10.0 | MODELLED (venue schedule) |
| Spread (2 × 0.75 half-spread) | 1.5 | ASSUMED (conservative p50 estimate) |
| Slippage (2 × 1.5 p75) | 3.0 | ASSUMED ("no live fills yet") |
| Funding (1 settlement × 6/8 horizon × 2× buffer; default rate 0.0001 when absent) | 1.5 | MODELLED with a DEFAULT input |
| Impact (small notional) | 0.5 | ASSUMED |
| Precision (step rounding) | 0.5 | ASSUMED |
| **Total** | **17.0** | `PRODUCTION_CONSERVATIVE_TCA_BPS` |

Source: `alpha/production_contract.py:4`; `alpha/evidence_pipeline.conservative_tca()`
(components plus `provenance.uncertainty = "high - no live TCA observations"`).

```text
17 bps is a ROUND-TRIP (open + close) CONSERVATIVE MODEL, per position/event,
not a realized cost and not per-side. Its own provenance string says the
uncertainty is high and that no live TCA observations exist.
Governance: STOP-7 / HG-C1-1 fix 17 bps = CONSERVATIVE_MODEL, never realized.
```

## 6. 17 → 22 Relationship

```text
22 - 17 = 5 bps
```

The 5 bps appears in code as `conservative_tca(statistical_buffer_bps: float = 5.0)`
→ `min_edge_bps = total_cost_bps + 5.0`, and as the literal string
`"17.0 conservative TCA + 5.0 statistical buffer = 22.0 threshold"`
(`application/cost_semantics.py`).

```text
5 bps rationale = UNKNOWN
No governance decision, ADR or Change Ledger row defines the 5 bps as a
statistical buffer, safety margin or profitability hurdle. It exists only as a
code default and a definition string. Codex does not supply a rationale.
```

## 7. Net Edge Definition

```text
per observation i :  r_i (direction-signed forward return, bps)
gross_edge_bps    =  mean(r_i)
net_edge_bps      =  gross_edge_bps - cost_bps     (cost_bps = 17.0 research model)
```

Code: `alpha/evidence_pipeline._edge_stats` → `edge = mean - cost_bps`;
`compute_measured_edge(points, cost_bps=...)`; `validate_alpha_evidence(tca_bps=...)`
re-derives it to build `AlphaEvidence` (`derivation = "oos_aligned_forward_returns_ci_v1.0"`).
One observation = **one OOS point** = one bar's signal with the forward return over
`horizon_bars = 6` (bar-scan path `measure_oos`). Cost is applied **once per
observation**, to the mean — there is no entry/exit double deduction (verified in
section 12).

## 8. H03 Raw Data Reconstruction

```text
dataset bytes   re-verified (verify_dataset_identity -> ok)
bars            1000 real Binance 1h klines (run-owned dataset)
rule            measure_oos(ma_fast=20, ma_slow=50, horizon_bars=6)
result          944 OOS points  (range(50, 1000-6))
LONG subset     raw_prob >  0.5 -> 497 points
SHORT subset    raw_prob <= 0.5 -> 447 points
```

## 9. H03 LONG Recalculation

| Metric | Canonical | Independent audit | Difference |
|---|---|---|---|
| n | 497 | 497 | 0 |
| gross edge (bps) | 13.067 (AlphaEvidence) | 13.066519 | 0.0005 |
| cost (bps) | 17.0 | 17.0 | 0 |
| net edge (bps) | −3.933 | −3.933481 | 0.0005 |
| ci_low (bps) | −14.895 | −14.894948 (i.i.d. normal) | < 1e-4 |
| ci_high (bps) | +7.028 | +7.027948 (i.i.d. normal) | < 1e-4 |

```text
The canonical AlphaEvidence CI is EXACTLY reproduced by an i.i.d. normal
interval:  net ± 1.96 · sd/√n  with sd = 124.6783 bps and se = 5.5926 bps.
Median = +0.521 bps: the mean is pulled up by a fat right tail (sd 124.7 ≫ mean 13.1).
```

## 10. H03 SHORT Recalculation

| Metric | Canonical | Independent audit | Difference |
|---|---|---|---|
| n | 447 | 447 | 0 |
| gross edge (bps) | −10.5737 | −10.5737 | 0 |
| net edge (bps) | −27.5737 | −27.5737 | 0 |
| ci (i.i.d. normal, net) | ≈ [−34.10, −21.05] | [−34.10, −21.05] | < 1e-3 |
| ci (block bootstrap, net) | ≈ [−37.69, −17.56] (A2 claim) | [−37.56, −17.55] (block ≈ 21) | ~0.1 |

## 11. Cost Model Audit

| Cost component | Current treatment | Source | Real/Model | Applied when |
|---|---|---|---|---|
| Fee | 10.0 bps round-trip (VIP0 taker 0.05% × 2) | Binance published schedule | MODELLED | once per observation |
| Spread | 1.5 bps (2 × 0.75) | conservative p50 estimate | ASSUMED | once per observation |
| Slippage | 3.0 bps (2 × 1.5 p75) | estimate, "no live fills yet" | ASSUMED | once per observation |
| Funding | 1.5 bps (default 0.0001 rate when no input) | model with a DEFAULT input | MODELLED (default) | once per observation |
| Impact | 0.5 bps | small-notional estimate | ASSUMED | once per observation |
| Precision | 0.5 bps | step-rounding estimate | ASSUMED | once per observation |
| Turnover | implicit (a full round trip per observation) | — | ASSUMED | — |

```text
Total 17.0 bps; conservative_tca provenance says "uncertainty: high - no live TCA
observations". No realized EconomicSample is used anywhere in this path
(ExecutionTruth and EconomicSample are separate planes and NOT_AVAILABLE here).
```

## 12. Double-Counting Audit

```text
cost is applied exactly ONCE, as a scalar subtraction from the mean:
    net = mean(r_i) - cost_bps
There is no per-observation fee deduction inside r_i (window_returns are raw
forward returns), no entry+exit double charge, and no second 17 bps deduction in
the package/certification path (which only READS net_edge_bps / net_ci_low_bps
from AlphaEvidence).
Double counting: NONE FOUND.
```

## 13. CI Implementation

| Path | Producer | Algorithm |
|---|---|---|
| **AlphaEvidence / Certification** | `alpha/evidence_pipeline._edge_stats` (via `validate_alpha_evidence`) | `ci = edge ± 1.96 · stdev/sqrt(n)` — **i.i.d. normal** |
| **IC Claim Plane** | `alpha/claim_stats._bootstrap_ci` → `circular_block_bootstrap_means` | circular block bootstrap, block `max(1, ⌊√n⌋)`, `R = 5000`, `lower = q(0.05)`, `upper = q(0.95)` |
| **Directional Claim (A2)** | same claim-plane primitive | same as above (A2 contract) |

```text
Certification consumes the FIRST one: evidence_package_producer maps
evidence.ci_low -> numbers.net_ci_low_bps, and research_certification compares
numbers.net_ci_low_bps >= 22.0.
```

## 14. CI Mathematical Definition

```text
CERTIFICATION-SIDE (what actually gates H03):
    se = sample_stdev(r) / sqrt(n)              (ddof = 1)
    L  = mean(r) - cost - 1.96 · se
    U  = mean(r) - cost + 1.96 · se
  -> a TWO-SIDED, CENTRAL 95% i.i.d. NORMAL interval around the NET edge.
     verified: 13.066519 - 17 ± 1.96 · 5.592585 = [-14.8949, +7.0279]

CLAIM-PLANE-SIDE:
    means = circular block bootstrap means (block = max(1, floor(sqrt(n))), R = 5000)
    L = quantile(means, 1 - ci_level) = q(0.05)
    U = quantile(means,   ci_level)   = q(0.95)
  -> a percentile interval with 5% in each tail: the central 90% mass, i.e. a
     one-sided 95% lower bound plus a 95th percentile.
```

## 15. One-sided / Two-sided Semantics

```text
Certification-side : two-sided central 95% (2.5% in each tail), i.i.d. normal.
                     Calling it a "95% CI" is correct.
Claim-plane-side   : the code sets ci_level = 0.95 but uses q(0.05)/q(0.95),
                     i.e. 5% in each tail — a central 90% interval, equivalently
                     a one-sided 95% lower bound. The EP1 Phase 11 plan calls it
                     "单侧 95% CI" (single-sided), so the code matches its own
                     plan; the unqualified label "95% CI" is what misleads.

SEMANTIC MISMATCH: the two planes use different tail conventions, and the
reporting strings ("CI", "95%") do not distinguish them. Neither is wrong for its
own purpose; treating them as interchangeable would be.
```

## 16. Block Bootstrap Audit

```text
primitive : claim_stats.circular_block_bootstrap_means
block size: max(1, int(sqrt(n)))          (hard-coded in the primitive)
resamples : R = ClaimPolicy.bootstrap_r = 5000
seed      : per-window `derive_window_seed(base_seed, window_index)`
            base_seed = ClaimSubmission.seed (default 0)
sampling  : circular — block starts drawn uniformly from [0, n), indices taken
            modulo n; blocks_per_sample = ceil(n / block); concatenated and
            truncated to n; the mean of each resample is the statistic.
```

```text
scope of use: the CLAIM plane (IC and A2 directional claims) only.
              Certification does NOT use the block bootstrap at all.
```

## 17. Block Size Audit

```text
why sqrt(n)?  BLOCK SIZE RATIONALE = UNKNOWN
```

The only statements found are the primitive's own docstring
(`block length = max(1, int(sqrt(n)))`) and the canonical implementation plan
(`docs/implementation/EP1_Phase11_Implementation_Plan.md`, I4/HG-3, which repeats
the same rule). **No governance decision, ADR, comment or citation justifies
√n** as the dependence length for these series. It is a convention, not a derived
quantity.

**Sensitivity (AUDIT ONLY — NOT CANONICAL; block-size scan, R = 5000, seed = 0,
net of 17.0 bps cost, LONG leg n = 497):**

| block | lower (net) | upper (net) | width |
|---|---|---|---|
| 1 (≈ i.i.d.) | −12.977 | +5.194 | 18.2 |
| 5 | −21.137 | +13.415 | 34.6 |
| 10 | −23.450 | +17.221 | 40.7 |
| 20 | −24.988 | +19.627 | 44.6 |
| **22 (= √497, canonical)** | **−25.432** | **+19.754** | **45.2** |
| 30 | −25.591 | +20.520 | 46.1 |
| 50 | −25.173 | +19.453 | 44.6 |

```text
Interpretation: the interval width is highly sensitive between block 1 and
block ~10 (18.2 bps vs 40.7 bps) and then plateaus; the canonical √n lands on
the plateau for this n. The choice does NOT change any H03 verdict:
  - LONG : the point estimate is negative, and no block size produces a lower
           bound anywhere near 22 — the most favourable case (block 1) gives a
           NET upper bound of only +5.2 bps, so the cell is not certifiable
           under any block size.
  - SHORT: every block size gives an entirely negative net interval.
No sensitivity result was written back to any canonical artefact.
```

## 18. Bootstrap R / Seed Audit

```text
R = 5000            : ENGINEERING CONVENTION
  source: ClaimPolicy.bootstrap_r (claim_policy_v1, "Any threshold change
  requires an ADR") and the EP1 Phase 11 plan. No Monte-Carlo-error derivation
  was found. The implementation plan does pin it, so it is at least reproducible
  and reviewable, but there is no statistical basis on record.

seed = 0 (default)  : the base seed is `ClaimSubmission.seed` with default 0;
  per-window seed = derive_window_seed(base_seed, window_index)
  = base_seed XOR (0x9E3779B97F4A7C15 * (window_index + 1)).
  -> deterministic (same data + contract + seed => same CI) and provenance-bound,
     because `seed` participates in the submission payload.

the certification-side i.i.d. normal CI has NO seed: it is a closed-form
computation and therefore trivially reproducible.
```

## 19. CI Reproducibility

```text
analytic (certification) CI : deterministic by construction; recomputed twice in
                              this audit with identical results.
block bootstrap (claim plane): same seed => same interval (verified by the A2
                              test T12/T13 and reproduced here at seed = 0).
drift risk : NONE observed. The only reproducibility caveat is that the bootstrap
             interval is a Monte-Carlo estimate (R = 5000), so it carries a small
             resampling error — not quantified anywhere in the repo.
```

## 20. CI Sensitivity

**Cost sensitivity (AUDIT ONLY; LONG leg, gross = +13.0665 bps):**

| cost (bps) | net edge (bps) |
|---|---|
| 0 | **+13.0665** |
| 5 | +8.0665 |
| 10 | +3.0665 |
| **17 (canonical)** | **−3.9335** |
| 22 | −8.9335 |

```text
The sign of H03's LONG net edge flips between cost 10 and cost 17. In other
words the negative verdict is driven by the conservative cost model, not by an
absent gross signal. This is a diagnosis only — no result was written back and
the 17 bps value was not touched.
```

## 21. Temporal Dependence Audit

| Diagnostic (LONG n = 497) | Value |
|---|---|
| lag-1 autocorrelation | **0.815** |
| lag-5 autocorrelation | 0.224 |
| lag-10 autocorrelation | 0.050 |

| Diagnostic (SHORT n = 447) | Value |
|---|---|
| lag-1 autocorrelation | **0.711** |
| lag-5 autocorrelation | −0.029 |
| lag-10 autocorrelation | −0.026 |

```text
Why: `measure_oos` emits one point per bar, and each point's forward return spans
`horizon_bars = 6`. Adjacent observations therefore share 5 of 6 bars of future
exposure — they are strongly dependent, not i.i.d.

Consequence for the CERTIFICATION side: the i.i.d. normal interval assumes the
`n` observations are independent draws; with acf(1) ≈ 0.8 the effective sample
size is far below 497, so that interval UNDERSTATES uncertainty (its width 21.9 bps
vs 45.2 bps for the block bootstrap).
Consequence for the CLAIM side: the block bootstrap does target dependence, but
its block length (√n) has no recorded rationale (section 17).
No overlap correction, no effective-N, no HAC/Newey-West exists anywhere.
```

## 22. Certification Decision Rule

```text
entry        : evaluate_evidence_package(sealed EvidencePackage) -> criteria ->
               evaluate_certification(package, min_net_ci_low_bps=22.0,
                                      min_samples=50)
observed     : numbers.net_edge_bps        (from AlphaEvidence.net_edge_bps)
uncertainty  : numbers.net_ci_low_bps      (from AlphaEvidence.ci_low, i.i.d. normal)
economic hurdle H = 22.0 bps

criteria     : ci_low_ge_22bps  == (net_ci_low >= 22.0)
               n_ge_50          == (sample_count >= 50)
               net_gt_0         == (net_edge > 0)
               evidence type    == verified DIRECTIONAL_TRADE_EDGE (HG-04)
+ qualification-backed criteria (oos / robustness / replication / multiplicity)
  which are forced NOT_RUN unless a verifiable QualificationResult reference
  is supplied
```

```text
Hypothesis framing: the rule is equivalent to
    H0: mu_net <= 22 bps      vs      H1: mu_net > 22 bps
tested with a lower confidence bound on mu_net. The bound is computed on the NET
edge and compared to 22, so the units match (there is no "CI around 0 vs a
hurdle" mismatch).
Because the bound is a TWO-SIDED 95% lower bound (2.5% left tail), the test is
STRICTER than a nominal one-sided 5% test — conservative in the right direction.
The statistical weakness is not the hypothesis alignment; it is the i.i.d.
assumption behind the bound (section 21).
```

## 23. Economic Meaning

```text
net_edge_bps = expected/research gross OOS edge MINUS a conservative modelled cost
             = a RESEARCH STATISTIC over historical OOS observations
             ≠ realized execution P&L          (ExecutionTruth)
             ≠ EconomicSample.net_bps          (realized economic truth)
             ≠ a forward prediction interval
```

This separation is not merely inferred: STOP-7 records
`EconomicSample.net_bps ≠ mean(returns_bps) − 17.0`, names 17 bps
`CONSERVATIVE_MODEL`, and FINDING-1 states that Certification certifies "the
defined Research Statistical Evidence", not historical realized net performance.
The audit confirms the code respects it (no realized sample is read on this path).

```text
Target parameter of the CI: the mean of the observed OOS forward-return
population, net of the modelled cost. It is NOT a predictive interval for future
strategy P&L. No code or document claims otherwise.
```

## 24. Multiplicity / Selection Bias

```text
COVERED by the current multiplicity contract:
  - attempts WITHIN one declared research unit / family
    (correction_required = tests_conducted > 1; Holm; M1-A family boundary)

NOT COVERED:
  - selection ACROSS research units / cells / symbols / windows
  - "run many units, keep the one that clears 22 bps"
```

```text
Selection-bias scenario (documented, not computed): if 100 candidate cells were
tested against H0: mu <= 22 and only the winner were reported, the winner's
nominal lower bound would no longer carry its nominal coverage — the maximum of
100 correlated statistics is upward-biased (winner's curse).
The current system has no contract that enumerates or corrects cross-unit
selection; neither `multiplicity_governance` nor any governance document defines
a cross-unit family.
GAP recorded. Not fixed. Not a reason to change 22 bps.
```

## 25. Research Unit LOCK Relationship

```text
Are 22 bps / the CI method / the cost model / the sample definition frozen in a
Research Unit LOCK-time evaluation contract for H03?

  H03 has NO Research Unit Admission and NO LOCK (see the decision packs).
  The run does carry a run-level `evaluation_contract.json`
  ({"min_samples": 10, "cost_bps": 17.0, "cert_bar_bps": 22.0,
    "horizon_bars": 6}, sha256 referenced by that run's QualificationResult),
  but that is a RUN-RESULT artefact, not a unit LOCK.
  The global 22 bps lives in `config/governance.yaml`; the CI method lives in
  code defaults.
```

```text
Consequence: because no LOCK-time unit contract pins the hurdle/cost/CI for H03,
the system cannot structurally forbid "look at the result, then pick the
threshold/CI". For H03 no such selection occurred (the artefacts predate any
result-driven choice and no parameter was changed), but the protection is
procedural, not contractual, at this frontier.
```

## 26. Independent Audit Comparison

| Metric (LONG) | Current canonical | Independent audit | Interpretation |
|---|---|---|---|
| n | 497 | 497 | exact |
| gross edge (bps) | 13.067 | 13.066519 | exact (rounding) |
| cost (bps) | 17.0 | 17.0 | exact |
| net edge (bps) | −3.933 | −3.933481 | exact (rounding) |
| canonical ci_low / ci_high | −14.895 / +7.028 | −14.894948 / +7.027948 | canonical CI **is** i.i.d. normal |
| i.i.d. normal CI (net) | −14.895 / +7.028 | −14.895 / +7.028 | identical |
| i.i.d. t CI (net, df 496) | not used | −14.895 / +7.028 | t ≈ normal at this n |
| block bootstrap (net, block √n) | A2 claim: −25.943 / +19.574 | −25.432 / +19.754 | same family, seed/derivation differs |
| lag-1 autocorrelation | not computed anywhere | 0.815 | dependence ignored by the certification CI |

| Metric (SHORT) | Current canonical | Independent audit | Interpretation |
|---|---|---|---|
| n | 447 | 447 | exact |
| net edge (bps) | −27.5737 | −27.5737 | exact |
| i.i.d. normal CI (net) | (not stored) | −34.10 / −21.05 | all-negative |
| block bootstrap (net) | A2 claim: −37.692 / −17.562 | −37.56 / −17.55 | same family |

## 27. Statistical / Economic Rating

```text
ECONOMIC BASIS (22 bps)     : PLAUSIBLE   (17 conservative + 5 buffer; the 5 is UNKNOWN)
NET EDGE DEFINITION         : PROVEN      (exact independent recomputation; formula in code)
COST MODEL                  : PLAUSIBLE   (component-by-component provenance, but all
                                           estimates; funding uses a default input;
                                           no live TCA observations)
CI METHOD                   : WEAK        (two incompatible conventions in one chain;
                                           certification uses an i.i.d. normal interval
                                           on strongly autocorrelated data)
DEPENDENCE HANDLING         : WEAK        (acf(1) 0.71-0.82; no correction on the
                                           certification path; block length unjustified)
BLOCK SIZE                  : UNKNOWN     (√n convention; no recorded rationale)
CERTIFICATION RULE          : PLAUSIBLE   (explicit, well-aligned hypothesis and units;
                                           limited by the weak uncertainty estimator)
MULTIPLICITY                : WEAK        (within-family only; no cross-unit/cell
                                           selection contract)
```

## 28. Findings

| # | Severity | Finding | Evidence |
|---|---|---|---|
| F1 | **HIGH** | **Two incompatible CI conventions in one chain.** Certification consumes `AlphaEvidence.ci_low` (i.i.d. normal, two-sided central 95%); the Claim Plane uses a circular block bootstrap with `q(0.05)/q(0.95)`. Nothing declares which is canonical where, and both are reported as a "CI". | `alpha/evidence_pipeline._edge_stats`; `evidence_validation`; `evidence_package_producer` (`net_ci_low_bps = evidence.ci_low`); `research_certification` (`>= 22.0`); `alpha/claim_stats._bootstrap_ci` |
| F2 | **HIGH** | **The certification interval understates uncertainty.** On the same data: i.i.d. normal width ≈ 21.9 bps vs block-bootstrap width ≈ 45.2 bps, with lag-1 autocorrelation 0.815 (LONG) / 0.711 (SHORT). The permissive direction of this error matters: a near-hurdle positive edge is judged against a too-narrow interval. | audit table (section 26); `measure_oos` (one point per bar, 6-bar window) |
| F3 | MEDIUM | **`5 bps` buffer rationale UNKNOWN.** `22 = 17 + 5` exists only as a code default/definition string; no governance record. | `cost_semantics.py` (`statistical_buffer_bps = 5.0`, definition string); no ledger/ADR hit |
| F4 | MEDIUM | **Block size `√n` rationale UNKNOWN** and the interval is highly sensitive to it (18.2 bps at block 1 → 45.2 bps at block 22). | `claim_stats.circular_block_bootstrap_means`; EP1 Phase 11 plan; sensitivity scan (section 17) |
| F5 | MEDIUM | **Duplicated `22.0` literals** across at least five independent sites, with divergent defaults: `config/governance.yaml`, `alpha/production_contract.PRODUCTION_MIN_EDGE_BPS`, `core/config/settings.py` (`min_edge_bps` default), `cli/admin.py` (`default=22.0`), `research/wave2a|b|c|d` (`min_net_ci_low_bps: float = 22.0`), `application/canonical_confidence.py` (`_CERT_BAR_BPS = Decimal("22")`). | those files |
| F6 | MEDIUM | **No cross-unit / cross-cell selection multiplicity contract.** `multiplicity_governance` covers attempts within one declared family only; selecting the best of many units/cells is outside any contract (winner's curse). | `multiplicity_governance` (`correction_required = tests_conducted > 1`); no governance text on cross-unit families |
| F7 | LOW-MED | **The 17 bps cost is entirely modelled**, with a **default funding rate** substituted when no input is supplied, and its own provenance string declares "no live TCA observations". | `evidence_pipeline.conservative_tca` |
| F8 | INFO | **The negative LONG verdict is cost-dominated**: gross `+13.07 bps` → net `−3.93 bps`; the sign flips between cost 10 and 17. | cost sensitivity (section 20) |
| F9 | INFO | **No H03 verdict depends on the CI choice**: LONG edge is negative; SHORT `ci_upper < 0` under both methods. | sections 9–10 |
| F10 | LOW | **No LOCK-time evaluation contract pins hurdle/cost/CI** for H03 (no RU Admission/LOCK exists); the run-level `evaluation_contract.json` is a run artefact, not a unit contract. | `data/foundation_runs/vs02b-h03/evaluation_contract.json`; RUAC v1 |

## 29. Human Decision Required

```text
H1  5 bps basis      : accept 17 + 5 as-is, or require a documented basis for the
                       buffer (and for the funding default) before it is treated
                       as governed rather than conventional.
H2  CI canonicality  : decide which uncertainty convention Certification must
                       consume — the i.i.d. normal interval, the circular block
                       bootstrap, or an explicitly different one — or record that
                       Certification deliberately uses a different estimator from
                       the Claim Plane.
H3  dependence       : decide whether the certification path must account for
                       serial dependence (acf(1) ≈ 0.7-0.8) at all.
H4  selection        : decide whether cross-unit / cross-cell selection requires
                       multiplicity coverage (and under whose family definition).
H5  LOCK placement   : decide whether the hurdle / cost basis / CI rule must be
                       frozen in a unit's LOCK-time evaluation contract.
```

```text
No Human decision is requested on the VALUE 22 bps itself: this audit found no
evidence that would justify changing it, and changing it is explicitly out of
scope.
```

## 30. Recommendation

```text
RECOMMENDED NEXT DECISION (advisory only — RECOMMENDATION ≠ APPROVAL)
```

| Priority | Recommendation | Why |
|---|---|---|
| 1 | Resolve **H2 + H3 together** (which CI feeds Certification, and whether dependence must be handled there) | it is simultaneously the one internal inconsistency (F1) and the one economic-inference risk (F2); both point at the same seam |
| 2 | Resolve **H1** (the 5 bps basis) | the hurdle's own composition is 23% unexplained |
| 3 | Record **F5** in the ambiguity register (duplicated 22.0 literals) | a source-of-truth divergence is a governance hygiene item, not a maths item |
| 4 | Resolve **H4** before any future cell hunt | otherwise a later winner inherits an unquantified selection adjustment |
| 5 | Resolve **H5** when the next unit is admitted | it is the structural protection against post-hoc threshold selection |

```text
Explicitly NOT recommended:
  changing 22 bps, 17 bps, n>=50, net>0 or any threshold
  rewriting the measurement or the claim plane
  continuing H04/H05/H06 (or any new research cell) before H2/H3 are decided
RECOMMENDATION ≠ APPROVAL. Nothing was implemented.
```

## 31. Boundary

```text
Code changes        : NONE
Semantic changes    : NONE
Governance changes  : NONE
Identity changes    : NONE
Threshold changes   : NONE
Research changes    : NONE      (H03 untouched; no new cell)
Certification chgs  : NONE
Frozen Zone         : ZERO-DIFF
Real Orders         : ZERO
Demo Orders         : ZERO
Mainnet Orders      : ZERO
Commit              : NOT DONE
Push                : NOT DONE
```

```text
Only artefacts created:
  docs/system-reconstruction/17-22bps-ci-audit/22BPS-CI-STATISTICAL-AUDIT.md  (this report)
  docs/system-reconstruction/17-22bps-ci-audit/audit-recomputation.json      (AUDIT ONLY - NOT CANONICAL)
```

## 32. Final Verdict

```text
AUDIT = COMPLETE

Case classification (per the audit's four cases):
  closest to CASE B  — 22 bps economic rationale = PLAUSIBLE,
                       CI = NEEDS REVIEW
  with a CASE D element — the chain carries two incompatible CI conventions and
                       an i.i.d. assumption on dependent data
  NOT Case A (not everything is proven), and NOT a claim that 22 bps is wrong.

Answer to the governing question ("is this decision system a sound basis for
SigForge production admission?"):
  the ARITHMETIC and the NET-EDGE DEFINITION are sound and exactly reproducible;
  the ECONOMIC HURDLE is traceable but 23% of it (the 5 bps) is unexplained;
  the UNCERTAINTY ESTIMATOR used by Certification is the weak link.
  Therefore: the system is auditable and internally re-computable, but its
  certification uncertainty semantics require a Human decision before it should
  be treated as settled.
```
