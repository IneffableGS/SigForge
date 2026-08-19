# R1 — SOL 6h BTC/ETH Cross-Market Context Research Report

Date: 2026-08-16
HEAD at start: `ed2f137`
Mode: research-only, no production changes

## Final Verdict

```text
R1_SOL_6H_CROSS_MARKET_ALPHA_NOT_PROVEN

FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
```

## Research Question

Does BTC/ETH cross-market context provide a repeatable, strict-OOS,
cost-adjusted SOL/USDT 6h alpha with locked-OOS 95% CI lower >= 22 bps?

Answer: **No.**

## Data

```text
SOLUSDT 1h OHLCV = 51,892 rows
BTCUSDT 1h OHLCV = 51,914 rows
ETHUSDT 1h OHLCV = 51,914 rows
common synchronized 1h rows = 51,892
complete synchronized 6h bars = 8,647
```

No duplicates or non-1h gaps in any series.

## Feature Contract

Pre-registered and frozen. BTC/ETH used only as explanatory features.

SOL label:

```text
SOL close(t+6h) / SOL close(t) - 1
```

## Hypothesis / Model Combinations

```text
hypothesis groups = 6
models = 4
total combinations = 24
threshold set = {0.50, 0.55, 0.60, 0.65, 0.70}
```

## Protocol

```text
research = 60%
calibration = 20%
locked OOS = 20%
purge = 26 bars
embargo = 6 bars
TCA = 17 bps
min_edge = 22 bps
```

## Results

```text
total combinations = 24
positive gross = 17
positive net = 0
CI lower > 0 = 0
certified = 0
```

### Best Candidate

```text
hypothesis = H3
model = extra_trees
samples = 1730
threshold = 0.5
gross_bps = 4.427
net_bps = -12.573
ci_low = -20.993
ci_high = -4.152
certified = false
```

### Distribution

```text
median locked-OOS CI lower = -23.104 bps
worst locked-OOS CI lower = below median
```

No combination has positive net edge. No combination has CI lower > 0.

## Multiple Testing

```text
24 pre-registered combinations tested.
0 positive net.
0 certified.
```

This is consistent with noise. No single positive candidate exists to trigger
selection-bias investigation.

## Conclusion

BTC/ETH cross-market context does not rescue SOL/USDT 6h under the frozen
22 bps lower-bound certification.

The scientific result is negative.

## Artifacts

```text
data/production_alpha/sol_usdt/raw/btc_klines_1h.csv
data/production_alpha/sol_usdt/raw/eth_klines_1h.csv
data/production_alpha/sol_usdt/cross_market_r1_acquisition_manifest.json
data/production_alpha/sol_usdt/reports/research/r1_cross_market_results.json
docs/research/2026-08-16-r1-cross-market-contract.md
```
