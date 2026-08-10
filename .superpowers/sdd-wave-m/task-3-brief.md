# Task 3 Brief: Regime / Weight Wiring for Multi-Alpha Combination

## Goal

Wave M Phase 3: wire weight sources into the combination seam. Priority:
explicit weights > regime routing (`route_alpha_by_regime`) > safe equal
default. Fail-closed and observable via a `weight_source` field. No
`expected_edge_bps`; no AlphaGate/direction/size/symbol/execution/portfolio/L5
contact; no registry/ledger/persistence.

## Files

- Create: `src/sigforge/layer7_evolution/alpha/combination_weights.py`
  (`WeightResolution` + `resolve_combination_weights`)
- Modify: `src/sigforge/layer7_evolution/alpha/combination.py`
  (add optional `weight_source` to AlphaCombination / combine / attach;
  add `attach_routed_combination_to_state`)
- Modify: `src/sigforge/layer4_decision/orchestrator.py`
  (call routed attach; default path behavior identical)
- Create: `tests/test_alpha_combination_weights.py`
- SDD ledger: `task-3-brief.md` / `task-3-report.md` / `progress.md`

## Interfaces

- `WeightResolution(weights: dict | None, source: str, reasons: tuple)`:
  source in `explicit | regime | none | invalid_explicit`.
- `resolve_combination_weights(*, signals, regime="", explicit_weights=None,
  alpha_scores=None, route_config=None, alpha_ref_family=None)`:
  - explicit present + valid -> `explicit` (highest priority)
  - explicit invalid -> `invalid_explicit` (fail-closed, no silent fallback)
  - else regime + alpha_scores + alpha_ref_family -> `route_alpha_by_regime`
    -> family weights mapped to alpha_refs; full coverage -> `regime`
  - else -> `none` (safe equal default)
- `combine_alpha_signals(..., weight_source="equal")` / `AlphaCombination`
  gains `weight_source: str = "equal"` (additive, Phase 1 tests unaffected).
- `attach_routed_combination_to_state(state, *, regime="", explicit_weights=None,
  alpha_scores=None, route_config=None, alpha_ref_family=None)`:
  `invalid_explicit` -> `state["alpha_combination"]=None`; otherwise attach with
  resolved weights + source.

## Steps

- [ ] Step 1: RED - `pytest tests/test_alpha_combination_weights.py` fails.
- [ ] Step 2: Implement.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - weights + combination/context + orchestrator +
      runtime seam + authority + learning production paths.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent Phase 3 commit.

## Acceptance

- Weight priority explicit > regime > equal is tested and observable
  (`weight_source`).
- No regime / no valid weights -> safe equal default (still combined).
- Invalid explicit weights -> blocked (no silent fallback).
- `alpha_provider=None` / default path behavior equivalent (routed attach with
  no source == Phase 2 equal behavior).
