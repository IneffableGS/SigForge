# PHASE 10C — Wave 2B: Venue-Aware Cost Sensitivity for Ranging MR (audit + design)

Date: 2026-08-21
Baseline HEAD: ce75277 (PHASE 10C Wave 2A closed NO_PROFITABLE_STRATEGY_FOUND)

## 1. Data audit — venue spread availability

Checked every SQLite database under `data/**` for historical bid/ask, spread,
orderbook, or trade-print data:

| artifact | table | rows | verdict |
|---|---|---:|---|
| data/orderbook_timeseries.db | orderbook_snapshots | 0 | EMPTY |
| data/orderbook_timeseries.db | orderbook_diffs | 0 | EMPTY |
| data/trades_timeseries.db | trade_ticks | 0 | EMPTY |
| data/small_live/orderbook_timeseries.db | orderbook_snapshots | 0 | EMPTY |
| data/soak_demo/orderbook_timeseries.db | orderbook_snapshots | 0 | EMPTY |

The schema for spread (best_bid / best_ask / spread_bps) exists but no real
history was ever recorded. The 4h panel and SOL 1h datasets contain only OHLCV
(plus funding); OHLCV high-low range is NOT a spread and cannot be substituted.

```
VENUE_SPREAD_DATA = UNKNOWN
DATA_INSUFFICIENT = TRUE (venue spread)
```

Per PHASE 10C rules: UNKNOWN is not zero, no proxy data is manufactured, and no
certification may rely on assumed spread. This wave therefore performs a
**hypothetical, non-certifiable** cost-sensitivity study, and the certification
gate additionally fails closed on `SPREAD_UNKNOWN_FAIL_CLOSED`.

## 2. Pre-registered design (fixed before OOS)

### 2.1 Hypothesis

Exactly the Wave 2A ranging-conditioned mean reversion cells, with parameters
unchanged:

- Signal: RSI(14) < 30 long / > 70 short.
- Regime condition: causal regime == `ranging` (thresholds 0.035 vol / 0.02
  trend, unchanged from Wave 2A).
- Direction scopes: `both`, `long`, `short`.
- Entry: next-bar open; Exit: fixed-horizon close.
- Horizons: h6 / h12 / h24 (bars of timeframe).
- Timeframes: SOL/USDT 1h (long history) + 19-symbol 4h panel.

### 2.2 Cost scenarios (explicitly hypothetical)

Per-leg cost = fee 5 bps + **spread S** + slippage 2 bps + impact 0 bps;
round trip doubles fee/spread/slippage; precision 0.1 bps; funding is real
per-symbol funding at entry (long pays, short receives).

Spread S per leg: 0.5 / 1.0 / 2.0 / 4.0 / 8.0 bps.

### 2.3 Dependence-aware CI

- Time-block bootstrap: unique decision timestamps are resampled in contiguous
  blocks (block size = 24h worth of bars: 24 for 1h, 6 for 4h); all trades at a
  sampled timestamp move together. This preserves cross-sectional and serial
  dependence.
- Certification additionally requires `venue_cost_verified=True`, which is
  impossible this wave (spread is assumed, not venue truth).

### 2.4 Reporting

All cells (dataset x horizon x direction x spread scenario) are reported,
including failures. No cell can certify this wave by construction.

### 2.5 Code changes (research layer only)

- `wave2a.run_cell_collect`: accept an explicit `base_cost_bps` (backward
  compatible).
- New `wave2b.py`: time-block bootstrap + scenario runner.
- `__main__.py`: `--wave2b` entrypoint -> `data/phase10c/wave2b_results.json`.

Frozen Zone untouched.

