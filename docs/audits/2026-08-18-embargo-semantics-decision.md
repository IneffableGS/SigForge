# Embargo Semantics Decision

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `f05ede3`

## Decision

```text
CANONICAL_PRODUCTION_RESEARCH_CONTRACT = embargo/step = 6 bars, purge = 26 bars
NO_BEHAVIOR_CHANGE = TRUE
```

## Trace

`research_pipeline.run_chunked_walkforward`:

```text
purge_gap = 26
embargo_bars = 6
test_indices = range(min_train_samples, n - horizon, embargo_bars)
```

`evidence_pipeline.run_walkforward_oos`:

```text
purge_gap = 26
embargo_pct = 0.0
step = 6
walkforward_oos_indices(..., step=step)
```

Both produce one test point every 6 bars, so the production OOS samples are
non-overlapping 6h prediction windows. The `embargo_pct` parameter in
`purged_cv` is a separate percentage-based mechanism that the research pipeline
does not use.

## Conclusion

The previous audit flag was a naming/documentation drift, not a statistical
contract divergence:

```text
embargo_bars (research_pipeline) == step (evidence_pipeline) == 6
```

No production behavior was changed.

## Locking Test

`tests/test_embargo_semantics.py` asserts:

```text
walk-forward step = 6
train_end <= test_index - 26
```

This prevents future silent drift of the canonical production research
sampling/purge semantics.
