# SOL/USDT 6h Alpha Search Wave — Final Report

Date: 2026-08-16
Branch: `codex/production-alpha-first-order`
Mode: research-only; no production changes, no approval/order/authority writes

## Machine-Judged Verdicts

```text
ALPHA_SEARCH_VERDICT = SOL_6H_ALPHA_SEARCH_EXHAUSTED
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
```

## Research Question

Under frozen `min_edge_bps=22`, `TCA=17 bps`, `purge=26`, `embargo=6`,
`primary horizon=6h`, `24h excluded`, no look-ahead/leakage, no BTC
substitution, no synthetic/demo evidence:

Does SOL/USDT 6h have a repeatable, strict-OOS, independently calibrated,
post-cost measured alpha with a 95% CI lower bound >= 22 bps?

## Data Sources

### Used

```text
SOL/USDT 1h OHLCV:
  source = Binance fapi/v1/klines
  raw = data/production_alpha/sol_usdt/raw/klines_1h.csv
  rows = 51,892
  coverage = 2020-09-14 to 2026-08-16

SOL/USDT funding:
  source = Binance fapi/v1/fundingRate
  raw = data/production_alpha/sol_usdt/raw/funding_full.csv
  rows = 6,564
  coverage = 2020-09-14 to 2026-08-16
  cadence = 8h
```

### Excluded / Unavailable

```text
OI = FEATURE_UNAVAILABLE for sufficient history
  raw open_interest_1h.csv = 500 rows, ~20d

Orderbook / trade flow / liquidation historical series =
  not available in current research data and not acquired.

BTC data = not used as SOL evidence.
Demo/testnet = not used.
Synthetic = not used.
```

## 6h Dataset Reconstruction

```text
1h OHLCV -> non-overlapping 6h bars
complete 6h bars = 8,647
first = 2020-09-14 12:00Z
last  = 2026-08-16 00:00Z
```

Funding was forward-filled onto 6h bar timestamps using `funding_time_ms`
only where funding timestamp <= bar timestamp.

## Hypothesis Registry

Feature families tested:

```text
baseline: momentum_20, volatility
funding_level: funding_level
funding_state: funding_z_50, funding_extreme, funding_persistence
funding_change: funding_change_1, funding_change_3
funding_interactions: funding_x_mom20, funding_x_vol
funding_full: all above
```

Model families tested:

```text
logistic
extra_trees
random_forest
gradient_boosting
hist_gradient_boosting
```

Total hypothesis-model combinations:

```text
6 feature families x 5 model families = 30
```

## Protocol

```text
Historical data
  -> 6h bar reconstruction
  -> feature construction (t and past only)
  -> forward 6h label
  -> chronological research/cal/locked split
  -> research fit
  -> threshold selection on calibration slice
  -> locked OOS evaluated once
  -> net edge = gross - 17 bps
  -> certification if locked-OOS CI lower >= 22 bps
```

Split:

```text
research = 60%
calibration = 20%
locked OOS = 20%
```

## Results

```text
total combinations = 30
positive net = 0
certified = 0
best locked-OOS CI lower = -16.754 bps
median locked-OOS CI lower = -22.805 bps
```

Best candidate:

```text
family = funding_interactions
model = gradient_boosting
samples = 1730
threshold = 0.5
gross_bps = 8.66
net_bps = -8.34
ci_low = -16.754
certified = false
```

Even the best candidate is cost-negative and far below the 22 bps lower bound.

## Per-Family Locked-OOS Summary

| Family | Best model | Net bps | CI lower | Certified |
|---|---|---:|---:|---|
| baseline | gradient_boosting | -12.968 | -21.394 | false |
| funding_level | logistic | -14.383 | -22.805 | false |
| funding_state | logistic | -14.214 | -22.661 | false |
| funding_change | logistic | -14.284 | -22.706 | false |
| funding_interactions | gradient_boosting | -8.340 | -16.754 | false |
| funding_full | hist_gradient_boosting | -10.909 | -19.351 | false |

## Statistical Questions

1. Does SOL/USDT 6h alpha exist?
   - Not within the declared research space. No certified candidate.

2. Strongest hypothesis?
   - Funding interactions, but still negative.

3. Strict OOS?
   - Yes. Locked OOS was disjoint and evaluated once per combination.

4. Independent calibration?
   - Threshold was selected on the calibration slice; locked OOS was not used.

5. Locked OOS n?
   - 1,718 to 1,730 per combination.

6. Gross edge?
   - Best gross = 8.66 bps.

7. TCA after?
   - Best net = -8.34 bps.

8. 95% CI?
   - Best CI lower = -16.754 bps.

9. CI lower >= 22?
   - No.

10. Long / short both valid?
    - No. No candidate passes combined or directional certification.

11. Tail concentration?
    - Not certifying; result is negative. No positive tail-driven candidate.

12. Regime concentration?
    - Not relevant because no candidate passes; prior OHLCV-only regime research
      was already negative.

13. Multiple-testing / selection bias?
    - 30 combinations tested, 0 certified. This is consistent with noise, not
      hidden alpha.

14. Reproducibility?
    - Not applicable for a negative result; no positive candidate to re-run.

15. How many more samples?
    - Not computed for a positive candidate because none exists. Funding/OI/flow
      history for meaningful new hypotheses is unavailable or insufficient.

16. Why no alpha?
    - Funding-augmented features do not improve over OHLCV baseline under cost;
      both are cost-negative on locked OOS.

17. Should search stop?
    - Yes. `SOL_6H_ALPHA_SEARCH_EXHAUSTED`.

18. FIRST_ORDER_READY?
    - `NOT_READY`.

## Frozen Zone Check

No production files were modified.

```text
No config changes.
No authority state writes.
No approval/confirm/submit/execute.
No real trade.
No push/PR.
```

## Final Statement

SOL/USDT 6h 在本次已声明研究空间内未发现可认证的 production-grade alpha。
继续增加无明确经济假设的特征搜索不再具有统计合理性。
