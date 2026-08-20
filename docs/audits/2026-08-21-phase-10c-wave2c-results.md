# PHASE 10C — Wave 2C: Cross-Sectional Funding-Rank Carry — Results & Adversarial Review

Date: 2026-08-21
Baseline HEAD: 5fd9d54
This phase commits: 8b711d8 (audit+design), ff94e78 (harness)

## WAVE 2C VERDICT

```
signal              : cross-sectional funding rank (19 symbols, K=3 extremes)
portfolio           : dollar-neutral long(neg funding) / short(pos funding), equal weight
horizons            : h6 / h12 / h24 (24h / 48h / 96h)
cells               : 3 horizons x (long, short, long-short) = 9, all pre-registered
certified           : 0
best OOS            : h6 portfolio net -25.4 bps (n=50, CI [-43.1, -1.9]) -> negative
verdict             : NO_PROFITABLE_STRATEGY_FOUND; funding-rank carry direction CLOSED
```

```
PROFITABILITY = NOT_PROVEN
CERTIFIED_CANDIDATE = NONE
REAL_TRADING = NO
PAPER/SHADOW = BLOCKED
```

## 1. Data

Funding: Binance FAPI public `fundingRate`, 19 symbols x 426 records (8h),
2026-04-01 .. 2026-08-20, provenance manifest present, backward-aligned to bar
start with 0.0% missing. Panel: 19 symbols x ~793 4h bars (live-updated; counts
are snapshot-dependent). Survivor universe (currently listed large caps) - P1
disclosed.

## 2. Protocol (frozen)

K=3 most-negative funding -> LONG; K=3 most-positive -> SHORT; entry
`open[t+1]`; exit `close[t+1+horizon]`; rebalance every `horizon` bars
(non-overlapping); equal weight 1/K; base cost 18.1 bps round trip
(fee 5 + spread 2 HYPOTHETICAL + slippage 2 HYPOTHETICAL + impact 0 + precision
0.1, per leg); funding DATA_VERIFIED at entry (long pays, short receives);
CI = time-block bootstrap over rebalance timestamps (block=6, adaptive shrink);
UNKNOWN funding skips the whole rebalance (fail-closed).

## 3. OOS results

### h6 (n=50 rebalances >= 50 samples)

| leg | gross bps | net bps | CI low | CI high | win |
|---|---:|---:|---:|---:|---:|
| long (neg funding) | -8.17 | -8.17 | -63.32 | +44.94 | 44% |
| short (pos funding) | -42.72 | -42.72 | -112.59 | +29.91 | 52% |
| long-short portfolio | -25.44 | -25.44 | -43.10 | -1.88 | 44% |

Funding contribution: +3.03 bps/rebalance. Turnover: 0.98 trades/bar.

### h12 (n=24)

| leg | net bps | CI low | CI high |
|---|---:|---:|---:|
| long | -65.56 | -125.67 | +6.17 |
| short | -41.23 | -120.20 | +13.41 |
| portfolio | -53.39 | -75.50 | -35.67 |

Funding contribution +6.03 bps. Sample gate fails (24 < 50).

### h24 (n=11)

| leg | net bps | CI low | CI high |
|---|---:|---:|---:|
| long | -4.00 | -212.49 | +184.08 |
| short | -63.58 | -274.48 | +49.55 |
| portfolio | -33.79 | -164.11 | +75.11 |

Funding contribution +11.33 bps. Sample gate fails (11 < 50).

## 4. Interpretation

The realized funding carry is real but tiny (+3 to +11 bps per holding period)
and does not offset either the 18.1 bps round-trip cost or the adverse price
moves of the extreme-funding buckets in OOS. The short leg was positive in IS
but negative in OOS (regime instability). There is no evidence of a
crowding-unwind price edge in this window. This direction is formally closed.

## 5. Adversarial review

| Attack | Finding |
|---|---|
| funding(t) lookahead | none - only rates settled <= bar t start (backward merge-asof) |
| rank leakage | none - ranking uses only funding known at t |
| next-bar execution | entry at open[t+1] |
| label leakage | none - no labels in signal |
| cross-sectional dependence | time-block bootstrap keeps all symbols at a timestamp together |
| temporal autocorrelation | non-overlapping rebalances + block bootstrap |
| sample independence | h6 passes the >= 50 rebalance gate; h12/h24 fail it (documented, not a strategy verdict) |
| multiple testing | 9 pre-registered cells, all reported, none positive |
| survivorship | P1 - currently-listed universe; delisted symbols absent |
| cost | funding DATA_VERIFIED; spread/slippage HYPOTHETICAL -> `venue_cost_verified=False`, no certification by construction |
| UNKNOWN -> 0 | none - unknown funding skips the rebalance |
| funding sign | long pays / short receives, verified in tests |
| turnover | reported (0.24-0.98 trades/bar) |

No P0 introduced.

## 6. Governance / Frozen Zone

Frozen Zone diff = ZERO (`layer5_execution/**`, `application/hitl_gate.py`
untouched). No Mainnet, no Paper/Shadow, no force_open / first-live-probe, no
22 bps / Certification / StrategyEngine / Risk / Safety / HITL changes.

## 7. Reproduction

`python -m sigforge.layer7_evolution.research --wave2c` ->
`data/phase10c/wave2c_results.json` (3 horizons, 0 certified, warnings []).
Targeted tests: 3 new wave2c tests + full research regression (75 passed).

