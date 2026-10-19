# HD-04b / PAD-05 — D8 consumption boundary decision record

> `SEMANTICALLY_APPROVED_IN_CONVERSATION — FORMAL SIGNATURE FIELDS PENDING`

## Decision

- D8 verdict is consumed after coordinator orchestration and before OMS.
- The invariant snapshot is supplied by the application layer.

## Evidence

- `src/sigforge/application/trade_service.py`
- `src/sigforge/application/production_execution_eligibility.py`
- `src/sigforge/application/cross_state_invariant.py`

## Approval record

- `APPROVER_IDENTITY`: `Owner (current conversation human; repository identity not persisted)`
- `AUTHORITY_BASIS`: `explicit owner authorization in current conversation`
- `DECISION_DATE`: `2026-10-13`
- `APPROVAL_TIMESTAMP`: `UNKNOWN`
- `FORMAL_SIGNATURE_STATUS`: `PENDING`

## Exclusions

This decision does not authorize production execution, venue connectivity, real trading, Gate closure, or runtime validation.
