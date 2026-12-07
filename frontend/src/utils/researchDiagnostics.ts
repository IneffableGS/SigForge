import { apiFetch } from './api';

export interface FundingDiagnosticsRunRow {
  record_id: string;
  kind: string;
  name: string | null;
  status: string | null;
  coverage_ratio: number | null;
  total_weight_slots: number | null;
  missing_slots: number | null;
  has_silent_zero_fallback: boolean | null;
  observed_intervals_hours: number[];
  quality_report_hash: string | null;
}

export interface PboDiagnosticsPayload {
  status: string;
  reason?: string;
  pbo: number | null;
  n_configs: number;
  n_blocks: number;
  n_combinations?: number;
  config_ids?: string[];
  aligned_periods?: number;
  diagnostic_only: boolean;
  stat_kind: string;
  authorizes_orders: boolean;
}

export interface ReturnAlphaBenchmarkRow {
  family: string;
  task_kind: string;
  model_label: string;
  record_id: string | null;
  spec_sha256: string | null;
  logical_dataset_hash: string | null;
  oos_periods: number;
  rank_ic: number | null;
  sharpe_annualized: number | null;
  total_return: number | null;
  max_drawdown: number | null;
  dsr_evaluated: boolean;
  beats_naive_baseline: boolean | null;
}

export interface RiskVolatilityBenchmarkRow {
  family: string;
  task_kind: string;
  model_label: string;
  record_id: string | null;
  spec_sha256: string | null;
  logical_dataset_hash: string | null;
  oos_periods: number;
  qlike_har: number | null;
  qlike_naive: number | null;
  qlike_vs_naive_delta: number | null;
  dm_qlike_har_vs_naive: number | null;
  beats_naive_baseline: boolean | null;
  time_hygiene_valid: boolean | null;
}

export interface NonFrozenAiBenchmarkPayload {
  freeze_policy: string;
  stat_kind: string;
  authorizes_orders: boolean;
  total_models: number;
  return_alpha_models: ReturnAlphaBenchmarkRow[];
  risk_volatility_models: RiskVolatilityBenchmarkRow[];
  benchmark_sha256: string;
}

export interface ResearchDiagnosticsOverview {
  stat_kind: string;
  authorizes_orders: boolean;
  freeze_policy: string;
  completed_runs_scanned: number;
  funding_diagnostics_runs: FundingDiagnosticsRunRow[];
  pbo_candidates: Record<string, string[]>;
  pbo_summary: PboDiagnosticsPayload;
  non_frozen_ai_benchmark: NonFrozenAiBenchmarkPayload;
  capabilities: {
    cpcv_available: boolean;
    stat_arb_pair_engine: string;
    stat_arb_portfolio_engine: string;
    non_frozen_ai_families: string[];
  };
}

export interface StatArbPairCandidate {
  pair_id: string;
  symbol_y: string;
  symbol_x: string;
  n_obs: number;
  hedge_ratio: number;
  intercept: number;
  r_squared: number;
  adf_statistic: number;
  is_cointegrated_5pct: boolean;
  kpss_stationary_5pct: boolean;
  is_mean_reverting: boolean;
  half_life: number | null;
  rolling_status: string | null;
  cointegrated_fraction: number | null;
}

export interface StatArbScreenPayload {
  status: string;
  stat_kind: string;
  authorizes_orders: boolean;
  engine?: string;
  symbols_scanned: number;
  common_days?: number;
  candidates: StatArbPairCandidate[];
}

export async function fetchResearchDiagnosticsOverview(): Promise<ResearchDiagnosticsOverview> {
  const res = await apiFetch('/api/research/diagnostics/overview');
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as ResearchDiagnosticsOverview;
}

export async function fetchResearchPboDiagnostics(): Promise<PboDiagnosticsPayload> {
  const res = await apiFetch('/api/research/diagnostics/pbo?n_blocks=8');
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as PboDiagnosticsPayload;
}

export async function fetchStatArbScreen(): Promise<StatArbScreenPayload> {
  const res = await apiFetch('/api/research/diagnostics/stat-arb/screen?max_pairs=5&min_obs=80');
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as StatArbScreenPayload;
}
