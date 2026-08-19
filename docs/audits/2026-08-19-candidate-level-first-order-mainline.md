# Candidate-Level First-Order Mainline

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `8c5b0d6`

## Result

```text
CANDIDATE_MODEL = COMPLETE
UNIVERSE_MODEL = HYBRID
DISCOVERY_PIPELINE = PARTIAL
CERTIFICATION_BOUNDARY = VALID
RANKING_BOUNDARY = VALID
FIRST_ORDER = CANDIDATE_LEVEL_CONTRACT_PRESENT; AUTHORIZATION_BLOCKED

SOL_STATUS = LOCAL_BLOCK
SYSTEM_ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
FIRST_ORDER_AUTHORIZATION = BLOCKED
```

## What Was Added

`src/sigforge/contracts/first_order_candidate.py`:

```text
FirstOrderCandidate
  symbol / horizon / direction / strategy / model
  gross_edge_bps / tca_bps / net_edge_bps
  ci_low_bps / ci_high_bps / certified
  evidence_fingerprint
  liquidity_available / venue_feasible
  risk_approved / safety_approved / hitl_ready

is_first_order_eligible(candidate, min_edge_bps)
rank_first_order_candidates(candidates, min_edge_bps)
```

## Existing Discovery / Universe

```text
Universe contract / cache / scan = EXISTS (layer0_universe, layer2_factor.universe)
Candidate discovery / selection      = EXISTS (layer2_factor.opportunity)
Candidate ranking                    = EXISTS (rank_panel / select_candidates)
Certified candidate ranking          = ADDED (rank_first_order_candidates)
Evidence certification               = EXISTS (evidence_validation)
First-order candidate prefilter      = ADDED (is_first_order_eligible)
```

The existing `CandidateOpportunity` is discovery-level and does not carry
certification. The new `FirstOrderCandidate` composes certification, economic,
liquidity, venue, risk, safety, and HITL fields at the contract layer. It is
not wired into production execution yet; wiring is a separate future step.

## Boundary Guarantee

```text
uncertified candidate -> rank_first_order_candidates excludes it
certified but CI low < threshold -> excluded
certified but missing risk/safety/HITL/venue/liquidity -> excluded
```

Ranking does not bypass certification.

## Frozen Safety

```text
22 bps = unchanged
AlphaGate = unchanged
OpsGate = unchanged
Risk / Safety / HITL = unchanged
force_open = false
auto_confirm = false
FROZEN_ZONE = ZERO_DIFF
```
