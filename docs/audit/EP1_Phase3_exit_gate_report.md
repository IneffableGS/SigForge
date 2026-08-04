# EP1 Phase 3 Exit Gate Report - Production Wiring

> **Run:** 2026-08-04T17:16:17.987297+00:00; **Status:** PASS
> **Basis:** migration-impact ?4 Phase 3.2 ? Issue Breakdown E-1..E-4 ? ADR-0506 v0.2
> **Fixture:** seed=42 ? factor panel (220ts x 10sym, trending) + reference window_returns ? signal store (200 daily buckets, 500 signals)

## 1. E-1 factor closed loop (parity verdicts)

- checks: {'funding_passed': True, 'funding_ic_matches_baseline': True, 'funding_lifecycle_passed': True, 'noise_killed': True, 'noise_lifecycle_killed': True, 'evidence_recorded': True}
- **Result:** PASS

## 2. E-2 signal closed loop (per-bucket IC -> non-backlog)

- checks: {'signal_passed_non_backlog': True, 'sample_n_bucket_count': True, 'wr_source_signal': True, 'lifecycle_passed': True, 'evidence_recorded': True}
- **Result:** PASS

## 3. E-4 determinism (two fresh assemblies, identical assertion dicts)

- identical: True
- **Result:** PASS

## 4. EP1 targeted pytest set

- {'ok': True, 'summary': ['49 passed in 66.80s (0:01:06)'], 'rc': 0}
- **Result:** PASS

## 5. A2 / B1 / B2 / B3 / B4 / B5 exit gates (subprocess; E-3 zero-change boundary)

- {'ok': True, 'gates': {'a2_exit_gate': {'rc': 0, 'green': True}, 'b1_exit_gate': {'rc': 0, 'green': True}, 'b2_exit_gate': {'rc': 0, 'green': True}, 'b3_exit_gate': {'rc': 0, 'green': True}, 'b4_exit_gate': {'rc': 0, 'green': True}, 'b5_exit_gate': {'rc': 0, 'green': True}}}
- **Result:** PASS

## Overall: EP1 PHASE 3 EXIT GATE: PASS
