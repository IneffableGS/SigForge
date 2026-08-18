# Certification Statistical Hardening

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `2c4b03b`

## Current Certification

```text
CURRENT_CERTIFICATION = VALID_FOR_CURRENT_NEGATIVE_RESULT
```

Current OOS signed strategy returns:

```text
n = 8631
lag1 autocorrelation = 0.0126
skew = 0.138
kurtosis = 16.886
first-half sd = 362.027 bps
second-half sd = 212.771 bps
sd ratio = 1.701
```

The negative result is not affected by heavy tails or heteroskedasticity. The
normal CI is acceptable for concluding "not certified".

## Risks for a Future Positive Candidate

```text
heavy tails          = PRESENT
heteroskedasticity   = PRESENT
serial dependence    = LOW but not zero
effective sample size= LIKELY REDUCED vs nominal n
regime instability   = MUST BE CHECKED
normal CI            = LIKELY OVERCONFIDENT FOR POSITIVE CANDIDATE
```

## Future-Positive Certification Policy

If a future candidate has:

```text
normal_ci_low >= 22 bps
```

it is NOT immediately certified. Before certification it must additionally
pass:

```text
1. minimum statistical checks:
   - sample_count meets production minimum
   - no look-ahead in feature/label alignment
   - purge=26, embargo/step=6, horizon=6h verified

2. preferred robust CI:
   - circular block bootstrap or stationary bootstrap CI
   - block length at least horizon bars
   - report robust CI lower, not only normal CI lower

3. regime stability:
   - split OOS by volatility/trend regime
   - edge must not be concentrated in one regime/tail

4. multiple-testing / selection:
   - report total candidate count and selection rule
   - no locked-OOS reuse for threshold/feature/model selection

5. economic robustness:
   - turnover and TCA sensitivity
   - net edge remains >= threshold under conservative TCA
```

The frozen `22 bps` threshold and normal-CI certification semantics are not
changed by this policy; robustness checks are additional evidence required
before any future positive candidate is promoted.

## Verdict

```text
FUTURE_POSITIVE_CERTIFICATION = REQUIRED_ROBUSTNESS_CHECKS
MINIMUM_STATISTICAL_CHECKS = sample, leakage, purge/embargo/horizon
PREFERRED_ROBUST_CI_METHOD = circular/stationary block bootstrap
BLOCK_STRATEGY = block length >= horizon bars
REGIME_STABILITY_CHECK = required
MULTIPLE_TESTING = report total hypotheses and locked-OOS discipline
```
