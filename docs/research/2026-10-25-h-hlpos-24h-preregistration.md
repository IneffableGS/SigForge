# H-HLPOS-24H — Hyperliquid smart-cohort positioning change → BTC/ETH h24 Preregistration

- Date: 2026-10-25 (UTC), frozen **before** any outcome exists: the positioning
  collector produced its first snapshot at 2026-10-25T15:36Z, and the first
  usable decision is 2026-10-27 00:xxZ (it needs the previous day's snapshot).
- Status: **IMMUTABLE** — no feature, cohort, horizon, universe, cost, sampling
  or gate change after this freeze. Any violation invalidates the unit.
- Authorization: HG-BORROW-1025 item 3 and HG-BATCH-1025B (owner, 2026-10-25).
- Machine lock: `docs/audits/2026-10-25-h-hlpos-24h-preregistration-lock.json`
  (sha256 of this document, the evaluator module and the evaluation script).

## 1. Hypothesis (H1, unique)

H1: the 24h change of the Hyperliquid "smart" cohort's net positioning ratio on
a coin predicts the sign of that coin's next-24h return strongly enough to give
a positive, cost-after net edge. If the gate fails, H1 is rejected.

Directional prior (frozen ex ante): **follow** the cohort — long when the ratio
rose over the last 24h, short when it fell. The contrarian interpretation is
**not** pre-registered and will not be run.

## 2. Data

- Positioning: `data/hyperliquid/positioning.db`, table `cohort_positioning`,
  cohort `smart`, written hourly by `scripts/ops/snapshot_hyperliquid_positioning.py`
  (`layer1_data/hyperliquid_positioning.py`). Cohort `smart` = the 100 best
  30-day PnL accounts with leaderboard account value ≥ $100k, selected from the
  public leaderboard **at selection time** and re-selected every 24h; the
  membership in force is stored with each snapshot (`cohort_selected_at`), so
  no later ranking leaks into earlier decisions.
- Prices: Binance spot 1h bars of universe `binance_spot_v2`
  (`data/panels_v2/ohlcv_v2.db`, fully closed bars only).
- Coins: BTC → BTC/USDT, ETH → ETH/USDT. No other coin is evaluated.

## 3. Feature, decision and signal

- `ratio(t) = net_notional / (long_notional + short_notional)` of the smart
  cohort on the coin at snapshot `t`; undefined when both legs are 0.
- Decision `E`: the first snapshot in [00:00, 01:00) UTC of each day.
  `E-24h`: the first snapshot in the same window of the previous day.
- Signal: `+1` if `ratio(E) > ratio(E-24h)`, `-1` if `<`, no trade when equal
  or when either snapshot or ratio is missing (fail-closed, no interpolation).
- One primary variant; `tests_conducted = 1`. The `whale` cohort and levels
  (instead of changes) are not evaluated.

## 4. Return and cost

- Entry `P_in` = close of the first 1h bar that starts at or after the
  snapshot time of `E`; exit `P_out` = close of the bar 24 bars later.
- `gross_bps = dir * (P_out / P_in - 1) * 1e4`.
- Cost: canonical `base_round_trip_cost_bps() = 18.1 bps` per trade (spot; no
  funding leg). `net_bps = gross_bps - 18.1`.
- Primary metric: mean `net_bps` over all pooled decisions (`net_edge_bps`).

## 5. Sample, windows and the single evaluation

- Nothing is estimated or tuned, so every decision after the freeze
  (`FREEZE_AT = 2026-10-25T16:00Z`) is out of sample.
- The gate is evaluated **once**, when ≥ 120 pooled decisions exist
  (≈ 60 days of BTC + ETH). Before that the verdict is `EVIDENCE MISSING`;
  interim runs report counts only and never a verdict.
- Daily decisions with a 24h hold do not overlap per coin.

## 6. Research Gate (unchanged, absolute)

- `n ≥ 50` trades; `net_edge_bps > 0`;
- `CI-low ≥ 22 bps` (repo `time_block_bootstrap_mean_ci`, block_size = 3
  decision timestamps, seed 0, 2000 resamples);
- cost-aware, point-in-time, provenance-valid;
- output strictly one of `PASS` / `FAIL` / `INVALID` / `EVIDENCE MISSING`.

The 22 bps threshold is absolute and will not be modified for any reason.

## 7. Diagnostics (non-gating)

Reported only after the single evaluation: long-only and short-only legs, BTC
and ETH separately, and the cohort read coverage (`members_read / members`).
They never enter the gate.

## 8. Stop conditions

- A collector outage that leaves fewer than 120 decisions by 2027-02-28 →
  `HARD STOP — DATA BUDGET INSUFFICIENT`; no window extension without a new
  preregistration.
- Any change to the collector's cohort definition after this freeze →
  `INVALID` for decisions after the change.
- Research Gate PASS **≠** Candidate; qualification, certification and any
  production use are separate later gates.

## 9. Implementation (frozen)

- Evaluator: `src/sigforge/layer7_evolution/research/h_hlpos.py`
- Script: `scripts/research/h_hlpos_evaluate.py`
- Tests: `tests/test_h_hlpos.py`
