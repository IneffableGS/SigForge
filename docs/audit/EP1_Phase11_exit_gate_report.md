# EP1 Phase 11 Claim Gate

> **Run:** 2026-08-04T23:46:47.285475+00:00 · **Branch:** codex/ep1-phase11-claim-gate · **Status:** PASS

## Assertions

| # | Assertion | Result | Detail |
|---|---|---|---|
| 1 | claim_policy_defaults_frozen | PASS | sample_n_min=200 ic_ir_min=0.3 min_oos_cycles=3 version=claim_policy_v1 |
| 2 | and_hard_gates | PASS | gate_ok=True gate_bad=False |
| 3 | zero_write | PASS | rows before=1 after=1 |
| 4 | real_prov_phase10_passes | PASS | type=ClaimEvidenceSet |
| 5 | real_prov_synthetic_rejected | PASS | reason=real_provenance_missing |
| 6 | hg4_dry_run_insufficient | PASS | {"H-R1": {"status": "INSUFFICIENT", "reason": "insufficient_oos_cycles"}, "H-R2": {"status": "INSUFFICIENT", "reason": "insufficient_oos_cycles"}, "H-R3": {"status": "INSUFFICIENT", "reason": "insufficient_oos_cycles"}} |
| 7 | injected_evidence_rejected | PASS | reason=injected_evidence_only |
| 8 | cli_help | PASS | rc=0 |
| 9 | existing_gates_regression | PASS | rc=0 tail=  1_e1_factor_closed_loop: OK
  2_e2_signal_closed_loop: OK
  3_determinism: OK
  4_ep1_targeted: OK
  5_six_gates: OK

EP1 PHASE 3 EXIT GATE: PASS
report: D:\SigForge\docs\audit\EP1_Phase3_exit_gate_report.md
json: data\ep1_phase3_exit_gate\exit_report.json
 |
| 10 | a2_real1_readonly_cycle_check | PASS | {"passed": true, "cycle2_total": 5, "note": "observation only; never an Alpha Validity claim (A2-REAL-1)"} |
| 11 | hr_c2_present | PASS | ClaimVerdict is a claim-plane audit result only. It does not automatically conve |
| 12 | hg1_label_provenance_guard | PASS | label_provenance_incomplete wired to regime claim types + label store verification (HG-1) |
| 13 | hg2_never_reads_is_oos | PASS | hits=[] |
| 14 | hg3_no_pooling_api | PASS | pool_names=[] |
| 15 | hg4_historical_zero_change | PASS | phase10 ledgers byte-identical across the gate run |
| 16 | terminal_hypothesis_never_clamed | PASS | status=NOT_CLAIMED reason=terminal_hypothesis |
| 17 | claim_evidence_and_freeze_guards | PASS | no_submission=missing_claim_evidence with_submission=CLAIMED |
| 18 | claim_tests | PASS | 58 passed in 16.22s |

## Phase 10 Real Dry-Run (HG-4)

| Hypothesis | status | reason |
|---|---|---|
| H-R1 | INSUFFICIENT | insufficient_oos_cycles |
| H-R2 | INSUFFICIENT | insufficient_oos_cycles |
| H-R3 | INSUFFICIENT | insufficient_oos_cycles |

ClaimVerdict is a claim-plane audit result only. It does not automatically convert Real-Market Measurement Acceptance, gate passed/validated, or cycle check PASS into Alpha Validity (HR-C2).

Phase 11 Claim Gate PASS; Alpha Validity remains NOT CLAIMED; Phase 10 real dry-run stays INSUFFICIENT(insufficient_oos_cycles) and historical evidence was not modified (HG-4).
