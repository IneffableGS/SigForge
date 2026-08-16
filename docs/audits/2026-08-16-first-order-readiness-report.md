# First Order Readiness Report (Checkpoint 9 - machine-judged)

Date: 2026-08-16
Branch: `codex/production-alpha-first-order`
HEAD: `dd482f9 + Checkpoint 3-5 evidence commits`
Mode: machine-judged, evidence-driven, read-only

## Verdict

**NOT READY**

`FIRST_ORDER_AUTHORIZATION = NOT_READY` (9 failing gates). No real order,
approval, confirm, submit, or execute occurred in this workflow. This report
does not authorize trading.

## Evidence provenance

| Asset | Path | Source |
|---|---|---|
| Raw 1h klines | `data/production_alpha/sol_usdt/raw/klines_1h.csv` | Binance FAPI official, 51,892 bars, 2020-09-14+ |
| Raw funding | `data/production_alpha/sol_usdt/raw/funding.csv` | Binance FAPI official, 6,564 pts, 2020-09+ |
| Raw OI | `data/production_alpha/sol_usdt/raw/open_interest_1h.csv` | Binance FAPI official, 500 pts (30d API cap) |
| Normalized OHLCV | `.../normalized/ohlcv_1h.parquet` | deterministic rebuild from raw |
| Features | `.../features/ohlcv_features.parquet` | OHLCV contract (momentum_5/20, volatility, rsi_14, volume_change, hl_range) |
| Labels | `.../labels/forward_labels.parquet` | close-to-close, threshold 0.001 |
| OOS points | `.../reports/oos_points_6h.json` | purged/embargoed walk-forward, 8,631 points |
| Calibration | `.../reports/calibration_6h.json` | isotonic on cal slice, eval on separate slice |
| Measured edge | `.../reports/measured_edge_6h.json` | OOS aligned forward returns |
| TCA | `.../reports/tca_6h.json` | conservative estimate, provenance marked |
| Artifact | `.../artifacts/sol_usdt_h6.joblib` (+ meta) | certified=False |
| Machine verdict | `.../reports/first_order_authorization.json` | evaluate_first_order_authorization |

## Model / Calibration / Evidence results (SOL/USDT, 1h, horizon 6h)

- Walk-forward: purged (26 bars) + embargoed (6 bars), non-overlapping
  prediction windows, 8,631 OOS points (2020-09-18 -> 2026-08-16).
- Calibration: isotonic fitted on earliest 40% OOS slice (3,452), evaluated on
  the remaining 60% (5,179) - fit and evaluation slices never overlap.
- Brier = 0.2491 (random baseline for balanced binary = 0.25).
- Directional accuracy = 53.16% (95% CI 51.8-54.5%).
- Raw probability concentration: ~95% of predictions in 0.40-0.55 -> the
  model has almost no discriminative power.
- Bucket returns: bucket 4 (prob 0.4-0.5) n=4,974 mean +2.6 bps; bucket 5
  n=201 +43.2 bps; bucket 6 n=4 +144.7 bps.

## Measured edge (OOS, cost 17.0 bps, TCA conservative)

| Direction | n | mean return | edge bps | 95% CI | certified |
|---|---|---|---|---|---|
| long (raw_prob > 0.5) | 1,084 | +49.5 | +32.5 | (1.8, 63.1) | NO (CI lower << min_edge) |
| short (raw_prob <= 0.5) | 7,547 | -2.1 | -19.1 | (-24.7, -13.5) | NO (negative) |
| **combined strategy** | 8,631 | +4.4 | **-12.6** | **(-18.9, +10.7)** | **NO** |

Long-only edge is driven by an extreme tail (p25 -201, p95 +871 bps), win
rate 54.8%, and its CI lower bound (1.8 bps) is far below the derived
`min_edge_bps` (22.0). The combined strategy edge is negative. The direction
selection itself is OOS-posterior, so no direction can be certified.

## TCA (conservative, no live fills)

```text
fee 10.0 + spread 1.5 + slippage 3.0 + funding 1.5 + impact 0.5 + precision 0.5
conservative_total_cost_bps = 17.0
statistical_buffer_bps = 5.0 (conservative, no live TCA)
min_edge_bps = 22.0
```

All components are marked `conservative_estimate`; sources and assumptions are
recorded in `reports/tca_6h.json`. The legacy 8.0 bps is NOT used as the
production authorization threshold.

## Alpha Authority

**BLOCKED.** No ENHANCE_ACTIVE state was created. Conditions not met:
artifact certified=False, calibration not credible, measured edge not
certified, registry absent, sample/edge requirements unmet. Authority remains
CLOSED; runtime continues to fail closed (production live has no heuristic
edge fallback).

## OpsGate

**NO_GO.** `valid_samples=1 < 50` and `soak_days=0 < 14`. Live production
observations must accumulate over real time; backtest samples are not live
operational evidence. Thresholds were not lowered.

## Gate matrix (machine-judged)

| Gate | Status | Evidence |
|---|---|---|
| production config | PASS | small_live mainnet config valid |
| credentials | PASS | mainnet legacy resolution + read-only balance probe (prior verified) |
| clock/heartbeat | FAIL | no fresh live heartbeat in this workflow |
| data isolation | PASS | small_live isolation invariant |
| universe | PASS | exactly SOL/USDT |
| L1 data | PASS | data gate allow (prior live dry-runs) |
| L2 SOL evidence | FAIL | artifact exists but certified=False |
| calibration | FAIL | Brier 0.249, accuracy 53.2%, no credible probability semantics |
| measured edge | FAIL | combined edge -12.6 bps, CI crosses 0 |
| measured edge >= min | FAIL | not certified; long CI lower 1.8 << min_edge 22.0 |
| TCA / min_edge | PASS (derived) | conservative 17.0 + buffer 5.0 = 22.0 bps, provenance marked |
| Alpha Authority | FAIL (BLOCKED) | no ENHANCE_ACTIVE |
| L4 decision | PASS | open_long in prior live dry-runs |
| direction consistency | FAIL | no certified edge direction to bind |
| Alpha Gate | BLOCKED | production live requires measured edge only |
| OpsGate | BLOCKED | valid_samples 1<50, soak 0<14 |
| Venue Gate | PASS | SOL minExec/floor validated (5.278 >= 5.0) |
| Truth | PASS | truth_verified=true |
| Reconciliation | PASS | reconciliation_pass=true |
| RiskGuard | PASS | trusted/ALLOW |
| Kill Switch | PASS | NORMAL |
| Flatten | PASS | inactive |
| HITL preflight | PASS (code/prior) | canonical runner fixed; prior production preflight passed |
| Approval | NOT REACHED | no approval created |
| OMS readiness | NOT REACHED | no submit path exercised |
| ledger/provenance | FAIL | no certified authority/edge ledger records |
| force_open=false | PASS | config false |
| auto_confirm=false | PASS | config empty |
| **FIRST_ORDER_AUTHORIZATION** | **NOT_READY** | 9 gates failing (machine verdict in `reports/first_order_authorization.json`) |

## Explicit blockers

1. SOL 6h measured edge not certified (combined edge negative; CI crosses 0).
2. Calibration not credible (Brier ~ random, no discriminative power).
3. Alpha Authority cannot be ENHANCE_ACTIVE without certified edge.
4. OpsGate time-dependent: 50 live samples / 14d soak not yet accumulated.
5. Ledger/provenance incomplete for authority + edge.
6. No fresh live heartbeat evidence in this workflow.

## What this proves

- The full evidence chain now runs end-to-end on real SOL/USDT data
  (5.9y OHLCV + funding, purged/embargoed walk-forward, isolated calibration,
  conservative TCA) and returns an honest NOT_READY.
- OHLCV-only 6h model does **not** demonstrate statistically credible
  production alpha. This is a scientific negative result, not a pipeline gap.
- No safety gate was lowered; no BTC/demo/testnet substitution; no fabricated
  evidence; no heuristic/confidence edge; no real order/approval.

## Final machine verdict

```text
FIRST_ORDER_READY = NOT READY
FIRST_ORDER_AUTHORIZATION = BLOCKED
```

Next human decision: whether to pursue further model research (e.g., richer
features, non-linear models, regime-conditioned hypotheses) or accept the
negative result and keep the system fail-closed.
