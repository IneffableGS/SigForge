import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { PersistentLedgerService } from '../src/server/services/PersistentLedgerService.js';
import { GovernanceService } from '../src/server/services/GovernanceService.js';
import { SimulationService } from '../src/server/services/SimulationService.js';

describe('P2 Persistent Economic Ledger & Reconciled Simulation Tests', () => {
  const testWalPath = path.resolve(process.cwd(), '.test-wal-p2.log');

  const cleanup = () => {
    if (fs.existsSync(testWalPath)) {
      try {
        fs.unlinkSync(testWalPath);
      } catch {
        // ignore
      }
    }
  };

  it('persists execution attempts to append-only WAL with sequential checksums and enforces attempt_cap=1', () => {
    cleanup();
    const ledger = new PersistentLedgerService(testWalPath);

    const record = ledger.commitExecutionAttempt({
      authorization_id: 'AUTH-TEST-P2-001',
      intent_id: 'INTENT-001',
      symbol: 'BTCUSDT',
      side: 'BUY',
      order_type: 'MARKET_TAKER',
      requested_qty: 0.1,
      requested_price: 65000,
      executed_qty: 0.1,
      executed_price: 65015,
      fee_bps: 5.0,
      fee_usdt: 3.25,
      slippage_bps: 2.3,
      slippage_usdt: 1.5,
      funding_drift_bps: 3.0,
      gross_pnl_bps: 28.5,
      gross_pnl_usdt: 18.525,
      net_pnl_bps: 13.2,
      net_pnl_usdt: 8.58,
      recorded_at_utc: new Date().toISOString(),
    });

    assert.equal(record.wal_sequence_num, 1);
    assert.equal(record.wal_checksum.length, 64);
    assert.equal(ledger.isAuthorizationConsumed('AUTH-TEST-P2-001'), true);

    // Double-consumption must be strictly rejected
    assert.throws(
      () => {
        ledger.commitExecutionAttempt({
          authorization_id: 'AUTH-TEST-P2-001', // Duplicate!
          intent_id: 'INTENT-002',
          symbol: 'BTCUSDT',
          side: 'BUY',
          order_type: 'MARKET_TAKER',
          requested_qty: 0.1,
          requested_price: 65000,
          executed_qty: 0.1,
          executed_price: 65015,
          fee_bps: 5.0,
          fee_usdt: 3.25,
          slippage_bps: 2.3,
          slippage_usdt: 1.5,
          funding_drift_bps: 3.0,
          gross_pnl_bps: 28.5,
          gross_pnl_usdt: 18.525,
          net_pnl_bps: 13.2,
          net_pnl_usdt: 8.58,
          recorded_at_utc: new Date().toISOString(),
        });
      },
      /already been consumed/
    );

    cleanup();
  });

  it('enforces atomic concurrency mutex to prevent race conditions on parallel execution attempts', () => {
    cleanup();
    const ledger = new PersistentLedgerService(testWalPath);

    // Request 1 acquires lock
    const locked1 = ledger.acquireExecutionLock('AUTH-CONCURRENT-001', 'INTENT-1', 5000);
    assert.equal(locked1, true);

    // Request 2 tries to acquire lock on the same authorization concurrently
    const locked2 = ledger.acquireExecutionLock('AUTH-CONCURRENT-001', 'INTENT-2', 5000);
    assert.equal(locked2, false, 'Parallel concurrent attempt must fail lock acquisition');

    // Request 1 completes or releases lock
    ledger.releaseExecutionLock('AUTH-CONCURRENT-001');

    // Subsequent lock can now be acquired
    const locked3 = ledger.acquireExecutionLock('AUTH-CONCURRENT-001', 'INTENT-3', 5000);
    assert.equal(locked3, true);

    cleanup();
  });

  it('recovers state fail-closed after process crash and preserves consumed authorizations', () => {
    cleanup();
    // 1. Process A writes to WAL
    const ledgerA = new PersistentLedgerService(testWalPath);
    ledgerA.commitExecutionAttempt({
      authorization_id: 'AUTH-CRASH-TEST',
      intent_id: 'INTENT-CRASH-001',
      symbol: 'SOLUSDT',
      side: 'BUY',
      order_type: 'MARKET_TAKER',
      requested_qty: 10,
      requested_price: 150,
      executed_qty: 10,
      executed_price: 150.04,
      fee_bps: 5.0,
      fee_usdt: 0.75,
      slippage_bps: 2.6,
      slippage_usdt: 0.39,
      funding_drift_bps: 3.0,
      gross_pnl_bps: 28.5,
      gross_pnl_usdt: 4.275,
      net_pnl_bps: 12.9,
      net_pnl_usdt: 1.935,
      recorded_at_utc: new Date().toISOString(),
    });

    // 2. Process B initializes (simulating reboot / crash recovery)
    const ledgerB = new PersistentLedgerService(testWalPath);
    const stateB = ledgerB.getState();

    assert.equal(stateB.total_records_count, 1);
    assert.equal(stateB.last_sequence_num, 1);
    assert.equal(stateB.reconciliation_balanced, true);
    assert.equal(ledgerB.isAuthorizationConsumed('AUTH-CRASH-TEST'), true);

    cleanup();
  });

  it('calibrates microsecond slippage and preserves the exact economic identity: Net = Gross - Friction', () => {
    cleanup();
    const ledger = new PersistentLedgerService(testWalPath);

    const calib = ledger.simulateCalibratedExecution({
      symbol: 'BTCUSDT',
      side: 'BUY',
      orderType: 'MARKET_TAKER',
      requestedQty: 1.0,
      requestedPrice: 60000,
    });

    assert.equal(calib.feeBps, 5.0);
    assert.ok(calib.slippageBps >= 2.0); // Base half spread + square root impact
    assert.ok(calib.executedPrice > 60000); // Buy slippage is adverse

    // Verify economic identity: Net = Gross - (Fee*2 + Slippage + Funding)
    const totalFriction = (calib.feeBps * 2) + calib.slippageBps + 3.0;
    const calculatedNet = Number((calib.grossPnlBps - totalFriction).toFixed(2));
    assert.equal(calib.netPnlBps, calculatedNet);

    cleanup();
  });

  it('guarantees economic feedback to research plane CANNOT autonomously promote strategies', () => {
    cleanup();
    const ledger = new PersistentLedgerService(testWalPath);

    ledger.commitExecutionAttempt({
      authorization_id: 'AUTH-PROMOTION-CHECK',
      intent_id: 'INTENT-CHECK',
      symbol: 'ETHUSDT',
      side: 'SELL',
      order_type: 'MARKET_TAKER',
      requested_qty: 5,
      requested_price: 3200,
      executed_qty: 5,
      executed_price: 3199.2,
      fee_bps: 5.0,
      fee_usdt: 8.0,
      slippage_bps: 2.5,
      slippage_usdt: 4.0,
      funding_drift_bps: 3.0,
      gross_pnl_bps: 35.0, // High positive economic return!
      gross_pnl_usdt: 56.0,
      net_pnl_bps: 19.5,
      net_pnl_usdt: 31.2,
      recorded_at_utc: new Date().toISOString(),
    });

    const feedbacks = ledger.getResearchFeedbackSamples();
    assert.equal(feedbacks.length, 1);
    assert.equal(feedbacks[0].feedback_classification, 'EMPIRICAL_EVIDENCE_ONLY');
    // NON-NEGOTIABLE INVARIANT: Autonomous promotion strictly barred
    assert.equal(feedbacks[0].autonomous_promotion_allowed, false);

    cleanup();
  });

  it('rejects execution when authorization is revoked in a revocation race condition', () => {
    cleanup();
    const gov = new GovernanceService();
    const ledger = new PersistentLedgerService(testWalPath);
    const sim = new SimulationService(gov, ledger);

    // Issue authorization
    const auth = gov.issueAuthorization({
      authorization_id: 'AUTH-P2-RACE-001',
      strategy_decision_id: 'DEC-P2-RACE',
      authority_id: 'AUTH-STRAT-P2',
      certification_decision_ref: 'CERT-P2-001',
      candidate_id: 'CAND-P2-001',
      strategy_identity: 'STRAT-P2-RACE',
      strategy_version: '1.0.0',
      strategy_definition_fingerprint: 'FP-P2-1234',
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

    // Revoke authorization prior to simulation execution
    gov.revokeAuthorization(auth.authorization_id, 'Emergency safety halt triggered');

    const result = sim.runSimulation({
      decision: {
        decision_id: 'DEC-P2-RACE',
        strategy_identity: 'STRAT-P2-RACE',
        symbol: 'SOLUSDT',
        direction: 'LONG',
        expected_edge_bps: 30.0,
        conviction: 0.85,
        horizon: '1h',
        timestamp_utc: new Date().toISOString(),
      },
      requestedPrice: 150,
      requestedQty: 10,
      authorizationId: auth.authorization_id,
      hitlConfirmed: true,
    });

    // Strictly fails closed
    assert.equal(result.success, false);
    assert.equal(result.stage_reached, 'C07_REJECTED');
    assert.ok(result.rejection_reasons.some(r => r.includes('revoked')));

    cleanup();
  });
});
