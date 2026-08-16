# Gate A.1 — Production Feature Contract Audit

Date: 2026-08-16
Mode: read-only
Parent Gate A verdict: `DATASET BLOCKED`
Gate A.1 verdict: **Gate A remains BLOCKED; feature contract refined.**

## 1. Frozen Production Runtime Call Chain

### 1.1 Forecast path

```text
run_forecast
  -> ForecastEngine.forecast(snapshot, horizon)
       -> selected models
            -> heuristic.predict(snapshot, horizon)
            -> structural.predict(snapshot, horizon)
            -> ml-direction.predict(snapshot, horizon)   # not active for SOL
            -> kronos-small.predict(snapshot, horizon)   # fallback/dropped for SOL
       -> _filter_raws
       -> _ensemble
```

### 1.2 Multi-horizon path

```text
build_term_structure(horizons=[6,12,24])
  for horizon in sorted(horizons):
      ForecastEngine.forecast(snapshot, horizon)
  returns base primary forecast with term_structure slices
```

The same `MarketSnapshot` is reused for each horizon. Horizon changes model
return scaling and path length, but does not re-fetch data.

## 2. Active L2 Models for SOL/USDT

Trace evidence:

```text
model_health = {"heuristic": "ok", "structural": "ok"}
```

`ml-direction` is absent because no SOL artifact exists.
`kronos-small` is filtered as fallback/no-artifact.

## 3. Runtime Feature Contract

### 3.1 HeuristicForecastModel

Inputs:

- `snapshot.ohlcv[-20:]`

Derived features:

```text
last_close
window_return
volatility
```

No funding/OI/orderbook/news features are used by this model.

### 3.2 StructuralForecastModel

Feature assembly: `build_forecast_features(snapshot)`.

Feature matrix:

| Feature | Source | Required | Fallback | Active for current SOL |
|---|---|---|---|---|
| momentum | OHLCV 20-bar window | yes if OHLCV present | absent if OHLCV unavailable | yes |
| volatility | OHLCV 20-bar window | yes if OHLCV present | absent if OHLCV unavailable | yes |
| funding_signal | `snapshot.funding_rate` | optional | absent if None or quality bad | yes when funding available |
| derivatives_signal | `snapshot.derivatives.long_short_ratio` / heatmap | optional | absent | no/partial |
| orderflow_signal | `snapshot.orderflow.cvd` | optional | absent | partial |
| onchain_signal | `snapshot.onchain.exchange_netflow_proxy` | optional | absent | partial |
| news_signal | `extract_news_event_features(snapshot)` | optional | absent | yes/partial |

Structural rule:

```text
available_signals = [feature_name for feature_name in _SIGNAL_WEIGHTS if feature_name in available]
if len(available_signals) < 2:
    return insufficient_available_features
```

Signal weights:

```text
momentum=0.30
funding=0.12
derivatives=0.18
orderflow=0.12
onchain=0.13
news=0.15
```

## 4. Training Feature Contract

Config:

```yaml
prediction.feature_set: extended
prediction.fetch_funding_history: true
prediction.graph_features_enabled: false
multi_horizon.horizons: [6, 12, 24]
```

Training feature names:

```text
OHLCV_FEATURE_NAMES:
  momentum_5
  momentum_20
  volatility
  rsi_14
  volume_change
  hl_range

DERIVATIVE_FEATURE_NAMES:
  funding_rate
  funding_ma_3
  funding_zscore
  oi_change_5
  oi_change_20

EXTENDED_FEATURE_NAMES = OHLCV_FEATURE_NAMES + DERIVATIVE_FEATURE_NAMES
```

Joint multi-horizon adds:

```text
horizon_norm
```

Label:

```text
forward_return(bars, i, horizon)
direction_label(forward_return, threshold=0.001)
```

## 5. Horizon Semantics

| Horizon | Model behavior |
|---|---|
| heuristic 6/12/24 | `forecast_return = ret * (horizon / window_size)` |
| structural 6/12/24 | `scale = horizon / 12`; `forecast_return = clamp(score*0.04*scale, -0.15, 0.15)` |
| path length | `forecast_path` length = horizon |
| quantile band | `volatility * sqrt(horizon)` |
| direction_prob | structural does not directly horizon-scale; heuristic scales via forecast_return |

## 6. Required vs Optional Data

`layer_health`:

```yaml
required_data_fields:
  - ohlcv
  - funding
  - open_interest
optional_data_fields:
  - open_interest
```

Training extended features require aligned:

```text
funding_rates list
open_interest list
```

If not aligned, `resolve_derivative_series` falls back to scalar:

```text
funding = [funding_rate] * n
oi = [open_interest] * n
mode = scalar_fallback
```

Scalar fallback is not acceptable for production evidence.

## 7. Missing Data for SOL Production Feature Contract

### 7.1 Available partial data

```text
SOL 1h OHLCV: 1000 continuous bars
SOL 4h OHLCV: 766 continuous bars
SOL 4h factor forward_returns: 765
SOL funding: 500 points, 8h cadence
SOL open_interest 1h: 500 continuous bars
```

### 7.2 Missing for production feature contract

1. Full 1h funding history aligned to the 1,000-bar OHLCV window.
2. Full 1h open-interest history aligned to the same window.
3. Historical orderbook/orderflow/tick series.
4. Historical news/social/onchain/defi/macro series for extended features.
5. 1h forward labels for horizons 6, 12, 24.
6. SOL ML artifact and calibration metadata.
7. SOL forecast outcome history.
8. Declared train/OOS boundary with purge/embargo.

## 8. Gate A Revision

Gate A verdict remains:

```text
DATASET BLOCKED
```

Revision:

- The dataset is not blocked because OHLCV continuity is missing.
- It is blocked because the required extended feature contract cannot be
  reconstructed for the full 1h production window and the required 1h
  multi-horizon labels are absent.

Minimum Feature Contract for a future DATASET VALID:

```text
for SOL/USDT, timeframe=1h:
  ohlcv[n] continuous
  funding[n] aligned, no scalar fallback
  open_interest[n] aligned, no scalar fallback
  labels for horizon in {6,12,24}
  symbol isolation
  purge gap and embargo metadata
```
