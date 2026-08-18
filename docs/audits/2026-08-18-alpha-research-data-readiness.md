# Alpha Research Data Readiness

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `3e3a9d5`

## Verdict

```text
ALPHA_DATA_READINESS = PARTIAL
ALPHA_RESEARCH_READY = NO_FOR_NEW_DATA_BLOCKED_HYPOTHESES
```

## Data Matrix

| Source | Historical coverage | Resolution | Research usability | Status |
| --- | --- | --- | --- | --- |
| SOL/USDT OHLCV | 51,892 rows, 2020-09-14 -> 2026-08-16 | 1h | already tested | AVAILABLE |
| SOL funding full | 6,564 rows | 8h points | already tested | AVAILABLE |
| SOL funding short | 500 rows | 8h points | redundant | AVAILABLE |
| SOL open interest | 500 rows (~30d) | 1h | insufficient | DATA_BLOCKED |
| BTC OHLCV | 51,914 rows | 1h | context only | AVAILABLE |
| ETH OHLCV | 51,914 rows | 1h | context only | AVAILABLE |
| taker imbalance | absent | n/a | required for v3 hypothesis | DATA_BLOCKED |
| liquidation | absent | n/a | required for v3 hypothesis | DATA_BLOCKED |
| orderbook/trade flow | absent | n/a | required for v3 hypothesis | DATA_BLOCKED |

## Canonical Sampling Contract

```text
step / embargo = 6 bars
purge = 26 bars
primary horizon = 6h
```

## READY_TO_RUN

```text
OHLCV/funding pipeline = READY_TO_RUN but already exhausted in prior waves
OI/taker/liquidation/orderflow = NOT_READY_TO_RUN due missing history
```

No synthetic data is used.

## Minimum New Data Requirement

At least one new economically motivated source with sufficient history to
support purged/embargoed locked-OOS:

```text
OI history >= 5 years
taker imbalance/CVD >= 5 years
liquidation flow >= 5 years
orderbook snapshot / OFI >= 5 years
```

Until then, no new certified candidate can be produced from new data.
