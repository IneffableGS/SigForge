# Production Alpha Contract Design

Status: Phase B — Architecture / Contract Design only
Date: 2026-08-16
Parent fact baseline: `docs/audits/2026-08-16-production-alpha-first-order-fact-baseline.md`

This document is a design spec, not an implementation plan. No business code,
config, or runtime behavior is changed in this phase.

## 0. Classification and Goal

Classification: **Architectural**.

Goal: define a fail-closed, evidence-driven Production Alpha → Gate → TradeIntent
→ OpsGate → Risk → HITL → Approval → OMS → Exchange first-order authorization
contract.

Success is **FIRST ORDER READY**, not an actual filled order. A real order is a
separate future human instruction.

## 1. Non-Negotiable Principles

1. No heuristic edge may authorize a production live order.
2. No probability semantics may be claimed without calibration and OOS evidence.
3. Confidence is not probability and is not edge.
4. L4 direction and Alpha direction must be consistent or the path fails closed.
5. Alpha Authority is mandatory for production live authorization.
6. OpsGate may not be lowered or bypassed. Its thresholds may only be replaced by
   equivalent-or-stronger evidence after a separate audited decision.
7. Analysis intent, authorized proposal, approval, submitted order, and fill are
   distinct states and must be distinct in ledger and observability.
8. Any missing, stale, unreadable, or unproven evidence fails closed.
9. Dry-run is not live evidence. BTC evidence is not SOL evidence.
10. Tests passing prove behavior, not Alpha validity.

## 2. Production Alpha Semantics Contract

### 2.1 Probability

A value may be called `probability` only when all of the following are true:

- The target event is explicitly defined.
- The value is produced by a fitted calibration mapping on out-of-sample data.
- The calibration artifact has provenance:
  - model fingerprint
  - feature fingerprint
  - symbol
  - horizon
  - training window
  - OOS window
  - embargo/purge parameters
  - calibration method
  - sample count
  - Brier score
  - reliability bins
- The probability is evaluated per symbol, horizon, side, and regime.

Otherwise it must be named `direction_score` or `direction_strength`, never
`direction_prob`.

### 2.2 Confidence

`confidence` is an uncertainty / signal-quality score. It may be used for:

- ensemble weighting
- reporting
- advisory sizing
- diagnostic gating

It may **not** be used as:

- an edge probability
- a substitute for `direction_prob`
- an input into `expected_edge_bps`
- a reason to override a directional mismatch

### 2.3 Measured Edge

A certified `measured_edge_bps` must come from aligned forward returns on OOS
samples, expressed in basis points, with:

- `measurement_source == "measured"`
- hypothesis id
- symbol
- direction
- horizon
- `window_returns`
- `window_returns_source`
- sample count
- validation timestamp
- max-age window
- model/feature fingerprints
- no train/test contamination

Existing `resolve_measured_edge` is a suitable starting point, but must be
extended to include explicit direction and symbol/horizon binding.

## 3. Edge Contract

### 3.1 What is `expected_edge_bps`

`expected_edge_bps` must be one of:

1. `measured_edge_bps` from an ENHANCE_ACTIVE Alpha Authority; or
2. `None` when no certified edge exists.

In production live mode, `None` must fail closed.

### 3.2 Remove heuristic fallback in production

The current:

```python
expected_edge_bps = max(
    edge(direction_prob),
    edge(confidence),
)
```

must not be the production-live edge path.

It may remain only for research/shadow/paper comparison, clearly labeled as
advisory and not authorization.

### 3.3 Edge derivation from empirical returns

If a calibrated direction probability is available, edge should be derived from
the conditional expected return, not a fixed linear formula.

Minimum derivation:

```text
edge_bps =
    mean(aligned_forward_return_bps | OOS validation, symbol, side, horizon)
    - estimated_total_cost_bps
```

No `(p - 0.5) * 200` may be used unless it is explicitly validated against the
same empirical return distribution.

### 3.4 Direction-aware edge

Edge must carry `direction`:

- `long`
- `short`
- `neutral`

The Alpha Gate must compare this direction with L4 action.

## 4. Cost / TCA Contract

### 4.1 Components

The minimum production cost model must account for:

- Binance taker/maker fee
- spread
- expected slippage
- funding for the holding horizon
- latency/impact estimate
- venue precision/notional floor effects

### 4.2 Required Evidence

For SOL/USDT, cost model must be based on:

- current venue fee schedule
- observed or conservatively estimated spread
- real or simulated TCA slippage distribution
- holding horizon equal to prediction horizon
- small-capital notional and position size

### 4.3 `min_edge_bps`

`min_edge_bps` must be:

```text
min_edge_bps =
    conservative_total_cost_bps
    + statistical_buffer_bps
```

`statistical_buffer_bps` must be justified by:

- estimation error
- tail slippage
- calibration uncertainty
- sample variance

The current `8.0` may remain as a provisional research value, but it cannot be
treated as production authorization until the derivation above is produced.

## 5. Direction Consistency Contract

### 5.1 Rules

```text
L4 action = OPEN_LONG  -> edge.direction must be long
L4 action = OPEN_SHORT -> edge.direction must be short
L4 action = HOLD       -> no authorization
```

Any mismatch is `BLOCKED`.

### 5.2 Required Ledger Evidence

Blocking reasons must record:

- L2/Alpha direction
- L4 action
- edge value
- mismatch type
- trace id

## 6. Alpha Authority Contract

### 6.1 Lifecycle

```text
Evidence -> Validation -> Registry -> Authority -> Runtime Gate -> TradeIntent
```

States:

- `NO_ALPHA`
- `SHADOW`
- `ELIGIBLE`
- `ENHANCE_PENDING_APPROVAL`
- `ENHANCE_ACTIVE`
- `BLOCKED`

### 6.2 Production live mandatory rule

In production live mode, before `TradeIntent` may become an authorized proposal:

```text
authority.state == ENHANCE_ACTIVE
authority.allowed == True
authority.edge_bps is valid
registry.state == live
health_ok == True
decay_ok == True
evidence_ok == True
symbol_ok == True
regime_ok == True
sample_count >= min_samples
```

If any condition is false or unknown, `run_alpha_gate` must return BLOCKED.

### 6.3 No fallback

The production runtime must not fallback from authority CLOSED to heuristic
edge.

## 7. OpsGate Contract

### 7.1 Classification

OpsGate is **B: a production evidence gate that must be preserved and may be
redefined only with equivalent-or-stronger evidence**.

Current hard requirements:

```text
valid_samples >= 50
soak_days >= 14
emergency clear
capital thin limits configured
```

These may not be reduced to make first order pass.

### 7.2 Replacement rule

Thresholds may only change after:

- a documented evidence proposal
- independent review
- a separate approval commit
- no impact on Frozen safety config except by explicit authorization

### 7.3 First-order evidence requirement

First-order live may only be authorized after OpsGate passes on **production
profile evidence**, not demo/testnet force-open artifacts.

## 8. First-Order Authorization State Machine

States:

1. `ANALYSIS_DRAFT`
2. `ALPHA_ELIGIBLE`
3. `ALPHA_AUTHORIZED`
4. `PROPOSAL_AUTHORIZED`
5. `PENDING_APPROVAL`
6. `APPROVED`
7. `SUBMITTED`
8. `FILLED`
9. `REJECTED`
10. `BLOCKED`

Transitions:

```text
ANALYSIS_DRAFT
  -> BLOCKED                       if L2/edge/authority/direction/gate fails
  -> ALPHA_ELIGIBLE                if analysis complete

ALPHA_ELIGIBLE
  -> ALPHA_AUTHORIZED              if Alpha Authority ENHANCE_ACTIVE
  -> BLOCKED                       otherwise in production live

ALPHA_AUTHORIZED
  -> PROPOSAL_AUTHORIZED           if OpsGate/Venue/Risk/Truth pass
  -> BLOCKED                       if any fail

PROPOSAL_AUTHORIZED
  -> PENDING_APPROVAL              if HITL required
  -> BLOCKED                       if approval unavailable/expired

PENDING_APPROVAL
  -> APPROVED                      on human confirm
  -> REJECTED                      on human reject

APPROVED
  -> SUBMITTED                     after OMS submit succeeds
  -> REJECTED/BLOCKED              if OMS submit fails without false fill

SUBMITTED
  -> FILLED                        only on exchange fill evidence
  -> BLOCKED                       on recovery/truth failure
```

## 9. Ledger / Provenance Contract

### 9.1 Separate states

The following must be separable in decision ledger, events, and storage:

```text
PREDICTION
TRADE_INTENT_DRAFT
ALPHA_GATE
ALPHA_AUTHORITY
PROPOSAL_AUTHORIZED
PENDING_APPROVAL
APPROVAL_CONFIRMED
ORDER_SUBMITTED
FILL
```

`TRADE_INTENT` alone must not mean authorized proposal.

### 9.2 Minimum provenance per authorized proposal

```text
alpha_ref
hypothesis_id
model_id / fingerprint
measured_edge_bps
direction
sample_count
validation_timestamp
registry_state
authority_state
ops_gate_verdict
risk_verdict
venue_verdict
approval_id
```

## 10. Fail-Closed Rules

Production live authorization fails closed when any of the following is true:

- no measured edge
- authority state not ENHANCE_ACTIVE
- registry missing/stale
- health/decay/evidence/symbol/regime not ok
- sample count insufficient
- direction mismatch
- edge below min
- OpsGate no_go
- venue gate block
- truth/reconciliation not verified
- risk not trusted/ALLOW
- safety not NORMAL
- pending approval conflict
- HITL preflight fails
- ledger/provenance incomplete
- data isolation violation
- force_open or auto_confirm configured for live open

## 11. Observability / Audit Contract

Required artifacts:

- Alpha Gate decision in decision ledger
- Alpha Authority decision in decision ledger
- OpsGate result in decision ledger
- direction mismatch reason in decision ledger
- proposal state change in decision ledger
- submission ledger state
- fill evidence
- reconciliation evidence

## 12. Testing / Verification Contract

Test layers:

1. Alpha math
2. Direction consistency
3. Authority lifecycle
4. OpsGate
5. Gate-chain E2E
6. HITL / approval
7. Ledger state separation
8. Regression for Truth/Risk/Kill/Flatten/Venue/EventShock/provenance

Tests must distinguish:

- behavior correct
- evidence present
- model valid

## 13. Architecture Options

### Option 1: Hard Alpha-Authority Gate Before L4 Authorization

Topology:

```text
L2/Alpha Evidence -> Validation -> Authority -> Edge -> L4 -> TradeIntent
```

Pros:

- strongest Alpha authority
- no L4 direction conflict downstream

Cons:

- requires certified SOL edge before any live path
- larger pre-trade dependency
- may delay execution-oriented validation

### Option 2: L4 First, Authority Gate After (Current Shape Hardened)

Topology:

```text
L2 -> L4 -> Authority/Gate -> TradeIntent
```

Pros:

- minimal change to existing pipeline
- preserves current cognitive flow

Cons:

- must add strong direction consistency
- must remove heuristic fallback
- easier to accidentally leave old edge path

### Option 3: Fused Decision with Advisory L2 and Mandatory Measured Edge

Topology:

```text
L2 advisory -> L4 fusion -> mandatory certified Alpha edge -> TradeIntent
```

Pros:

- best long-term separation
- clean direction contract

Cons:

- highest implementation complexity
- requires new fusion/provenance seams
- more work before first order

### Recommendation

**Option 2: L4 First, Authority/Gate After, hardened.**

Reason:

- It preserves the current production call graph.
- It is the smallest change that removes the two dangerous semantics:
  - heuristic fallback
  - confidence-as-edge
- It can be made fail-closed with a single deep gate seam.
- It is auditable and does not require introducing a new model.

## 14. Recommended Production Topology

```text
Live CLI
  -> Truth/Risk/Venue startup
  -> L1 snapshot
  -> L2 forecast (advisory)
  -> L3 research (advisory)
  -> L4 council/PM decision
  -> Direction consistency check
  -> Alpha Authority mandatory resolution
  -> Alpha Gate using measured edge only
  -> OpsGate
  -> Venue Gate
  -> RiskGuard
  -> HITL gate
  -> authorized proposal
  -> human approval
  -> OMS submit
  -> fill/reconciliation
```

## 15. Module Map

Proposed modules:

1. `alpha_semantics`
   - direction_score / probability / confidence definitions
2. `alpha_evidence`
   - OOS acquisition, calibration, buckets, provenance
3. `measured_edge`
   - measured edge resolution with direction/horizon/symbol binding
4. `alpha_authority`
   - existing authority lifecycle, mandatory production gate
5. `alpha_gate`
   - measured-edge-only gate
6. `direction_consistency`
   - L4 action vs edge direction
7. `ops_gate`
   - preserved evidence gate
8. `hitl_gate`
   - fixed canonical preflight runner
9. `trade_intent_authorization`
   - separates draft vs proposal
10. `first_order_authorization`
    - machine-judged final GO/NO-GO

## 16. Gate Matrix

| Gate | Production rule | Evidence required | Current status |
|---|---|---|---|
| L1 data | pass data quality | source/score | PASS |
| L2 evidence | SOL OOS/calibration required | artifact + buckets | MISSING |
| L2 calibration | required if probability semantics | Brier/reliability | MISSING |
| Alpha measured edge | required | OOS aligned returns | MISSING |
| Alpha Authority | mandatory ENHANCE_ACTIVE | registry/health/decay/evidence | MISSING |
| L4 decision | must be non-hold for open | decision event | PASS |
| Direction consistency | required | direction/edge/action | MISSING |
| Alpha Gate | measured edge >= min | measured edge + TCA | BLOCKED |
| OpsGate | 50 samples / 14 days or stronger | production evidence | BLOCKED |
| Venue Gate | notional >= min | venue filters | PASS |
| Truth | verified | truth snapshot | PASS |
| Reconciliation | pass | truth snapshot | PASS |
| RiskGuard | trusted/ALLOW | risk state | PASS |
| Kill Switch | NORMAL | safety state | PASS |
| Flatten | inactive | safety state | PASS |
| HITL | canonical preflight pass | fixed runner | BLOCKED |
| Approval | human confirmation | approval events | NOT REACHED |
| OMS | submit ready | venue readiness | NOT REACHED |
| FIRST_ORDER_AUTHORIZATION | all above pass | machine-judged report | BLOCKED |

## 17. Evidence Acquisition Plan

### 17.1 SOL ML artifact

Steps:

1. Acquire SOL OHLCV/feature history.
2. Train on purged/embargoed walk-forward splits.
3. Calibrate with isotonic or equivalent.
4. Persist artifact with fingerprints.
5. Evaluate OOS only.

### 17.2 Evaluation report

For SOL, per horizon and side:

- sample count
- Brier
- reliability bins
- directional accuracy
- probability bucket conditional return
- cost-adjusted return
- long/short decomposition
- regime decomposition
- drawdown/tail
- leakage controls
- provenance

### 17.3 Cost model

Collect:

- fee schedule
- spread distribution
- slippage distribution
- funding estimates
- latency/impact estimate

Then derive conservative `min_edge_bps`.

## 18. P0 / P1 / P2 in Phase B

### P0

No confirmed exploit. Highest risk design item:

- Production runtime must never fallback from missing authority to heuristic
  edge.

### P1

- confidence-as-edge
- uncalibrated direction_prob
- missing direction consistency
- missing SOL evidence
- unsupported min_edge/cost model
- HITL preflight mismatch
- TRADE_INTENT semantic ambiguity

### P2

- naming/observability mismatch
- Alpha Gate not in decision ledger
- SOL model lifecycle missing

## 19. Keep / Must Fix / Defer

### Keep unchanged

- EventShock 6-path and provenance
- Venue floor precision fix
- Truth/Risk startup
- Venue Gate
- Kill Switch / Flatten
- OpsGate fail-closed logic
- Existing authority pure-function contract

### Must fix before first order

- production edge source
- confidence removal from edge
- direction consistency
- SOL evidence
- cost/min_edge derivation
- Alpha Authority mandatory runtime
- HITL runner
- ledger state separation
- OpsGate evidence accumulation

### Can defer

- multi-alpha combination
- advanced fusion
- optional Kronos/TimesFM/Chronos
- bandit optimization

## 20. Promotion Ladder

```text
Phase B contract approved
-> TDD implementation
-> SOL evidence acquisition
-> calibration/OOS report
-> measured edge certified
-> Alpha Authority ENHANCE_ACTIVE
-> OpsGate production evidence pass
-> HITL canonical gate pass
-> E2E dry-run pass
-> static analysis pass
-> FIRST ORDER READY
-> STOP for explicit human order instruction
```

## 21. Machine-Judged First-Order Conditions

All of the following must be true before `FIRST ORDER READY`:

```text
production config valid
credentials valid
clock/heartbeat valid
data isolation valid
universe valid
L1 data valid
L2 SOL OOS/calibration evidence valid
measured_edge_bps valid and >= derived min_edge
Alpha Authority ENHANCE_ACTIVE
L4 decision non-hold
direction consistent
OpsGate GO
Venue Gate pass
Truth verified
Reconciliation pass
Risk trusted/ALLOW
Kill Switch NORMAL
Flatten inactive
HITL preflight pass
no pending approval conflict
ledger/provenance complete
```

If any condition is false, status is `NOT READY`.

## 22. Phase B Checkpoint

Status: **STOP — Phase B design complete.**

No business code was changed. No commit/push was made.

Next phase requires human approval of this Production Alpha Contract before any
implementation plan or code change.
