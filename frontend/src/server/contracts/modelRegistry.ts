/**
 * SigForge Canonical Contracts - Model Registry, Experiment Tracking & AI Research Assistant
 * Implements Goal 3:
 * - Unified Model Registry (Chronos2, DeepForecasters, Microstructure ML)
 * - Reproducible Experiment Tracking bound to DatasetManifest & ResearchRun
 * - Cross-Model Evaluation & Comparison Matrix
 * - AI Research Assistant Guardrails (ASSISTIVE_ONLY, strictly barred from direct execution)
 */

export interface ModelMetrics {
  information_coefficient_ic: number;
  ic_information_ratio: number;
  directional_accuracy_pct: number;
  calmar_ratio: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  turnover_daily: number;
  simulated_net_edge_bps: number;
  inference_latency_ms: number;
}

export interface PredictiveModel {
  model_id: string;
  name: string;
  version: string;
  architecture: 'TRANSFORMER_FORECASTER' | 'GRADIENT_BOOSTED_TREES' | 'TEMPORAL_CONV_NET' | 'DEEP_STATE_SPACE' | 'HYBRID_ENSEMBLE';
  status: 'ACTIVE_CANDIDATE' | 'BENCHMARK' | 'VALIDATING' | 'REJECTED' | 'DEPRECATED';
  target_symbol: string;
  prediction_horizon: string; // '15m' | '1h' | '4h' | '24h'
  features_used: string[];
  parameters_count: number;
  metrics: ModelMetrics;
  created_at_utc: string;
  description: string;
}

export interface ExperimentRun {
  experiment_id: string;
  model_id: string;
  dataset_manifest_ref: string;
  hypothesis_ref: string;
  hyperparameters: Record<string, any>;
  train_window: { start_utc: string; end_utc: string };
  val_window: { start_utc: string; end_utc: string };
  oos_window: { start_utc: string; end_utc: string };
  status: 'COMPLETED' | 'FAILED' | 'PRUNED';
  metrics: ModelMetrics;
  meets_oos_criteria: boolean;
  notes: string;
  executed_at_utc: string;
}

export interface ModelComparisonResult {
  metric_name: string;
  benchmark_value: number;
  challenger_value: number;
  delta: number;
  winner: 'BENCHMARK' | 'CHALLENGER' | 'TIE';
}

export interface AIResearchRequest {
  query_type: 'FACTOR_SYNTHESIS' | 'FALSIFICATION_POSTMORTEM' | 'REGIME_DIAGNOSTIC' | 'COST_EDGE_OPTIMIZATION';
  hypothesis_id?: string;
  target_symbol?: string;
  market_context?: string;
  additional_prompt?: string;
}

export interface AIResearchResponse {
  analysis_id: string;
  model_used: string;
  query_type: string;
  insights: string;
  recommendations: string[];
  safety_classification: 'ASSISTIVE_RESEARCH_ONLY';
  execution_authority_granted: false; // Invariant: AI NEVER grants trade authority
  timestamp_utc: string;
}

export interface ObservabilityMetrics {
  server_uptime_seconds: number;
  timestamp_utc: string;
  total_api_requests: number;
  active_authorizations: number;
  consumed_attempts: number;
  eligibility_evaluations_count: number;
  c07_rejections_count: number;
  c08_rejections_count: number;
  registered_models_count: number;
  completed_experiments_count: number;
  audit_logs_count: number;
  reconciliation_balanced: boolean;
  fail_closed_active: boolean;
  production_min_edge_bps: number;
}

export interface FoundationModelBenchmarkResult {
  model_id: string;
  model_name: string;
  architecture: string;
  horizon: '1h' | '4h';
  dataset_ref: string;
  train_days: number;
  val_days: number;
  oos_days: number;
  rank_ic: number;
  ic_ir: number;
  mae_bps: number;
  directional_accuracy_pct: number;
  gross_edge_bps: number;
  friction_floor_bps: number; // legacy; backend conservative round-trip cost is 17 bps
  net_edge_bps: number; // gross_edge - friction_floor
  gate_passed_22bps: boolean; // legacy per-period gate flag (retired as the certification rule; not served by the backend)
  adr0514_verdict: 'CERTIFIED_CANDIDATE' | 'FALSIFIED' | 'INSUFFICIENT';
  onnx_artifact_sha256: string;
  inference_latency_ms: number;
}
