# HD-08 / PAD-16 — Risk provider and equity sizing decision record

> `SEMANTICALLY_APPROVED_IN_CONVERSATION — FORMAL SIGNATURE FIELDS PENDING`

## Decision

- Risk provider uses the authoritative account source.
- `RiskContext.equity_usdt` uses `total_equity_usdt`.
- `available_balance_usdt` remains separate.
- Missing, unknown, or invalid total equity fails closed.
- Free balance must not silently substitute for total equity.

## Important scope note

This is a new explicit owner decision made in the current conversation. It must not be represented as proof that a historical signed approval existed.

## Evidence

- `src/sigforge/application/strategy_decision_coordinator.py::build_risk_context_from_account`
- `src/sigforge/layer5_execution/exchange/base.py`
- `src/sigforge/layer5_execution/exchange/binance.py`
- `src/sigforge/layer5_execution/exchange/fake.py`
- `tests/test_real_context_integration.py`
- `tests/test_hd07_regime_integration.py`

## Approval record

- `APPROVER_IDENTITY`: `Owner (current conversation human; repository identity not persisted)`
- `AUTHORITY_BASIS`: `explicit owner authorization in current conversation`
- `DECISION_DATE`: `2026-10-13`
- `APPROVAL_TIMESTAMP`: `UNKNOWN`
- `FORMAL_SIGNATURE_STATUS`: `PENDING`

## Exclusions

This decision does not authorize production execution, venue connectivity, real trading, Gate closure, or runtime validation.
