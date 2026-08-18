# Wave 2 — Candidate First-Order Path

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `cc9562c`

## Result

```text
WAVE = 2
PRODUCTION_CANDIDATE_BINDING = WIRED
CANDIDATE -> RECOMMENDATION = PRODUCTION_WIRED
RECOMMENDATION -> PREFLIGHT = PRODUCTION_WIRED
PREFLIGHT -> AUTHORIZATION = PRODUCTION_WIRED
AUTHORIZATION -> PRODUCTION_CALLER = WIRED
CANONICAL_AUTHORIZATION_AUTHORITY = first_order_authorization.evaluate_first_order_authorization
LEGACY_PATH = PRESENT
DUAL_PRODUCTION_PATH = YES (candidate path is observational; legacy path remains execution)
CANDIDATE_LIFECYCLE = PARTIAL

SOL_STATUS = LOCAL_BLOCK
SYSTEM_ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
FIRST_ORDER_AUTHORIZATION = BLOCKED
PRODUCTION_SAFETY = UNCHANGED
FROZEN_ZONE = ZERO_DIFF
```

## Wiring

`TradeService.trade` now, when candidate selection exists, computes:

```text
candidates = bind_trade_candidates(...)
recommendation = recommend_first_order_candidate(...)
preflight = first_order_preflight_from_candidate(...)
authorization = evaluate_authorization_with_candidate(...)
```

Results are written into `result.state` as:

```text
candidate_binding
candidate_recommendation
candidate_preflight
candidate_authorization
```

They do not change the existing execution gate path.

## Fail-Closed

```text
no evidence -> recommendation None -> preflight blocked -> authorization NOT_READY
operational_checks default {} -> existing authorization remains NOT_READY
```

No fake positive evidence was created.

## Not Started

```text
WAVE_3_STARTED = NO
```
