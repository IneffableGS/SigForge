# Task 1 Brief: Learning Assessment Core — Outcome → Attribution → Health/Decay

## Goal

Wave L Phase 1: build the read-only assessment core of the Closed-Loop
Outcome → Learning loop. One pure assembly that turns real ledger outcomes into
a per-alpha learning assessment (attribution + validation + H2 health + H3
decay + revalidation freshness). Advisory only - never writes, never
auto-suspends / retires / promotes.

## Files

- Create: `src/sigforge/layer7_evolution/alpha/learning_loop.py`
- Create: `tests/test_learning_loop.py` (drafted in the interrupted prior turn;
  re-verified RED before implementation)

## Interfaces

- `LearningAssessment` (frozen dataclass): alpha_ref, trades, wins, win_rate,
  total_pnl_pct, avg_pnl_pct, coverage_ratio, validation, health_state,
  health_score, decay, decay_breach, recommend_suspend, recommend_retire,
  revalidation_due, no_data, reasons + `to_dict()`.
- `LearningLoopReport` (frozen dataclass): assessments tuple, total_trades,
  coverage_ratio, unmatched_trades, no_data, reasons + `to_dict()`.
- `build_learning_assessment(*, alpha_ref, attribution=None, coverage_ratio=None,
  validation=None, decay=None, decay_threshold=0.5, decay_trend=None, as_of=None,
  revalidation_window_days=30, now=None) -> LearningAssessment`
  - Reuses H2 `build_alpha_health` and H3 `assess_alpha_decay`.
  - Fail-closed: no inputs -> `no_data=True`, health `not_scored`; missing/stale
    `as_of` -> `revalidation_due=True`.
- `assess_learning_loop(*, eval_ledger, dec_ledger, registry=None,
  alpha_refs=None, kinds=("live_alpha","paper_alpha"),
  revalidation_window_days=30, now=None) -> LearningLoopReport`
  - Reuses G4 `build_alpha_attribution` + G1 `AlphaTraceResolver` +
    `runtime_factory._validation_by_hypothesis/_validation_for`.
  - Read-only; no new registry / ledger / persistence.

## Steps

- [ ] **Step 1: Verify RED** - `pytest tests/test_learning_loop.py` fails
      (module missing).
- [ ] **Step 2: Implement** `learning_loop.py` per interfaces above.
- [ ] **Step 3: GREEN** - targeted tests pass.
- [ ] **Step 4: Regression** - production-path tests (learning_loop + alpha
      attribution/trace/health/decay/runtime resolver/authority gate).
- [ ] **Step 5: Checks** - `git diff --check`, Frozen Zone audit, canonical
      hash audit, worktree check.
- [ ] **Step 6: Commit** - independent Phase 1 commit (only Wave L files;
      Wave K files remain uncommitted per Wave K standing instruction).

## Acceptance

- Production assembly maps real ledger outcomes -> per-alpha assessment with
  correct attribution/health/decay; empty ledgers -> `no_data=True`.
- `expected_edge_bps` untouched (this is the learning loop, not authority).
- Frozen Zone 0 diff; canonical data 0 new mutation; no new registry/ledger.
