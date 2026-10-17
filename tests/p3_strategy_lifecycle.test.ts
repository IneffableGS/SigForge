import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { GovernanceService } from '../src/server/services/GovernanceService.js';
import { StrategyLifecycleService } from '../src/server/services/StrategyLifecycleService.js';

describe('P3 Continuous Research & Strategy Lifecycle Management Tests', () => {
  it('detects alpha decay and automatically triggers circuit-breaker revocation when net edge is consecutively sub-threshold', () => {
    const gov = new GovernanceService();
    const lifecycle = new StrategyLifecycleService(gov);

    // Issue an active production authorization for FundingCarry_v1
    const auth = gov.issueAuthorization({
      authorization_id: 'AUTH-DECAY-TEST-001',
      strategy_decision_id: 'DEC-DECAY-001',
      authority_id: 'AUTH-STRAT-DECAY',
      certification_decision_ref: 'CERT-DECAY-001',
      candidate_id: 'CAND-DECAY-001',
      strategy_identity: 'FundingCarry_v1',
      strategy_version: '1.2.0',
      strategy_definition_fingerprint: 'FP-STRAT-DECAY-123',
      symbol: 'SOLUSDT',
      venue: 'BINANCE_FUTURES',
      account_scope_id: 'FUT-ACCT-SCOPE-1',
      maximum_notional_usdt: 5000,
      maximum_capital_usdt: 5000,
      maximum_position_pct: 0.08,
      maximum_leverage: 3.0,
      valid_from_utc: new Date(Date.now() - 60000).toISOString(),
      valid_until_utc: new Date(Date.now() + 3600000).toISOString(),
      approved_by: 'HUMAN_GOVERNANCE_DECISION',
    });

    assert.equal(auth.is_revoked, false);

    // Observation 1: sub-threshold (15.0 bps < 22.0 bps)
    const obs1 = lifecycle.recordAlphaObservation('HR-C1', 15.0);
    assert.equal(obs1.tracker.consecutive_sub_threshold_observations, 3); // initial was 2, now 3!
    assert.equal(obs1.circuit_breaker_triggered, true); // Breached threshold (3 >= 3)!
    assert.equal(obs1.tracker.decay_status, 'REVOCATION_TRIGGERED');

    // Verify that GovernanceService received the auto-revocation call!
    const updatedAuth = gov.getAuthorization('AUTH-DECAY-TEST-001');
    assert.ok(updatedAuth);
    assert.equal(updatedAuth.is_revoked, true);
    assert.match(updatedAuth.revoked_by || '', /Automated Alpha Decay Circuit Breaker/);
  });

  it('detects severe feature and data drift via KS-statistic and PSI', () => {
    const lifecycle = new StrategyLifecycleService();

    // Baseline: low volatility funding rate distribution
    const baseline = [0.01, 0.012, 0.015, 0.014, 0.013];

    // Current: severe regime shift with 5x higher mean and variance
    const shifted = [0.15, 0.18, 0.22, 0.19, 0.25];

    const drift = lifecycle.evaluateDrift('funding_rate', 'SOLUSDT', baseline, shifted);

    assert.equal(drift.feature_name, 'funding_rate');
    assert.ok(drift.ks_statistic > 0.35);
    assert.ok(drift.psi_index > 0.25);
    assert.equal(drift.drift_status, 'SEVERE_DRIFT');

    // Stable distribution test
    const stable = [0.011, 0.013, 0.014, 0.012, 0.015];
    const stableDrift = lifecycle.evaluateDrift('funding_rate_stable', 'SOLUSDT', baseline, stable);
    assert.equal(stableDrift.drift_status, 'STABLE');
  });

  it('queries falsification knowledge base and rejects repeating known falsified parameter spaces', () => {
    const lifecycle = new StrategyLifecycleService();

    const knowledge = lifecycle.getFalsificationKnowledge();
    assert.ok(knowledge.length >= 2);

    const costErosionEntry = knowledge.find(k => k.failure_category === 'COST_FLOOR_EROSION');
    assert.ok(costErosionEntry);
    assert.match(costErosionEntry.rejection_root_cause, /friction floor/i);

    // Test Anti-Repetition guard
    const forbiddenCheck = lifecycle.isExperimentForbidden('4h_Momentum_Breakout', 2);
    assert.equal(forbiddenCheck.forbidden, true);
    assert.match(forbiddenCheck.reason || '', /Forbidden by FALSIFY-001-RET4H/);

    // Compliant parameter check (> 4h holding period)
    const allowedCheck = lifecycle.isExperimentForbidden('4h_Momentum_Breakout', 24);
    assert.equal(allowedCheck.forbidden, false);
  });

  it('enforces human approval boundary on AI experiment recommendations', () => {
    const lifecycle = new StrategyLifecycleService();

    const recs = lifecycle.getRecommendations();
    assert.ok(recs.length >= 2);

    for (const r of recs) {
      assert.equal(r.requires_human_approval, true);
      assert.equal(r.approval_status, 'PENDING_HUMAN_APPROVAL');
    }

    // Human operator explicit approval
    const approved = lifecycle.approveRecommendation(recs[0].recommendation_id, 'HEAD_OF_QUANT_RESEARCH');
    assert.equal(approved.approval_status, 'APPROVED');
    assert.equal(approved.approved_by, 'HEAD_OF_QUANT_RESEARCH');
    assert.ok(approved.approved_at_utc);
  });
});
