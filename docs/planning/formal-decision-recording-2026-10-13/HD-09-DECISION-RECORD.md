# HD-09 / PAD-17 — Coordinator ownership decision record

> `SEMANTICALLY_APPROVED_IN_CONVERSATION — FORMAL SIGNATURE FIELDS PENDING`

## Decision

- `strategy_decision_coordinator.orchestrate_*` is the sole formal `StrategyDecision` orchestration entry point.

## Evidence

- `src/sigforge/application/strategy_decision_coordinator.py`
- `tests/test_coordinator_idempotency.py`
- `tests/test_strategy_decision_coordinator_integration.py`

## Approval record

- `APPROVER_IDENTITY`: `Owner (current conversation human; repository identity not persisted)`
- `AUTHORITY_BASIS`: `explicit owner authorization in current conversation`
- `DECISION_DATE`: `2026-10-13`
- `APPROVAL_TIMESTAMP`: `UNKNOWN`
- `FORMAL_SIGNATURE_STATUS`: `PENDING`

## Exclusions

This decision does not authorize production execution, venue connectivity, real trading, Gate closure, or runtime validation.
