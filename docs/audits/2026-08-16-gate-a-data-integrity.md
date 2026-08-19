# Gate A — SOL/USDT Data Integrity

Date: 2026-08-16
Mode: read-only evidence acquisition
Verdict: **DATASET BLOCKED**

## Summary

The available SOL/USDT data is partially continuous and symbol-isolated, but it
is not sufficient to reconstruct the production prediction dataset required by
the approved Production Alpha Contract.

The strongest positive finding is a 1,000-bar, continuous 1h OHLCV snapshot in
`data/small_live/sigforge_market_cache.db`. However, the corresponding feature
history, outcome history, and calibration-ready labels are incomplete or
missing, so Gate A fails.

## Evidence

### SOL/USDT OHLCV

1h market-cache payload:

```text
crypto:ohlcv:SOL/USDT:1h:1000
bars = 1000
unique = 1000
first = 2026-07-05 15:00:00+00:00
last  = 2026-08-16 06:00:00+00:00
non-1h gaps = 0
is_closed=false count = 0
```

4h historical database:

```text
data/ohlcv_history_phase13.db
SOL/USDT 4h = 766 bars
first = 2026-04-10 16:00:00+00:00
last  = 2026-08-16 04:00:00+00:00
unique = 766
missing expected 4h bars = 0
```

### SOL/USDT Feature History

`data/small_live/feature_store/derivatives.db`:

```text
funding: 500 points
  first=2026-02-28 00:00Z
  last=2026-08-13 08:00Z
  cadence: not 1h-aligned

open_interest:1h: 500 points
  first=2026-07-23 15:00Z
  last=2026-08-13 10:00Z
  non-1h gaps = 0
```

Other SOL market-cache feature entries are single snapshots, not historical
series:

```text
social
news
onchain
tick
defi
orderbook
macro
open_interest snapshot
funding snapshot
```

### Factor Panel

`data/factor_panel_phase13.db`:

```text
SOL/USDT factor_values = 2,282
  factor ids: ret_24h, ret_4h, vol_24h
  unique timestamps = 764

SOL/USDT forward_returns = 765
  horizon = 4h
```

This is 4h factor evidence, not 1h production-runtime evidence.

### Forecast History

`data/small_live/sigforge_forecasts.db`:

```text
SOL/USDT forecast_records = 12
all horizon = 6
outcome_checked = 0
direction_correct = null
actual_return_pct = null
```

No SOL forecast outcome history exists.

### Model Artifacts

`data/small_live/data/models`:

```text
btc_usdt_h6.joblib
btc_usdt_h12.joblib
btc_usdt_h24.joblib
```

No SOL/USDT ML artifact exists.

## Gate A Findings

| Check | Status |
|---|---|
| SOL 1h OHLCV continuity | PASS for 1000 cached bars |
| SOL 4h OHLCV continuity | PASS for 766 historical bars |
| duplicate detection | PASS: no duplicates in checked sets |
| symbol isolation | PASS: SOL and BTC artifacts/series are separate |
| missing bars | PASS for checked OHLCV windows |
| feature availability timestamp | FAIL: most non-OHLCV features are snapshots only |
| label horizon alignment | FAIL: production runtime horizon is 6 bars/1h; no matching labeled outcomes |
| train/OOS boundary evidence | FAIL: no SOL training/OOS split or provenance exists |
| purge/embargo implementability | PARTIAL: OHLCV is continuous enough to attempt it, but feature/label coverage is incomplete |
| SOL outcome history | FAIL: zero checked outcomes |
| SOL ML/calibration artifact | FAIL: absent |

## Minimum Data Supplement Required

Before Gate A can become `DATASET VALID`, the following SOL/USDT production
data must be available and symbol-isolated:

1. At least the full 1h feature window matching the 1,000-bar OHLCV window:
   - funding history at 1h or correctly resampled cadence
   - open interest history at 1h
   - orderbook/orderflow/tick history
   - news/social/onchain/defi/macro history if extended features are used
2. Label/outcome series aligned to production horizons:
   - 6, 12, 24 bar forward returns on 1h
   - long/short or direction labels
   - outcome timestamp source
3. A declared train/OOS boundary with purge gap and embargo.
4. No BTC substitution.
5. No demo/testnet substitution.
6. Sufficient SOL samples to support OOS calibration and measured-edge
   estimation under the production sample threshold.

## Final Verdict

**DATASET BLOCKED**

SOL/USDT currently has usable partial OHLCV history, but not enough aligned
feature, label, and outcome history to reconstruct the production Alpha
dataset without substituting BTC or demo/testnet evidence.
