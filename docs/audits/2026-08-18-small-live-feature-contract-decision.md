# Small-Live Production ML Feature Contract Decision

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `d87baef`

## Decision

```text
EXPECTED_PRODUCTION_CONTRACT = ohlcv
RECOMMENDED_DECISION = CHANGE config/small_live prediction.feature_set from extended to ohlcv
```

## Current Contract

```text
config/small_live/sigforge.yaml
forecast.prediction.feature_set = extended
```

## Evidence

1. The production SOL/USDT 6h artifact metadata declares:

```text
data/production_alpha/sol_usdt/artifacts/sol_usdt_h6.meta.json
feature_set = ohlcv
feature_names = [momentum_5, momentum_20, volatility, rsi_14, volume_change, hl_range]
```

2. Runtime inference is driven by artifact feature names:

```text
src/sigforge/layer2_forecast/models/ml_direction.py
feats = build_ml_features(snapshot, artifact.feature_names, horizon=horizon)
```

`build_ml_features` uses OHLCV features when no extended feature name is present.

3. The frozen contract amendment proposal explicitly recommended `ohlcv` for
   production ML because OI history is unavailable and 24h is statistically
   unattainable.

Therefore the runtime and frozen design already agree on `ohlcv`; only the
training config remained on `extended`.

## Risk

- Low runtime risk: production inference already uses the `ohlcv` artifact.
- Training drift risk: future retraining would have used `extended`, which is
  unavailable/inconsistent for SOL. Aligning config to `ohlcv` removes that
  drift.

## Change Applied

```text
config/small_live/sigforge.yaml
feature_set: extended -> feature_set: ohlcv
```

No Frozen Zone, threshold, TCA, purge, embargo, or horizon change was made.
