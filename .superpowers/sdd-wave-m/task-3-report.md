# Task 3 Report: Regime / Weight Wiring for Multi-Alpha Combination

## What I implemented

- Created `combination_weights.py`: `WeightResolution` + 
  `resolve_combination_weights(signals, regime, explicit_weights, alpha_scores,
  route_config, alpha_ref_family)`:
  - explicit weights valid -> `explicit` (highest priority)
  - explicit invalid -> `invalid_explicit` (fail-closed, no silent fallback)
  - else regime + alpha_scores + alpha_ref_family -> `route_alpha_by_regime`
    family weights mapped to alpha_refs; full coverage -> `regime`
  - else -> `none` (safe equal default); routing exceptions -> `none`
- Modified `combination.py`:
  - `AlphaCombination` gains `weight_source: str = "equal"` (additive; Phase 1
    tests unaffected); `combine_alpha_signals(..., weight_source="equal")` and
    `attach_combination_to_state(..., weight_source="equal")` pass it through.
  - Added `attach_routed_combination_to_state(...)`: `invalid_explicit` ->
    `state["alpha_combination"]=None`; otherwise attach with resolved weights +
    source (explicit/regime/equal).
- Modified `orchestrator.py`: uses `attach_routed_combination_to_state`; with no
  sources the behavior is identical to Phase 2 (equal weights).

## What I tested and test results

Created `tests/test_alpha_combination_weights.py` (13 tests): explicit priority
over regime; explicit invalid (negative / partial) -> invalid_explicit; no
regime -> safe equal; regime mapping (funding weight > orderbook); no family
map / partial coverage / routing error -> safe equal; routed attach
invalid_explicit blocks; routed attach regime weights applied; routed default
equal; weight_source in to_dict; combine with regime source.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_alpha_combination_weights.py -q`

Result: `ImportError: cannot import name 'combination_weights'` - genuine RED.

### GREEN

Command: `python -m pytest tests/test_alpha_combination_weights.py
tests/test_alpha_combination_context.py tests/test_alpha_combination.py -q`

Result: `37 passed in 50.95s` (one test fixture fix: routing-error test uses a
score object that raises on attribute access, so the exception is caught inside
resolve).

### Regression check

weights + combination + context + runtime seam + resolver wiring + authority
binding/gate + learning loop/driver/triggers + outcome closure + decision
orchestrator/integration + production alpha runtime -> `123 passed`. Default
path byte-equivalence re-verified.

## Files changed

- `src/sigforge/layer7_evolution/alpha/combination_weights.py` - created
- `src/sigforge/layer7_evolution/alpha/combination.py` - modified (weight_source
  + routed attach)
- `src/sigforge/layer4_decision/orchestrator.py` - modified (routed attach call)
- `tests/test_alpha_combination_weights.py` - created
- SDD ledger: `task-3-brief.md` / `task-3-report.md` / `progress.md`

## Checks

- `git diff --check`: clean
- Frozen Zone: 0 contact
- canonical hashes unchanged (evaluation `734EB568`, decision_ledger
  `ECA468C5`, signals `DA8981D0`, chroma `20B4D0BB`); `data/model_governance`
  MISSING
- No new registry/ledger/persistence; no expected_edge_bps; combined_score
  never wired to AlphaGate/direction/size/symbol/execution; no
  portfolio/L5 contact

## Known findings / deferred

- Production wiring of a real `alpha_scores` source (ShadowEvaluationPipeline
  AlphaScoreSet) into the routed attach is left to the caller/Phase 4+; the
  seam + production-path tests prove the wiring contract. Wave M Phase 4
  boundary: shadow-vs-combined comparison - NOT started.
