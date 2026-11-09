/**
 * SigForge Canonical Contracts - Research & Evidence Plane
 * Decision records: ADR-0514, ADR-0513, ADR-0510, ADR-0509
 */

export type MeasurementSource = 'measured' | 'injected' | 'synthetic';

export type ClaimVerdictStatus = 'CLAIMED' | 'NOT_CLAIMED' | 'INSUFFICIENT' | 'FALSIFIED';

export type RegimeType = 'trending' | 'ranging' | 'high_volatility' | 'event_risk' | 'all';

export interface DatasetManifest {
  dataset_id: string;
  symbol: string;
  market_type: 'USDT_FUTURES' | 'SPOT';
  timeframe: string;
  fingerprint: string; // SHA-256 hash of dataset content
  timezone: 'UTC';
  start_time_utc: string;
  end_time_utc: string;
  row_count: number;
  data_version: string;
  /** Point-in-time compliant; null = the dataset identity does not record it (bridge: never derived). */
  pit_compliant: boolean | null;
  /** Bridge extras (GET /api/research/datasets): the declared dataset name and its file count. */
  dataset_ref?: string | null;
  file_count?: number | null;
}

/** RUN_KINDS of contracts/research_run.py. */
export type ResearchRunKind = 'RESEARCH_DECLARATION' | 'HISTORICAL_REMEASUREMENT' | 'PAPER_SIMULATION_RUN';

/** GET /api/research/runs item: a canonical, binding-verified research run. Null = not recorded in the run. */
export interface ResearchRun {
  run_id: string;
  dataset_id: string;
  timestamp_utc: string;
  config_fingerprint: string | null;
  train_window: { start: string; end: string } | null;
  val_window: { start: string; end: string } | null;
  oos_window: { start: string; end: string } | null;
  is_oos_disjoint: boolean | null;
  code_version: string | null;
  run_kind?: ResearchRunKind | string;
  research_unit_ref?: string | null;
  producer_identity?: string | null;
}

export interface ValidationEvidence {
  evidence_id: string;
  hypothesis_id: string;
  run_id: string;
  factor_name: string;
  measurement_source: MeasurementSource; // MUST be 'measured' for claims (HR-C1)
  sample_n: number;
  ic_mean: number;
  ic_ir: number;
  hit_rate: number;
  normalized_ic_mean: number;
  rolling_ic_stability: number;
  falsifiable_ic_range: [number, number]; // [lower_noise, upper_noise]
  declared_regime: RegimeType;
  measured_regime: RegimeType;
  is_oos: boolean;
  cycle_index: number;
  trace_id: string;
  created_at_utc: string;
  /** Bridge extra: economic edge metrics of a measured economic sample (decimal strings), e.g. net_bps. */
  edge_metrics?: Record<string, string | null> | null;
}

/**
 * ClaimPolicy v1 (decision record ADR-0514): independent claim-plane thresholds
 * AND hard gates: all conditions must pass
 */
export interface ClaimPolicy {
  policy_version: 'v1';
  min_independent_runs: number; // >= 3 independent runs across >= 3 disjoint OOS cycles
  min_sample_n_per_run: number; // >= 200 per run
  ic_ci_lower_bound_min: number; // > 0 with HAC / autocorrelation correction
  min_ic_ir: number; // >= 0.30
  min_hit_rate: number; // > 0.52
  min_rolling_stability: number; // >= 0.60
  news_pit_required_for_event_risk: boolean; // Event risk requires News PIT
}

export const DEFAULT_CLAIM_POLICY: ClaimPolicy = {
  policy_version: 'v1',
  min_independent_runs: 3,
  min_sample_n_per_run: 200,
  ic_ci_lower_bound_min: 0.001, // Single-sided 95% CI lower bound must strictly exceed 0
  min_ic_ir: 0.30,
  min_hit_rate: 0.52,
  min_rolling_stability: 0.60,
  news_pit_required_for_event_risk: true,
};

export interface ClaimVerdict {
  hypothesis_id: string;
  claim_type: 'per_regime' | 'all' | 'cross_regime' | 'falsified';
  verdict: ClaimVerdictStatus;
  reasons: string[];
  evaluated_evidence_count: number;
  cycles_covered: number;
  aggregate_ic_mean: number;
  ci_95_lower: number;
  hac_adjusted: boolean;
  is_zero_write: true; // Strictly read-only audit evaluation (HR-C7)
  evaluated_at_utc: string;
}

export interface CostModelParameters {
  taker_fee_bps: number; // 5.0 bps per leg (10.0 bps roundtrip)
  maker_fee_bps: number; // 2.0 bps per leg
  assumed_spread_bps: number; // 2.0 bps per leg (4.0 bps roundtrip)
  assumed_slippage_bps: number; // 2.0 bps per leg (4.0 bps roundtrip)
  precision_buffer_bps: number; // 0.1 bps
  base_round_trip_cost_bps: number; // legacy seed (18.1), unused; backend cost is GET /api/research/cost-model conservative_cost_bps
}

export const CANONICAL_COST_MODEL: CostModelParameters = {
  taker_fee_bps: 5.0,
  maker_fee_bps: 2.0,
  assumed_spread_bps: 2.0,
  assumed_slippage_bps: 2.0,
  precision_buffer_bps: 0.1,
  base_round_trip_cost_bps: 18.1,
};

export interface EconomicEdgeAssessment {
  gross_edge_bps: number;
  total_roundtrip_cost_bps: number;
  net_edge_bps: number;
  ci_lower_bound_bps: number;
  sample_count: number;
  meets_certification_threshold: boolean; // legacy flag; certification is the layered cert-v2 standard (GET /api/research/cost-model)
  failure_reasons: string[];
}

export interface CandidateQualification {
  candidate_id: string;
  hypothesis_id: string;
  claim_verdict: ClaimVerdict;
  qualified: boolean;
  qualification_timestamp_utc: string;
  disqualification_reason?: string;
}

export interface CertificationRecord {
  certification_id: string;
  candidate_id: string | null;
  status: 'NONE' | 'CERTIFIED' | 'REVOKED';
  min_production_edge_bps: 22.0; // per-trade gross fallback (PRODUCTION_MIN_EDGE_BPS), not a certification rule
  min_sample_count: 50; // Minimum OOS sample count
  certified_by: string;
  certified_at_utc: string | null;
  cost_model_applied: CostModelParameters;
  evaluation_details?: {
    candidate_tested: string;
    gross_edge_bps: number;
    cost_deduction_bps: number;
    net_edge_bps: number;
    net_edge_ci_lower_bps: number;
    sample_count: number;
    verdict_reason: string;
  };
  notes: string;
}

