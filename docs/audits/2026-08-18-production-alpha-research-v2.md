# Production Alpha Research v2

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `a34556d`
- Mode: research evidence review; no threshold or gate change

## Verdict

```text
ALPHA_V2 = NO_CERTIFIED_CANDIDATE
```

## Candidate Hypothesis Matrix

| Candidate | Horizon | Feature/data | Status | Reason |
| --- | --- | --- | --- | --- |
| H1 OHLCV expanded | 6h | OHLCV returns/volatility/trend/volume/candle | ALREADY_NEGATIVE | best locked-OOS CI lower negative |
| H2 Funding-augmented | 6h | OHLCV + funding level/state/change/interactions | ALREADY_NEGATIVE | 30 combinations, 0 certified |
| H3 BTC/ETH cross-market | 6h | SOL + BTC/ETH lag returns/volatility | ALREADY_NEGATIVE | 24 combinations, 0 certified |
| H4 OI positioning | 6h | open interest history | DATA_BLOCKED | only ~30d history |
| H5 Taker imbalance | 6h | aggTrade/CVD history | DATA_BLOCKED | historical series unavailable |
| H6 Liquidation flow | 6h | liquidation history | DATA_BLOCKED | historical series unavailable |
| H7 Orderbook OFI/depth | 6h | orderbook/trade-flow history | DATA_BLOCKED | historical series unavailable |
| H8 12h horizon | 12h | same OHLCV/funding | NOT_PRIMARY | lower statistical capacity; not first-order primary |

## Best Available Locked-OOS Results

```text
OHLCV-only:
  best gross = +4.436 bps (extra_trees)
  best net   = -12.564 bps
  best CI low = -21.111 bps
  certified  = false

Funding:
  best gross = +8.66 bps
  best net   = -8.34 bps
  best CI low = -16.754 bps
  certified  = false

BTC/ETH cross-market:
  best gross = +4.427 bps
  best net   = -12.573 bps
  best CI low = -20.993 bps
  certified  = false
```

## Failure Classification

```text
primary failure = transaction-cost and statistical threshold
secondary failure = calibration/classification power near random
```

The dominant pattern is that gross edges are small and unstable, so after the
17 bps conservative TCA the net CI lower bound is far below the 22 bps
requirement. This is consistent with no exploitable edge in the tested space,
not with a missing model hyperparameter.

## Required Fields Summary

```text
candidate = none certified
horizon = 6h primary
feature contract = OHLCV (canonical)
sample definition = non-overlapping 6h close-to-close forward return
gross edge = see per-family best
net edge = see per-family best
cost/TCA = 17.0 bps
confidence interval = normal 95%
CI lower = all negative
calibration = not credible
robustness = not certifying
turnover = not evaluated for positive candidate
failure modes = cost-negative, calibration weak
reproducibility = negative result consistent across declared space
```

## Decision

No new model/feature search was run because every currently available
economically motivated feature family is either already tested or data-blocked.
Further parameter/feature mining without a new data source or economic
hypothesis would increase multiple-testing risk and is not justified under the
frozen certification standard.

```text
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
```
