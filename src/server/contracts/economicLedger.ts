/**
 * SigForge Canonical Contracts - P2 Persistent Economic Ledger & Reconciled Execution
 * Implements Stage 2:
 * - Persistent Write-Ahead Log (WAL) Attempt Ledger
 * - Atomic execution locking & Race-condition protection
 * - Calibrated Slippage & Market Impact Microstructure Model
 * - Reconciled Economic Sample Feedback Loop (strictly barred from autonomous strategy promotion)
 */

export interface PersistentLedgerRecord {
  record_id: string;
  authorization_id: string;
  intent_id: string;
  symbol: string;
  side: 'BUY' | 'SELL';
  order_type: 'MARKET_TAKER' | 'PASSIVE_MAKER';
  requested_qty: number;
  requested_price: number;
  executed_qty: number;
  executed_price: number;
  fee_bps: number;
  fee_usdt: number;
  slippage_bps: number;
  slippage_usdt: number;
  funding_drift_bps: number;
  gross_pnl_bps: number;
  gross_pnl_usdt: number;
  net_pnl_bps: number;
  net_pnl_usdt: number;
  status: 'COMMITTED' | 'RECONCILED' | 'RECOVERED_FAIL_CLOSED';
  recorded_at_utc: string;
  wal_sequence_num: number;
  wal_checksum: string;
}

export interface SlippageModelCalibration {
  model_type: 'CALIBRATED_SQUARE_ROOT_IMPACT';
  base_spread_bps: number; // e.g. 2.0 bps half-spread
  depth_liquidity_usd: number; // e.g. $5,000,000 top 1% book depth
  impact_coefficient_gamma: number; // e.g. 0.15
  adverse_selection_prob: number; // For maker orders
}

export interface AtomicExecutionLock {
  authorization_id: string;
  intent_id: string;
  locked_at_ms: number;
  lock_ttl_ms: number;
}

export interface PersistentLedgerState {
  wal_file_path: string;
  total_records_count: number;
  last_sequence_num: number;
  last_wal_checksum: string;
  reconciliation_balanced: boolean;
  unresolved_discrepancies_count: number;
  last_crash_recovery_utc: string | null;
  recovered_intents_count: number;
}

export interface ResearchFeedbackSample {
  sample_id: string;
  hypothesis_id: string;
  symbol: string;
  simulated_at_utc: string;
  realized_net_edge_bps: number;
  realized_sharpe: number;
  fee_drag_bps: number;
  slippage_drag_bps: number;
  feedback_classification: 'EMPIRICAL_EVIDENCE_ONLY';
  autonomous_promotion_allowed: false; // Invariant: Economic feedback NEVER auto-promotes
}
