/**
 * SigForge Canonical Contracts - P3 Continuous Research & Strategy Lifecycle Management
 * Implements Stage 3:
 * - Alpha decay detection & automated circuit-breaker revocation
 * - Data drift & Feature drift monitoring (PSI, KS-statistic)
 * - Execution quality monitoring (Implementation Shortfall)
 * - Falsification knowledge base (Anti-repetition memory)
 * - Experiment recommendation queue with mandatory human approval boundary
 */

export interface AlphaDecayTracker {
  /** Bridge: '<symbol>|<regime>' of the real AlphaDecayMonitor tracker. */
  tracker_id?: string;
  hypothesis_id: string | null;
  strategy_identity: string | null;
  symbol: string;
  // null: the Python decay monitor measures signal IC, not net edge in bps.
  baseline_net_edge_bps: number | null; // e.g. initial 25.0 bps
  current_realized_edge_bps: number | null; // rolling average
  decay_rate_pct: number | null;
  half_life_days: number | null;
  decay_status: 'HEALTHY' | 'DECAYING' | 'REVOCATION_TRIGGERED' | 'KILLED' | 'INSUFFICIENT';
  consecutive_sub_threshold_observations: number | null;
  max_tolerated_sub_threshold: number | null; // e.g. 3 consecutive breaches triggers auto-kill
  last_evaluated_at_utc: string;
  revocation_reference?: string;
}

export interface DriftMonitorMetrics {
  feature_name: string;
  symbol: string;
  ks_statistic: number; // Kolmogorov-Smirnov distance (0 - 1)
  psi_index: number; // Population Stability Index
  drift_status: 'STABLE' | 'MODERATE_DRIFT' | 'SEVERE_DRIFT';
  baseline_mean: number;
  current_mean: number;
  sample_size: number;
  evaluated_at_utc: string;
}

export interface ExecutionQualityMetrics {
  symbol: string;
  implementation_shortfall_bps: number;
  fill_ratio: number;
  effective_vs_quoted_spread_ratio: number;
  toxic_flow_adverse_selection_ratio: number;
  status: 'OPTIMAL' | 'DEGRADED_EXECUTION' | 'LATENCY_ARBITRAGED';
  evaluated_at_utc: string;
}

export interface FalsificationKnowledgeEntry {
  failure_id: string;
  hypothesis_id: string;
  factor_name: string;
  failure_category:
    | 'COST_FLOOR_EROSION'
    | 'OVERFITTING_P_HACKING'
    | 'REGIME_BREAKDOWN'
    | 'TEMPORAL_LEAKAGE'
    | 'ALPHA_DECAY';
  falsified_at_utc: string;
  rejection_root_cause: string;
  forbidden_parameter_space: Record<string, any>;
  lessons_learned: string;
}

export interface ExperimentRecommendation {
  recommendation_id: string;
  parent_hypothesis_id: string;
  proposed_variation: string;
  target_regime: 'trending' | 'ranging' | 'high_volatility' | 'event_risk';
  rationale: string;
  expected_improvement: string;
  requires_human_approval: true; // Strict Governance Boundary
  approval_status: 'PENDING_HUMAN_APPROVAL' | 'APPROVED' | 'DISMISSED';
  created_at_utc: string;
  approved_at_utc?: string;
  approved_by?: string;
}
