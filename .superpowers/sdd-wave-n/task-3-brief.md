# Task 3 Brief: Outcome Closure (production data_dir -> attribution -> assessment)

## Goal

Wave N P3: a single production entry that closes fill -> eval ledger ->
attribution -> learning assessment over a profile data_dir, reusing Wave L
(`assess_learning_loop`) and G1/G4. Read-only; no auto-execution.

## Files

- Modify: `src/sigforge/layer7_evolution/alpha/learning_triggers.py`
  (add `run_production_learning_closure`)
- Create: `tests/test_production_outcome_closure.py`
- SDD ledger: `task-3-brief.md` / `task-3-report.md` / `progress.md`

## Interfaces

- `run_production_learning_closure(*, data_dir, operator="ops",
  kinds=("live_alpha","paper_alpha"), max_interval_days=30, now=None)
  -> LearningLoopReport` (builds ledgers + H1 registry from the profile
  data_dir; calls `assess_learning_loop`).

## Steps

- [ ] Step 1: RED - `pytest tests/test_production_outcome_closure.py` fails.
- [ ] Step 2: Implement.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - closure + learning loop/triggers + attribution +
      shadow runtime production paths.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent P3 commit.

## Acceptance

- Seeded profile data_dir -> assessments with coverage; triggers derivable
  (full closure). Empty data_dir -> no_data.
- Read-only; no auto-execution; no new registry/ledger/persistence.
