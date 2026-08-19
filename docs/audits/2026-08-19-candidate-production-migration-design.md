# Candidate Production Mainline Migration Design

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `75abbae`
- Mode: design audit only, no implementation

## Proposed Canonical Path

```text
TradeService.trade(...)
  -> Universe/Discovery (existing run_candidate_selection)
  -> CandidateOpportunity selection
  -> Evidence lookup (evidence_validation / AlphaEvidence)
  -> bind FirstOrderCandidate
  -> certify / filter / rank
  -> CandidateFirstOrderPreflight
  -> candidate_authorization_adapter
  -> first_order_authorization.evaluate_first_order_authorization
  -> existing production gates
```

## Current Production Path

```text
TradeService.trade
  -> run_candidate_selection (flag-gated, optional)
  -> AnalyzeService.analyze(symbol, candidate_selection)
  -> factory decision/fusion/provenance uses CandidateOpportunity
  -> existing AlphaGate/Authority/Risk path
  -> execution boundary
```

Candidate is currently a provenance/fusion input only. It does not drive
First-Order authorization.

## Mainline Gap

```text
Candidate -> Evidence -> Certification -> Ranking -> Recommendation -> Preflight
are implemented but TEST_ONLY. No production caller binds them into
TradeService/AnalyzeService.
```

## Candidate Entrypoint

```text
Domain/contract layer: FirstOrderCandidate
Orchestration: TradeService/AnalyzeService should consume it, not own symbol semantics.
```

## Discovery Entrypoint

```text
Reuse TradeService.run_candidate_selection + opportunity_service.
Do not create a new Universe/Discovery authority.
```

## Evidence / Certification Entrypoint

```text
Reuse existing evidence_validation.validate_alpha_evidence + AlphaEvidence.
Do not copy certification.
```

## Ranking / Recommendation / Preflight Entrypoint

```text
Reuse candidate_lifecycle / candidate_first_order_preflight.
These modules remain pure orchestration; they are not authorization authorities.
```

## Authorization Authority

```text
AUTHORIZATION_AUTHORITY = first_order_authorization.evaluate_first_order_authorization
```

## Legacy Path

```text
LEGACY_PATH = AnalyzeService/TradeService symbol-level flow
MIGRATION = introduce candidate as canonical opportunity input; retire symbol-level later
```

## Files to Touch (future implementation only)

```text
src/sigforge/application/trade_service.py
src/sigforge/application/factory.py
```

Possibly a small adapter seam if needed:

```text
src/sigforge/application/candidate_lifecycle.py (already exists)
src/sigforge/application/candidate_first_order_preflight.py (already exists)
src/sigforge/application/candidate_authorization_adapter.py (already exists)
```

## Files to Leave Unchanged

```text
src/sigforge/layer5_execution/**
src/sigforge/layer5_execution/oms.py
src/sigforge/layer5_execution/truth/**
src/sigforge/layer5_execution/risk/**
src/sigforge/layer5_execution/safety/**
src/sigforge/layer5_execution/exchange/binance.py
src/sigforge/application/hitl_gate.py
```

## New Callers Required

```text
TradeService/AnalyzeService must call:
  assemble_first_order_candidates
  recommend_first_order_candidate
  first_order_preflight_from_candidate
  evaluate_authorization_with_candidate
```

## Old Callers to Retain

```text
Keep run_candidate_selection / CandidateSelection path until candidate binding is stable.
```

## Rollback / Fail-Closed

```text
If candidate binding fails:
  return no recommendation
  preflight blocked
  authorization blocked
  do not fall back to a candidate-less unsafe execution path
```

## Migration Waves

```text
Wave 1: Add production evidence lookup/binding seam in TradeService (read-only candidate).
Wave 2: Call candidate preflight + adapter before existing authorization.
Wave 3: Deprecate legacy symbol-level opportunity semantics only after evidence.
```

No wave is implemented in this audit.

## Risk

```text
MIGRATION_RISK = MEDIUM
```

Risk is concentrated in orchestration wiring and candidate failure handling,
not in Frozen Zone or statistical certification.

## Final Judgement

```text
NEXT_REQUIRED_ACTION = HUMAN_APPROVAL_BEFORE_IMPLEMENTATION
FROZEN_ZONE = ZERO_DIFF
REAL_TRADING = NO
PUSH = NO
PR = NO
```
