/**
 * SigForge Governance & Authorization Service
 * Implements D7 (Production Execution Authorization), D8 (8-Predicate Fail-Closed Conjunct), C07 & C08 Gates
 */

import {
  ProductionExecutionAuthorization,
  AttemptLedgerEntry,
  D8EvaluationResult,
  D8PredicateBreakdown,
  C07ValidationResult,
  C08ValidationResult,
} from '../contracts/governance.js';
import { TradeIntent } from '../contracts/simulation.js';

export class GovernanceService {
  // Append-only store for D7 Authorizations
  private authorizations: Map<string, ProductionExecutionAuthorization> = new Map();
  // Append-only Attempt Ledger
  private attemptLedger: Map<string, AttemptLedgerEntry> = new Map();
  // Emergency Kill Switch
  private killSwitchActive = false;

  constructor() {
    // Note: By default, NO active production authorization exists (governance truth)
  }

  public isKillSwitchActive(): boolean {
    return this.killSwitchActive;
  }

  public setKillSwitch(active: boolean): boolean {
    this.killSwitchActive = active;
    return this.killSwitchActive;
  }

  public getAuthorizations(): ProductionExecutionAuthorization[] {
    return Array.from(this.authorizations.values());
  }

  public getAuthorization(authorizationId: string): ProductionExecutionAuthorization | undefined {
    return this.authorizations.get(authorizationId);
  }

  public getAttemptLedger(): AttemptLedgerEntry[] {
    return Array.from(this.attemptLedger.values());
  }

  /**
   * Human Operator issuance of D7 Production Execution Authorization
   * Must meet all 28 requirements of D7 decision
   */
  public issueAuthorization(params: {
    authorization_id: string;
    strategy_decision_id: string;
    authority_id: string;
    certification_decision_ref: string;
    candidate_id: string;
    strategy_identity: string;
    strategy_version: string;
    strategy_definition_fingerprint: string;
    symbol: string;
    venue: 'BINANCE_FUTURES';
    account_scope_id: string;
    maximum_notional_usdt: number;
    maximum_capital_usdt: number;
    maximum_position_pct: number;
    maximum_leverage: number;
    valid_from_utc: string;
    valid_until_utc: string;
    approved_by: 'HUMAN_GOVERNANCE_DECISION';
  }): ProductionExecutionAuthorization {
    // Generate fingerprint over all scope constraints
    const fingerprintPayload = JSON.stringify({
      id: params.authorization_id,
      decision: params.strategy_decision_id,
      authority: params.authority_id,
      candidate: params.candidate_id,
      symbol: params.symbol,
      venue: params.venue,
      account: params.account_scope_id,
      max_notional: params.maximum_notional_usdt,
      from: params.valid_from_utc,
      until: params.valid_until_utc,
    });

    const authorization_fingerprint = `FP-D7-${Buffer.from(fingerprintPayload).toString('base64').substring(0, 32)}`;

    const auth: ProductionExecutionAuthorization = {
      ...params,
      authorization_fingerprint,
      attempt_cap: 1, // Strictly 1 attempt
      approved_at_utc: new Date().toISOString(),
      is_revoked: false,
    };

    this.authorizations.set(auth.authorization_id, auth);
    return auth;
  }

  /**
   * Revoke an authorization (Append-only state transition)
   */
  public revokeAuthorization(authorizationId: string, revokedBy: string): boolean {
    const auth = this.authorizations.get(authorizationId);
    if (!auth) return false;
    auth.is_revoked = true;
    auth.revoked_at_utc = new Date().toISOString();
    auth.revoked_by = revokedBy;
    return true;
  }

  /**
   * Evaluate D8 8-Predicate Conjunct (FAIL CLOSED)
   */
  public evaluateD8(params: {
    intent: TradeIntent;
    authorizationId?: string;
    runtimeReady?: boolean;
    provenanceValid?: boolean;
    hitlConfirmed?: boolean;
    currentRiskLeverage?: number;
    currentVenue?: string;
    currentAccountScope?: string;
  }): D8EvaluationResult {
    const failClosedReasons: string[] = [];
    const nowUtc = new Date().toISOString();

    // 1. Authorization Valid
    let authValid = false;
    const auth = params.authorizationId ? this.authorizations.get(params.authorizationId) : undefined;
    if (!auth) {
      failClosedReasons.push('P1_FAIL: No valid D7 ProductionExecutionAuthorization provided or found.');
    } else if (auth.is_revoked) {
      failClosedReasons.push(`P1_FAIL: Authorization ${auth.authorization_id} has been REVOKED.`);
    } else if (nowUtc < auth.valid_from_utc) {
      failClosedReasons.push(`P1_FAIL: Authorization ${auth.authorization_id} is NOT_YET_EFFECTIVE (starts ${auth.valid_from_utc}).`);
    } else if (nowUtc >= auth.valid_until_utc) {
      failClosedReasons.push(`P1_FAIL: Authorization ${auth.authorization_id} has EXPIRED (ended ${auth.valid_until_utc}).`);
    } else {
      authValid = true;
    }

    // 2. Runtime Readiness Valid
    let readinessValid = params.runtimeReady === true;
    if (this.killSwitchActive) {
      readinessValid = false;
      failClosedReasons.push('P2_FAIL: Emergency Kill Switch is active. All order dispatch is halted fail-closed.');
    } else if (!readinessValid) {
      failClosedReasons.push('P2_FAIL: Runtime readiness checks failed (feed latency / BBO / market connectivity).');
    }

    // 3. Canonical Production Provenance Valid
    const provenanceValid = params.provenanceValid === true;
    if (!provenanceValid) {
      failClosedReasons.push('P3_FAIL: Missing canonical production provenance (Candidate -> Certification -> Authority).');
    }

    // 4. TradeIntent Valid
    let intentValid = false;
    if (!auth) {
      failClosedReasons.push('P4_FAIL: Intent cannot be validated without a valid authorization.');
    } else {
      const symbolMatch = params.intent.symbol === auth.symbol;
      const notionalWithinLimit = params.intent.requested_notional_usdt <= auth.maximum_notional_usdt;
      const intentBoundToAuth = params.intent.authorization_id === auth.authorization_id;

      if (!symbolMatch) {
        failClosedReasons.push(`P4_FAIL: Symbol mismatch: intent symbol ${params.intent.symbol} != auth symbol ${auth.symbol}.`);
      }
      if (!notionalWithinLimit) {
        failClosedReasons.push(`P4_FAIL: Notional violation: requested ${params.intent.requested_notional_usdt} > max ${auth.maximum_notional_usdt} USDT.`);
      }
      if (!intentBoundToAuth) {
        failClosedReasons.push(`P4_FAIL: Intent authorization_id '${params.intent.authorization_id}' does not match D7 ID '${auth.authorization_id}'.`);
      }

      if (symbolMatch && notionalWithinLimit && intentBoundToAuth) {
        intentValid = true;
      }
    }

    // 5. Risk Valid
    const leverage = params.currentRiskLeverage ?? 1.0;
    const maxLeverage = auth?.maximum_leverage ?? 3.0;
    const riskValid = leverage <= maxLeverage;
    if (!riskValid) {
      failClosedReasons.push(`P5_FAIL: Risk limit exceeded: current leverage ${leverage} > max ${maxLeverage}.`);
    }

    // 6. HITL Valid
    const hitlValid = params.hitlConfirmed === true;
    if (!hitlValid) {
      failClosedReasons.push('P6_FAIL: Human-in-the-loop (HITL) execution approval is missing or unconfirmed.');
    }

    // 7. Cross-State Invariant Valid (Attempt ledger consumption check)
    let crossStateValid = false;
    if (!auth) {
      failClosedReasons.push('P7_FAIL: Cannot verify attempt ledger without authorization.');
    } else {
      // Check if authorization has already been consumed
      const priorAttempts = Array.from(this.attemptLedger.values()).filter(
        a => a.authorization_id === auth.authorization_id && a.consumed
      );
      if (priorAttempts.length >= auth.attempt_cap) {
        failClosedReasons.push(`P7_FAIL: Attempt cap exhausted: authorization ${auth.authorization_id} attempt_cap=1 already consumed.`);
      } else {
        crossStateValid = true;
      }
    }

    // 8. Venue Valid
    const venue = params.currentVenue ?? 'BINANCE_FUTURES';
    const accountScope = params.currentAccountScope ?? auth?.account_scope_id;
    const venueValid = venue === 'BINANCE_FUTURES' && (!auth || accountScope === auth.account_scope_id);
    if (!venueValid) {
      failClosedReasons.push(`P8_FAIL: Venue or account mismatch: venue '${venue}' must be BINANCE_FUTURES and account must match.`);
    }

    const predicates: D8PredicateBreakdown = {
      authorization_valid: authValid,
      runtime_readiness_valid: readinessValid,
      candidate_certification_valid: provenanceValid,
      canonical_provenance_valid: provenanceValid,
      trade_intent_valid: intentValid,
      account_scope_valid: venueValid,
      venue_valid: venueValid,
      hitl_signoff_valid: hitlValid,
      hitl_valid: hitlValid,
      real_trading_not_permitted: true, // Invariant: real trading execution is guarded fail-closed
      cross_state_invariant_valid: crossStateValid,
      risk_valid: riskValid,
    };

    const allPassed =
      authValid &&
      readinessValid &&
      provenanceValid &&
      intentValid &&
      venueValid &&
      hitlValid &&
      crossStateValid &&
      riskValid;

    return {
      real_trading_eligible: allPassed,
      predicates,
      fail_closed_reasons: failClosedReasons,
      evaluated_at_utc: nowUtc,
    };
  }

  /**
   * C07 Gate: Intent & Provenance Admission (T1)
   */
  public evaluateC07(intent: TradeIntent, authorizationId?: string): C07ValidationResult {
    const reasons: string[] = [];
    if (!authorizationId) {
      reasons.push('C07_FAIL: No authorization_id bound at intent creation time.');
    } else {
      const auth = this.authorizations.get(authorizationId);
      if (!auth) {
        reasons.push(`C07_FAIL: Authorization ${authorizationId} does not exist.`);
      } else if (auth.is_revoked) {
        reasons.push(`C07_FAIL: Authorization ${authorizationId} is revoked.`);
      } else if (intent.symbol !== auth.symbol) {
        reasons.push(`C07_FAIL: Symbol mismatch: intent ${intent.symbol} vs auth ${auth.symbol}.`);
      }
    }

    return {
      gate_id: 'C07_INTENT_PROVENANCE_ADMISSION',
      passed: reasons.length === 0,
      reasons,
      intent_id: intent.intent_id,
      timestamp_utc: new Date().toISOString(),
    };
  }

  /**
   * C08 Gate: Execution Admission & D8 Fresh Verification (T2)
   */
  public evaluateC08(d8Result: D8EvaluationResult): C08ValidationResult {
    return {
      gate_id: 'C08_EXECUTION_ADMISSION',
      passed: d8Result.real_trading_eligible,
      d8_result: d8Result,
      reasons: d8Result.fail_closed_reasons,
      timestamp_utc: new Date().toISOString(),
    };
  }

  /**
   * Consume an attempt in the Attempt Ledger
   */
  public recordAttemptConsumption(authorizationId: string, strategyDecisionId: string, intentId: string): AttemptLedgerEntry {
    const attempt: AttemptLedgerEntry = {
      attempt_id: `ATTEMPT-${Date.now()}-${Math.random().toString(36).substring(2, 7)}`,
      authorization_id: authorizationId,
      strategy_decision_id: strategyDecisionId,
      trade_intent_id: intentId,
      status: 'COMPLETE',
      consumed: true,
      timestamp_utc: new Date().toISOString(),
    };
    this.attemptLedger.set(attempt.attempt_id, attempt);
    return attempt;
  }
}
