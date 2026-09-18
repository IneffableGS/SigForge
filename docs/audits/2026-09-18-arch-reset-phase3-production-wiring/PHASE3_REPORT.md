# PHASE 3 REPORT — Production Wiring (ARCH-RESET Option A)

## 1. Objective

Make `Certified Candidate → StrategyDecision → Strategy TradeIntent → ExecutionPipeline` a REAL production path with no `last_proposal` fallback and no alternate intent entering the spine from the trade mainline.

## 2. Baseline

- HEAD `e3bf715`; Phase 2 changes present in the working tree.
- FACT (Phase 1 finding #6 re-verified): `trade_service.trade()` consumed `self._app.intent_handler.last_proposal` — the last proposal produced by ANY bus `TRADE_INTENT` publish — with no identity binding to the resolved Strategy TradeIntent.
- FACT (Phase 1 finding #10 re-verified): `AnalyzeService.analyze()` (the function also used by the trade mainline) conditionally published the advisory L4 intent via `_publish_trade_intent` when the alpha gate allowed; `ExecutionIntentHandler` then called `pipeline.propose()` on that L4 intent. With default settings no order auto-executes (all open/close intents require approval), but with `approval_expired_v0` + `auto_confirm_modes` the same publish path CAN auto-execute an uncertified L4 intent before the candidate mainline gate runs. This violated the documented invariant `NO-CANDIDATE → NO-INTENT → NO-ORDER → NO-POSITION` (`application/candidate_lifecycle.py:168`) at the intent level (test `test_trade_service_l1_l5_blocks_without_certified_candidate` previously asserted a `TRADE_INTENT` event without a certified candidate).

## 3. Changes

1. `src/sigforge/application/factory.py`
   - `AnalyzeService.analyze()` gains `publish_trade_intent: bool = True`. The trade mainline passes `False`, so the advisory L4 intent is never published from the trade flow. All other analyze callers keep the existing behavior (byte-for-byte default path).
2. `src/sigforge/application/trade_service.py`
   - The resolved Strategy TradeIntent is correlated (`correlation_id = trace_id`) and published through the EXISTING sanctioned gate+publish path `AnalyzeService._publish_trade_intent` (cross-state invariants for live, ops gate, data gate, structural provenance validation) → `ensure_trade_intent_published` → `ExecutionIntentHandler.handle` → `ExecutionPipeline.propose()` (the sole execution seam, Frozen Zone unchanged).
   - `last_proposal` is no longer trusted: after publish, the proposal is accepted only if `intent_handler.last_intent.intent_id == intent.intent_id`; any mismatch fails closed with `PROPOSAL_INTENT_MISMATCH` and no order.
   - Ledger projection (PREDICTION / TRADE_INTENT stages) now happens AFTER the publish so `ensure_trade_intent_published` idempotency can never swallow the strategy publish (with `production_event_wiring_v1` on, the pre-publish ledger stage would have suppressed the publish).
   - Dry-run keeps its previous ledger/projection behavior and never publishes.
3. Tests
   - NEW `tests/test_strategy_trade_intent_wiring.py`:
     - forward trace: real paper app + real bus + real pipeline — the Strategy TradeIntent (id `strategy-*`, `strategy_source.certification_id` = canonical decision id) reaches the spine; the L4 intent id never does; approval stays pending (HITL preserved, no order);
     - fail-closed: a stale/mismatched proposal is rejected via `PROPOSAL_INTENT_MISMATCH`.
   - UPDATED `tests/test_analyze_service.py::test_trade_service_l1_l5_blocks_without_certified_candidate`: without a certified candidate the trade flow now publishes NO `TRADE_INTENT` event and performs NO spine activity, matching the candidate_lifecycle invariant.

## 4. Architecture Effect

- Trade mainline intent authority: ONLY the certified StrategyEngine intent (sole bridge `StrategyIntentResolver`).
- Execution authority unchanged: `ExecutionPipeline.propose` (Frozen Zone untouched; `git status` confirms zero modifications under `src/sigforge/layer5_execution`).
- No new execution seam: the strategy intent reuses the existing single publish path and the existing `ExecutionIntentHandler` subscription.
- The analyze CLI/API path is unchanged (default `publish_trade_intent=True`); its conditional L4 publish remains pre-existing behavior and is classified in Phase 8 (non-blocking for the strategy mainline; live mode fails closed via alpha gate).

## 5. Tests

- New wiring tests: 2 passed (`tests/test_strategy_trade_intent_wiring.py`).
- Regression batch: `tests/test_approval_expired.py tests/test_data_gate_trade.py tests/test_wp08f_f5_force_open.py tests/test_universe_candidate_wiring.py tests/test_analyze_service.py tests/test_trade_service_candidate_e2e.py tests/test_pew0_intent_wiring.py tests/test_first_strategy_round_trip_e2e.py tests/test_mode_runtime.py tests/test_strategy_trade_intent_wiring.py` = 48 passed.
- Extended batch: `tests/test_m5_smoke.py tests/test_decision_ledger_strategy_stage.py tests/test_orchestrator_json_seats.py tests/test_alpha_authority_binding.py` = 22 passed.
- Phase 2 suites re-run after Phase 3 changes: 37 + 71 passed (see PHASE2_REPORT §5).

## 6. Runtime Evidence

- No live/testnet runtime invoked. Runtime-equivalent evidence: real `build_paper_app` bus + pipeline exercised by the new wiring tests (proposal created, approval pending, no order).
- `python -m sigforge.governance check` after change: `verdict=PENDING exit_code=0`, identical pre-existing pending items (P5 continuity chain, post-p5 readiness); `frozen_zone_integrity` unchanged at 144 pre-existing findings; no new findings.

## 7. Persistence Evidence

- No new persistence artifacts; decision-ledger append order corrected (§3.2) and covered by wiring test.

## 8. Truth Evidence

- No orders/fills; OMS/ledger/reconciliation untouched.

## 9. Provenance Evidence

- The executed proposal is bound to the Strategy TradeIntent by identity check; the intent carries `strategy_source.candidate_id / certification_id / certification_decision_fingerprint / evidence_id` (Phase 2), so forward trace `intent → proposal → spine` and reverse trace `spine intent → certification decision` are both enforced in tests.

## 10. Governance Evidence

- Change Ledger row CHG-2026-09-027 appended (append-only).
- Frozen Zone untouched; thresholds untouched; HITL/approval semantics untouched (paper approval remains pending in the wiring test).

## 11. Invariants Checked

- No AI/Research direct ordering: research/candidate modules gain no execution path; the trade mainline can only publish the certified strategy intent.
- No new execution seam: single publish path + single subscriber + `pipeline.propose`.
- Fail-closed: no candidate → no publish; mismatch → no order; publish block → no order.
- `REAL_TRADING_ELIGIBLE` remains FALSE.

## 12. Remaining Unknowns

- The non-trade analyze path still conditionally publishes the L4 intent in non-live modes (pre-existing; fail-closed in live). Classified as Phase 8 (orchestrator/legacy publish boundary, non-blocking for the strategy mainline). NOT silently adopted as "safe": it is recorded as a known boundary issue for Phase 8.

## 13. Human Gate Required

NO for the wiring itself (Option A authorized; no Frozen Zone, threshold, or HITL semantic change). The next Human Gate remains Certified Strategy Authorization (no certified candidate exists).

## 14. Exit Criteria

1. Strategy-driven execution path = REAL — PASS (forward trace test on real app/bus/pipeline).
2. `ExecutionPipeline` unchanged authority — PASS (zero Frozen Zone diffs).
3. No alternate execution seam — PASS for the trade mainline (L4 publish suppressed; identity guard fail-closed).
4. Provenance preserved — PASS (Phase 2 identity fields + identity guard).
5. Fail-closed preserved — PASS (mismatch test).
6. Targeted tests pass — PASS (48 + 22 + 2 + 37 + 71).
7. Relevant regression pass — PASS (governance check unchanged; broader suites green).

## 15. Status

**PROVEN** (for the strategy-driven trade mainline; the non-trade analyze publish boundary is explicitly deferred to Phase 8 with evidence, not silently accepted).
