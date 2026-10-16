import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { GovernanceService } from '../src/server/services/GovernanceService.js';
import { TradeIntent } from '../src/server/contracts/simulation.js';

describe('Goal 2: Governance, D7 Authorization & D8 8-Predicate Conjunct Tests', () => {
  it('strictly FAILS CLOSED when no D7 authorization is provided', () => {
    const gov = new GovernanceService();
    const mockIntent: TradeIntent = {
      intent_id: 'INTENT-TEST-001',
      strategy_decision_id: 'DEC-001',
      authorization_id: null,
      symbol: 'SOLUSDT',
      side: 'BUY',
      order_type: 'LIMIT',
      requested_qty: 10,
      requested_price: 150,
      requested_notional_usdt: 1500,
      created_at_utc: new Date().toISOString(),
      status: 'PENDING_APPROVAL',
    };

    const d8Result = gov.evaluateD8({
      intent: mockIntent,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });

    assert.equal(d8Result.real_trading_eligible, false);
    assert.equal(d8Result.predicates.authorization_valid, false);
    assert.ok(d8Result.fail_closed_reasons.some(r => r.includes('P1_FAIL')));
  });

  it('fails when authorization is expired or revoked', () => {
    const gov = new GovernanceService();
    const pastDate = new Date(Date.now() - 3600000).toISOString();
    const olderDate = new Date(Date.now() - 7200000).toISOString();

    const auth = gov.issueAuthorization({
      authorization_id: 'AUTH-EXPIRED-001',
      strategy_decision_id: 'DEC-002',
      authority_id: 'AUTH-STRAT-001',
      certification_decision_ref: 'CERT-001',
      candidate_id: 'CAND-001',
      strategy_identity: 'FundingCarry_v1',
      strategy_version: '1.0.0',
      strategy_definition_fingerprint: 'FP-STRAT-1234',
      symbol: 'SOLUSDT',
      venue: 'BINANCE_FUTURES',
      account_scope_id: 'FUT-ACCT-SCOPE-1',
      maximum_notional_usdt: 3000,
      maximum_capital_usdt: 5000,
      maximum_position_pct: 0.08,
      maximum_leverage: 3.0,
      valid_from_utc: olderDate,
      valid_until_utc: pastDate,
      approved_by: 'HUMAN_GOVERNANCE_DECISION',
    });

    const mockIntent: TradeIntent = {
      intent_id: 'INTENT-TEST-002',
      strategy_decision_id: 'DEC-002',
      authorization_id: auth.authorization_id,
      symbol: 'SOLUSDT',
      side: 'BUY',
      order_type: 'LIMIT',
      requested_qty: 10,
      requested_price: 150,
      requested_notional_usdt: 1500,
      created_at_utc: new Date().toISOString(),
      status: 'PENDING_APPROVAL',
    };

    const result = gov.evaluateD8({
      intent: mockIntent,
      authorizationId: auth.authorization_id,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });

    assert.equal(result.real_trading_eligible, false);
    assert.equal(result.predicates.authorization_valid, false);
    assert.ok(result.fail_closed_reasons.some(r => r.includes('EXPIRED')));
  });

  it('fails when requested notional exceeds maximum notional ceiling', () => {
    const gov = new GovernanceService();
    const now = Date.now();
    const futureDate = new Date(now + 3600000).toISOString();
    const currentDate = new Date(now - 1000).toISOString();

    const auth = gov.issueAuthorization({
      authorization_id: 'AUTH-NOTIONAL-001',
      strategy_decision_id: 'DEC-003',
      authority_id: 'AUTH-STRAT-001',
      certification_decision_ref: 'CERT-001',
      candidate_id: 'CAND-001',
      strategy_identity: 'FundingCarry_v1',
      strategy_version: '1.0.0',
      strategy_definition_fingerprint: 'FP-STRAT-1234',
      symbol: 'SOLUSDT',
      venue: 'BINANCE_FUTURES',
      account_scope_id: 'FUT-ACCT-SCOPE-1',
      maximum_notional_usdt: 2000, // Max 2,000 USDT
      maximum_capital_usdt: 5000,
      maximum_position_pct: 0.08,
      maximum_leverage: 3.0,
      valid_from_utc: currentDate,
      valid_until_utc: futureDate,
      approved_by: 'HUMAN_GOVERNANCE_DECISION',
    });

    const overIntent: TradeIntent = {
      intent_id: 'INTENT-TEST-003',
      strategy_decision_id: 'DEC-003',
      authorization_id: auth.authorization_id,
      symbol: 'SOLUSDT',
      side: 'BUY',
      order_type: 'LIMIT',
      requested_qty: 20,
      requested_price: 150,
      requested_notional_usdt: 3000, // 3,000 USDT > 2,000 USDT limit
      created_at_utc: new Date().toISOString(),
      status: 'PENDING_APPROVAL',
    };

    const result = gov.evaluateD8({
      intent: overIntent,
      authorizationId: auth.authorization_id,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });

    assert.equal(result.real_trading_eligible, false);
    assert.equal(result.predicates.trade_intent_valid, false);
    assert.ok(result.fail_closed_reasons.some(r => r.includes('Notional violation')));
  });

  it('enforces attempt_cap = 1 consumption through the Attempt Ledger', () => {
    const gov = new GovernanceService();
    const now = Date.now();
    const futureDate = new Date(now + 3600000).toISOString();
    const currentDate = new Date(now - 1000).toISOString();

    const auth = gov.issueAuthorization({
      authorization_id: 'AUTH-CAP-001',
      strategy_decision_id: 'DEC-004',
      authority_id: 'AUTH-STRAT-001',
      certification_decision_ref: 'CERT-001',
      candidate_id: 'CAND-001',
      strategy_identity: 'FundingCarry_v1',
      strategy_version: '1.0.0',
      strategy_definition_fingerprint: 'FP-STRAT-1234',
      symbol: 'SOLUSDT',
      venue: 'BINANCE_FUTURES',
      account_scope_id: 'FUT-ACCT-SCOPE-1',
      maximum_notional_usdt: 5000,
      maximum_capital_usdt: 5000,
      maximum_position_pct: 0.08,
      maximum_leverage: 3.0,
      valid_from_utc: currentDate,
      valid_until_utc: futureDate,
      approved_by: 'HUMAN_GOVERNANCE_DECISION',
    });

    const intent: TradeIntent = {
      intent_id: 'INTENT-TEST-004',
      strategy_decision_id: 'DEC-004',
      authorization_id: auth.authorization_id,
      symbol: 'SOLUSDT',
      side: 'BUY',
      order_type: 'LIMIT',
      requested_qty: 10,
      requested_price: 150,
      requested_notional_usdt: 1500,
      created_at_utc: new Date().toISOString(),
      status: 'PENDING_APPROVAL',
    };

    // First evaluation: all conditions met
    const firstCheck = gov.evaluateD8({
      intent,
      authorizationId: auth.authorization_id,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });
    assert.equal(firstCheck.real_trading_eligible, true);

    // Verify all 8 individual predicates
    assert.equal(firstCheck.predicates.authorization_valid, true);
    assert.equal(firstCheck.predicates.runtime_readiness_valid, true);
    assert.equal(firstCheck.predicates.candidate_certification_valid, true);
    assert.equal(firstCheck.predicates.trade_intent_valid, true);
    assert.equal(firstCheck.predicates.account_scope_valid, true);
    assert.equal(firstCheck.predicates.hitl_signoff_valid, true);
    assert.equal(firstCheck.predicates.real_trading_not_permitted, true);
    assert.equal(firstCheck.predicates.cross_state_invariant_valid, true);

    // Test C07 Intent & Provenance Admission gate
    const c07Result = gov.evaluateC07(intent, auth.authorization_id);
    assert.equal(c07Result.passed, true);
    assert.equal(c07Result.gate_id, 'C07_INTENT_PROVENANCE_ADMISSION');

    // Test C08 Execution Admission gate
    const c08Result = gov.evaluateC08(firstCheck);
    assert.equal(c08Result.passed, true);
    assert.equal(c08Result.gate_id, 'C08_EXECUTION_ADMISSION');

    // Consume attempt in the Attempt Ledger
    gov.recordAttemptConsumption(auth.authorization_id, 'DEC-004', intent.intent_id);

    // Second evaluation: cross_state_invariant fails due to attempt_cap = 1 exhausted
    const secondCheck = gov.evaluateD8({
      intent,
      authorizationId: auth.authorization_id,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });
    assert.equal(secondCheck.real_trading_eligible, false);
    assert.equal(secondCheck.predicates.cross_state_invariant_valid, false);
    assert.ok(secondCheck.fail_closed_reasons.some(r => r.includes('Attempt cap exhausted')));

    // C08 must reject on exhausted attempt
    const c08Second = gov.evaluateC08(secondCheck);
    assert.equal(c08Second.passed, false);
  });

  it('revoking authorization causes immediate fail-closed across D8 and C07', () => {
    const gov = new GovernanceService();
    const now = Date.now();
    const auth = gov.issueAuthorization({
      authorization_id: 'AUTH-REVOKE-001',
      strategy_decision_id: 'DEC-REV-001',
      authority_id: 'AUTH-STRAT-001',
      certification_decision_ref: 'CERT-001',
      candidate_id: 'CAND-001',
      strategy_identity: 'FundingCarry_v1',
      strategy_version: '1.0.0',
      strategy_definition_fingerprint: 'FP-STRAT-1234',
      symbol: 'SOLUSDT',
      venue: 'BINANCE_FUTURES',
      account_scope_id: 'FUT-ACCT-SCOPE-1',
      maximum_notional_usdt: 5000,
      maximum_capital_usdt: 5000,
      maximum_position_pct: 0.08,
      maximum_leverage: 3.0,
      valid_from_utc: new Date(now - 1000).toISOString(),
      valid_until_utc: new Date(now + 3600000).toISOString(),
      approved_by: 'HUMAN_GOVERNANCE_DECISION',
    });

    const intent: TradeIntent = {
      intent_id: 'INTENT-REV-001',
      strategy_decision_id: 'DEC-REV-001',
      authorization_id: auth.authorization_id,
      symbol: 'SOLUSDT',
      side: 'BUY',
      order_type: 'LIMIT',
      requested_qty: 10,
      requested_price: 150,
      requested_notional_usdt: 1500,
      created_at_utc: new Date().toISOString(),
      status: 'PENDING_APPROVAL',
    };

    // Revoke
    const revoked = gov.revokeAuthorization(auth.authorization_id, 'HUMAN_OPERATOR_CHIEF');
    assert.equal(revoked, true);

    // C07 check
    const c07 = gov.evaluateC07(intent, auth.authorization_id);
    assert.equal(c07.passed, false);
    assert.ok(c07.reasons.some(r => r.includes('revoked')));

    // D8 check
    const d8 = gov.evaluateD8({
      intent,
      authorizationId: auth.authorization_id,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });
    assert.equal(d8.real_trading_eligible, false);
    assert.equal(d8.predicates.authorization_valid, false);
    assert.ok(d8.fail_closed_reasons.some(r => r.includes('REVOKED')));
  });
});
