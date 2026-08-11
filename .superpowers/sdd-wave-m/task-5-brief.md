# Task 5 Brief: Production Alpha Combination Readiness Gate (Wave M final)

## Goal

Wave M Phase 5: read-only readiness gate reusing the Wave K layered pattern
(TECHNICAL / EVIDENCE / OPERATIONAL / PRODUCTION ENABLEMENT). Default = current
system reality -> Production Enablement BLOCKED. Never auto-enables / promotes /
goes live / changes integration_mode; never creates or derives
`expected_edge_bps`; combined_score never becomes an edge.

## Files

- Create: `src/sigforge/layer7_evolution/alpha/combination_readiness.py`
- Modify: `src/sigforge/cli/admin.py` (`alpha-combination-readiness` read-only
  CLI; file is clean at HEAD)
- Create: `tests/test_combination_readiness.py`
- SDD ledger: `task-5-brief.md` / `task-5-report.md` / `progress.md`

## Interfaces

- `CombinationReadinessReport` (frozen dataclass): technically_ready,
  evidence_ready, operationally_ready, production_enablement_ready,
  combination_evidence (dict), evidence_source, multi_alpha_count,
  human_approved, integration_mode, reasons + `to_dict()` (NO
  expected_edge_bps fields).
- `evaluate_combination_readiness(*, combination_core_ok=False,
  decision_context_ok=False, weight_wiring_ok=False, comparison_ok=False,
  evidence_present=False, evidence_source="none", multi_alpha_count=0,
  min_evidence_alphas=2, human_approved=False, integration_mode="audit_only")`:
  - TECHNICAL = all four phase flags
  - EVIDENCE = TECHNICAL and evidence_source == "real_validated" and
    evidence_present and multi_alpha_count >= min_evidence_alphas
  - OPERATIONAL = EVIDENCE and human_approved and integration_mode == "enhance"
  - PRODUCTION = OPERATIONAL (fail-closed; BLOCKED reason otherwise)
- CLI `alpha-combination-readiness` (--evidence-source --multi-alpha-count
  --approved --integration-mode --json; defaults = current reality ->
  PRODUCTION BLOCKED).

## Steps

- [ ] Step 1: RED - `pytest tests/test_combination_readiness.py` fails.
- [ ] Step 2: Implement.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - readiness + combination/comparison/weights/context +
      Wave K authority readiness + learning + orchestrator production paths.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent Phase 5 commit.

## Acceptance

- Default (current system) -> TECHNICAL ready, EVIDENCE/OPERATIONAL/PRODUCTION
  BLOCKED.
- No expected_edge_bps anywhere; combined_score never converted to edge.
- Wave M formal closure = P1-P4 technically complete + Phase 5 gate delivered
  (production enablement intentionally BLOCKED); no auto-enable.
