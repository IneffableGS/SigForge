# H03-SOL-1H-V1 - Pre-Registration (Admission Stage)

> **Type:** Research Unit pre-registration (Admission stage, Tier 1)
> **Research Unit:** H03-SOL-1H-V1
> **Admission status:** APPROVED - Human Gate A (Tier 1 governance boundary only, D1-D6 CLOSED)
> **identity_state:** BOUNDARY_ONLY, **classification_state:** PENDING_IDENTITY
> **Schema:** docs/governance/2026-09-research-unit-artifact-schema-v1.md
> **Contract:** docs/governance/2026-09-research-unit-admission-contract-v1.md

Tier 2 fields - hypothesis identity triple, research and strategy timeframe,
dataset refs and evidence roles, dataset fingerprint, evaluation contract and
the R1-R5 classification - are NOT declared here. They are declared and frozen
at LOCK. [LOCK:field] markers below are declaration-timing markers, not values.

## 1. Unit identity (Tier 1)

    research_unit_id : H03-SOL-1H-V1
    parent_unit_id   : null
    predecessor_ids  : []
    identity_state   : BOUNDARY_ONLY
    classification_state : PENDING_IDENTITY
    classification   : ABSENT (derived from the Tier 2 triple at LOCK)

Human-explicit independent first lawful Unit. null and [] are Human Decision,
not system defaults.

    hypothesis context : H03 / Trend Following MA Crossover (context only)
    H03 = HypothesisFamily
    H03 is NOT ResearchUnit
    bare H03 = forbidden machine identity
    H03-direct-no-unit = forbidden
    H03-SOL-1H-V1 is NOT a HypothesisFamily ID
    hypothesis_family_id : [LOCK:hypothesis_family_id] (NOT declared at admission)

## 2. Data universe (Tier 1 coarse boundary)

    asset and symbol : SOLUSDT (single symbol only)
    venue            : Binance Futures (binance)
    market           : USDT-M perpetual (usdt-m-futures)
    bar timeframe intent : 1h
    bar semantics    : closed candle
    timezone         : UTC
    data source policy : real Binance market-data path
    historical reuse : NONE (no BTC or Spot reuse; no H03-v1 freeze inheritance)
    window policy    : NEW explicit [start,end)
    window start     : NOT YET SPECIFIED (no invented date; no BTC or H03 inheritance)
    window end       : NOT YET SPECIFIED (concrete window deferred to Dataset and LOCK)
    research_timeframe : [LOCK:research_timeframe]
    strategy_timeframe : [LOCK:strategy_timeframe]

## 3. Claim intent (Tier 1)

    hypothesis_family_context : H03 / Trend Following MA Crossover
    claim intent : MA20 x MA50 EVENT
    direction    : BOTH
    LONG  : independently evaluated
    SHORT : independently evaluated
    pooled claim         : FORBIDDEN
    pooled qualification : FORBIDDEN
    registry expected_direction : NOT authoritative (Human BOTH prevails)
    regime intent : TRENDING ONLY (research intent only)
    Trending V3 exact definition : NOT DECIDED (deferred)
    strategy_logic_fingerprint : [LOCK:strategy_logic_fingerprint]
    factor_family_ids          : [LOCK:factor_family_ids]
    evaluation_contract        : [LOCK:evaluation_contract]
    claim population and exact evaluation contract : NOT frozen at D-R4

No 22bps, n-count, or net thresholds are frozen in this admission.

## 4. Failure condition (Tier 1, F2 Direction-independent failure)

    F2 = Direction-independent failure.
    LONG and SHORT are independently evaluated directions.
    Neither direction may rescue, substitute, or override the other.
    Each direction is judged under later preregistered and LOCKED evaluation semantics.
    D-R4 does NOT pre-write concrete performance thresholds.
    Registry invalidation_condition is NOT mechanically copied.

## 5. Budget (Tier 1)

    tests_conducted_max = 1 (independent Human Decision for H03-SOL-1H-V1; NOT inherited from MOM-1)

## 6. OOS and claim contract reference (Tier 1)

    name    : claim_plane
    version : claim_policy_v1
    hash    : acb1e2551b5df26a1fc2d8e84bc772c8321aa1d7cc46799d379d0d31ee3ff92f

Thresholds are referenced, never restated or redefined here. hash is
system-derived from the canonical claim_policy_v1 thresholds. oos_contract_ref
is strictly distinct from Tier-2 evaluation_contract.

## 7. Requirement strategy (Tier 1, approved, no artifact in this construction)

    strategy : v2 semantics to NEW lawful Requirement (Option A, APPROVED)
    reuse    : NONE (no req-h03-direct-v1, req-h03-direct-v2, or H03-direct-no-unit reuse)
    modify   : NONE (historical Requirements untouched)
    new requirement_id : NOT YET CREATED (bound to new lawful Unit when created)

No Requirement artifact is created in this Admission Construction.

## 8. Owner, Approver, Human decision (Tier 1)

    owner    : Lyn (current assignment for H03-SOL-1H-V1; NOT inherited)
    approver : Lyn (new Human Decision for H03 D-R4 and Gate A; NOT inherited)
    human_decision : APPROVED (D1-D6 CLOSED; D6 = APPROVE GATE A)
    prereg_spec_path : docs/research/H03-SOL-1H-V1/preregistration.md
    Gate A APPROVED means the Tier-1 package may enter formal Admission build.
    Gate A is NOT Admission run, LOCK, ResearchRun, Qualification,
    Certification, or Production Strategy Authority.

## 9. LOCK-time declarations

    hypothesis_family_id       : [LOCK:hypothesis_family_id]
    factor_family_ids          : [LOCK:factor_family_ids]
    strategy_logic_fingerprint : [LOCK:strategy_logic_fingerprint]
    research_timeframe         : [LOCK:research_timeframe]
    strategy_timeframe         : [LOCK:strategy_timeframe]
    dataset_refs               : [LOCK:dataset_refs]
    dataset_roles              : [LOCK:dataset_roles]
    dataset_fingerprint        : [LOCK:dataset_fingerprint]
    dataset_sha256             : [LOCK:dataset_sha256]
    evaluation_contract        : [LOCK:evaluation_contract]
    classification             : [LOCK:classification] (R1 to R5 result)
    identity_sha256            : [LOCK:identity_sha256]
    lock_sha256                : [LOCK:lock_sha256]
    locked_at_utc              : [LOCK:locked_at_utc]

## 10. What this admission does NOT authorize

    no LOCK                 no ResearchRun              no Evidence
    no Dataset Manifest     no Qualification            no Candidate
    no Certification        no Production Strategy Authority
    no StrategyDecision     no TradeIntent              no OMS and no live
    no concrete start or end invention   no Tier-2 declaration
    no Requirement artifact creation     no historical Requirement modification

recorded_at_utc is the system instantiation time of this artifact. No decision
timestamp is written here, per the Timestamp Removal Amendment.
