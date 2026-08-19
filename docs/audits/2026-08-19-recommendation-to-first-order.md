# Recommendation -> First-Order Preflight Integration

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `892fa56`

## Result

```text
CANDIDATE_LIFECYCLE = PARTIAL
RECOMMENDATION -> FIRST_ORDER_PREFLIGHT = WIRED
CANDIDATE -> EXISTING_AUTHORIZATION = PARTIAL (candidate prefilter wired; final authority unchanged)
SYMBOL_LEVEL_COUPLING = NONE_NEW (config still single-symbol MVP)

SOL_STATUS = LOCAL_BLOCK
SYSTEM_ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
FIRST_ORDER_AUTHORIZATION = BLOCKED
PRODUCTION_SAFETY = UNCHANGED
```

## Wiring

`src/sigforge/application/candidate_first_order_preflight.py`:

```text
CandidateFirstOrderPreflight
first_order_preflight_from_candidate(candidate_or_none, min_edge_bps)
```

This is a candidate-level prefilter, not a new authorization authority. Final
authorization remains `first_order_authorization.evaluate_first_order_authorization`.

## Boundary

```text
recommend_first_order_candidate(...)
  -> FirstOrderCandidate | None
  -> first_order_preflight_from_candidate(...)
  -> candidate-level pass/fail
  -> existing production authorization
```

```text
no certified executable candidate -> preflight blocked
uncertified candidate             -> preflight blocked
eligible contract                 -> preflight passes (contract-level only)
```

No positive evidence fixture was fabricated. The eligible-contract path is a
pure contract boundary test, not production evidence.

## Safety

```text
22 bps = unchanged
AlphaGate / OpsGate / Risk / Safety / HITL = unchanged
force_open = false
auto_confirm = false
FROZEN_ZONE = ZERO_DIFF
```
