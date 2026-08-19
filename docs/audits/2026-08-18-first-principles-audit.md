# SigForge First-Principles Audit

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `f931b75`
- Mode: architecture / economic / statistical audit, no production code change

## 1. First-Principles Model

```text
Market
  -> Data
  -> Features / State
  -> Hypothesis / Signal
  -> Expected Return
  -> Gross Edge
  -> Execution Costs / TCA
  -> Net Edge
  -> Statistical Uncertainty
  -> Robust Certification
  -> Candidate Selection
  -> Portfolio / Risk
  -> Execution Feasibility
  -> Trade Recommendation
  -> Human Approval
  -> Order
  -> Fill
  -> Truth / Reconciliation
  -> Outcome
  -> Feedback / Research
```

Current code maps to this chain:

| Step | Current location | Authority |
| --- | --- | --- |
| Market/Data | L0/L1 | data plane |
| Features/State | L2 factor/prediction | research |
| Hypothesis/Signal | L2/L3/L7 alpha | research |
| Expected/Gross/Net edge | evidence_pipeline/evidence_validation | research evidence |
| Uncertainty/CI/certification | evidence_pipeline/evidence_validation | research evidence |
| Candidate selection | opportunity/universe | research |
| Portfolio/Risk | L4/L5 Risk | production |
| Execution feasibility | L5 venue/OMS | production |
| Recommendation | TradeIntent | decision |
| Approval | Approval/HITL | human |
| Order/Fill/Truth/Reconciliation | L5 OMS/truth/recovery | production |
| Outcome/Feedback | L7 ledgers/evolution | research feedback |

## 2. Candidate Definition

A candidate should be:

```text
symbol
horizon
direction
strategy/model
expected gross edge
expected costs
expected net edge
uncertainty
certification status
risk state
execution feasibility
```

The system has partial support through `AlphaSignal`, `AlphaEvidence`, and
universe/opportunity candidates, but the First-Order path currently hard-codes
`symbols: [SOL/USDT]` in `config/small_live`. The candidate model is therefore
usable but not fully first-class at the authorization boundary.

## 3. Alpha Economic Definition

Correct first-principles definition:

```text
Alpha = tradeable conditional expected return
        - execution costs
        - required risk adjustment
```

Current pipeline represents the first two terms:

```text
signed return -> gross edge -> TCA -> net edge
```

Risk adjustment is applied downstream in RiskGuard, not inside AlphaEvidence.
This separation is acceptable; however, a certified candidate should not claim
risk-adjusted excess return unless risk is explicit.

## 4. 22 bps Reassessment

```text
22 bps is not a universal truth; it is the current production certification
policy:

conservative TCA = 17 bps
statistical buffer = 5 bps
=> min net CI lower = 22 bps
```

This is an economic + governance policy, not a mathematical definition of
Alpha. It remains frozen for now.

## 5. Universe Model

Current repo has universe/opportunity discovery modules, but `small_live` is
single-symbol. Recommendation:

```text
HYBRID:
  cheap universe screening
  -> focused candidate research
  -> certification
  -> ranking
  -> portfolio/risk
  -> execution
```

Do not implement market-wide discovery immediately; the existing universe
modules are enough to phase it in when Alpha discovery is no longer
SOL-specific.

## 6. First Order Definition

First Order should be candidate-level, not symbol-level:

```text
FIRST_ORDER =
  a certified candidate
  + economic edge after TCA
  + statistical robustness
  + liquidity/venue feasibility
  + risk/safety approval
  + runtime/OMS/truth/reconciliation ready
  + HITL approval
```

Current `FIRST_ORDER` is implicitly SOL/USDT 6h because `small_live` config is
single-symbol. This is a reasonable MVP limit, not a fatal architecture error,
but it should be reframed.

## 7. Research / Recommendation / Authorization / Execution

```text
Discovery       != Recommendation
Recommendation  != Authorization
Authorization   != Order
```

Current code has separate `TradeIntent`, Approval, and execution layers. This
boundary is valid.

## 8. Current SOL Status

```text
CURRENT_SOL_STATUS = LOCAL_BLOCK
```

SOL/USDT 6h failure is a local candidate/horizon negative, not proof that the
system has no tradeable opportunity. It must not be upgraded into a system-level
blocker.

## 9. Over-Coupling Check

```text
SOL-specific assumptions      = present in config only, acceptable MVP
single-symbol assumptions     = present in small_live config, acceptable MVP
single-horizon assumptions    = primary 6h, contract-frozen
alpha pipeline/execution      = decoupled (AlphaProvider/Evidence/Authority)
research evidence/asset       = currently SOL-specific but not code-coupled
First Order/one candidate     = implicit, needs candidate-level reframing
```

No large refactor is required.

## 10. Recommended Mainline

```text
Market Universe
-> Data Quality
-> Market State
-> Alpha Discovery
-> Candidate
-> Economic Edge
-> Statistical Certification
-> Candidate Ranking
-> Portfolio/Risk
-> Execution Feasibility
-> Recommendation
-> Authorization
-> Execution
-> Truth/Reconciliation
-> Outcome
-> Research Feedback
```

Mapping to current architecture:

```text
Market Universe         = EXISTS (universe modules)
Data Quality            = EXISTS (L1 quality/gates)
Market State            = EXISTS (L2/L3)
Alpha Discovery         = EXISTS (research pipeline)
Candidate               = PARTIAL (needs candidate-level first-order binding)
Economic Edge           = EXISTS (evidence pipeline)
Statistical Certification = PARTIAL (normal CI; robustness policy added)
Candidate Ranking       = EXISTS (universe/opportunity)
Portfolio/Risk          = EXISTS (RiskGuard)
Execution Feasibility   = EXISTS (venue/OMS)
Recommendation          = EXISTS (TradeIntent)
Authorization           = EXISTS (FirstOrder/Approval)
Execution               = EXISTS (L5 OMS)
Truth/Reconciliation    = EXISTS (truth/reconciliation)
Outcome                 = EXISTS (L7)
Research Feedback       = EXISTS (L7 evolution)
```

## 11. Decision

```text
IMPLEMENTATION_REQUIRED = NO_FOR_THIS_WAVE
```

The architecture is fundamentally sound. The highest-value next step is not
more code, but:

```text
1. obtain a new economically motivated long-history data source, or
2. widen the universe with existing discovery modules after a candidate-level
   First-Order contract is defined.
```

## 12. Final Machine Judgement

```text
FIRST_PRINCIPLES_MODEL = COMPLETE
ECONOMIC_CHAIN = VALID (risk adjustment downstream)
STATISTICAL_CERTIFICATION = PARTIAL (normal CI + required robustness policy)
UNIVERSE_MODEL = HYBRID
CANDIDATE_MODEL = NEEDS_LIGHT_REFRAME
FIRST_ORDER_DEFINITION = NEEDS_LIGHT_REFRAME
RESEARCH_TO_PRODUCTION_BOUNDARY = VALID
CURRENT_SOL_STATUS = LOCAL_BLOCK
RECOMMENDED_MAINLINE = Universe -> Data -> Discovery -> Candidate -> Evidence -> Risk -> Execution -> Truth -> Learning
IMPLEMENTATION_REQUIRED = NO
FIRST_ORDER_AUTHORIZATION = BLOCKED
REAL_TRADING = NO
PUSH = NO
PR = NO
FROZEN_ZONE = ZERO_DIFF
```
