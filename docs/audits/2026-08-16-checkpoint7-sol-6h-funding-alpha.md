# Checkpoint 7 — SOL/USDT 6h Funding-Augmented Alpha Research

Date: 2026-08-16
Mode: read-only research + research-only scripts
Verdict: **SOL_6H_FUNDING_ALPHA_NOT_PROVEN**

## Frozen Contract

The following were treated as frozen and were not modified:

- `min_edge_bps = 22.0`
- conservative TCA = 17.0 bps
- OOS-only measured edge
- 95% CI lower bound >= 22 bps
- purge = 26 bars
- embargo = 6 bars
- primary horizon = 6h
- 24h excluded
- calibration and final OOS isolated
- locked final OOS only evaluated once
- no look-ahead / leakage
- no BTC substitution
- no demo/testnet substitution
- no OI
- no production code/config changes
- no approval/confirm/submit/execute

## Data Used

```text
SOL/USDT 1h OHLCV:
  source: data/small_live/sigforge_market_cache.db
  key: crypto:ohlcv:SOL/USDT:1h:1000
  bars: 1000
  first: 2026-07-05 15:00Z
  last: 2026-08-16 06:00Z

SOL/USDT funding:
  source: data/small_live/feature_store/derivatives.db
  series_type: funding
  points: 500
  first: 2026-02-28 00:00Z
  last: 2026-08-13 08:00Z
  cadence: 8h

OI: EXCLUDED
```

## 6h Bar Reconstruction

Non-overlapping 6h bins were built from the 1h OHLCV cache.

```text
raw 6h bins = 168
complete 6h bars = 166
first complete bar = 2026-07-05 18:00Z
last complete bar = 2026-08-16 00:00Z
```

The first partial 3-bar bin and final partial 1-bar bin were excluded.

Funding was forward-filled onto 6h bar timestamps using only funding points
with timestamp <= bar timestamp. No OI was used.

## Research Feature Contract

Research-only features:

```text
momentum5
momentum20
volatility
funding
funding_zscore
funding_change
```

Label:

```text
next 6h close-to-close return
```

## OOS Protocol

### Development OOS

- Development rows: 125
- Locked final OOS rows: 20
- Development walk-forward OOS predictions: 79
- Train window: all prior rows ending at `test_idx - purge`
- Test row: after purge + embargo gap
- Model: ordinary least squares linear regression on the six research features
- Calibration: isotonic regression fitted only on development OOS predictions

### Final Locked OOS

- Final model trained on all 125 development rows.
- Calibration was fitted on the 79 development OOS predictions.
- Locked final OOS evaluated once: 20 rows.

## Results

```text
development OOS mean signed return: 0.0515 bps
final locked OOS sample count: 20
final locked OOS mean signed return: 0.0079 bps
final locked OOS 95% CI lower bound: -0.0261 bps
after TCA 17 bps: -17.0261 bps
required lower bound: 22 bps
```

The result is far below the required `22 bps` lower bound.

## Data Sufficiency

The 6h OHLCV window is very short:

```text
complete 6h bars = 166
usable research rows = 145
development rows = 125
locked final OOS rows = 20
development OOS predictions = 79
```

This is not enough for a production-grade certification under a 22 bps lower
bound. A 20-row final OOS window produces very wide confidence intervals.

## Leakage / Isolation Checks

- Features use only bars up to and including row `i`.
- Label uses only `i+1`.
- Funding alignment uses only funding timestamps <= current bar timestamp.
- Calibration did not use locked final OOS rows.
- Model selection did not use locked final OOS rows.
- OI was not used.
- BTC data was not used.

## Final Verdict

**SOL_6H_FUNDING_ALPHA_NOT_PROVEN**

Funding history does not currently provide a repeatable, strictly OOS,
independently calibrated, post-TCA 6h SOL/USDT edge meeting the frozen
22 bps 95% CI lower-bound requirement.
