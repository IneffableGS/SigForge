# First-Principles Mainline Checkpoint Audit

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `ff6f5d8`
- Mode: read-only call-graph audit

## Verdict

```text
CANDIDATE_LIFECYCLE = PARTIAL
AUTHORIZATION -> PRODUCTION_CALLER = MISSING
NEXT_REQUIRED_CHANGE = NONE_AT_AUDIT_LEVEL (no code change required this wave)
```

## Caller Classification

| Module / function | Callers found | Classification |
| --- | --- | --- |
| `candidate_lifecycle.py` | tests only | TEST_ONLY |
| `candidate_first_order_preflight.py` | tests only | TEST_ONLY |
| `candidate_authorization_adapter.py` | tests only | TEST_ONLY |
| `first_order_authorization.evaluate_first_order_authorization` | tests + candidate adapter | TEST_ONLY / ADAPTER_ONLY |

No production entrypoint calls any of these modules.

## Segment Status

```text
UNIVERSE_MODEL = HYBRID

DISCOVERY -> CANDIDATE      = APPLICATION_WIRED
CANDIDATE -> EVIDENCE       = CONTRACT_ONLY
EVIDENCE -> CERTIFICATION   = APPLICATION_WIRED (evidence_validation)
CERTIFICATION -> RANKING    = CONTRACT_ONLY
RANKING -> RECOMMENDATION   = CONTRACT_ONLY
RECOMMENDATION -> PREFLIGHT = CONTRACT_ONLY
PREFLIGHT -> AUTHORIZATION  = CONTRACT_ONLY
AUTHORIZATION -> PRODUCTION_CALLER = MISSING
```

## Real Production Path

The real runtime path remains the existing `AnalyzeService` / `TradeService` /
`factory` gate chain. It is symbol-level/legacy and is not yet driven by the
new `FirstOrderCandidate` contract.

```text
CANONICAL_AUTHORIZATION_AUTHORITY = first_order_authorization.evaluate_first_order_authorization
LEGACY_SYMBOL_PATH = PRESENT
DUAL_PRODUCTION_PATH = NO (candidate path is not production-wired)
```

## SOL Boundary

```text
SOL_STATUS = LOCAL_BLOCK
SYSTEM_ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
```

```text
SOL failure != Universe failure != Candidate pipeline failure != global failure
```

```text
no certified executable candidate
-> recommendation None
-> preflight blocked
-> authorization blocked
```

## Safety

```text
22 bps = unchanged
Gross -> TCA -> Net -> CI -> Certification = unchanged
AlphaGate / OpsGate / Risk / Safety / HITL = unchanged
force_open = false
auto_confirm = false
FROZEN_ZONE = ZERO_DIFF
```

## Final Machine Judgement

```text
CANDIDATE_LIFECYCLE = PARTIAL
UNIVERSE_MODEL = HYBRID
SOL_STATUS = LOCAL_BLOCK
SYSTEM_ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
FIRST_ORDER_AUTHORIZATION = BLOCKED
PRODUCTION_SAFETY = UNCHANGED
FROZEN_ZONE = ZERO_DIFF
REAL_TRADING = NO
PUSH = NO
PR = NO
```
