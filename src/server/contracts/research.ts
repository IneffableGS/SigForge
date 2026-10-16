/**
 * SigForge Canonical Contracts - Research & Evidence Plane
 * Governed by ADR-0514, ADR-0513, ADR-0510, ADR-0509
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
  pit_compliant: boolean; // Point-In-Time compliant
}

export interface ResearchRun {
  run_id: string;
  dataset_id: string;
  timestamp_utc: string;
  config_fingerprint: string;
  train_window: { start: string; end: string };
  val_window: { start: string; end: string };
  oos_window: { start: string; end: string };
  is_oos_disjoint: boolean;
  code_version: string;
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
}

/**
 * ADR-0514 ClaimPolicy v1: Independent Claim Plane Thresholds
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
  min_production_edge_bps: number; // 22.0 bps hard threshold
  certified_by: string;
  certified_at_utc: string | null;
  notes: string;
}
