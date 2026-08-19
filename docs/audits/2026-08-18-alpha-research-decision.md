# Alpha Research Decision

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `a6e194e`

## Decision

```text
ALPHA_DECISION = EXHAUSTED_FOR_AVAILABLE_DATA; CONTINUE_ONLY_WITH_NEW_DATA
SOL_6H_ALPHA_SEARCH_EXHAUSTED = YES_FOR_DECLARED_AVAILABLE_SPACE
```

## Already Tested / Negative

```text
OHLCV baseline + expanded returns/volatility/trend/volume/candle features
Funding level/state/change/interactions/full
BTC/ETH cross-market lag returns and volatility
```

All tested families produced no certified candidate:

```text
positive_net = 0
certified = 0
best CI lower = negative
```

These are falsified/negative within the declared available feature space, not
"not tested".

## Not Tested Because Data Missing

```text
long-history open interest positioning
taker buy/sell imbalance / CVD
liquidation flow
orderbook OFI / depth / trade-flow pressure
```

## Future Economic Hypotheses

| Hypothesis | Required data | Min history | Mechanism | Falsification criterion |
| --- | --- | --- | --- | --- |
| OI positioning extremes | open interest | >= 5 years | crowded-position unwinds | net CI lower < 22 bps |
| Taker imbalance momentum | aggTrade side/CVD | >= 5 years | informed flow persistence | net CI lower < 22 bps |
| Liquidation cascade | liquidation events | >= 5 years | forced-selling continuation/reversal | net CI lower < 22 bps |
| OFI/depth imbalance | orderbook snapshots | >= 5 years | order-flow pressure short-horizon | net CI lower < 22 bps |
| Volatility/regime interaction | OHLCV + regime | >= 5 years | state-dependent edge | net CI lower < 22 bps |

All future hypotheses still use the same frozen certification:

```text
locked-OOS, purge=26, embargo/step=6, horizon=6h
net CI lower >= 22 bps, TCA=17 bps
```

## Conclusion

No further feature/model mining on the already-available SOL OHLCV/funding data
is statistically justified. Continue only if a new economically motivated
historical data source becomes available.
