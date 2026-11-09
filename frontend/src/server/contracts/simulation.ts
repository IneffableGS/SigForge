/**
 * SigForge Canonical Contracts - Simulation, Execution Truth & Economic Feedback
 * Distinguishes:
 * - Research Truth (model/IC predictions)
 * - Execution Feasibility Truth (pre-flight & risk bounds)
 * - Execution Truth (actual order fills & exchange receipts)
 * - Economic Truth (realized net PnL after genuine fees & slippage)
 */

export interface StrategyDecision {
  decision_id: string;
  strategy_identity: string;
  strategy_version: string;
  symbol: string;
  direction: 'LONG' | 'SHORT' | 'NEUTRAL';
  conviction: number; // 0.0 - 1.0
  expected_edge_bps: number;
  timeframe: string;
  generated_at_utc: string;
}

export interface TradeIntent {
  intent_id: string;
  strategy_decision_id: string;
  authorization_id: string | null; // Bound to a production execution authorization
  symbol: string;
  side: 'BUY' | 'SELL';
  order_type: 'LIMIT' | 'MARKET';
  requested_qty: number;
  requested_price: number;
  requested_notional_usdt: number;
  created_at_utc: string;
  status: 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'EXPIRED';
}

export type ExecutionStatus = 'NEW' | 'PARTIALLY_FILLED' | 'FILLED' | 'CANCELLED' | 'REJECTED';

export interface SimulatedFill {
  fill_id: string;
  order_id: string;
  price: number;
  qty: number;
  fee_usdt: number;
  slippage_bps: number;
  timestamp_utc: string;
}

export interface ExecutionTruth {
  execution_truth_id: string;
  order_id: string;
  intent_id: string;
  symbol: string;
  side: 'BUY' | 'SELL';
  order_type: 'LIMIT' | 'MARKET';
  requested_qty: number;
  filled_qty: number;
  avg_fill_price: number;
  total_fee_usdt: number;
  total_slippage_usdt: number;
  realized_slippage_bps: number;
  status: ExecutionStatus;
  fills: SimulatedFill[];
  execution_environment: 'ISOLATED_DETERMINISTIC_SIMULATION' | 'BINANCE_DEMO' | 'PRODUCTION';
  timestamp_utc: string;
}

/**
 * EconomicSample: strictly derived from ExecutionTruth.
 * CANNOT be synthesized from StrategyDecision or TradeIntent.
 */
export interface EconomicSample {
  sample_id: string;
  execution_truth_id: string;
  strategy_identity: string;
  symbol: string;
  entry_price: number;
  exit_price: number;
  qty: number;
  gross_pnl_usdt: number;
  fee_deduction_usdt: number;
  slippage_deduction_usdt: number;
  net_pnl_usdt: number;
  notional_usdt: number;
  net_edge_bps: number; // (net_pnl_usdt / notional_usdt) * 10,000
  meets_production_threshold: boolean; // net_edge_bps >= PRODUCTION_MIN_EDGE_BPS (per-trade gross fallback)
  timestamp_utc: string;
}

export interface ResearchIntent {
  intent_id: string;
  trigger_reason: 'SUB_THRESHOLD_EDGE' | 'FACTOR_DECAY' | 'REGIME_MISMATCH' | 'HIGH_SLIPPAGE';
  strategy_identity: string;
  symbol: string;
  observed_net_edge_bps: number;
  target_net_edge_bps: number; // per-trade gross fallback (PRODUCTION_MIN_EDGE_BPS)
  recommended_research_focus: string;
  created_at_utc: string;
}

export interface ExecutionFeasibilityTruth {
  feasibility_id: string;
  intent_id: string;
  authorization_id: string | null;
  runtime_ready: boolean;
  bbo_fresh: boolean;
  latency_ms: number;
  risk_leverage_within_bounds: boolean;
  notional_within_cap: boolean;
  hitl_confirmed: boolean;
  eligible_for_execution: boolean;
  timestamp_utc: string;
}

export interface FourTruthsRecord {
  pipeline_id: string;
  research_truth: {
    decision_id: string;
    strategy_identity: string;
    expected_edge_bps: number;
    conviction: number;
  };
  feasibility_truth: ExecutionFeasibilityTruth;
  execution_truth: ExecutionTruth | null;
  economic_truth: EconomicSample | null;
  feedback_loop: ResearchIntent | null;
  reconciliation_status: 'MATCHED' | 'DISCREPANCY' | 'FAIL_CLOSED';
  timestamp_utc: string;
}

export interface ReconciliationDiscrepancy {
  type: 'ORPHAN_INTENT' | 'UNCONSUMED_AUTH' | 'NOTIONAL_MISMATCH' | 'PRICE_DEVIATION' | 'UNRECORDED_FILL';
  reference_id: string;
  expected: string | number;
  actual: string | number;
  severity: 'WARNING' | 'CRITICAL';
}

export interface ReconciliationReport {
  report_id: string;
  audited_at_utc: string;
  intents_count: number;
  authorizations_count: number;
  execution_truths_count: number;
  economic_samples_count: number;
  attempt_ledger_count: number;
  balanced: boolean;
  discrepancies: ReconciliationDiscrepancy[];
}

