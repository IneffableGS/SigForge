import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { GovernanceService } from '../src/server/services/GovernanceService.js';
import { SimulationService } from '../src/server/services/SimulationService.js';
import { StrategyDecision } from '../src/server/contracts/simulation.js';

describe('Goal 2: Controlled Simulation & Execution-Truth Loop Tests', () => {
  it('rejects execution at C07 if no authorization is provided', () => {
    const gov = new GovernanceService();
    const sim = new SimulationService(gov);

    const decision: StrategyDecision = {
      decision_id: 'DEC-SIM-001',
      strategy_identity: 'TrendFollower_v2',
      strategy_version: '2.1.0',
      symbol: 'BTCUSDT',
      direction: 'LONG',
      conviction: 0.85,
      expected_edge_bps: 35.0,
      timeframe: '1h',
      generated_at_utc: new Date().toISOString(),
    };

    const res = sim.runSimulation({
      decision,
      requestedPrice: 65000,
      requestedQty: 0.05,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });

    assert.equal(res.success, false);
    assert.equal(res.stage_reached, 'C07_REJECTED');
    assert.equal(res.c07_passed, false);
  });

  it('rejects execution at C08/D8 if HITL signoff is unconfirmed', () => {
    const gov = new GovernanceService();
    const sim = new SimulationService(gov);

    const now = Date.now();
    const auth = gov.issueAuthorization({
      authorization_id: 'AUTH-SIM-002',
      strategy_decision_id: 'DEC-SIM-002',
      authority_id: 'AUTH-STRAT-002',
      certification_decision_ref: 'CERT-002',
      candidate_id: 'CAND-002',
      strategy_identity: 'TrendFollower_v2',
      strategy_version: '2.1.0',
      strategy_definition_fingerprint: 'FP-STRAT-5678',
      symbol: 'BTCUSDT',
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

    const decision: StrategyDecision = {
      decision_id: 'DEC-SIM-002',
      strategy_identity: 'TrendFollower_v2',
      strategy_version: '2.1.0',
      symbol: 'BTCUSDT',
      direction: 'LONG',
      conviction: 0.85,
      expected_edge_bps: 35.0,
      timeframe: '1h',
      generated_at_utc: new Date().toISOString(),
    };

    // run without HITL
    const res = sim.runSimulation({
      decision,
      requestedPrice: 65000,
      requestedQty: 0.05,
      authorizationId: auth.authorization_id,
      hitlConfirmed: false, // NOT CONFIRMED
      runtimeReady: true,
      provenanceValid: true,
    });

    assert.equal(res.success, false);
    assert.equal(res.stage_reached, 'C08_D8_REJECTED');
    assert.equal(res.c08_passed, false);
    assert.ok(res.rejection_reasons.some(r => r.includes('P6_FAIL')));
  });

  it('completes the full loop to ExecutionTruth and EconomicSample with fee & slippage accounting', () => {
    const gov = new GovernanceService();
    const sim = new SimulationService(gov);

    const now = Date.now();
    const authId = `AUTH-SIM-003-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;
    const auth = gov.issueAuthorization({
      authorization_id: authId,
      strategy_decision_id: 'DEC-SIM-003',
      authority_id: 'AUTH-STRAT-003',
      certification_decision_ref: 'CERT-003',
      candidate_id: 'CAND-003',
      strategy_identity: 'FundingCarry_v1',
      strategy_version: '1.2.0',
      strategy_definition_fingerprint: 'FP-STRAT-9012',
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

    const decision: StrategyDecision = {
      decision_id: 'DEC-SIM-003',
      strategy_identity: 'FundingCarry_v1',
      strategy_version: '1.2.0',
      symbol: 'SOLUSDT',
      direction: 'LONG',
      conviction: 0.70,
      expected_edge_bps: 18.0, // 18.0 bps is below 22.0 bps production gate!
      timeframe: '1h',
      generated_at_utc: new Date().toISOString(),
    };

    const res = sim.runSimulation({
      decision,
      requestedPrice: 150,
      requestedQty: 10,
      authorizationId: auth.authorization_id,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });

    assert.equal(res.success, true);
    assert.equal(res.stage_reached, 'EXECUTED');
    assert.equal(res.c07_passed, true);
    assert.equal(res.c08_passed, true);

    // Verify ExecutionTruth
    const truth = res.execution_truth;
    assert.ok(truth);
    assert.equal(truth.status, 'FILLED');
    assert.equal(truth.execution_environment, 'ISOLATED_DETERMINISTIC_SIMULATION');
    assert.ok(truth.total_fee_usdt > 0, 'Fee must be deducted');
    assert.ok(truth.realized_slippage_bps > 0, 'Slippage must be modeled');

    // Verify EconomicSample is strictly derived from ExecutionTruth
    const econ = res.economic_sample;
    assert.ok(econ);
    assert.equal(econ.execution_truth_id, truth.execution_truth_id);
    assert.ok(econ.net_pnl_usdt < econ.gross_pnl_usdt, 'Net PnL must deduct fees and slippage');

    // Because expected return was 18 bps and fees+slippage took ~12 bps, net edge < 22.0
    assert.equal(econ.meets_production_threshold, false);

    // Verify feedback loop: emitted ResearchIntent
    const feedback = res.research_intent;
    assert.ok(feedback);
    assert.equal(feedback.trigger_reason, 'SUB_THRESHOLD_EDGE');
    assert.equal(feedback.target_net_edge_bps, 22.0);
    assert.match(feedback.recommended_research_focus, /22.0 bps/);

    // Verify FourTruths Distinction
    const fourTruths = sim.getFourTruths();
    assert.equal(fourTruths.length > 0, true);
    const latestTruth = fourTruths[fourTruths.length - 1];
    assert.equal(latestTruth.reconciliation_status, 'MATCHED');
    assert.ok(latestTruth.research_truth.expected_edge_bps > 0, 'Research truth has expected edge');
    assert.ok(latestTruth.feasibility_truth.eligible_for_execution, 'Feasibility truth confirmed');
    assert.ok(latestTruth.execution_truth !== null, 'Execution truth is populated');
    assert.ok(latestTruth.economic_truth !== null, 'Economic truth is populated');
    assert.equal(latestTruth.execution_truth!.execution_environment, 'ISOLATED_DETERMINISTIC_SIMULATION');

    // Verify Reconciliation Balancing
    const recon = sim.reconcileExecutionState();
    assert.equal(recon.balanced, true);
    assert.equal(recon.discrepancies.length, 0);
    assert.ok(recon.execution_truths_count >= 1);
    assert.ok(recon.economic_samples_count >= 1);
    assert.ok(recon.attempt_ledger_count >= 1);
  });

  it('enforces fail-closed recovery for pending intents on system restart', () => {
    const gov = new GovernanceService();
    const sim = new SimulationService(gov);

    // Run recovery on empty/clean state
    const recovery = sim.recoverPendingIntents();
    assert.equal(recovery.aborted_count, 0);

    // State reconciliation is clean
    const recon = sim.reconcileExecutionState();
    assert.equal(recon.balanced, true);
    assert.equal(recon.discrepancies.length, 0);
  });
});
