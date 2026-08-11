# Task 3 Report: Loop Driver Wiring + H4 Human Consumption Entry

## What I implemented

Created `src/sigforge/layer7_evolution/alpha/learning_driver.py`:

- `LearningLoopDriverConfig` (enabled=False, min_interval_sec=3600, operator,
  kinds, max_interval_days, trace_id).
- `DriverRunResult` + `to_dict()`.
- `run_learning_loop_driver(...)` - fail-closed enable + throttle guard:
  disabled -> skipped; throttled (recent `alpha_learning_trigger` record
  within min_interval_sec) -> skipped; else runs
  `run_learning_loop_triggers`. `force=True` is the explicit operator override.
- `h4_action_hint(kind, alpha_ref)` - advisory H4/S21 command hints (never
  executes).
- `HUMAN_ACTION_REQUIRED` marker for status output.

Modified `src/sigforge/cli/admin.py`:
- `alpha-learning-triggers [run|status]` (action defaults to `run`, so Phase 2
  behavior/shape is unchanged).
- `run` = operator on-demand driver call (force=True; advisory-only).
- `status` = read existing `alpha_learning_trigger` records, mark each
  `HUMAN ACTION REQUIRED`, attach H4 hint.

Modified `src/sigforge/layer7_evolution/alpha/learning_loop.py`:
- Decoupled from uncommitted `runtime_factory._validation_*` private imports:
  local `_validation_by_hypothesis` / `_validation_for` helpers now include
  `timestamp`, fixing a latent gap in the committed state (freshness check no
  longer depends on an uncommitted runtime_factory line). Same semantics.

## What I tested and test results

Created `tests/test_learning_loop_driver.py` (11 tests): disabled fail-closed;
force override; enabled run; throttle skip + force bypass; empty-ledger no-data
run; H4 hint mapping for all kinds; DriverRunResult to_dict; CLI status
marks HUMAN ACTION REQUIRED; CLI run default shape unchanged.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_learning_loop_driver.py -q --no-header`

Result: `ImportError: cannot import name 'learning_driver'` - genuine RED.

### GREEN

Command: `python -m pytest tests/test_learning_loop_driver.py
tests/test_learning_triggers.py tests/test_learning_loop.py -q`

Result: `33 passed in 3.20s`.

### Regression check

driver + triggers + loop + S21 revalidation + attribution/trace/health/decay +
resolver wiring + authority binding/gate + outcome closure + runtime seam +
CLI tests -> `119 passed in 209.19s`. No regressions (incl. learning_loop
decoupling refactor).

## Files changed

- `src/sigforge/layer7_evolution/alpha/learning_driver.py` - created
- `src/sigforge/layer7_evolution/alpha/learning_loop.py` - modified (decoupling)
- `src/sigforge/cli/admin.py` - modified (action run/status + H4 status view)
- `tests/test_learning_loop_driver.py` - created
- SDD ledger: `task-3-brief.md` / `task-3-report.md` / `progress.md`

## Checks

- `git diff --check`: clean
- Frozen Zone: 0 contact
- canonical hashes unchanged (evaluation `734EB568`, decision_ledger
  `ECA468C5`, signals `DA8981D0`, chroma `20B4D0BB`); `data/model_governance`
  MISSING
- Wave K uncommitted files (decision_pipeline.py / factory.py /
  runtime_factory.py / authority.py / authority_comparison.py /
  readiness_authority.py / test_alpha_authority*.py / test_alpha_gate_authority.py)
  were NOT staged in this commit.
- No new registry / persistence (throttle marker derived from existing
  `alpha_learning_trigger` records in the evaluation ledger).

## Known findings / deferred

- Wave L Phase 4 boundary (proposal, NOT started): H4 human CLI consumption of
  advisory triggers is already displayable; Phase 4 could add a
  human-confirmed mapping (e.g., `alpha-lifecycle` acceptance of the
  `alpha_learning_trigger` id) - still fully manual. No auto-execution.
