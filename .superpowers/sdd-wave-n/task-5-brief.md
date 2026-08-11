# Task 5 Brief: Runtime Enablement Readiness Gate (Wave N final)

## Goal

Wave N P5: layered readiness gate (reuse Wave K/M pattern) for the SHADOW
runtime enablement. TECHNICAL (P1-P4) / EVIDENCE (real production outcomes) /
OPERATIONAL (human approval + profile flag) / SHADOW RUNTIME ENABLEMENT.
**Production Decision Authority must remain explicitly BLOCKED.**

## Files

- Create: `src/sigforge/layer7_evolution/alpha/runtime_readiness.py`
- Modify: `src/sigforge/cli/admin.py` (`alpha-runtime-readiness` read-only CLI)
- Create: `tests/test_runtime_readiness.py`
- SDD ledger: `task-5-brief.md` / `task-5-report.md` / `progress.md`

## Interfaces

- `RuntimeEnablementReadinessReport` (frozen dataclass): technically_ready /
  evidence_ready / operationally_ready / shadow_runtime_enablement_ready /
  decision_authority_enabled (always False) / runtime_evidence /
  evidence_source / production_outcomes / human_approved / profile_enabled /
  integration_mode / reasons + `to_dict()` (no expected_edge_bps fields).
- `evaluate_runtime_enablement_readiness(*, provider_ok=False,
  shadow_runtime_ok=False, outcome_closure_ok=False, learning_driver_ok=False,
  evidence_source="none", production_outcomes=0, min_outcomes=1,
  human_approved=False, profile_enabled=False, integration_mode="audit_only")`.
- CLI `alpha-runtime-readiness` (--evidence-source --production-outcomes
  --approved --profile-enabled --json; defaults = current reality -> BLOCKED).

## Steps

- [ ] Step 1: RED - `pytest tests/test_runtime_readiness.py` fails.
- [ ] Step 2: Implement + CLI.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - Wave N full chain (P1-P5) + Wave K/M readiness +
      learning + shadow runtime.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent P5 commit (Wave N final).

## Acceptance

- Default -> TECHNICAL ready, EVIDENCE/OPERATIONAL/SHADOW ENABLEMENT BLOCKED;
  decision authority always BLOCKED.
- No expected_edge_bps; no auto-enable; no Frozen contact.
