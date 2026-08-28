# Alpha Path Readiness — Risk-Budget Notional Carry-Through (NOW-SAFE fix)

* Date: 2026-08-28 · Scope: contract-preserving fix in non-Frozen
  `application/strategy_engine/intent_adapter.py`; OMS sizing path untouched.
* Problem: `StrategyEngine._notional` computes risk-budget sizing
  (`equity * risk_pct / stop_pct`) into `StrategyDecision.notional_usdt`, but
  `strategy_decision_to_intent` dropped it; OMS then fell back to
  equity-percentage sizing, silently discarding the risk budget.
* Fix: `EntrySpec.notional_usdt = decision.notional_usdt` (EntrySpec and OMS
  already implement fixed-notional sizing; the adapter now honors the
  contract). `None` preserves legacy equity-pct semantics.
* Tests (TDD): `tests/test_strategy_intent_risk_notional.py` (red before,
  green after); regression suites pass:
  `test_strategy_intent_adapter` / `test_pilot_intent` / `test_contracts_intent`
  / `test_strategy_engine` / `test_strategy_intent_resolver` /
  `test_wp01_intent_single_flight_integration` (52 passed total incl. new).
* Independent verifier: `verifier.py` -> `verify_report.json` **PASS**.
* Verified separately: Alpha entry probability-as-price issue is **already
  fixed** in HEAD (`type="market", price=None` + regression test
  `test_entry_never_uses_probability_as_price`); no change needed.
* Not touched: layer5_execution (Frozen Zone), Gate, evaluator, evidence
  semantics, research, P5, USER WIP.
