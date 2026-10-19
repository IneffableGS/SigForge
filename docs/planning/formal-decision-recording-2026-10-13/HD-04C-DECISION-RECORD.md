# HD-04c / PAD-06 — venue_valid authority decision record

> `SEMANTICALLY_APPROVED_IN_CONVERSATION — FORMAL SIGNATURE FIELDS PENDING`

## Decision

- `run_venue_readiness(exchange, [symbol]).ready` is the authoritative source for `venue_valid`.
- This indicates venue-side readiness only.
- It does not grant trading authority and does not replace risk, HITL, or order-level checks.

## Evidence

- `src/sigforge/application/venue_readiness.py`
- `src/sigforge/application/trade_service.py`
- `tests/test_venue_readiness.py`

## Approval record

- `APPROVER_IDENTITY`: `Owner (current conversation human; repository identity not persisted)`
- `AUTHORITY_BASIS`: `explicit owner authorization in current conversation`
- `DECISION_DATE`: `2026-10-13`
- `APPROVAL_TIMESTAMP`: `UNKNOWN`
- `FORMAL_SIGNATURE_STATUS`: `PENDING`

## Exclusions

This decision does not authorize venue connectivity, production execution, real trading, Gate closure, or runtime validation.
