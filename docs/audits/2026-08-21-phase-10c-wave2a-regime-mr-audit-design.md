# PHASE 10C — Wave 2A: Regime-Conditioned Mean Reversion (audit + design)

Date: 2026-08-21
Baseline HEAD: efc55c6

## 1. Read-only audit

### 1.1 MR-1 current implementation

`mean_reversion_signal` (hypotheses.py): RSI(14) over a causal window
`bars[:index+1]`; RSI < 30 -> long, RSI > 70 -> short, else flat. Exit is a
fixed horizon (close-to-close with next-bar-open entry). Parameters are
canonical and were pre-registered in PHASE 10B. No direction filter, no regime
filter, no funding input.

### 1.2 Regime engine

`causal_regime(bars, index)` (evaluator.py) returns a causal label from bars
0..index only: `high_volatility` if 20-bar vol > 0.035, else `trending` if
`|20-bar return| > 0.02`, else `ranging`. It is state-only, backward-looking and
usable as both a conditioning input and a diagnostic split. The legacy
`RegimeEngineV2/V3` exists but is snapshot-based; the research evaluator uses
the causal scalar, which is sufficient for Wave 2A.

### 1.3 LONG/SHORT independent evaluation

`EvaluationResult` already reports `long_net_bps` / `short_net_bps` /
`long_count` / `short_count`, but certification is on the combined result. Wave
2A needs per-direction scoped hypotheses; this is a composition concern (mask
the opposite direction), not a missing primitive.

### 1.4 Multi-symbol data

- `data/ohlcv_history_phase13.db` contains 19 symbols x 791 4h bars
  (2026-04-10 .. 2026-08-20), real Binance data: ADA APT ARB ATOM AVAX BCH BNB
  BTC DOGE DOT ETH LINK LTC NEAR OP SOL SUI UNI XRP (all /USDT).
- SOL/USDT 1h long history (51,892 bars, 2020-09-14 .. 2026-08-16) with 6,564
  funding records remains the primary single-symbol dataset.
- Funding for the 19-symbol 4h panel is NOT in the repository
  (`feature_store/derivatives.db` only has BTC/ETH/SOL, 100 recent points).
  Binance FAPI public `fapi/v1/fundingRate` is reachable (verified HTTP 200) and
  the repo already contains the paginated fetch primitive
  (`acquisition.fetch_binance_funding`). Wave 2A will fetch this real funding
  history for the panel symbols into a provenance-tracked cache; if fetch fails,
  the affected symbol fails closed (no trade evaluated).

### 1.5 Cost model

`TradingCost` / `expected_round_trip_cost` already accept fee, spread,
slippage, impact, funding, precision; `total_bps=None` when any component is
unknown. No code change needed for cost plumbing; the Wave 2A runner must supply
complete funding per symbol/timeframe or fail closed.

### 1.6 Evaluator integrity re-check

- Causal features: yes (rolling/shift backward only).
- No same-bar execution: entry at `open[t+1]`, decision uses bars <= t.
- No fixed-direction bias: trades are selected by the signal.
- No selection bias in the harness: all registered hypotheses are run and
  reported; no cherry-picking.
- `StrategyCandidate`/certification consumption: `_certification_verdict` in
  validation.py mirrors `certify_candidate` with the 22 bps value sourced from
  `production_contract.PRODUCTION_MIN_EDGE_BPS`; new evidence flows through the
  same function.

## 2. Design (pre-registered, no post-OOS tuning)

### 2.1 Hypothesis matrix (per timeframe x horizon)

Base signal is unchanged: RSI(14) < 30 long / > 70 short.

| id | regime condition | direction scope |
|---|---|---|
| W2A-MR-RANG | causal regime == ranging | both |
| W2A-MR-RANG-L | causal regime == ranging | long only |
| W2A-MR-RANG-S | causal regime == ranging | short only |
| W2A-MR-TREND | causal regime == trending | both |
| W2A-MR-TREND-L | causal regime == trending | long only |
| W2A-MR-TREND-S | causal regime == trending | short only |
| W2A-MR-HVOL | causal regime == high_volatility | both |
| W2A-MR-HVOL-L | causal regime == high_volatility | long only |
| W2A-MR-HVOL-S | causal regime == high_volatility | short only |

Horizons: h6 / h12 / h24 (in bars of the timeframe). Timeframes: SOL 1h (long
history) and the 19-symbol 4h panel (multi-symbol, recent).

Total registered tests: 9 hypotheses x 3 horizons = 27 per symbol set; all 27
are run and reported per symbol set (multiplicity is accounted for in the
report).

### 2.2 Trade logic (each hypothesis)

```
feature: RSI(14) + causal regime at bar t
signal: RSI extreme AND regime == target AND direction in scope
direction: +1 (long) / -1 (short)
entry timestamp: t+1 bar start
entry price: open[t+1]
exit: close[t+1+horizon]
gross return: sign * (exit/entry - 1)
cost: canonical round-trip (fee + spread + slippage + funding + precision)
net return: gross - cost
```

### 2.3 OOS protocol

- Causal features only.
- Purge = horizon, embargo = max(horizon, 1% of bars) at the IS/OOS boundary.
- Non-overlapping sampling: one decision every `horizon` bars.
- Fixed parameters recorded in each hypothesis provenance.
- Bootstrap CI: iid for single-symbol runs; **time-clustered bootstrap** for the
  pooled multi-symbol panel (resamples unique decision timestamps, keeping all
  contemporaneous symbols together) to account for cross-sectional correlation.

### 2.4 Success gate (unchanged)

Certification requires: net CI lower >= 22 bps + >= 50 independent samples +
positive net alpha + explicit long/short evidence + multi-symbol evidence +
regime stability + complete cost + no leakage + multiplicity accounted for.
Otherwise NO_PROFITABLE_STRATEGY_FOUND.

### 2.5 New code (research layer only; no execution spine changes)

- `layer7_evolution/research/wave2a.py`: pre-registered hypothesis builder,
  panel loader, funding cache, pooled evaluator, time-clustered bootstrap.
- `layer7_evolution/research/validation.py`: add `mask` + direction-scope
  support to the existing runner (backward compatible).
- `layer7_evolution/research/__main__.py` or a dedicated `wave2a` CLI: full
  matrix run -> `data/phase10c/results.json`.

Frozen Zone (`layer5_execution/**`, `application/hitl_gate.py`) is not touched
unless a genuine correctness bug is found, in which case it gets a separate
commit.

