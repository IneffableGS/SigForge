# Task 4 Report: Learning Loop Driver (production data_dir) + H4 action items

## What I implemented

Modified `learning_driver.py`:
- `run_production_learning_driver(*, data_dir, config=None, force=False,
  now=None) -> DriverRunResult` - builds the profile ledgers + H1 registry
  from data_dir and delegates to the Wave L driver (fail-closed enabled /
  throttle / force).
- `list_h4_action_items(*, data_dir) -> tuple[dict, ...]` - read-only H4 action
  items from existing `alpha_learning_trigger` records (marker
  HUMAN ACTION REQUIRED + hint).

## What I tested and test results

Created `tests/test_production_learning_driver.py` (5 tests): disabled skips;
force runs + records; enabled + throttled; H4 action items read-only with
markers/hints; empty -> ().

## TDD Evidence

### RED

Command: `python -m pytest tests/test_production_learning_driver.py -q`

Result: `ImportError: cannot import name 'run_production_learning_driver'` -
genuine RED.

### GREEN

Command: `python -m pytest tests/test_production_learning_driver.py
tests/test_learning_loop_driver.py tests/test_production_outcome_closure.py -q`

Result: `21 passed in 2.96s`.

### Regression check

driver + closure + learning loop/triggers + shadow runtime + provider ->
`53 passed`.

## Files changed

- `src/sigforge/layer7_evolution/alpha/learning_driver.py` - modified
- `tests/test_production_learning_driver.py` - created
- SDD ledger: `task-4-brief.md` / `task-4-report.md` / `progress.md`

## Checks

- `git diff --check`: clean; Frozen Zone: 0 contact
- canonical hashes unchanged; `data/model_governance` MISSING
- No auto-execution; no new registry/ledger/persistence
