# Task 2 Report: Decision Context Seam — AlphaCombination → DecisionState

## What I implemented

- `combination.py`: added `attach_combination_to_state(state, *, regime="",
  weights=None)` - no signals -> state unchanged; combined ->
  `state["alpha_combination"] = combination.to_dict()`; blocked -> None.
  Never produces/derives `expected_edge_bps`.
- `layer4_decision/state.py`: `DecisionState` TypedDict gains
  `alpha_combination: dict | None` (total=False -> optional).
- `layer4_decision/orchestrator.py`: after the alpha attach block, when
  `state["alpha_signals"]` is present, calls the helper with the resolved
  `regime`. Default path (no provider / no signals) untouched.

## What I tested and test results

Created `tests/test_alpha_combination_context.py` (6 tests): no signals ->
state unchanged; combined attached without edge fields; blocked -> None with
other fields untouched; helper matches pure `combine_alpha_signals`; production
path (provider) attaches combined context; default path has no
`alpha_combination` / `alpha_signals` keys.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_alpha_combination_context.py -q`

Result: `ImportError: cannot import name 'attach_combination_to_state'` -
genuine RED.

### GREEN

Command: `python -m pytest tests/test_alpha_combination_context.py
tests/test_alpha_combination.py -q`

Result: `24 passed in 62.66s`.

### Regression check

combination context + combination + runtime seam + resolver wiring + authority
binding/gate + learning loop/driver/triggers + outcome closure + decision
orchestrator/integration + production alpha runtime -> `110 passed`. Default
path byte-equivalence re-verified (`test_analyze_default_equivalence_with_provider_none`).

## Files changed

- `src/sigforge/layer7_evolution/alpha/combination.py` - modified (helper)
- `src/sigforge/layer4_decision/state.py` - modified (optional field)
- `src/sigforge/layer4_decision/orchestrator.py` - modified (advisory attach)
- `tests/test_alpha_combination_context.py` - created
- SDD ledger: `task-2-brief.md` / `task-2-report.md` / `progress.md`

## Checks

- `git diff --check`: clean
- Frozen Zone: 0 contact
- canonical hashes unchanged (evaluation `734EB568`, decision_ledger
  `ECA468C5`, signals `DA8981D0`, chroma `20B4D0BB`); `data/model_governance`
  MISSING
- No new registry/ledger/persistence; TradeIntent direction/size/symbol
  untouched; no AlphaGate edge / portfolio / execution / L5 contact

## Known findings / deferred

- Wave M Phase 3 boundary: regime / explicit weight wiring into the
  combination (weights source) + production-path evidence - NOT started.
