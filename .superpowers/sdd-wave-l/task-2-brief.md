# Task 2 Brief: Lifecycle Trigger Seam + Revalidation/Retrain Trigger

## Goal

Wave L Phase 2: turn the advisory `LearningAssessment` (Phase 1) into advisory
lifecycle / revalidation / retrain triggers. Records go to the EXISTING
evaluation ledger (kind `alpha_learning_trigger`) for H4 human consumption.
Never auto-suspends / retires / promotes / retrains.

## Files

- Create: `src/sigforge/layer7_evolution/alpha/learning_triggers.py`
- Create: `tests/test_learning_triggers.py`
- Modify: `src/sigforge/cli/admin.py` (add `alpha-learning-triggers` read-only
  command)
- SDD ledger: `task-2-brief.md` / `task-2-report.md` / `progress.md`

## Interfaces

- `LearningTrigger` (frozen dataclass): alpha_ref, kind
  (`suspend|retire|revalidate|retrain`), advisory_only=True, created_at,
  assessment (dict evidence), operator + `to_dict()`.
- `TriggerRunReport` (frozen dataclass): triggers tuple, recorded_ids,
  total_trades, coverage_ratio, no_data, reasons + `to_dict()`.
- `align_revalidation_due(*, as_of, max_interval_days=30, now=None) -> bool`:
  literal reuse of S21 `revalidation.revalidation_due`.
- `build_learning_triggers(assessment, *, max_interval_days=30, now=None)`
  -> tuple[LearningTrigger, ...]:
  - `recommend_suspend` -> `suspend`; `recommend_retire` -> `retire`
  - S21-aligned due -> `revalidate`
  - due AND (decay_breach OR health in marginal/unhealthy) -> `retrain`
  - no duplicate kinds per alpha.
- `record_learning_triggers(eval_ledger, triggers, *, trace_id="learning-loop",
  symbol="", operator="ops") -> tuple[int, ...]` (existing ledger, kind
  `alpha_learning_trigger`).
- `run_learning_loop_triggers(*, eval_ledger, dec_ledger, registry=None,
  alpha_refs=None, kinds=("live_alpha","paper_alpha"), operator="ops",
  trace_id="learning-loop", now=None, max_interval_days=30) -> TriggerRunReport`.
- CLI `alpha-learning-triggers` (`--data-dir --operator --json`).

## Steps

- [ ] Step 1: RED - `pytest tests/test_learning_triggers.py` fails.
- [ ] Step 2: Implement `learning_triggers.py`.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - learning_loop + attribution/trace/health/decay/
      S21 revalidation + CLI regression.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent Phase 2 commit (Wave L files only).

## Acceptance

- Advisory-only: triggers never execute H4 transitions or retraining.
- No new registry / persistence (existing evaluation ledger only).
- S21 revalidation freshness semantics reused verbatim.
- Frozen Zone 0 diff; canonical data 0 new mutation.
