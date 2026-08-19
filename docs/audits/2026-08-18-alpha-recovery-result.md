# SOL/USDT 6h Alpha Recovery Result

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `df533f7`
- Mode: research evidence review; no model training, no certification change

## Verdict

```text
ALPHA_RECOVERY_RESULT = NO_CERTIFIED_CANDIDATE
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
```

## Search Space Already Evaluated

```text
1. SOL/USDT 6h OHLCV-only
   candidates: 6 model families
   best locked-OOS CI lower = negative
   certified = 0

2. SOL/USDT 6h funding-augmented
   feature families x model families = 30
   positive_net = 0
   certified = 0
   best ci_low = -16.754 bps

3. SOL/USDT 6h BTC/ETH cross-market
   feature groups x models = 24
   positive_net = 0
   certified = 0
   best ci_low = -20.993 bps
```

## Current Canonical Measured Edge

From `data/production_alpha/sol_usdt/reports/measured_edge_6h.json`:

```text
long  net edge = 32.495 bps, CI lower = 1.844 bps, certified = false
short net edge = -19.099 bps, CI lower = -24.738 bps, certified = false
combined edge = -12.619 bps
```

Certification requires `locked-OOS 95% CI lower >= 22.0 bps`. No candidate
satisfies this.

## Why No New Search Was Run

No new economically motivated, historically available feature family remains:

- OI history is unavailable beyond ~30 days.
- Orderbook/trade-flow/liquidation history is not available in current research
  data.
- BTC/ETH context was already tested and did not add certified edge.

Running more model/threshold/feature combinations without a new economic
hypothesis would increase multiple-testing risk and is not statistically
justified under the frozen certification standard.

## Recommended Next Research Direction

Only if new data becomes available and can support a strict purged/embargoed
locked-OOS study:

```text
long-history OI
taker buy/sell imbalance
liquidation flow
orderbook OFI/depth
```

Until then, SOL/USDT 6h remains `NO_CERTIFIED_CANDIDATE`.
