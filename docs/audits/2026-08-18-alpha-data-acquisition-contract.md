# Alpha Data Acquisition Contract

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `26188f8`

## Verdict

```text
ALPHA_DATA_ACQUISITION_READY = NO_FOR_FULL_RESEARCH_V2
OHLCV_FUNDING_ACQUISITION_READY = YES
```

## Existing Acquisition Entrypoint

`src/sigforge/layer7_evolution/alpha/acquisition.py` already supports:

```text
fetch_binance_klines     -> fapi/v1/klines
fetch_binance_funding    -> fapi/v1/fundingRate
fetch_binance_oi_hist    -> futures/data/openInterestHist (last ~30d)
```

It does not provide a historical taker imbalance, liquidation, or orderbook
snapshot/OFF acquisition path.

## Required Fields and Minimum Coverage

| Data | Required fields | Resolution | Minimum history | Entrypoint | Status |
| --- | --- | --- | --- | --- | --- |
| SOL OHLCV | timestamp_utc, OHLC, volume | 1h | >= 5 years | acquisition.py | READY |
| SOL funding | funding_time_ms, funding_rate | 8h | >= 5 years | acquisition.py | READY |
| SOL OI | timestamp_utc, sum_open_interest | 1h | >= 5 years | acquisition.py | INSUFFICIENT (~30d) |
| taker imbalance | ts, buy_volume, sell_volume / side | >= 1m | >= 5 years | NOT_IMPLEMENTED | MISSING |
| liquidation | ts, side, notional/usd | event | >= 5 years | NOT_IMPLEMENTED | MISSING |
| orderbook/trade flow | ts, depth/OFI/CVD | snapshot/event | >= 5 years | NOT_IMPLEMENTED | MISSING |

## Missing-Data Policy

```text
Do not forward-fill long missing windows.
Do not synthesize rows.
Mark missing periods explicitly.
Fail closed when minimum history/sample count is not met.
```

## Alignment Contract

```text
primary horizon = 6h
step / embargo = 6 bars
purge = 26 bars
feature(t) must use only <= t information
```

## Minimum Usable Samples

Any new candidate must be able to produce an independent locked-OOS sample
count sufficient to estimate the CI lower bound under the production
certification bar. No synthetic or demo/testnet data may be used.

## Next External Dependency

```text
Add historical taker imbalance / liquidation / orderbook flow acquisition,
or provide a long-history OI source.
```

Until one of these is available, Alpha Research v3 remains data-blocked.
