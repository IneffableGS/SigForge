# Edge Calculation Chain — Canonical Freeze

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `d6e9980`

## Canonical Chain

```text
step 1  realized forward return
        r(t) = close(t+6h)/close(t) - 1        unit: decimal

step 2  signed strategy return
        long  if p>0.5: s(t) = +r(t)
        short if p<=0.5: s(t) = -r(t)

step 3  gross edge
        gross_bps = mean(s(t) * 10000)          unit: bps, per-sample mean

step 4  cost
        cost_bps = 17.0                         unit: bps, per-sample/round-turn
        entered once after gross mean

step 5  net edge
        net_bps = gross_bps - cost_bps          unit: bps

step 6  standard error
        se = stdev(s_bps) / sqrt(n)             assumes i.i.d.

step 7  confidence interval
        ci_low = net_bps - 1.96 * se
        ci_high = net_bps + 1.96 * se

step 8  certification
        certified = ci_low >= 22.0 bps
```

## Unit / Sampling / Horizon

```text
sample = one OOS decision point at 6h spacing
horizon = 6h
overlap = non-overlapping via step=6 / embargo_bars=6
purge = 26 bars
cost unit = bps per round-turn sample
```

## Issue Check

```text
double counting             = NOT FOUND
unit mismatch               = NOT FOUND
look-ahead                  = NOT FOUND in labeled OOS points
cost leakage                = NOT FOUND
sample-selection bias       = NOT FOUND in current negative result
overlap-induced confidence  = REDUCED BY 6H STEP; normal CI still unadjusted
```

## Verdict

```text
EDGE_CALCULATION_CHAIN = CANONICAL_AND_CONSISTENT
NO_PRODUCTION_SEMANTICS_CHANGE = TRUE
```
