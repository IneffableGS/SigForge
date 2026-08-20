# PHASE 10B — Alpha Discovery & Research Reconstruction: Results

Date: 2026-08-20
Baseline HEAD: 0da71d0 (PHASE 10 closed NO_PROFITABLE_STRATEGY_FOUND)
This work HEAD range: d962e19..HEAD

## 1. Verdict

```
NO_PROFITABLE_STRATEGY_FOUND
CERTIFIED_CANDIDATE = NONE
REAL_TRADING = NO
PAPER/SHADOW = BLOCKED
```

No pre-registered hypothesis satisfies the existing certification contract
(net CI lower >= 22 bps + >= 50 samples) on the deterministic SOL/USDT 1h
dataset (2020-09-14..2026-08-16). This is reported honestly; the gate was not
relaxed and no sample/evidence was manufactured.

## 2. Dataset & protocol

- Symbol: SOL/USDT, Binance USDT-M perpetual, 1h bars.
- Rows: 51,892 klines (2020-09-14 .. 2026-08-16) + 6,564 funding records.
- Source: `data/production_alpha/sol_usdt/raw/klines_1h.csv` (deterministic).
- Features: strictly causal (rolling/shift backward-looking only).
- Entry: next-bar open after signal bar (no same-bar lookahead).
- Exit: fixed-horizon close.
- Sampling: non-overlapping, one decision every `horizon` bars.
- Split: first 60% calibration/IS, last 40% OOS, with `purge = horizon` and
  `embargo = max(horizon, 1% of bars)` applied at the boundary.
- CI: percentile bootstrap (2.5/97.5), 2,000 resamples.
- Reproduce: `python -m sigforge.layer7_evolution.research`
  (writes `data/phase10b_research/results.json`).

## 3. Canonical cost model (round-trip, per trade)

```
one-leg taker fee 5 bps x2  = 10 bps
one-leg spread    2 bps x2  =  4 bps
one-leg slippage  2 bps x2  =  4 bps
one-leg impact    0 bps      =  0 bps (explicit small-notional assumption)
funding (long side, per holding)   (h6 0.75 / h12 1.5 / h24 3.0 bps)
precision rounding               0.1 bps
-----------------------------------------------
round-trip total: h6 18.85 / h12 19.60 / h24 21.10 bps
```

UNKNOWN is never coerced to zero. Funding is charged on the long side for both
sides (conservative: short-side funding benefit is not credited). Impact=0 is an
explicit assumption valid only at small notional, not an UNKNOWN fallback.

## 4. OOS results (net, bps per trade)

| H | Hypothesis | n | gross | net | CI low | CI high | PF | certified |
|---|---|---|---|---|---|---|---|---|
| 6 | MOM-1 momentum | 2938 | -0.45 | -19.30 | -27.48 | -11.54 | 0.78 | no |
| 6 | MR-1 mean reversion | 846 | +1.38 | -17.47 | -30.98 | -4.12 | 0.79 | no |
| 6 | VOLB-1 breakout | 298 | -17.79 | -36.64 | -58.86 | -14.36 | 0.60 | no |
| 6 | RGMOM-1 regime momentum | 1841 | -0.56 | -19.41 | -29.54 | -8.98 | 0.79 | no |
| 6 | FUND-1 funding contrarian | 19 | +6.74 | -12.11 | -130.21 | +139.61 | 0.90 | no |
| 12 | MOM-1 momentum | 1478 | -0.32 | -19.92 | -34.83 | -3.85 | 0.83 | no |
| 12 | MR-1 mean reversion | 431 | +3.71 | -15.89 | -45.70 | +14.98 | 0.87 | no |
| 12 | VOLB-1 breakout | 168 | -9.90 | -29.50 | -74.16 | +13.55 | 0.76 | no |
| 12 | RGMOM-1 regime momentum | 928 | -8.57 | -28.17 | -49.00 | -6.94 | 0.79 | no |
| 12 | FUND-1 funding contrarian | 11 | +92.54 | +72.94 | -74.73 | +263.58 | 2.38 | no* |
| 24 | MOM-1 momentum | 731 | -6.89 | -27.99 | -57.82 | +3.35 | 0.83 | no |
| 24 | MR-1 mean reversion | 207 | +29.97 | +8.87 | -54.28 | +72.44 | 1.06 | no |
| 24 | VOLB-1 breakout | 60 | -57.17 | -78.27 | -183.44 | +30.79 | 0.64 | no |
| 24 | RGMOM-1 regime momentum | 461 | -25.07 | -46.17 | -86.07 | -4.25 | 0.75 | no |
| 24 | FUND-1 funding contrarian | 7 | -106.42 | -127.52 | -419.22 | +216.51 | 0.51 | no |

\* FUND-1 h12 has positive point net edge but 11 samples (< 50) and CI lower
well below 22 bps — rejected on sample + CI, not considered.

## 5. Stability / degradation / cost-stress

- Momentum (MOM-1) and regime-momentum (RGMOM-1) are consistently negative in
  IS, OOS, degraded OOS, and cost-stressed OOS across all horizons.
- Mean-reversion (MR-1) shows a positive gross edge in the longer horizon
  (h24 +29.97 gross) but net point estimate is positive only at h24 (+8.87) and
  the CI spans a large negative lower bound — not statistically positive.
- Funding (FUND-1) is sample-poor and unstable: h12 OOS +72.94 net on 11 samples
  vs IS -51.97 on 301 samples. This is not a stable edge.
- Cost-stressing (cost x1.5) moves every hypothesis further negative except the
  already-unstable FUND-1 h12 point estimate.

## 6. Long / short and regime splits

- No hypothesis shows a stable positive edge in both long and short legs.
- MR-1 is positive in the `ranging` regime on some horizons (h12 ranging
  +27.96 bps) but negative in `trending`/`high_volatility`; this is a candidate
  future hypothesis, not a certified edge.
- Momentum signals are negative in both `trending` and `ranging`.

## 7. Overfitting / data-snooping assessment

- Parameters were fixed a-priori (RSI 14/30/70, Donchian 20, 24-bar momentum,
  funding 0.05%). No grid search or threshold tuning to pass the gate.
- 15 (hypothesis x horizon) tests were run; none passed, so multiplicity does
  not change the conclusion. If a future signal passes, a Bonferroni /
  multiplicity accounting will be required.
- Single-symbol limitation: SOL/USDT is a survivor over the window. A single-
  symbol result cannot be generalized cross-sectionally; a certified candidate
  would need multi-symbol / multi-regime OOS evidence.
- Direction scope is "both" (long+short combined). A production candidate must
  be direction-specific with per-direction CI; combined evidence is diagnostic
  only.

## 8. Adversarial review findings

| Attack | Result |
|---|---|
| lookahead in features | none (rolling/shift backward-only) |
| same-bar lookahead in execution | none (entry = next-bar open) |
| hidden execution assumption | disclosed (open entry / close exit, fixed horizon) |
| cost underestimation | none found; conservative funding/impact treatment |
| UNKNOWN -> ZERO | none (funding NaN -> no trade; cost incomplete -> fail-closed) |
| candidate bypass certification | none (22 bps value from `production_contract`) |
| StrategyEngine bypass candidate | none (requires `certified` + evidence) |
| legacy PM/LLM direction | none (adapter `LEGACY_UNVALIDATED`, engine rejects) |
| LONG/SHORT selection bias | reported both legs, not cherry-picked |
| regime selection overfit | reported full regime breakdown |
| CI assumption | P2: iid bootstrap; non-overlapping samples reduce, not eliminate, autocorrelation |
| impact=0 | P2: valid only at small notional; must be >0 for larger size |

No P0 was introduced by this phase.

## 9. Research -> StrategyEngine interface (PHASE 10B-7)

Verified unchanged and passing:

- `StrategyEngine` consumes only `MarketContext` + `ResearchAlphaContext` +
  `EconomicOpportunityContext` + `RiskContext`; no PM/LLM/heuristic direction
  authority is imported or reachable.
- `LegacyPortfolioDecisionAdapter` produces `LEGACY_UNVALIDATED` and the engine
  rejects it with `CERTIFICATION_REQUIRED`.
- Uncertified forecast / missing evidence / missing cost / negative net edge /
  CI below threshold all fail-closed (covered by `tests/test_strategy_engine.py`).

## 10. Final status

```
PROFITABILITY = NOT_PROVEN
REAL_TRADING = NO
NET_CI_LOWER >= 22bps = FALSE for every tested hypothesis/horizon
```

**Current research space does not contain a strategy that satisfies the 22 bps
net-CI certification contract.** Do not enter PHASE 11 (Paper/Shadow).

Next research directions (not yet implemented): regime-conditioned mean
reversion (long/short split, multi-symbol), funding carry with a higher sample
regime (e.g., cross-sectional funding rank across symbols), and orderbook/micro-
structure only if real historical orderbook data is sufficient.

