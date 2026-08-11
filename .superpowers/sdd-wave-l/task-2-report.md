# Task 2 Report: Lifecycle Trigger Seam + Revalidation/Retrain Trigger

## What I implemented

Created `src/sigforge/layer7_evolution/alpha/learning_triggers.py`:

- `LearningTrigger` + `TriggerRunReport` frozen dataclasses with `to_dict()`.
- `align_revalidation_due(...)` - literal reuse of S21
  `revalidation.revalidation_due(last_revalidated_at, max_interval_days, now)`.
- `build_learning_triggers(assessment, ...)` - advisory kind mapping:
  `recommend_suspend -> suspend`, `recommend_retire -> retire`,
  S21-aligned due -> `revalidate`, due + (decay_breach or unhealthy) -> `retrain`.
- `record_learning_triggers(...)` - writes advisory records into the EXISTING
  evaluation ledger (kind `alpha_learning_trigger`), payload includes
  `advisory_only=True` + operator.
- `run_learning_loop_triggers(...)` - production path: assess loop -> build
  triggers -> record -> report. No auto-execution of H4 transitions / retrain.
- CLI `alpha-learning-triggers` (`--data-dir --operator --json`) in admin.py.

## What I tested and test results

Created `tests/test_learning_triggers.py` (11 tests): healthy -> no triggers;
suspend/revalidate/retrain kind mapping; retire on rising decay; no duplicate
kinds; S21 alignment; existing-ledger recording; production path with real
ledgers; empty-ledger fail-closed; report to_dict; CLI end-to-end.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_learning_triggers.py -q --no-header`

Result: `ImportError: cannot import name 'learning_triggers'` - genuine RED.

### GREEN

Command: `python -m pytest tests/test_learning_triggers.py tests/test_learning_loop.py -q`

Result: `21 passed in 2.15s` (one test expectation corrected: decay breach +
stale validation legitimately emits suspend+revalidate+retrain; one fixture
made `validation.timestamp` consistent with `as_of`).

### Regression check

learning_triggers + learning_loop + S21 revalidation + attribution/trace/
health/decay + resolver wiring + authority binding/gate + outcome closure +
runtime seam + CLI tests -> `107 passed in 230.81s`. No regressions.

## Files changed

- `src/sigforge/layer7_evolution/alpha/learning_triggers.py` - created
- `tests/test_learning_triggers.py` - created
- `src/sigforge/cli/admin.py` - modified (alpha-learning-triggers CLI; the file
  also carries the previously-reviewed Wave K P5 `alpha-authority-readiness`
  hunk - documented boundary accommodation, both hunks ride this commit)
- SDD ledger: `task-2-brief.md` / `task-2-report.md` / `progress.md`

## Checks

- `git diff --check`: clean
- Frozen Zone: 0 contact
- canonical hashes unchanged (evaluation `734EB568`, decision_ledger
  `ECA468C5`, signals `DA8981D0`, chroma `20B4D0BB`); `data/model_governance`
  MISSING
- No new registry / persistence (existing evaluation ledger only)

## Known findings / deferred

- admin.py commit-boundary accommodation (Wave K P5 readiness CLI hunk rides
  with this commit because both hunks were uncommitted in the same file).
- Wave L Phase 3 boundary: loop driver wiring (on-demand/scheduled invocation
  of `run_learning_loop_triggers` + H4 human CLI consumption of
  `alpha_learning_trigger` records) - still no auto-execution.
