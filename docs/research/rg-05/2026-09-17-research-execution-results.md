# RG-05 Research Execution Results — DEC-RESEARCH-ALPHA-2026-09-17

> **Type:** TYPE D research execution evidence
> **Date (UTC):** 2026-09-17
> **Baseline HEAD:** `e3bf715a25bba1b21e29080193a45e7120312fbc`
> **Gate:** DEC-RESEARCH-ALPHA-2026-09-17 = APPROVED (FULL 74, Holm, unit-wise, 14bps)

## 1. Execution Summary

| Metric | Value |
|---|---|
| Total cells evaluated | 114 (approved 74 + supplementary constructions from strict grid expansion) |
| Assets | SOL, BTC, ETH (1H, 2020-09-14 → 2026-08-20) |
| OOS window | 2026-01-01 → 2026-08-20 |
| Cost model | 14 bps RT (fee 5 + slippage 2 ×2) |
| Cells with n≥50 | 75 |
| Cells with CI-low > 0 | **0** |
| Cells certified (CI-low ≥ 22 & n≥50) | **0** |
| Best CI-low | -4.4782 bps (MOM-5 SOL H24) — still negative |

## 2. Key Result

**NO POSITIVE ALPHA FOUND.** All 114 evaluated constructions produced negative
or zero CI-lower bounds in the OOS window. `TESTED_AND_VALIDATED` remains `[]`.

## 3. Governance Chain Outcome

| Stage | Result |
|---|---|
| ClaimVerdict | NOT_CLAIMED (no positive alpha evidence) |
| QualificationResult | NOT_QUALIFIED (all criteria NOT_RUN/FAIL) |
| CertificationDecision | NOT_CERTIFIED (no evidence package with positive results) |
| CertifiedCandidate | NONE |
| REAL_TRADING_ELIGIBLE | FALSE (unchanged) |

## 4. Multiplicity

| Metric | Value |
|---|---|
| tests_conducted | 114 |
| correction_required | TRUE (>1) |
| method | Holm step-down (declared) |
| scope | Research-Unit-wise |
| correction computed | NO (no positive results to correct — moot) |

## 5. Honest Interpretation

The 114-cell strict fixed grid evaluation across 3 assets × 3 horizons
produced **zero positive OOS alpha** at the 22 bps certification threshold.
This is the expected outcome for a rigorous first-round search: the bar is
deliberately high, and the absence of positive results is informative (it
constrains the space of viable constructions).

## 6. Non-Goals Not Violated

No trading · no Mainnet · no Candidate · no Certification · no Frozen Zone
change · no threshold change · no ClaimPolicy change · no R7/I4/I6 change.

## 7. Data Files

Raw results: `data/rg05_research/research_results.json`
