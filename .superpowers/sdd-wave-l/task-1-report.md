# Task 1 Report: Learning Assessment Core — Outcome → Attribution → Health/Decay

## What I implemented

Created `src/sigforge/layer7_evolution/alpha/learning_loop.py` (read-only
Closed-Loop Outcome → Learning assessment core):

- `LearningAssessment` + `LearningLoopReport` frozen dataclasses with
  `to_dict()`.
- `build_learning_assessment(...)` - pure per-alpha assembly reusing H2
  `build_alpha_health` and H3 `assess_alpha_decay`; fail-closed on missing
  evidence (`no_data=True`, health `not_scored`); missing/stale `as_of` ->
  `revalidation_due=True`.
- `assess_learning_loop(...)` - production assembly reusing G4
  `build_alpha_attribution`, G1 `AlphaTraceResolver`, H1 registry and
  `runtime_factory._validation_by_hypothesis/_validation_for`.

One additive fix in `runtime_factory.py`: `_validation_for` key whitelist now
includes `timestamp` (needed by the loop's revalidation freshness check). That
file also carries uncommitted Wave K changes, so this line will ride with the
Wave K commit boundary (documented cross-phase dependency).

## What I tested and test results

Created `tests/test_learning_loop.py` (10 tests): pure assessment fields /
fail-closed no-data / decay breach suspend / rising retire / stale + missing
as_of revalidation / to_dict / production-path ledger assembly / empty-ledger
no_data / report to_dict.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_learning_loop.py -q --no-header`

Result: `ImportError: cannot import name 'learning_loop'` (module missing) -
collection error, genuine RED.

### GREEN

Command: `python -m pytest tests/test_learning_loop.py -q --no-header`

Result: `10 passed in 1.34s` (after adding `timestamp` to the
`runtime_factory._validation_for` whitelist so `as_of` propagates).

### Regression check

`tests/test_learning_loop.py test_alpha_attribution.py test_alpha_trace_resolver.py
test_alpha_health.py test_alpha_decay.py test_alpha_runtime_resolver_wiring.py
test_alpha_authority_binding.py test_alpha_gate_authority.py
test_alpha_outcome_closure.py test_alpha_runtime_seam.py`
→ `72 passed in 234.35s`. No regressions in attribution / health / decay /
resolver / authority consumers of the shared provider.

## Files changed

- `src/sigforge/layer7_evolution/alpha/learning_loop.py` - created
- `tests/test_learning_loop.py` - created
- `src/sigforge/layer7_evolution/alpha/runtime_factory.py` - modified (add
  `timestamp` to `_validation_for` whitelist; rides with Wave K commit)
- `.superpowers/sdd-wave-l/task-1-brief.md` + `task-1-report.md` +
  `progress.md` - SDD ledger

## Checks

- `git diff --check`: clean
- Frozen Zone: 0 contact (no layer5_execution / small_live / soak_demo /
  binance_env / secrets / live_preflight / credentials)
- canonical hashes unchanged: evaluation `734EB568`, decision_ledger
  `ECA468C5`, signals `DA8981D0`, chroma `20B4D0BB`; `data/model_governance`
  MISSING
- No new registry / ledger / persistence

## Known findings / deferred

- `runtime_factory.py` carries both Wave K (uncommitted) and this task's
  one-line change; the Wave L Phase 1 commit intentionally excludes it to keep
  commit boundaries independent.
- Wave L Phase 2 boundary: lifecycle trigger seam (advisory trigger records
  into the EXISTING evaluation ledger + read-only CLI) + revalidation/retrain
  trigger integration; still no auto-execution.
