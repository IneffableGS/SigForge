# RG-06 Research Execution Results

> **Type:** TYPE D research execution evidence
> **Date (UTC):** 2026-09-17
> **Gate:** RG-06 APPROVE WITH CHANGES (42-cell revised contract)
> **Baseline HEAD:** e3bf715a25bba1b21e29080193a45e7120312fbc

## Execution Summary

| Metric | Value |
|---|---|
| Total cells | 42 |
| n≥50 | 40 |
| CI-low > 0 | **0** |
| CI-low ≥ 22 bps | **0** |
| Certified (uncorrected) | **0** |
| Holm significant | 4 (statistically significant mean > 0, but CI-low < 22) |

## Key Finding

**NO POSITIVE ALPHA at the 22 bps certification threshold.**
All 42 preregistered constructions produced CI-lower bounds ≤ 0 in OOS.
4 cells show statistically significant positive means (p < Holm threshold),
but none reach the 22 bps certification bar.

## Top 3 by CI-low
1. BTC-SOL-LEAD SOL H12: n=454, ci_low=-11.41 (holm=True)
2. VOLMOM BTC H6: n=927, ci_low=-15.56 (holm=False)
3. VOLMOM ETH H12: n=463, ci_low=-16.01 (holm=True)

## Governance Chain Outcome
ClaimVerdict = NOT_CLAIMED · QualificationResult = NOT_QUALIFIED ·
CertificationDecision = NOT_CERTIFIED · CertifiedCandidate = NONE ·
REAL_TRADING_ELIGIBLE = FALSE
