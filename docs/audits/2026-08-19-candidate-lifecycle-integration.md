# Candidate Lifecycle Integration

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `1336363`

## Result

```text
CANDIDATE_LIFECYCLE = PARTIAL (contract + composition wired; execution not wired)
UNIVERSE_MODEL = HYBRID

DISCOVERY -> CANDIDATE      = WIRED
CANDIDATE -> EVIDENCE       = WIRED
EVIDENCE -> CERTIFICATION   = WIRED
CERTIFICATION -> RANKING    = WIRED
RANKING -> RECOMMENDATION   = WIRED
RECOMMENDATION -> FIRST_ORDER = WIRED_AT_CONTRACT_BOUNDARY_ONLY

SOL_STATUS = LOCAL_BLOCK
SYSTEM_ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
FIRST_ORDER_AUTHORIZATION = BLOCKED
```

## What Was Integrated

`src/sigforge/application/candidate_lifecycle.py`:

```text
candidate_from_opportunity_and_evidence(...)
assemble_first_order_candidates(...)
recommend_first_order_candidate(...)
```

It composes the existing discovery authority (`CandidateOpportunity`) with the
existing certification authority (`AlphaEvidence`) into
`FirstOrderCandidate`. It does not replace either authority and does not
authorize execution.

## Local Failure

```text
SOL/USDT 6H evidence unavailable
-> candidate.certified = false
-> excluded from ranking/recommendation
-> LOCAL_BLOCK
```

Other opportunities still pass through the same mapping independently. If no
candidate is certified and executable, `recommend_first_order_candidate`
returns `None` and First-Order remains BLOCKED.

## Boundary

```text
discovered != evidenced != certified != ranked != recommended != first-order eligible != authorized != submitted
```

Ranking is executed only through `rank_first_order_candidates`, which filters
to certified, economically valid, executable candidates.

## Frozen Safety

```text
22 bps = unchanged
AlphaGate / OpsGate / Risk / Safety / HITL = unchanged
force_open = false
auto_confirm = false
FROZEN_ZONE = ZERO_DIFF
```
