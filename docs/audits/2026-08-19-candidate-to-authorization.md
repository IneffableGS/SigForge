# Candidate -> Existing Authorization Integration

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `962c94f`

## Result

```text
CANDIDATE_LIFECYCLE = PARTIAL
RECOMMENDATION -> FIRST_ORDER_PREFLIGHT = WIRED
CANDIDATE -> EXISTING_AUTHORIZATION = WIRED
AUTHORIZATION_AUTHORITY = EXISTING
SYMBOL_LEVEL_COUPLING = NONE_NEW

SOL_STATUS = LOCAL_BLOCK
SYSTEM_ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
FIRST_ORDER_AUTHORIZATION = BLOCKED
PRODUCTION_SAFETY = UNCHANGED
```

## Wiring

`src/sigforge/application/candidate_authorization_adapter.py`:

```text
candidate_authorization_checks(candidate, min_edge_bps)
evaluate_authorization_with_candidate(candidate, min_edge_bps, operational_checks)
```

The adapter only maps candidate-owned Alpha fields:

```text
measured_edge_valid
measured_edge_ge_min
direction_consistent
```

Alpha Authority, operational, risk, safety, and HITL checks remain
caller-supplied. The adapter calls the existing
`first_order_authorization.evaluate_first_order_authorization`; it does not
create a second authorization authority.

## Fail-Closed

```text
no candidate            -> authorization NOT_READY
uncertified candidate   -> authorization NOT_READY
candidate missing fields-> authorization NOT_READY via existing required keys
```

The positive-path test uses a pure `FirstOrderCandidate` contract object with
all operational checks true. This is interface compatibility evidence only,
not production authorization evidence.

## Safety

```text
22 bps = unchanged
AlphaGate / OpsGate / Risk / Safety / HITL = unchanged
force_open = false
auto_confirm = false
FROZEN_ZONE = ZERO_DIFF
```
