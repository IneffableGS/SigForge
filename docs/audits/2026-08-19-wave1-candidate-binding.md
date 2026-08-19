# Wave 1 — Production Candidate Evidence Binding

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `68cb81d`

## Result

```text
WAVE = 1
PRODUCTION_CANDIDATE_BINDING = WIRED
TRADE_SERVICE -> CANDIDATE = WIRED
CANDIDATE -> EVIDENCE = WIRED
EVIDENCE -> CERTIFICATION = REUSED_EXISTING_AUTHORITY
SOL_STATUS = LOCAL_BLOCK
PRODUCTION_SAFETY = UNCHANGED
FROZEN_ZONE = ZERO_DIFF
```

## What Changed

- `FirstOrderCandidate.direction` is now optional (`None` when unknown).
- `candidate_lifecycle.bind_trade_candidates` and
  `bind_trade_candidate_for_symbol` were added.
- `TradeService.trade` now accepts an optional `evidence_provider` and, when
  `candidate_selection` exists, binds the traded candidate's evidence into a
  `FirstOrderCandidate` in `result.state["candidate_binding"]`.

No recommendation, preflight, authorization, risk, safety, or execution
semantics were changed.

## Fail-Closed

```text
no evidence_provider -> evidence lookup returns None
no candidate selection -> no binding
candidate binding -> certified false unless real evidence is provided
```

No fake positive evidence was created.

## Not Started

```text
WAVE_2_STARTED = NO
WAVE_3_STARTED = NO
```
