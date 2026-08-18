# Edge / Certification Calculation Chain Audit

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `0d3aabc`
- Mode: read-only derivation, source trace, and evidence recomputation

## 1. Calculation Chain

```text
raw OHLCV
  -> features at t
  -> model probability p(up) at t
  -> realized forward_return(t) = close(t+6h)/close(t) - 1
  -> strategy signed return:
       long if p > 0.5   => +forward_return
       short if p <= 0.5 => -forward_return
  -> returns_bps = signed forward_return * 10000
  -> gross_edge_bps = mean(returns_bps)
  -> net_edge_bps = gross_edge_bps - cost_bps
  -> se = stdev(returns_bps) / sqrt(n)
  -> ci_low = net_edge_bps - 1.96 * se
  -> certified = ci_low >= min_edge_bps
```

## 2. Gross Edge Definition

```text
gross_edge_bps = mean(strategy_signed_forward_return_bps)
```

It is a per-sample mean, not a compounded portfolio return and not
volume/notional weighted.

## 3. Prediction -> Realized Edge

`compute_measured_edge` partitions OOS points by predicted probability:

```text
long_returns  = [ p.forward_return * 10000 for p if p.raw_prob > 0.5 ]
short_returns = [-p.forward_return * 10000 for p if p.raw_prob <= 0.5 ]
```

The sign is the model direction; the magnitude is the realized forward return.

## 4. Long / Short / Combined

Long and short are computed separately. There is no single combined direction
within `compute_measured_edge`; the separate `combined_edge_bps` in
`first_order_authorization.json` is the external aggregate strategy result.

## 5. Costs / TCA

`conservative_tca` components:

```text
fee       10.0 bps
spread     1.5 bps
slippage   3.0 bps
funding    1.5 bps
impact     0.5 bps
precision  0.5 bps
total     17.0 bps
```

Cost is subtracted once, after the gross mean, inside `_edge_stats`:

```text
edge = mean - cost_bps
```

No double-count was found. TCA is a conservative estimate, not observed live
fill data.

## 6. Net Edge

```text
net_edge_bps = gross_edge_bps - cost_bps
```

Yes, the implementation is exactly Gross Edge minus costs for the per-direction
mean.

## 7. Sample Definition

Samples are OOS prediction points. With `step=6` / `embargo_bars=6`, they are
non-overlapping 6h prediction windows. Samples are not trades, bars, or
episodes; they are model decision points at 6h spacing.

## 8. Overlap / Correlation

Purge and step reduce leakage and overlap, but the normal CI does not adjust for
residual autocorrelation or heteroskedasticity. This is the main open
statistical question.

## 9. CI Method

```text
se = sample_std / sqrt(n)
ci = net_edge +/- 1.96 * se
```

This is a normal-approximation 95% interval. It is appropriate only if samples
are approximately i.i.d.

## 10. CI Lower Meaning

`ci_low` estimates the lower confidence bound of the mean net strategy edge in
bps under the normal approximation.

## 11. `CI Lower >= 22 bps` Meaning

Statistically: the lower 95% confidence bound of the estimated net edge must be
at least 22 bps.

Economically: after conservative transaction costs and a 5 bps statistical
buffer, the model must still show a positive excess edge with high confidence.

## 12. What 22 bps Applies To

`22 bps` applies to the CI lower bound of the **net edge**, not the gross edge.

```text
min_edge_bps = conservative_total_cost_bps + statistical_buffer_bps
             = 17.0 + 5.0
             = 22.0
```

## 13. Issue Review

```text
unit consistency       = OK
direction sign         = OK (short negates forward return)
cost double-count      = NOT FOUND
look-ahead             = NOT FOUND in labeled OOS points
sample weighting       = EQUAL WEIGHT; not notional weighted
independence assumption= OPEN STATISTICAL QUESTION
```

## Independent Recompute

### Long

```text
n = 1084
gross = 49.495 bps
cost = 17.0 bps
net = 32.495 bps
ci_low = 1.844 bps
ci_high = 63.145 bps
se = (32.495 - 1.844) / 1.96 = 15.639 bps
implied_std = 15.639 * sqrt(1084) = 514.7 bps
certified = false because 1.844 < 22
```

### Short

```text
n = 7547
gross = -2.099 bps
cost = 17.0 bps
net = -19.099 bps
ci_low = -24.738 bps
ci_high = -13.46 bps
se = (-19.099 - (-24.738)) / 1.96 = 2.877 bps
implied_std = 2.877 * sqrt(7547) = 249.9 bps
certified = false because -24.738 < 22
```

The implementation arithmetic is internally consistent.

## Verdict

```text
EDGE_CALCULATION_STATUS = CONSISTENT
CI_CALCULATION_STATUS = CONSISTENT_UNDER_IID_NORMAL_ASSUMPTION
CERTIFICATION_SEMANTICS = CONSISTENT_WITH_FROZEN_CONTRACT
CALCULATION_CHAIN = AUDITED
OPEN_STATISTICAL_QUESTIONS = autocorrelation/heteroskedasticity adjustment
DECISION_REQUIRED = NO (current negative evidence is unaffected)
```

No calculation or gate was changed.
