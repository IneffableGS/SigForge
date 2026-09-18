# PHASE 2 REPORT — Strategy Execution Contract (ARCH-RESET Option A)

## 1. Objective

Formalize the Option A chain as a code-level, test-level contract:

`Certified Candidate → StrategyDecision → StrategyIntentResolver → Strategy TradeIntent → (Phase 3 wiring) → ExecutionPipeline`

with fail-closed provenance and explicit authority ownership.

## 2. Baseline

- HEAD `e3bf715a25bba1b21e29080193a45e7120312fbc`, branch `master`, working tree unchanged from Phase 1 T_end (23 modified + 100 untracked) before this phase.
- Frozen Zone diff = 0 (verified via `git status --porcelain` on frozen paths and `sigforge.governance check`: `frozen_zone_integrity: 144 pre-existing findings`, unchanged count).
- `CERTIFIED_CANDIDATE = NONE`; the only `certification_decision.json` (`docs/audits/2026-08-27-h-xsec-official-evidence/`) has `final_state = NOT_CERTIFIED`, `execution_blocked = true`, `real_trading_eligible = false`.
- FACT: the contract machinery was already committed at HEAD (`242a356` StrategyEngine sole intent producer; `def2f60` single certification decision authority; `e3bf715` canonical qualification result) under approved DEC-CERTAUTH-2026-09-16 and HG-QR gates.

## 3. Changes

1. `src/sigforge/application/strategy_engine/strategy_intent_resolver.py`
   - `resolve()` now consumes the canonical `ProvenanceVerdict` directly instead of the boolean wrapper; fail-closed on `not verdict.ok` (unchanged behavior, verified identity preserved).
   - The OPEN decision is stamped with `certification_id = verdict.decision_id` (frozen dataclass replace; no mutation).
2. `src/sigforge/application/strategy_engine/intent_adapter.py`
   - `strategy_source` gains `certification_id` and `certification_decision_fingerprint` (additive keys; no consumer breaks; TradeIntent schema unchanged).
3. Tests: `tests/test_strategy_intent_resolver.py`, `tests/test_trade_service_candidate_e2e.py` assert the certification identity lands on the intent.
4. Governance: `docs/governance/CHANGE-LEDGER.md` CHG-2026-09-026 appended (append-only).

NOT changed: Frozen Zone, layer5_execution, Policy/Risk/HITL semantics, thresholds, certification authority, pilot/experiment channels.

## 4. Architecture Effect

- Strategy Intent Authority = CERTIFIED STRATEGY / StrategyEngine via `StrategyIntentResolver.resolve` (sole bridge; FACT: `src/sigforge/application/strategy_engine/strategy_intent_resolver.py:37`).
- Execution Authority = ExecutionPipeline / Policy / Risk / HITL / OMS (unchanged; Frozen Zone untouched).
- Reverse chain now provable from the intent artifact alone: `TradeIntent.strategy_source{candidate_id, certification_id, certification_decision_fingerprint, evidence_id, model_version, feature_version, edge/CI, regime, horizon}` → `DecisionStore.get(certification_id)` → `CertificationDecision` (fingerprint-recomputed, evidence_fingerprint-matched) → qualification/evidence refs.
- Still owned by Phase 3: the production caller that submits the resolved Strategy TradeIntent into `ExecutionPipeline.propose()` (currently `trade_service` reads `intent_handler.last_proposal`; classified in Phase 1 finding #6/#10 and re-verified this phase).

## 5. Tests

- Targeted (after change): `tests/test_strategy_intent_resolver.py tests/test_strategy_intent_adapter.py tests/test_first_strategy_round_trip_e2e.py tests/test_certification_runtime_chain.py tests/test_qualification_runtime_chain.py tests/test_trade_service_candidate_e2e.py tests/test_reality_semantics.py tests/test_certification_provenance.py tests/test_candidate_mainline_guard.py` = 37 passed.
- Isolation regression: `tests/test_experiment_intent_guard.py tests/test_pilot_intent.py tests/test_pilot_adversarial.py tests/test_hourly_research_cycle.py tests/test_first_strategy_round_trip_evidence.py tests/test_qualification_runtime_chain.py` = 71 passed.
- Fail-closed coverage (pre-existing, re-run): uncertified flag, unverifiable/wrong decision ref, fingerprint mismatch, evidence mismatch, tampered artifact, NOT_CERTIFIED decision, missing exit plan, missing equity, HOLD/REJECT never maps to intent.

## 6. Runtime Evidence

- No live/testnet runtime was invoked (no candidate exists; execution fail-closed by candidate mainline gate in every mode — FACT: `candidate_mainline_blocks_execution` returns `verdict != "READY"`, tests `test_not_ready_blocks_in_every_mode`).
- `python -m sigforge.governance check` after change: `verdict=PENDING exit_code=0` — identical pending items as the pre-change baseline (P5 continuity chain gap + post-p5 readiness gap, both pre-existing, both fail-closed). No new findings.

## 7. Persistence Evidence

- No new persistence artifacts created (certification store untouched; no candidate registry writes).

## 8. Truth Evidence

- No orders, fills, ledger or reconciliation activity occurred; truth plane untouched.

## 9. Provenance Evidence

- Provenance verifier (single trust root, fail-closed): `src/sigforge/application/certification_provenance.py` — reference match, fingerprint recompute/match, evidence-provenance match, decision == CERTIFIED.
- New: intent-level certification identity (see §3) — verified by tests above.

## 10. Governance Evidence

- Authority documents re-read this phase: architecture constitution, development constitution, roadmap, anti-drift protocol, research audit protocol, FORBIDDEN-SHORTCUTS, KNOWN-AMBIGUITIES, DEC-CERTAUTH-2026-09-16 record, `config/governance.yaml`.
- Change Ledger row CHG-2026-09-026 appended.
- Anti-drift discipline: claims labeled FACT/INFERENCE/UNKNOWN; INFERENCE items listed in §12.

## 11. Invariants Checked

- No new execution seam; no direct OMS/exchange access from strategy/research (FACT: resolver/adapter import graph contains no layer5/OMS/exchange modules).
- 22 bps / n≥50 / 200/3 thresholds untouched (FACT: diff touches none of them).
- Frozen Zone untouched (FACT: no file under frozen paths modified by this phase).
- Human Pilot (`IntentSource.HUMAN`, `alpha_ref=None`, pilot contract tests) and Experiment channels unchanged and never classified Strategy Driven.
- REAL_TRADING_ELIGIBLE remains FALSE and is not set anywhere by this phase.

## 12. Remaining Unknowns

- INFERENCE (to be proven in Phase 3): during `trade()`, `analyze()` may publish the legacy L4 intent on the bus, which `ExecutionIntentHandler` proposes through the spine; and the resolved Strategy TradeIntent currently has no production caller — `trade_service` consumes `intent_handler.last_proposal`, which may not correspond to the resolved strategy intent. This is Phase 1 finding #6/#10 and remains the Phase 3 target.
- UNKNOWN: certification lifetime / re-certification semantics (OPEN per DEC-CERTAUTH §7/§10; not blocking while no certified candidate exists).

## 13. Human Gate Required

NO for Phase 2 itself (Option A already authorized; no threshold/authority/Frozen Zone change). The next Human Gate (Certified Strategy Authorization) applies only when a real candidate reaches CERTIFIED — currently NONE.

## 14. Exit Criteria

1. Contract explicit — PASS (code + DEC-CERTAUTH record + this report).
2. TradeIntent schema/provenance explicit — PASS (certification identity now on intent).
3. Certification provenance verifiable — PASS (canonical verifier + tests).
4. StrategyDecision → TradeIntent sanctioned bridge — PASS (`intent_adapter`, sole producer).
5. TradeIntent → ExecutionPipeline contract — PARTIAL (schema-level provenance PASS; production submission path is Phase 3 scope and is explicitly listed as open).
6–8. Fail-closed tests (invalid provenance / no-certification / wrong-candidate-certification) — PASS.
9–10. Pilot/Experiment isolation and Non-Alpha Pilot contract — PASS (tests re-run).

## 15. Status

**PROVEN (with criterion 5 explicitly deferred to Phase 3 by the master plan).**
STOP conditions: none triggered. Proceed to PHASE 3.
