# Basis / Carry Alpha Research — Pre-Registration

- Date (UTC): 2026-09-09
- HEAD: `c18d5fa`
- Phase: 12 — OFFLINE RESEARCH ONLY
- Status: PRE-REGISTERED BEFORE RESULT COMPUTATION

## 1. Dataset (basis-v1, immutable)

```text
File: data/basis_research/normalized_basis_1h_common.csv
Fingerprint: 070aa1d3000e20bae244538a93bf0fa34243e355c100e65e45621f039cb5b7c2
Symbols: BTCUSDT / ETHUSDT / SOLUSDT
Rows/symbol: 51,872 (common spot+perp)
Window: 2020-09-14T07:00Z .. 2026-08-16T10:00Z (open_time)
```

Research script must recompute fingerprint and fail-closed on mismatch.

## 2. Time Semantics (no leakage)

```text
Row time = candle open_time_ms (UTC interval start)
Signal uses prices available at candle close_time = open_time_ms + 1H
Future measurement starts at that same close_time (close-to-close approximation)
No execution at open of the signal candle
No forward fill / imputation
```

## 3. Split

```text
TRAIN:      2020-09-14 .. 2024-12-31
VALIDATION: 2025-01-01 .. 2025-12-31
OOS:        2026-01-01 .. 2026-08-16
Non-overlap sampling step = horizon H for return/basis-change cells.
```

## 4. Hypotheses & Fixed Tests

### H1 — Basis Mean Reversion

```text
Feature: z_basis = (basis_pct - rolling_mean(w)) / rolling_std(w)
Windows w ∈ {24, 72, 168} hours (fixed)
Extreme: z_basis >= +1.0 (positive extreme) or <= -1.0 (negative extreme)
Outcome: future basis change = basis_pct[t+H] - basis_pct[t]
Horizons H ∈ {1, 4, 12}
Cells: symbol × window × horizon × tail
Report per period: n, mean, median future basis change
```

Mechanistic sign test:

- Positive extreme should be followed by negative mean future basis change
- Negative extreme should be followed by positive mean future basis change
- Direction must hold in VALIDATION and OOS

### H2 — Basis → Future Return Prediction

```text
Feature: z_basis (same fixed windows)
Outcome: future spot return and future perp return over H ∈ {1,4,12}
Non-overlap samples (step H)
Statistic: OLS slope of outcome on z_basis per period
```

No strategy PnL is computed at this stage.

### H3 — Funding / Basis + Funding Carry

```text
Funding source:
  BTC/ETH: data/experiment1b_research/raw/{SYM}-funding.csv
  SOL:     data/production_alpha/sol_usdt/raw/funding.csv
Funding alignment: most recent funding_time_ms < candle close_time_ms
  (strictly before close; no future funding)

Models (OLS, per symbol × horizon × period):
  M-funding:  future perp return ~ funding_rate
  M-basis:    future perp return ~ basis_pct
  M-both:     future perp return ~ basis_pct + funding_rate
Question: does basis add predictive information beyond funding?
```

No tradable PnL is constructed unless mechanism evidence is robust (see §8).

## 5. Cost Model

```text
This phase computes predictive/mechanistic evidence only.
If tradability is examined later:
  - spot leg + perp leg (two legs)
  - fee 5bps/side per leg, slippage 2bps/side per leg
  - funding cash flow modeled separately
  - no perfect simultaneous fill assumption without explicit label
```

## 6. Acceptance

Primary acceptance requires ALL:

```text
A. TRAIN direction evidence exists
B. VALIDATION effect in hypothesized direction
C. OOS effect in hypothesized direction
D. effect in same direction in >=2 symbols
E. survives neighborhood/window robustness (>=2 of 3 windows)
F. economically meaningful after realistic two-leg costs (only if tested)
G. no leakage
H. not dependent on one isolated window/symbol
```

Otherwise → `NO ROBUST EDGE` or `WEAK / INCONCLUSIVE`.

## 7. Outputs

```text
data/basis_research/research_results/basis_carry_h1.json
data/basis_research/research_results/basis_carry_h2.json
data/basis_research/research_results/basis_carry_h3.json
docs/research/2026-09-09-basis-carry-alpha-research.md
```

## 8. Scope Guards

No ML, no multi-timeframe overlay, no extra families, no OI/flow/sentiment,
no threshold/window mining after seeing results, no production changes.
