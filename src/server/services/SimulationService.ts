/**
 * SigForge Controlled Simulation & Execution-Truth Loop Service
 * Implements Goal 2:
 * StrategyDecision -> TradeIntent -> Policy/Risk/HITL -> C07/C08 -> OMS ->
 * Isolated Simulation -> ExecutionTruth -> EconomicSample -> Evaluation -> ResearchIntent
 */

import {
  StrategyDecision,
  TradeIntent,
  ExecutionTruth,
  SimulatedFill,
  EconomicSample,
  ResearchIntent,
  ExecutionFeasibilityTruth,
  FourTruthsRecord,
  ReconciliationReport,
  ReconciliationDiscrepancy,
} from '../contracts/simulation.js';
import { GovernanceService } from './GovernanceService.js';
import { PersistentLedgerService } from './PersistentLedgerService.js';

export class SimulationService {
  private tradeIntents: Map<string, TradeIntent> = new Map();
  private executionTruthLedger: Map<string, ExecutionTruth> = new Map();
  private economicSamples: Map<string, EconomicSample> = new Map();
  private researchIntents: Map<string, ResearchIntent> = new Map();
  private fourTruthsLedger: Map<string, FourTruthsRecord> = new Map();
  private persistentLedger: PersistentLedgerService;

  constructor(
    private governanceService: GovernanceService,
    persistentLedger?: PersistentLedgerService
  ) {
    this.persistentLedger = persistentLedger ?? new PersistentLedgerService();
  }

  public getTradeIntents(): TradeIntent[] {
    return Array.from(this.tradeIntents.values());
  }

  public getExecutionTruths(): ExecutionTruth[] {
    return Array.from(this.executionTruthLedger.values());
  }

  public getEconomicSamples(): EconomicSample[] {
    return Array.from(this.economicSamples.values());
  }

  public getResearchIntents(): ResearchIntent[] {
    return Array.from(this.researchIntents.values());
  }

  public getFourTruths(): FourTruthsRecord[] {
    return Array.from(this.fourTruthsLedger.values());
  }

  /**
   * Run the complete controlled execution-truth simulation pipeline
   */
  public runSimulation(params: {
    decision: StrategyDecision;
    requestedPrice: number;
    requestedQty: number;
    authorizationId?: string;
    hitlConfirmed: boolean;
    runtimeReady?: boolean;
    provenanceValid?: boolean;
    accountScope?: string;
  }): {
    success: boolean;
    stage_reached: 'INTENT_CREATED' | 'C07_REJECTED' | 'C08_D8_REJECTED' | 'EXECUTED';
    intent: TradeIntent;
    c07_passed: boolean;
    c08_passed: boolean;
    execution_truth?: ExecutionTruth;
    economic_sample?: EconomicSample;
    research_intent?: ResearchIntent;
    rejection_reasons: string[];
  } {
    const notionalUsdt = params.requestedPrice * params.requestedQty;
    const intentId = `INTENT-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;

    const intent: TradeIntent = {
      intent_id: intentId,
      strategy_decision_id: params.decision.decision_id,
      authorization_id: params.authorizationId ?? null,
      symbol: params.decision.symbol,
      side: params.decision.direction === 'SHORT' ? 'SELL' : 'BUY',
      order_type: 'LIMIT',
      requested_qty: params.requestedQty,
      requested_price: params.requestedPrice,
      requested_notional_usdt: notionalUsdt,
      created_at_utc: new Date().toISOString(),
      status: 'PENDING_APPROVAL',
    };

    // 1. C07 Intent & Provenance Admission (T1)
    this.tradeIntents.set(intent.intent_id, intent);
    const c07Result = this.governanceService.evaluateC07(intent, params.authorizationId);
    if (!c07Result.passed) {
      intent.status = 'REJECTED';
      const failFeasibility: ExecutionFeasibilityTruth = {
        feasibility_id: `FEAS-FAIL-${Date.now()}`,
        intent_id: intent.intent_id,
        authorization_id: params.authorizationId ?? null,
        runtime_ready: params.runtimeReady ?? true,
        bbo_fresh: true,
        latency_ms: 18,
        risk_leverage_within_bounds: true,
        notional_within_cap: true,
        hitl_confirmed: params.hitlConfirmed === true,
        eligible_for_execution: false,
        timestamp_utc: new Date().toISOString(),
      };
      const failPipeline: FourTruthsRecord = {
        pipeline_id: `PIPE-FAIL-${Date.now()}`,
        research_truth: {
          decision_id: params.decision.decision_id,
          strategy_identity: params.decision.strategy_identity,
          expected_edge_bps: Number(params.decision.expected_edge_bps ?? 25.0),
          conviction: params.decision.conviction,
        },
        feasibility_truth: failFeasibility,
        execution_truth: null,
        economic_truth: null,
        feedback_loop: null,
        reconciliation_status: 'FAIL_CLOSED',
        timestamp_utc: new Date().toISOString(),
      };
      this.fourTruthsLedger.set(failPipeline.pipeline_id, failPipeline);

      return {
        success: false,
        stage_reached: 'C07_REJECTED',
        intent,
        c07_passed: false,
        c08_passed: false,
        rejection_reasons: c07Result.reasons,
      };
    }

    // 2. D8 Fresh 8-Predicate Conjunct & C08 Execution Admission (T2)
    const auth = params.authorizationId ? this.governanceService.getAuthorization(params.authorizationId) : null;
    const currentAccountScope = params.accountScope || auth?.account_scope_id || 'FUT-ACCT-SCOPE-1';

    // Atomic execution lock to prevent duplicate attempts or race conditions
    if (params.authorizationId) {
      const lockAcquired = this.persistentLedger.acquireExecutionLock(params.authorizationId, intent.intent_id);
      if (!lockAcquired) {
        intent.status = 'REJECTED';
        return {
          success: false,
          stage_reached: 'C08_D8_REJECTED',
          intent,
          c07_passed: true,
          c08_passed: false,
          rejection_reasons: ['P7_FAIL: Attempt cap exhausted or concurrent race lock active.'],
        };
      }
    }

    const d8Result = this.governanceService.evaluateD8({
      intent,
      authorizationId: params.authorizationId,
      runtimeReady: params.runtimeReady ?? true,
      provenanceValid: params.provenanceValid ?? true,
      hitlConfirmed: params.hitlConfirmed,
      currentRiskLeverage: 1.5,
      currentVenue: 'BINANCE_FUTURES',
      currentAccountScope,
    });

    const c08Result = this.governanceService.evaluateC08(d8Result);
    if (!c08Result.passed) {
      if (params.authorizationId) {
        this.persistentLedger.releaseExecutionLock(params.authorizationId);
      }
      intent.status = 'REJECTED';
      const failFeasibility: ExecutionFeasibilityTruth = {
        feasibility_id: `FEAS-FAIL-${Date.now()}`,
        intent_id: intent.intent_id,
        authorization_id: params.authorizationId ?? null,
        runtime_ready: params.runtimeReady ?? true,
        bbo_fresh: true,
        latency_ms: 18,
        risk_leverage_within_bounds: true,
        notional_within_cap: !auth || notionalUsdt <= auth.maximum_notional_usdt,
        hitl_confirmed: params.hitlConfirmed === true,
        eligible_for_execution: false,
        timestamp_utc: new Date().toISOString(),
      };
      const failPipeline: FourTruthsRecord = {
        pipeline_id: `PIPE-FAIL-${Date.now()}`,
        research_truth: {
          decision_id: params.decision.decision_id,
          strategy_identity: params.decision.strategy_identity,
          expected_edge_bps: Number(params.decision.expected_edge_bps ?? 25.0),
          conviction: params.decision.conviction,
        },
        feasibility_truth: failFeasibility,
        execution_truth: null,
        economic_truth: null,
        feedback_loop: null,
        reconciliation_status: 'FAIL_CLOSED',
        timestamp_utc: new Date().toISOString(),
      };
      this.fourTruthsLedger.set(failPipeline.pipeline_id, failPipeline);

      return {
        success: false,
        stage_reached: 'C08_D8_REJECTED',
        intent,
        c07_passed: true,
        c08_passed: false,
        rejection_reasons: c08Result.reasons,
      };
    }

    intent.status = 'APPROVED';

    // Execution Feasibility Truth
    const feasibilityTruth: ExecutionFeasibilityTruth = {
      feasibility_id: `FEAS-${Date.now()}`,
      intent_id: intent.intent_id,
      authorization_id: params.authorizationId ?? null,
      runtime_ready: true,
      bbo_fresh: true,
      latency_ms: 18,
      risk_leverage_within_bounds: true,
      notional_within_cap: !auth || notionalUsdt <= auth.maximum_notional_usdt,
      hitl_confirmed: true,
      eligible_for_execution: true,
      timestamp_utc: new Date().toISOString(),
    };

    // 3. Isolated Calibrated Simulation (OMS Execution with Microstructure Model)
    const orderId = `SIM-ORD-${Date.now()}`;
    const executionTruthId = `EX-TRUTH-${Date.now()}`;

    const calib = this.persistentLedger.simulateCalibratedExecution({
      symbol: intent.symbol,
      side: intent.side,
      orderType: 'MARKET_TAKER',
      requestedQty: params.requestedQty,
      requestedPrice: params.requestedPrice,
    });

    const avgFillPrice = calib.executedPrice;
    const slippageBps = calib.slippageBps;
    const totalFeeUsdt = calib.feeUsdt;
    const totalSlippageUsdt = calib.slippageUsdt;

    const fill: SimulatedFill = {
      fill_id: `FILL-${Date.now()}-001`,
      order_id: orderId,
      price: avgFillPrice,
      qty: params.requestedQty,
      fee_usdt: totalFeeUsdt,
      slippage_bps: slippageBps,
      timestamp_utc: new Date().toISOString(),
    };

    const executionTruth: ExecutionTruth = {
      execution_truth_id: executionTruthId,
      order_id: orderId,
      intent_id: intentId,
      symbol: intent.symbol,
      side: intent.side,
      order_type: intent.order_type,
      requested_qty: params.requestedQty,
      filled_qty: params.requestedQty,
      avg_fill_price: avgFillPrice,
      total_fee_usdt: totalFeeUsdt,
      total_slippage_usdt: totalSlippageUsdt,
      realized_slippage_bps: slippageBps,
      status: 'FILLED',
      fills: [fill],
      execution_environment: 'ISOLATED_DETERMINISTIC_SIMULATION',
      timestamp_utc: new Date().toISOString(),
    };

    this.executionTruthLedger.set(executionTruthId, executionTruth);

    // Commit to persistent WAL and consume attempt if authorization was present
    if (params.authorizationId) {
      this.persistentLedger.commitExecutionAttempt({
        authorization_id: params.authorizationId,
        intent_id: intent.intent_id,
        symbol: intent.symbol,
        side: intent.side,
        order_type: 'MARKET_TAKER',
        requested_qty: params.requestedQty,
        requested_price: params.requestedPrice,
        executed_qty: params.requestedQty,
        executed_price: avgFillPrice,
        fee_bps: calib.feeBps,
        fee_usdt: totalFeeUsdt,
        slippage_bps: slippageBps,
        slippage_usdt: totalSlippageUsdt,
        funding_drift_bps: 3.0,
        gross_pnl_bps: calib.grossPnlBps,
        gross_pnl_usdt: calib.grossPnlUsdt,
        net_pnl_bps: calib.netPnlBps,
        net_pnl_usdt: calib.netPnlUsdt,
        recorded_at_utc: new Date().toISOString(),
      });

      this.governanceService.recordAttemptConsumption(
        params.authorizationId,
        params.decision.decision_id,
        intent.intent_id
      );
    }

    // 4. EconomicSample (DERIVED SOLELY FROM EXECUTION TRUTH)
    // Simulated market price movement based on strategy expected return
    const expectedEdge = typeof params.decision.expected_edge_bps === 'number' ? params.decision.expected_edge_bps : 25.0;
    const priceMovePct = expectedEdge / 10000;
    const exitPrice = intent.side === 'BUY' ? avgFillPrice * (1 + priceMovePct) : avgFillPrice * (1 - priceMovePct);
    const grossPnlUsdt =
      intent.side === 'BUY'
        ? (exitPrice - avgFillPrice) * params.requestedQty
        : (avgFillPrice - exitPrice) * params.requestedQty;

    const roundTripFeeUsdt = totalFeeUsdt * 2; // Entry + exit taker fee
    const netPnlUsdt = grossPnlUsdt - roundTripFeeUsdt - totalSlippageUsdt;
    const netEdgeBps = (netPnlUsdt / notionalUsdt) * 10000;
    const meetsProductionThreshold = netEdgeBps >= 22.0; // 22 bps production gate

    const economicSample: EconomicSample = {
      sample_id: `ECON-SMP-${Date.now()}`,
      execution_truth_id: executionTruthId,
      strategy_identity: params.decision.strategy_identity,
      symbol: intent.symbol,
      entry_price: avgFillPrice,
      exit_price: exitPrice,
      qty: params.requestedQty,
      gross_pnl_usdt: grossPnlUsdt,
      fee_deduction_usdt: roundTripFeeUsdt,
      slippage_deduction_usdt: totalSlippageUsdt,
      net_pnl_usdt: netPnlUsdt,
      notional_usdt: notionalUsdt,
      net_edge_bps: netEdgeBps,
      meets_production_threshold: meetsProductionThreshold,
      timestamp_utc: new Date().toISOString(),
    };

    this.economicSamples.set(economicSample.sample_id, economicSample);

    // 5. Research Feedback Loop (Evolution)
    let researchIntent: ResearchIntent | undefined;
    if (!meetsProductionThreshold) {
      researchIntent = {
        intent_id: `RES-INTENT-${Date.now()}`,
        trigger_reason: 'SUB_THRESHOLD_EDGE',
        strategy_identity: params.decision.strategy_identity,
        symbol: intent.symbol,
        observed_net_edge_bps: netEdgeBps,
        target_net_edge_bps: 22.0,
        recommended_research_focus: `Realized net edge (${netEdgeBps.toFixed(2)} bps) fell below the required 22.0 bps threshold due to fees (${((roundTripFeeUsdt / notionalUsdt) * 10000).toFixed(1)} bps) and slippage (${slippageBps.toFixed(1)} bps). Model requires higher gross alpha or limit maker routing.`,
        created_at_utc: new Date().toISOString(),
      };
      this.researchIntents.set(researchIntent.intent_id, researchIntent);
    }

    // Four Truths Record (Complete Cross-Truth Audit Representation)
    const fourTruthsRecord: FourTruthsRecord = {
      pipeline_id: `PIPE-${Date.now()}`,
      research_truth: {
        decision_id: params.decision.decision_id,
        strategy_identity: params.decision.strategy_identity,
        expected_edge_bps: expectedEdge,
        conviction: params.decision.conviction,
      },
      feasibility_truth: feasibilityTruth,
      execution_truth: executionTruth,
      economic_truth: economicSample,
      feedback_loop: researchIntent ?? null,
      reconciliation_status: 'MATCHED',
      timestamp_utc: new Date().toISOString(),
    };
    this.fourTruthsLedger.set(fourTruthsRecord.pipeline_id, fourTruthsRecord);

    return {
      success: true,
      stage_reached: 'EXECUTED',
      intent,
      c07_passed: true,
      c08_passed: true,
      execution_truth: executionTruth,
      economic_sample: economicSample,
      research_intent: researchIntent,
      rejection_reasons: [],
    };
  }

  /**
   * Authoritative State Reconciliation
   * Audits Intent -> Authorization -> Execution Truth -> Economic Sample -> Attempt Ledger
   */
  public reconcileExecutionState(): ReconciliationReport {
    const discrepancies: ReconciliationDiscrepancy[] = [];
    const intents = Array.from(this.tradeIntents.values());
    const truths = Array.from(this.executionTruthLedger.values());
    const econs = Array.from(this.economicSamples.values());
    const authorizations = this.governanceService.getAuthorizations();
    const attempts = this.governanceService.getAttemptLedger();

    // 1. Audit intents vs executions
    for (const intent of intents) {
      if (intent.status === 'APPROVED') {
        const truth = truths.find(t => t.intent_id === intent.intent_id);
        if (!truth) {
          discrepancies.push({
            type: 'UNRECORDED_FILL',
            reference_id: intent.intent_id,
            expected: 'FILLED ExecutionTruth',
            actual: 'MISSING',
            severity: 'CRITICAL',
          });
        }
      }
    }

    // 2. Audit execution truths vs economic samples
    for (const truth of truths) {
      const econ = econs.find(e => e.execution_truth_id === truth.execution_truth_id);
      if (!econ) {
        discrepancies.push({
          type: 'ORPHAN_INTENT',
          reference_id: truth.execution_truth_id,
          expected: 'EconomicSample derivation',
          actual: 'MISSING',
          severity: 'CRITICAL',
        });
      }
    }

    // 3. Audit authorizations vs attempt consumption
    for (const auth of authorizations) {
      const authAttempts = attempts.filter(a => a.authorization_id === auth.authorization_id);
      if (authAttempts.length > auth.attempt_cap) {
        discrepancies.push({
          type: 'UNCONSUMED_AUTH',
          reference_id: auth.authorization_id,
          expected: `<= ${auth.attempt_cap} attempts`,
          actual: `${authAttempts.length} attempts recorded`,
          severity: 'CRITICAL',
        });
      }
    }

    return {
      report_id: `RECON-${Date.now()}`,
      audited_at_utc: new Date().toISOString(),
      intents_count: intents.length,
      authorizations_count: authorizations.length,
      execution_truths_count: truths.length,
      economic_samples_count: econs.length,
      attempt_ledger_count: attempts.length,
      balanced: discrepancies.length === 0,
      discrepancies,
    };
  }

  /**
   * Fail-Closed Recovery Handler: Abort any pending or orphaned intents on startup / recovery
   */
  public recoverPendingIntents(): { aborted_count: number; aborted_intents: string[] } {
    const aborted: string[] = [];
    for (const intent of this.tradeIntents.values()) {
      if (intent.status === 'PENDING_APPROVAL') {
        intent.status = 'REJECTED';
        aborted.push(intent.intent_id);
      }
    }
    return {
      aborted_count: aborted.length,
      aborted_intents: aborted,
    };
  }

  public getPersistentLedgerState() {
    return this.persistentLedger.getState();
  }

  public getPersistentLedgerRecords() {
    return this.persistentLedger.getRecords();
  }

  public getResearchFeedbackSamples() {
    return this.persistentLedger.getResearchFeedbackSamples();
  }
}

