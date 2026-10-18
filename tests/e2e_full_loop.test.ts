/**
 * Phase 5 End-to-End Full Loop Integration Test
 * Verifies the authoritative execution cycle across all 7 layers:
 * 1. Market Ingestion & Contract Spec (L0)
 * 2. L1 Microstructure & Technical Indicators (L1/L2)
 * 3. Market Regime & Realized Volatility Percentile (L3)
 * 4. Multi-Agent Council Consensus (L4)
 * 5. Deterministic TradeIntent Generation with Decimal Precision Snapping
 * 6. Governance C07 / D8 / HITL Admission Gates (ADR-0002)
 * 7. Simulation Execution Truth, Fee & Slippage Accounting, and WAL Ledger Settlement
 * 8. Emergency Kill Switch Fail-Closed Halt Verification
 */

import { test, describe } from 'node:test';
import assert from 'node:assert/strict';
import { BinanceService } from '../src/server/services/BinanceService.js';
import { BinanceMetadataRegistry } from '../src/server/services/BinanceMetadataRegistry.js';
import { DecimalPrecisionEngine } from '../src/server/services/DecimalPrecisionEngine.js';
import { DecisionPipelineService } from '../src/server/services/DecisionPipelineService.js';
import { GovernanceService } from '../src/server/services/GovernanceService.js';
import { SimulationService } from '../src/server/services/SimulationService.js';
import { NotificationService } from '../src/server/services/NotificationService.js';

describe('Phase 5: End-to-End Autonomous Alpha Full Loop Integration', () => {
  const bncService = new BinanceService();
  const metaRegistry = bncService.getMetadataRegistry();
  const decisionPipeline = new DecisionPipelineService(bncService, metaRegistry);
  const governanceService = new GovernanceService();
  const simulationService = new SimulationService(governanceService);
  const notificationService = new NotificationService();

  test('Stage 1 to 4: Executes deterministic L1-L4 Cognition Pipeline on live symbol', async () => {
    const analysis = await decisionPipeline.analyzeSymbol('BTCUSDT', '1h', 50000);

    assert.equal(analysis.symbol, 'BTCUSDT');
    assert.ok(analysis.indicators.currentPrice > 0);
    assert.ok(analysis.indicators.ema9 > 0);
    assert.ok(analysis.indicators.atr14 > 0);
    assert.ok(analysis.seats.length === 4);

    // Sum of dynamic regime weights should approximate 1.0
    const sumWeights = analysis.seats.reduce((sum, s) => sum + s.weight, 0);
    assert.ok(Math.abs(sumWeights - 1.0) < 0.05, `Seat weights sum ${sumWeights} must equal ~1.0`);

    // Consensus score must be between -1.0 and 1.0
    assert.ok(
      analysis.consensusScore >= -1.0 && analysis.consensusScore <= 1.0
    );
  });

  test('Stage 5: Generates compliant TradeIntent snapped by DecimalPrecisionEngine', async () => {
    const intent = await decisionPipeline.createExecutionIntent('DOGEUSDT', 'BUY', 25000);

    assert.equal(intent.symbol, 'DOGEUSDT');
    assert.ok(intent.quantity > 0);
    assert.ok(intent.notionalUsdt >= 5.0, 'Must satisfy Binance MIN_NOTIONAL ($5.0)');

    // Verify quantity conforms strictly to stepSize precision
    const spec = await bncService.getContractSpec('DOGEUSDT');
    const snapResult = DecimalPrecisionEngine.snapQuantity(intent.quantity, spec.stepSize, spec.minQty, spec.maxQty);
    assert.equal(
      intent.quantity,
      snapResult.quantityNum,
      'Intent quantity must be strictly snapped by DecimalPrecisionEngine'
    );
  });

  test('Stage 6 to 7: Evaluates C07/D8 Gates, executes simulation truth, and records economic WAL sample', async () => {
    // 1. Generate decision and intent
    const intent = await decisionPipeline.createExecutionIntent('BTCUSDT', 'BUY', 50000);

    // 2. Issue a valid D7 Production Authorization
    const auth = governanceService.issueAuthorization({
      authorization_id: `AUTH-E2E-${Date.now()}`,
      strategy_decision_id: `DEC-E2E-${Date.now()}`,
      authority_id: 'PSA-E2E-DIRECTOR',
      certification_decision_ref: 'CERT-E2E-ALPHA',
      candidate_id: 'CANDIDATE-E2E-1',
      strategy_identity: 'CognitionPipeline_L4',
      strategy_version: '2.0.0',
      strategy_definition_fingerprint: 'FP-E2E-SHA256-VALID',
      symbol: 'BTCUSDT',
      venue: 'BINANCE_FUTURES',
      account_scope_id: 'BINANCE_FUTURES_MAIN',
      maximum_notional_usdt: 100000,
      maximum_capital_usdt: 100000,
      maximum_position_pct: 30,
      maximum_leverage: 10,
      valid_from_utc: new Date(Date.now() - 60000).toISOString(),
      valid_until_utc: new Date(Date.now() + 3600000).toISOString(),
      approved_by: 'HUMAN_GOVERNANCE_DECISION',
    });

    const canonicalIntent = {
      intent_id: intent.intentId,
      symbol: 'BTCUSDT' as const,
      direction: intent.side === 'BUY' ? ('LONG' as const) : ('SHORT' as const),
      side: intent.side,
      requested_quantity: intent.quantity,
      requested_notional_usdt: intent.notionalUsdt,
      timestamp_utc: new Date().toISOString(),
      limit_price: intent.limitPrice,
      authorization_id: auth.authorization_id,
    };

    // 3. Evaluate C07 Gate
    const c07Result = governanceService.evaluateC07(canonicalIntent as any, auth.authorization_id);
    assert.equal(c07Result.passed, true, `C07 Gate must pass: ${c07Result.reasons.join(', ')}`);

    // 4. Run Simulation Truth Loop with HITL confirmation
    const simResult = simulationService.runSimulation({
      decision: {
        decision_id: auth.strategy_decision_id,
        strategy_identity: 'CognitionPipeline_L4',
        strategy_version: '2.0.0',
        symbol: 'BTCUSDT',
        direction: intent.side === 'BUY' ? 'LONG' : 'SHORT',
        conviction: 0.88,
        expected_edge_bps: 26.5,
        timeframe: '1h',
        generated_at_utc: new Date().toISOString(),
      },
      requestedPrice: intent.limitPrice,
      requestedQty: intent.quantity,
      authorizationId: auth.authorization_id,
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });

    assert.equal(simResult.success, true, `Simulation execution failed: ${simResult.rejection_reasons?.join(', ')}`);
    assert.equal(simResult.stage_reached, 'EXECUTED');
    assert.ok(simResult.execution_truth, 'Must generate immutable ExecutionTruth receipt');
    assert.ok(simResult.economic_sample, 'Must log EconomicSample with fee and slippage accounting');

    const truth = simResult.execution_truth!;
    assert.equal(truth.status, 'FILLED');
    assert.ok(truth.total_fee_usdt > 0, 'Must deduct execution fees');
    assert.ok(truth.realized_slippage_bps >= 0, 'Must model slippage');

    const sample = simResult.economic_sample!;
    assert.equal(sample.symbol, 'BTCUSDT');
    assert.ok(sample.net_pnl_usdt <= sample.gross_pnl_usdt);

    // 5. Verify Attempt Ledger consumption
    const attempts = governanceService.getAttemptLedger();
    const consumed = attempts.some(a => a.authorization_id === auth.authorization_id);
    assert.equal(consumed, true, 'Authorization must be consumed in append-only attempt ledger');
  });

  test('Stage 8: Fail-Closed Protection - Emergency Kill Switch halts execution instantly', async () => {
    // 1. Trip Kill Switch
    governanceService.setKillSwitch(true);

    const alertResult = await notificationService.dispatchAlert({
      severity: 'EMERGENCY',
      category: 'SECURITY',
      title: 'Kill Switch Activated in E2E Test',
      message: 'Halted all trading execution fail-closed',
    });
    assert.equal(alertResult.aggregated, false);

    // 2. Attempt execution under Kill Switch
    const fakeIntent = {
      intent_id: 'INTENT-KILL-TEST',
      symbol: 'BTCUSDT',
      direction: 'LONG' as const,
      side: 'BUY' as const,
      requested_quantity: 0.1,
      requested_notional_usdt: 6800,
      timestamp_utc: new Date().toISOString(),
      limit_price: 68000,
    };

    const d8Result = governanceService.evaluateD8({
      intent: fakeIntent as any,
      authorizationId: 'AUTH-TEST-KILL',
      hitlConfirmed: true,
      runtimeReady: true,
      provenanceValid: true,
    });

    assert.equal(d8Result.real_trading_eligible, false);
    assert.ok(
      d8Result.fail_closed_reasons.some(r => r.includes('Emergency Kill Switch is active')),
      'Must cite active Kill Switch in fail-closed reasons'
    );

    // Reset kill switch
    governanceService.setKillSwitch(false);
  });
});
