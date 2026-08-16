# SOL/USDT 6h Alpha Research & Evidence Search Report

Date: 2026-08-16
Branch: `codex/production-alpha-first-order`
Mode: research-only, no production gate / authority / order changes

## Research question

Under the approved Production Alpha Contract Amendment (feature_set=ohlcv,
primary horizon=6h) and unchanged certification bar
(locked-OOS net edge 95% CI lower bound >= 22 bps, TCA cost fixed at 17 bps),
does SOL/USDT 6h have a repeatable, OOS, cost-positive, certifiable measured
edge?

## Method (anti data-mining layering)

```text
Training (walk-forward) -> Model selection (research slice, earliest 60%)
-> Calibration + threshold selection (cal slice, next 20%)
-> Locked final OOS (last 20%, single evaluation only)
```

- Walk-forward: chunked retraining (every 30 test points), purge_gap=26,
  embargo=6, min_train=60; 8,600 OOS points per model (2020-09 -> 2026-08).
- Feature sets: baseline OHLCV (6) vs expanded OHLCV (28, all t/past-derived:
  multi-scale returns, realized vol, ATR/range, candle structure, trend,
  breakout/mean-reversion, volume/price, skew/kurtosis, vol-adjusted momentum).
- Models: logistic, logistic_l2, extra_trees, random_forest,
  gradient_boosting, histogram gradient boosting (sklearn-compatible).
- Model selection locked to the research slice only; isotonic calibration
  fitted on the cal slice; threshold (0.50-0.70) chosen on the cal slice;
  locked OOS evaluated exactly once with the calibrated probabilities.

## Results

### Model selection (research slice, raw Brier, n=5,160)

| model | research Brier |
|---|---|
| logistic | 0.25116 |
| logistic_l2 | 0.25099 |
| **extra_trees (selected)** | **0.24830** |
| random_forest | 0.24982 |
| gradient_boosting | 0.25077 |
| hist_gradient_boosting | 0.26201 |

Random baseline for balanced binary = 0.25. No model shows discriminative
power on the research slice.

### Locked OOS (best model extra_trees, calibrated, threshold 0.5, n=1,720)

```text
accuracy        = 54.2%
net edge        = -14.25 bps
95% CI          = (-22.80, -5.70)
certification lower bound = -22.80 bps  << 22.0 bps
VERDICT         = NOT CERTIFIED
```

### Per-model locked OOS (raw probabilities, threshold 0.5, n=1,720 each)

| model | net edge | 95% CI |
|---|---|---|
| logistic | -13.55 | (-22.10, -5.01) |
| logistic_l2 | -12.84 | (-21.39, -4.29) |
| extra_trees | -12.56 | (-21.11, -4.02) |
| random_forest | -11.98 | (-20.53, -3.43) |
| gradient_boosting | -11.15 | (-19.70, -2.61) |
| hist_gradient_boosting | -11.46 | (-20.01, -2.92) |

All six model families have a **significantly negative** net edge on the
locked OOS (every CI upper bound < 0). None approaches the 22 bps
certification bar.

### Regime research (locked OOS, best model)

The t-only volatility regime rule classified all 1,720 locked-OOS samples as
`ranging` (SOL 1h volatility never exceeded the 3.5% high-vol threshold), so
regime slicing yields no independent sub-population to certify. Reported for
completeness; not certifiable.

### Threshold research

Threshold selection on the cal slice chose 0.50 (highest cal-slice net edge).
Full-universe (threshold 0.50) locked-OOS net edge is -14.25 bps; raising the
threshold only reduces sample size and does not produce a positive certified
edge.

## Conclusion

**No certifiable SOL/USDT 6h measured edge exists** within the researched
space (OHLCV-derived features, sklearn model families, walk-forward OOS,
17 bps TCA, 22 bps certification bar). The best model's locked-OOS CI lower
bound is -22.8 bps; all model families are significantly cost-negative.

This is a scientific negative result, obtained with a strict
research/calibration/locked-OOS layering. No production safety semantics,
authority state, OpsGate, thresholds, or TCA assumptions were changed.
`FIRST_ORDER_AUTHORIZATION` remains BLOCKED / NOT READY.

## Provenance

- Data: `data/production_alpha/sol_usdt/raw` (Binance FAPI, 2020-09-14+,
  51,892 closed 1h bars)
- OOS points per model: `data/production_alpha/sol_usdt/reports/research/oos_*.json`
- Summary: `data/production_alpha/sol_usdt/reports/research/research_summary.json`
- Code: `src/sigforge/layer7_evolution/alpha/research_pipeline.py`
  (deterministic seeds, feature manifest, purge/embargo params, model configs)
