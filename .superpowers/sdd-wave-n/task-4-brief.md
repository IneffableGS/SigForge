# Task 4 Brief: Learning Loop Driver (production data_dir)

## Goal

Wave N P4: production driver entry over a profile data_dir (reuse Wave L
`run_learning_loop_driver`) + read-only H4 action items view. On-demand /
scheduled invocation; never auto-executes lifecycle actions.

## Files

- Modify: `src/sigforge/layer7_evolution/alpha/learning_driver.py`
  (add `run_production_learning_driver`, `list_h4_action_items`)
- Create: `tests/test_production_learning_driver.py`
- SDD ledger: `task-4-brief.md` / `task-4-report.md` / `progress.md`

## Interfaces

- `run_production_learning_driver(*, data_dir, config=None, force=False,
  now=None) -> DriverRunResult` (builds ledgers + H1 registry from data_dir;
  calls the Wave L driver).
- `list_h4_action_items(*, data_dir) -> tuple[dict, ...]` (reads
  `alpha_learning_trigger` records; each item = alpha_ref/kind/created_at/
  HUMAN ACTION REQUIRED marker + H4 hint).

## Steps

- [ ] Step 1: RED - `pytest tests/test_production_learning_driver.py` fails.
- [ ] Step 2: Implement.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - driver + closure + learning loop + shadow runtime.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent P4 commit.

## Acceptance

- Production driver fail-closed (disabled/throttled -> skipped); force runs.
- H4 action items read-only with markers + hints; empty when no triggers.
- No auto-execution; no new registry/ledger/persistence.
