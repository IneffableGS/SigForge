# Task 3 Brief: Loop Driver Wiring + H4 Human Consumption Entry

## Goal

Wave L Phase 3: controlled on-demand/scheduled invocation entry for
`run_learning_loop_triggers()` + an `alpha-learning-triggers status` view that
reads existing `alpha_learning_trigger` advisory records and marks them
**HUMAN ACTION REQUIRED**. Strictly advisory-only - no auto
suspend/retire/promote/retrain.

## Files

- Create: `src/sigforge/layer7_evolution/alpha/learning_driver.py`
- Create: `tests/test_learning_loop_driver.py`
- Modify: `src/sigforge/cli/admin.py` (`alpha-learning-triggers` gains
  `action` = run|status; status shows HUMAN ACTION REQUIRED + H4 hints)
- Modify: `src/sigforge/layer7_evolution/alpha/learning_loop.py` (decouple from
  uncommitted `runtime_factory._validation_*` private imports - local helpers
  incl. `timestamp`; fixes latent committed-state freshness gap)
- SDD ledger: `task-3-brief.md` / `task-3-report.md` / `progress.md`

## Interfaces

- `LearningLoopDriverConfig` (frozen dataclass): enabled=False,
  min_interval_sec=3600.0, operator="ops", kinds=("live_alpha","paper_alpha"),
  max_interval_days=30, trace_id="learning-loop".
- `DriverRunResult` (frozen dataclass): skipped, reason,
  report: TriggerRunReport | None + `to_dict()`.
- `run_learning_loop_driver(*, eval_ledger, dec_ledger, registry=None,
  config=None, force=False, now=None) -> DriverRunResult`:
  - not enabled and not force -> skipped (fail-closed)
  - throttled (recent `alpha_learning_trigger` record within min_interval_sec)
    and not force -> skipped
  - else runs `run_learning_loop_triggers`.
- `h4_action_hint(kind, alpha_ref="<alpha_ref>") -> str` - advisory H4/S21
  command hints (never executes).
- CLI: `alpha-learning-triggers [run|status]` - run = operator on-demand driver
  call (force); status = read existing advisory records with HUMAN ACTION
  REQUIRED markers.

## Steps

- [ ] Step 1: RED - `pytest tests/test_learning_loop_driver.py` fails.
- [ ] Step 2: Implement driver + CLI + learning_loop decoupling.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - learning loop/triggers/driver + S21 revalidation +
      CLI + alpha production paths.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree (Wave K
      uncommitted files must not be staged).
- [ ] Step 6: Commit - independent Phase 3 commit (Wave L files + admin.py
      which is clean at HEAD).

## Acceptance

- Driver fail-closed when disabled; throttle guard without new persistence
  (last-run derived from existing `alpha_learning_trigger` records).
- Status output marks advisory records HUMAN ACTION REQUIRED with H4 hints.
- No auto suspend/retire/promote/retrain; no new registry/persistence.
- Frozen Zone 0 diff; canonical 0 new mutation; Wave K files untouched.
