# PHASE 10C — Wave 2B: Venue-Aware Cost Sensitivity — Results & Adversarial Review

Date: 2026-08-21
Baseline HEAD: ce75277
This phase commits: 2e5172c (audit+design), 796f437 (harness), 3c7cdd5 (block-bootstrap fix)

## WAVE 2B VERDICT

```
venue spread data   : UNKNOWN -> DATA_INSUFFICIENT (orderbook/trade tables empty)
cost basis          : HYPOTHETICAL sensitivity (0.5/1/2/4/8 bps per leg), non-certifiable
CI                  : time-block bootstrap (adaptive block)
cells tested        : 90 (SOL 1h + 19-symbol 4h panel) x (both/long/short) x h6/h12/h24 x 5 spreads
certified           : 0 (all fail SPREAD_UNKNOWN_FAIL_CLOSED + sample/CI)
best CI lower       : +10.37 bps (SOL h24 RANG both, spread 0.5, n=47) -> below 22, n<50, not venue-verified
```

```
PROFITABILITY = NOT_PROVEN
CERTIFIED_CANDIDATE = NONE
REAL_TRADING = NO
PAPER/SHADOW = BLOCKED
```

## 1. Data audit result

`orderbook_snapshots`, `orderbook_diffs`, `trade_ticks` exist in schema but hold
0 rows across the workspace. No real historical per-symbol spread is available.
Per PHASE 10C rules, spread is declared UNKNOWN and no proxy data (e.g.,
high-low range) is manufactured. Certification therefore fails closed on
`SPREAD_UNKNOWN_FAIL_CLOSED` for every cell this wave, independent of the
hypothetical numbers.

## 2. Protocol (unchanged from Wave 2A)

- Signal: RSI(14) < 30 long / > 70 short, causal regime == `ranging`,
  directions both/long/short; entry next-bar open; exit fixed-horizon close;
  h6/h12/h24.
- Cost per leg = 5 fee + S spread + 2 slippage + 0 impact; round trip doubles
  fee/spread/slippage + 0.1 precision; funding is real per-symbol funding at
  entry (long pays, short receives), UNKNOWN funding fails closed.
- CI: block bootstrap over decision timestamps (block = 24h of bars; adaptive
  shrink for sparse cells so CI keeps variance).
- Reproduce: `python -m sigforge.layer7_evolution.research --wave2b`
  (writes `data/phase10c/wave2b_results.json`).

## 3. Results

90 cells, 0 certified. All cells carry `venue_cost_verified=False`; 32 cells
have a positive CI lower, and every one of them also fails `>= 50 samples`
(n = 18-47). Two illustrative sensitivity paths:

SOL/USDT 1h, h24, RANG both, n=47:

| spread/leg | net bps | CI low | CI high |
|---|---:|---:|---:|
| 0.5 | +45.68 | +10.37 | +86.33 |
| 1.0 | +44.68 | +9.37 | +85.33 |
| 2.0 | +42.68 | +7.37 | +83.33 |
| 4.0 | +38.68 | +3.37 | +79.33 |
| 8.0 | +30.68 | -4.63 | +71.33 |

This is the most favorable cell in the wave: even at a hypothetical 0.5 bps/leg
spread it stays below the 22 bps CI gate and below 50 samples, and the spread
itself is not venue-verified.

The previously noted panel h12 RANG-S point estimate (+185 bps, n=21) now
correctly reports a wide CI (-1254 to +419) after the adaptive block fix; it was
and remains sample-insufficient.

## 4. Adversarial review

| Attack | Finding |
|---|---|
| venue spread UNKNOWN -> 0 | no - declared UNKNOWN, fail-closed, hypothetical scenarios labeled |
| proxy spread (high-low) | not used - prohibited, no manufactured data |
| lookahead / regime / label leakage | none - causal features, entry open[t+1] |
| survivorship / symbol selection | P1 - panel is currently-listed large caps; all 19 symbols included |
| long/short / regime cherry-picking | none - all directions and RANG/TREND/HVOL regimes run; HVOL empty in OOS disclosed |
| cost understatement | P2 - spread is the sensitivity axis; slippage/impact remain estimates |
| funding sign | handled (long pays, short receives) |
| multiple testing | 90 cells, none certified; verdict robust |
| CI / autocorrelation | block bootstrap preserves cross-sectional + short-run serial dependence; two-timestamp cells can still degenerate (n<50 reject) |
| sample independence | non-overlapping sampling every horizon |
| reproducibility | P2 - `ohlcv_history_phase13.db` is live-updated by the Phase 13 accumulator; exact cell counts depend on the data snapshot (791 vs 792 bars changed trade sets but not the verdict) |

No P0 introduced.

## 5. Governance / Frozen Zone

- Frozen Zone diff = ZERO (`layer5_execution/**`, `application/hitl_gate.py`
  untouched).
- No Mainnet, no Paper/Shadow, no force_open / first-live-probe, no 22 bps /
  Certification / StrategyEngine / Risk / Safety / HITL changes.

## 6. Recommendation

The ranging-MR direction shows a fragile, sample-poor positive signal that does
not survive either the sample gate or the cost gate. Before any further pursuit
of this family, real venue spread data is required (Wave 2B is blocked on
DATA_INSUFFICIENT). Recommended next: Wave 2C (cross-sectional funding-rank
carry) where funding data IS real and complete; revisit ranging-MR only if
historical orderbook/L1 data becomes available.

Until a cell satisfies `net CI lower >= 22 bps + >= 50 samples + venue-verified
complete cost + multi-symbol stability + no leakage`, the verdict remains
NO_PROFITABLE_STRATEGY_FOUND.

