# HD-07 / PAD-15 — Market provider decision record

> `SEMANTICALLY_APPROVED_IN_CONVERSATION — FORMAL SIGNATURE FIELDS PENDING`

## Decision

- Market provider uses the `MarketSnapshot` / `AnalyzeService` measured pipeline.
- `MarketContext.regime` is derived from `RegimeEngineV3.assess(snapshot).dominant`.
- `high_volatility` remains fail-closed.
- No additional mapping is invented.

## Evidence

- `src/sigforge/application/strategy_decision_coordinator.py::build_market_context`
- `src/sigforge/layer2_forecast/regime_engine_v3.py`
- `src/sigforge/layer2_forecast/regime_engine_v2.py::detect_regime_with_probability`
- `tests/test_hd07_regime_integration.py`

## Approval record

- `APPROVER_IDENTITY`: `Owner (current conversation human; repository identity not persisted)`
- `AUTHORITY_BASIS`: `explicit owner authorization in current conversation`
- `DECISION_DATE`: `2026-10-13`
- `APPROVAL_TIMESTAMP`: `UNKNOWN`
- `FORMAL_SIGNATURE_STATUS`: `PENDING`

## Exclusions

This decision does not authorize production execution, venue connectivity, real trading, Gate closure, or runtime validation.
