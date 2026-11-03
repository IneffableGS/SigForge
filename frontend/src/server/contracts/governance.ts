/**
 * SigForge Canonical Contracts - Governance & Production Authorization Plane
 * Governed by (canonical names; historical codes in docs/architecture/naming-conventions.md):
 * - Production execution authorization (human gate HG-D7-PRODUCTION-EXECUTION-AUTHORIZATION-001, 2026-09-26)
 * - Production execution eligibility: 8-predicate conjunct (fail-closed)
 * - Canonical trade-intent gate: intent & provenance admission
 * - Production execution authority: execution & readiness admission
 */

export interface ProductionExecutionAuthorization {
  authorization_id: string; // e.g. "AUTH-D7-20261016-SOL-001"
  authorization_fingerprint: string; // Cryptographic hash over all scope fields
  strategy_decision_id: string; // 1:1 binding to specific StrategyDecision
  authority_id: string; // Production Strategy Authority ID
  certification_decision_ref: string; // Ref to Certification
  candidate_id: string; // Ref to Candidate
  strategy_identity: string; // Exact match (e.g., "FundingRateCarry_v1")
  strategy_version: string; // Exact match (e.g., "1.2.0")
  strategy_definition_fingerprint: string;
  symbol: string; // Exact single-symbol match (e.g. "SOLUSDT") - no wildcards
  venue: 'BINANCE_FUTURES'; // Exact match only
  account_scope_id: string; // Exact match (e.g. "FUT-ACCT-SCOPE-1")
  maximum_notional_usdt: number; // Hard ceiling (actual <= max_notional)
  maximum_capital_usdt: number;
  maximum_position_pct: number;
  maximum_leverage: number;
  valid_from_utc: string; // UTC ISO-8601
  valid_until_utc: string; // UTC ISO-8601
  attempt_cap: 1; // Strict attempt cap = 1 (one authorization -> one real execution attempt)
  approved_by: 'HUMAN_GOVERNANCE_DECISION'; // Required human approval (no AI auto-grant)
  approved_at_utc: string;
  is_revoked: boolean;
  revoked_at_utc?: string;
  revoked_by?: string;
}

export type AttemptLedgerStatus = 'RESERVED' | 'SUBMITTING' | 'SUBMITTED' | 'ABORTED' | 'COMPLETE';

export interface AttemptLedgerEntry {
  attempt_id: string;
  authorization_id: string;
  strategy_decision_id: string;
  trade_intent_id: string;
  status: AttemptLedgerStatus;
  consumed: boolean; // Once consumed, execution opportunity cannot be restored
  timestamp_utc: string;
}

export interface EligibilityPredicateBreakdown {
  // Predicate 1: Authorization exists, valid fingerprint, not expired, not revoked
  authorization_valid: boolean;
  // Predicate 2: Fresh feeds, latency within limit, exchange connection live
  runtime_readiness_valid: boolean;
  // Predicate 3: Candidate -> Certification -> Production Strategy Authority exact chain
  candidate_certification_valid: boolean;
  canonical_provenance_valid: boolean;
  // Predicate 4: Intent bound to authorization, symbol exact match, notional <= max_notional
  trade_intent_valid: boolean;
  // Predicate 5: Venue is BINANCE_FUTURES, account matches account_scope_id
  account_scope_valid: boolean;
  venue_valid: boolean;
  // Predicate 6: Human In The Loop signoff confirmed
  hitl_signoff_valid: boolean;
  hitl_valid: boolean;
  // Predicate 7: Real trading fail-closed invariant
  real_trading_not_permitted: boolean;
  // Predicate 8: Attempt ledger unconsumed, no duplicate submissions
  cross_state_invariant_valid: boolean;
  // Additional safety checks
  risk_valid: boolean;
}

export interface EligibilityEvaluationResult {
  real_trading_eligible: boolean; // Derived boolean: ALL 8 MUST BE TRUE
  predicates: EligibilityPredicateBreakdown;
  fail_closed_reasons: string[];
  evaluated_at_utc: string;
}

export interface C07ValidationResult {
  gate_id: 'C07_INTENT_PROVENANCE_ADMISSION';
  passed: boolean;
  reasons: string[];
  intent_id: string;
  timestamp_utc: string;
}

export interface C08ValidationResult {
  gate_id: 'C08_EXECUTION_ADMISSION';
  passed: boolean;
  eligibility_result: EligibilityEvaluationResult;
  reasons: string[];
  timestamp_utc: string;
}
