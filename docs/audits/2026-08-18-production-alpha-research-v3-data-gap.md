# Production Alpha Research v3 — Data Gap Checkpoint

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `3a4c791`

## Verdict

```text
ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
ALPHA_CANDIDATES = 0_NEW
ALPHA_CERTIFIED = false
```

## Data Availability

```text
SOL/USDT 1h OHLCV        = AVAILABLE (5.9 years)
SOL/USDT funding         = AVAILABLE (5.9 years)
SOL/USDT open interest   = INSUFFICIENT (~30 days)
taker buy/sell imbalance = UNAVAILABLE (historical)
liquidation flow         = UNAVAILABLE (historical)
orderbook OFI/depth      = UNAVAILABLE (historical)
orderflow / aggTrade     = UNAVAILABLE (historical)
```

## Candidate Status

```text
OHLCV expanded        = ALREADY_NEGATIVE
Funding-augmented     = ALREADY_NEGATIVE
BTC/ETH cross-market  = ALREADY_NEGATIVE
OI                    = DATA_BLOCKED
Taker imbalance       = DATA_BLOCKED
Liquidation           = DATA_BLOCKED
Orderbook/orderflow   = DATA_BLOCKED
```

No new candidate was trained in this wave because every newly motivated
hypothesis requires data that is not available in sufficient history. Using
synthetic, mock, demo, or testnet data would violate the production evidence
contract and is explicitly rejected.

## Data Gap

To run a valid Production Alpha Research v3 candidate, at minimum one of the
following must be available with enough history to support purged/embargoed
locked-OOS evaluation:

```text
OI history >= 5 years
taker imbalance / CVD history >= 5 years
liquidation history >= 5 years
orderbook snapshot history >= 5 years (or OFI reconstructed series)
```

Until then, SOL/USDT 6h remains `NO_CERTIFIED_CANDIDATE`.

```text
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
```
