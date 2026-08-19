# Certification Semantics Audit

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `abe0943`
- Mode: read-only audit and independent recomputation

## 1. Definitions and Units

```text
forward_return(t) = close(t+horizon) / close(t) - 1   (decimal)
returns_bps        = forward_return * 10000           (basis points)
gross_edge_bps     = mean(returns_bps)
net_edge_bps       = gross_edge_bps - cost_bps
cost_bps           = conservative TCA = 17.0 bps
min_edge_bps       = 22.0 bps = 17.0 bps TCA + 5.0 bps statistical buffer
certified          = net_edge_bps_CI_lower >= 22.0 bps
```

## 2. CI Method

Current code uses a normal approximation:

```text
se       = stdev(returns_bps) / sqrt(sample_count)
ci_low   = net_edge_bps - 1.96 * se
ci_high  = net_edge_bps + 1.96 * se
```

This is a standard 95% normal interval and matches the implementation in
`evidence_pipeline._edge_stats`.

## 3. Independent Recompute from Current Evidence

### Long

```text
sample_count = 1084
gross_edge_bps = 49.495
cost_bps = 17.0
net_edge_bps = 32.495
ci_low = 1.844
ci_high = 63.145
```

Implied standard error:

```text
se = (32.495 - 1.844) / 1.96 = 15.639 bps
implied stdev = 15.639 * sqrt(1084) = 514.7 bps
```

Certification:

```text
1.844 < 22.0 => certified = false
```

### Short

```text
sample_count = 7547
gross_edge_bps = -2.099
cost_bps = 17.0
net_edge_bps = -19.099
ci_low = -24.738
ci_high = -13.46
```

Implied standard error:

```text
se = (-19.099 - (-24.738)) / 1.96 = 2.877 bps
implied stdev = 2.877 * sqrt(7547) = 249.9 bps
```

Certification:

```text
-24.738 < 22.0 => certified = false
```

### Conclusion

The arithmetic is internally consistent. The current evidence does not certify.

## 4. Leakage / Sampling Review

- Labels are close-to-close forward returns; no future feature is used at t.
- `purge_gap = 26` is applied in the research pipeline.
- `embargo_bars = 6` is used by `research_pipeline.run_chunked_walkforward`.
- `step = 6` / `sampling_interval = 6` produces non-overlapping 6h prediction
  windows.

Caveat to verify before any future certification:

```text
evidence_pipeline.run_walkforward_oos exposes embargo_pct=0.0 by default,
while research_pipeline uses embargo_bars=6. The artifact metadata records
embargo_bars=6. A future production rebuild must confirm which canonical
embargo surface produced the artifact; do not silently mix the two.
```

## 5. Economic Semantics

`22 bps` is not a heuristic Alpha target. It is:

```text
conservative TCA 17 bps
+ statistical buffer 5 bps
= 22 bps required net CI lower bound
```

Requiring the CI lower bound of the net edge to clear 22 bps is conservative:
it demands the measured edge survive both estimated transaction costs and a
5 bps statistical buffer. No error was found in this framing.

## 6. Statistical Caveat

The normal CI assumes independent, identically distributed samples. The
purge/embargo and non-overlapping sampling reduce but may not eliminate
autocorrelation and heteroskedasticity in forward returns. A future certified
candidate should additionally report:

```text
autocorrelation of strategy returns
turnover
regime concentration
tail concentration
```

This is not a current arithmetic bug; it is an economic/statistical risk that
should be checked before a positive candidate is promoted.

## 7. Verdict

```text
CERTIFICATION_SEMANTICS = CONSISTENT_WITH_FROZEN_CONTRACT
NO_DOUBLE_COUNT = VERIFIED
UNIT_SEMANTICS = CONSISTENT
EMBARGO_SURFACE = NEEDS_EXPLICIT_CANONICAL_CONFIRMATION
CURRENT_EVIDENCE = NOT_CERTIFIED
```

No code or gate was changed.
