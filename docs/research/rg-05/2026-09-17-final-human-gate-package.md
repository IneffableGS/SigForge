# RG-05 FINAL HUMAN GATE PACKAGE
# DEC-RESEARCH-ALPHA-2026-09-17 — Minimal Formal Research Round

> **Type:** TYPE D/E Human Gate — Research Execution Authorization Request
> **Date (UTC):** 2026-09-17
> **Preregistration:** `docs/research/rg-05/preregistration_v1.json`
> **Preregistration fingerprint:** `f88e5be40f706b56e2acaa6890150c971e67f4772fce6769834f56a1fe81deee`
> **Baseline HEAD:** `e3bf715a25bba1b21e29080193a45e7120312fbc`
> **Status:** READY FOR HUMAN SIGNING

## 1. Research Hypothesis

Two independent hypotheses about 1H crypto price behavior that have NOT been
tested by the 156 previously closed cells:

**Hypothesis A — Range Position Mean-Reversion**
When the 1H close price sits near the bottom of the recent N-bar high/low range,
the next H bars tend to exhibit positive returns (mean-reversion from range extremes).
Conversely, when the close sits near the top of the range, the next H bars tend to
exhibit negative returns.

**Hypothesis B — Sequential Direction Continuation**
When the last N consecutive 1H bars all have positive returns, the next H bars tend
to exhibit continued positive returns (momentum continuation). Conversely, when the
last N consecutive 1H bars all have negative returns, the next H bars tend to exhibit
continued negative returns.

These are economically distinct hypotheses: A uses WHERE the price sits within the
high/low range; B uses HOW MANY consecutive bars have moved in the same direction.
Neither is derivable from the other.

## 2. Why Existing 156 Cells Are Closed

All 156 previously evaluated cells used one of these information sources:
- close-to-close momentum (sign of pct_change over N bars)
- RSI(14) band classification (30/70)
- MA-deviation trend (close vs SMA20)
- Donchian channel breakout (close > prior_high)
- Volume-confirmed momentum (volume_ratio > 1)
- Volume trend direction (volume pct_change sign)
- Volatility-filtered momentum (HIGH/LOW regime)
- Regime-gated momentum (trending/high_vol)
- Cross-asset lead-lag (BTC return → SOL/ETH)
- Cross-asset relative strength (SOL−BTC)
- Unconditional funding carry
- Funding rate reversal
- Cross-sectional vol reversal
- Cross-sectional liquidation
- Order-flow imbalance

**None** of these used:
- The RELATIVE POSITION of close within the high/low range (Primitive A)
- The COUNT of consecutive same-direction bars (Primitive B)

These are different information dimensions from any of the 156 closed cells.

## 3. Why Range Position Is Genuinely New

The 114-cell OHLCV search used `close.pct_change(N)` for momentum and
`(close - SMA20) / SMA20` for trend. Both derive from close-to-close comparisons.

Range position uses:
`(close - min(low, N bars)) / (max(high, N bars) - min(low, N bars))`

This is a DIFFERENT formula with DIFFERENT inputs (high/low, not just close)
capturing a DIFFERENT information dimension (WHERE in the range the price is,
not how much the price moved).

Mathematically: you CANNOT derive range_position from close-only momentum
because range_position requires high and low data that momentum doesn't use.
This is verified by the fact that different price paths with the same momentum
can have very different range positions.

## 4. Why Sequential Pattern Is Genuinely New

The 114-cell search used `sign(close.pct_change(N))` — the NET direction over
N bars. Sequential direction uses the COUNT of consecutive bars with the same
sign of 1H return.

These diverge when intermediate returns have mixed signs:
- Path: +1%, -0.5%, +1%, -0.5%, +1% → cumulative momentum = +1, sequential = 0
- Path: +0.3%, +0.3%, +0.3%, +0.3%, +0.3% → cumulative momentum = +1, sequential = +1

Same cumulative momentum, different sequential patterns → different information.

## 5. Final Cell Count

```text
Primitive A (Range Position): 2 lookbacks × 3 assets × 3 horizons = 18 cells
Primitive B (Sequential Direction): 2 thresholds × 3 assets × 3 horizons = 18 cells
TOTAL = 36 cells
```

## 6. Exact Preregistration

Full artifact: `docs/research/rg-05/preregistration_v1.json`
Fingerprint: `f88e5be40f706b56e2acaa6890150c971e67f4772fce6769834f56a1fe81deee`

Each cell explicitly defines:
- construction (formula)
- lookback/threshold parameters
- asset
- label horizon
- signal availability time (bar close)
- zero-range behavior
- insufficient-lookback behavior
- cost model

No parameters are left to implementation discretion.

## 7. Research Unit

```text
Unit = single Research Unit (SOL + BTC + ETH)
Type = strict fixed grid (36 pre-registered cells)
Data = 1H OHLCV from Binance USDT-M Futures
Period = 2020-09-14 → 2026-08-16 (common window)
Assets = independent attempt dimensions (each asset × construction × horizon = cell)
```

## 8. Dataset

```text
SOL: data/production_alpha/sol_usdt/raw/klines_1h.csv (51892 bars)
BTC: data/experiment1b_research/raw/BTCUSDT-1h.csv (52000 bars)
ETH: data/experiment1b_research/raw/ETHUSDT-1h.csv (52000 bars)
Fingerprint: computed from dataset_fingerprint() at LOCK time
```

## 9. Cost Model

```text
cost = 14 bps round-trip (fee 5 bps/side + slippage 2 bps/side)
+ realized funding (for positions crossing funding timestamps)
= matching Exp1/1B research cost precedent (E2/E3)
```

## 10. OOS

```text
OOS window = 2026-01-01 → 2026-08-16 (matching Exp1/1B calendar split)
OOS identity = calendar-based (matching Exp1/1B precedent; CycleLedger ADVANCED
boundaries are the governance-preferred mechanism but require a cycle ledger
that this research unit does not yet have — calendar-based is the fallback
per research-audit-protocol)
Non-overlap sampling: every H-th bar (H = label horizon)
```

## 11. Multiplicity / Holm

```text
method = Holm step-down (implemented in multiplicity_governance.py)
scope = Research-Unit-wise (all 36 cells = one correction family)
alpha = 0.05
tests_conducted = 36
correction_required = TRUE (>1)
```

## 12. Qualification Contract

```text
Certification threshold (inherited, unchanged):
  ci_low_bps >= 22.0
  n >= 50
  net > 0

Qualification authority:
  application.research_certification.evaluate_certification

Fail-closed:
  missing/incomplete evidence → NOT_CERTIFIED
  Holm correction → NOT_CERTIFIED if not all cells pass
```

## 13. LOCK Requirement

```text
Research Unit LOCK MUST be created AFTER preregistration freeze and BEFORE
research execution. This is because the Qualification contract requires a
LOCKED Research Unit (identity_sha256 / lock_sha256) for QualificationResult.

LOCK is included in this Human Gate authorization scope (preregistration
freeze + LOCK = pre-research governance steps).
```

## 14. Expected Evidence Artifacts

```text
1. attempt ledger (one entry per cell, all 36 cells)
2. alpha_validation records (measured, per cell)
3. QualificationResult (per cell or per family)
4. EvidencePackage (if any cell passes)
5. CertificationDecision (CERTIFIED / NOT_CERTIFIED)
6. CertifiedCandidate (if CERTIFIED)
```

## 15. R7 Parallel Track

R7 readiness (33 flags) is a SEPARATE workstream that can proceed in parallel.
It does NOT block preregistration or research execution. It DOES block
Mainnet access (I4 → I6).

## 16. Critical Path

```text
THIS GATE (signed)
  ↓
preregistration freeze (done — this document)
  ↓
LOCK creation
  ↓
research execution (36 cells)
  ↓
results evaluation
  ↓
if positive: Qualification → Certification → Candidate → Strategy → Mainnet
if negative: report and STOP (honest negative result)
```

## 17. Human Authorization Required

```text
[ ] APPROVE RG-05 FINAL MINIMAL ALPHA ROUND (36 cells)
[ ] AUTHORIZE preregistration freeze (done — this document)
[ ] AUTHORIZE Research Unit LOCK
[ ] AUTHORIZE Research Execution

SIGNATURE: _________________
DATE: 2026-09-17
```
