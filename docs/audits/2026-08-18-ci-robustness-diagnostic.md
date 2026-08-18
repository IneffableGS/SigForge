# CI Statistical Robustness Diagnostic

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `c54bca3`
- Mode: read-only diagnostic; no certification semantics change

## Data Used

`data/production_alpha/sol_usdt/reports/oos_points_6h.json`

Samples are 6h-spaced OOS points. Strategy signed return is:

```text
signed_return_bps = +forward_return_bps if raw_prob > 0.5
                    -forward_return_bps if raw_prob <= 0.5
```

## Recalculated Summary

```text
n = 8631
mean = 4.381 bps
sd = 296.962 bps
lag1_autocorrelation = 0.0126
skew = 0.138
kurtosis = 16.886
first_half_sd = 362.027 bps
second_half_sd = 212.771 bps
sd_ratio = 1.701
```

## Findings

```text
serial correlation         = LOW (lag1 ~ 0.013)
heteroskedasticity         = PRESENT (first/second half sd ratio 1.70)
non-normality / heavy tails= PRESENT (kurtosis 16.9)
effective sample reduction = LIKELY for normal CI
```

The normal CI is a mean estimate and the mean sign is currently negative when
costs are applied, so the certification decision is not affected. However, if
a future candidate is positive, the normal CI lower bound may be overconfident
because the returns are heavy-tailed and heteroskedastic.

## Verdict

```text
IID_ASSUMPTION_RISK = HIGH
DEPENDENCE_DETECTED = NO_SIGNIFICANT_SERIAL_CORRELATION
CI_ROBUSTNESS_STATUS = NORMAL_CI_OK_FOR_CURRENT_NEGATIVE_RESULT; SENSITIVE_FOR_FUTURE_POSITIVE_CANDIDATES
```

Recommendation: for any future certified candidate, additionally report
autocorrelation, turnover, regime concentration, tail concentration, and a
robust/bootstrap CI. Do not change the frozen 22 bps certification semantics.
