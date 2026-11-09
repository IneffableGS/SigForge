/**
 * SigForge Canonical Contracts - Research Credibility & Validation Specification
 * Covers:
 * - Pre-registered hypothesis catalog & Family-Wise Error Rate (FWER) trial budgeting
 * - Purged & Embargoed Walk-Forward Cross-Validation
 * - Deflated Sharpe Ratio (DSR) computation (Bailey & López de Prado 2014)
 * - Market regime stratification analysis
 * - Cryptographic End-to-End Evidence Chain
 */

export interface PreRegisteredHypothesis {
  hypothesis_id: string;
  pre_registered_at_utc: string;
  author: string;
  hypothesis_text: string;
  formula_expression: string;
  target_symbol: string;
  target_timeframe: string;
  expected_direction: 'LONG' | 'SHORT' | 'SYMMETRIC_MEAN_REVERSION';
  target_regimes: ('trending' | 'ranging' | 'high_volatility' | 'event_risk')[];
  max_allowable_tuning_trials: number;
  consumed_tuning_trials: number;
  status: 'PRE_REGISTERED' | 'EVALUATING' | 'FALSIFIED' | 'VALIDATED';
}

export interface PurgedWalkForwardFold {
  fold_index: number;
  train_window: { start_utc: string; end_utc: string };
  purge_window: { start_utc: string; end_utc: string; duration_hours: number };
  embargo_window: { start_utc: string; end_utc: string; duration_hours: number };
  oos_window: { start_utc: string; end_utc: string };
  oos_samples_count: number;
  oos_information_coefficient: number;
  oos_sharpe_ratio: number;
  oos_gross_edge_bps: number;
  oos_fee_drag_bps: number;
  oos_slippage_bps: number;
  oos_net_edge_bps: number;
  passed_hurdle: boolean;
}

export interface DeflatedSharpeAnalysis {
  observed_sharpe: number;
  benchmark_sharpe: number;
  number_of_trials: number;
  sample_length_periods: number;
  skewness: number;
  kurtosis: number;
  expected_maximum_sharpe: number;
  deflated_sharpe_ratio: number;
  p_value: number;
  is_statistically_significant: boolean; // p-value < 0.05
}

export interface RegimeStratificationResult {
  regime: 'trending' | 'ranging' | 'high_volatility' | 'event_risk';
  sample_count: number;
  win_rate_pct: number;
  gross_edge_bps: number;
  net_edge_bps: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  passed_regime_hurdle: boolean; // legacy regime hurdle flag, not a certification rule
}

export interface EndToEndEvidenceChain {
  evidence_chain_id: string;
  hypothesis_id: string;
  generated_at_utc: string;
  dataset_manifest_ref: {
    dataset_id: string;
    symbol: string;
    fingerprint: string;
    pit_compliant: boolean;
  };
  pre_registration_ref: {
    registered_at_utc: string;
    trials_budget_exhausted: boolean;
    remaining_trials: number;
  };
  purged_walkforward_summary: {
    total_folds: number;
    passed_folds: number;
    mean_oos_net_edge_bps: number;
    mean_oos_sharpe: number;
    zero_leakage_verified: boolean;
  };
  deflated_sharpe_summary: DeflatedSharpeAnalysis;
  regime_stratification: RegimeStratificationResult[];
  adr0514_verdict: {
    claim_verdict: 'CLAIMED' | 'NOT_CLAIMED' | 'INSUFFICIENT' | 'FALSIFIED';
    production_candidate_eligible: boolean;
    minimum_net_edge_required_bps: number;
    actual_net_edge_bps: number;
  };
  chain_integrity_signature: string;
}
