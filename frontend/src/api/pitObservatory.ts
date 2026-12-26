import { apiFetch } from '../utils/api';
import type { WorkbenchGrantInfo, WorkbenchRunItem } from './csMaptWorkbench';

export interface PitVersionEntry {
  version_id: string;
  stage: string;
  universe_scope: string;
  db_file: string;
  sha256: string;
  funding_db_sha256?: string;
  rule_fingerprint_sha256?: string;
  weeks: number;
  delisted_count: number;
  overlap_with_fixed20: number | null;
  status: string;
  evidence_confidence: string;
  note_zh: string;
}

export interface PitReadinessLayer {
  id: string;
  label_zh: string;
  label_en: string;
  status: string;
  details: Record<string, unknown>;
}

export interface PitSummaryResponse {
  schema_version: string;
  holdout_cutoff_utc: string;
  full_snapshot_verification_status?: 'FULL_SNAPSHOT_MOUNTED_RO' | 'FULL_SNAPSHOT_NOT_VERIFIED' | string;
  resolved_sources: Record<string, unknown>;
  active_mode: string;
  version_index: PitVersionEntry[];
  pit_manifest: Record<string, unknown> | null;
  snapshot_manifest: Record<string, unknown> | null;
  forward_pit_rosters_recent: string[];
  fixed_20_universe: string[];
  readiness: {
    layers: PitReadinessLayer[];
    wiring_gaps: { location: string; gap: string; required_gate: string }[];
    governance_notice_zh: string;
  };
  authorizes_orders: boolean;
  live_eligible: boolean;
}

export type PitViewMode = 'AS_OF' | 'RETROSPECTIVE';

export interface PitMemberSnapshot {
  symbol: string;
  rank: number;
  prev_rank: number | null;
  rank_delta: number | null;
  trailing_quote_volume_usdt: number | null;
  age_days_as_of: number | null;
  asset_class_as_of?: string;
  lifecycle_status: string;
  evidence_confidence: string;
  in_fixed_20: boolean | null;
  status_change: 'ENTERED' | 'RETAINED';
  funding_archive_available: boolean;
  mark_archive_available: boolean;
  migration_target: string | null;
  ticker_reuse_observed?: boolean;
}

export interface PitEvolutionSnapshot {
  as_of_ts_ms: number;
  as_of_utc: string;
  date: string;
  rule_fingerprint_sha256: string | null;
  total_alive_eligible: number;
  delisted_member_count: number | null;
  overlap_with_fixed20: number | null;
  entered: string[];
  exited: string[];
  retained_count: number;
  members: PitMemberSnapshot[];
}

export interface PitDefinedEdge {
  source: string;
  target: string;
  relation_type: string;
  co_periods?: number;
  co_ratio?: number;
  effective_month_utc?: string;
  effective_ts_ms?: number | null;
}

export interface PitEvolutionResponse {
  status: string;
  source_kind: string;
  view_mode?: PitViewMode;
  full_snapshot_verification_status?: 'FULL_SNAPSHOT_MOUNTED_RO' | 'FULL_SNAPSHOT_NOT_VERIFIED' | string;
  source_file?: string;
  granularity: string;
  evidence_confidence: string;
  dataset_manifest_sha256: string | null;
  holdout_cutoff_utc: string;
  pagination?: { offset: number; limit: number; total_snapshots: number; returned: number };
  summary: {
    n_snapshots: number;
    first_as_of_utc?: string | null;
    last_as_of_utc?: string | null;
    distinct_symbols_ever_selected?: number;
    delisted_symbols_ever_selected?: string[];
    delisted_symbol_count?: number | null;
    mean_rebalance_turnover_ratio?: number;
    mean_overlap_with_static_pool?: number | null;
    min_overlap_with_static_pool?: number | null;
    max_overlap_with_static_pool?: number | null;
  };
  snapshots: PitEvolutionSnapshot[];
  defined_edges: PitDefinedEdge[];
  edge_semantics_zh?: string;
  unavailable_reason_zh?: string;
  fixed_20_universe: string[];
}

export interface PitLifecycleContract {
  symbol: string;
  asset_class: string;
  lifecycle_status: string;
  evidence_confidence: string;
  first_archive_utc: string | null;
  last_archive_utc: string | null;
  bars_observed?: number;
  migration_target?: string | null;
  ticker_reuse_split_ts_ms?: number | null;
  funding_archive_months?: number | null;
  mark_archive_months?: number | null;
  note?: string;
}

export interface PitLifecycleResponse {
  schema_version: string;
  source_kind: string;
  holdout_cutoff_utc: string;
  confidence_taxonomy: string[];
  lifecycle_counts: Record<string, number>;
  confidence_counts: Record<string, number>;
  asset_class_counts: Record<string, number>;
  total_contracts_matched: number;
  contracts: PitLifecycleContract[];
  migrations: {
    old_symbol: string;
    new_symbol: string | null;
    migration_type: string;
    effective_month_utc: string;
    note: string;
    confidence: string;
  }[];
  ticker_reuse_splits: {
    symbol: string;
    old_asset: string;
    old_window_utc: string;
    split_ts_ms: number | null;
    new_asset: string;
    confidence: string;
  }[];
  archive_gaps_vs_delistings: {
    event_id: string;
    window_utc: string;
    duration_hours: number | null;
    category: string;
    symbols: string[];
    confidence: string;
    treatment: string;
    note_zh: string;
  }[];
}

export interface PitQualityCell {
  symbol: string;
  in_fixed_20: boolean;
  daily_bars_count: number | null;
  first_day_utc: string | null;
  last_day_utc: string | null;
  funding_events_count: number | null;
  kline_coverage_status: string;
  funding_coverage_status: string;
  mark_price_tier: string;
  l3_exchange_rules_status: string;
  archive_gap_count: number;
  drilldown_records: {
    event_id: string;
    window_utc: string;
    category: string;
    confidence: string;
    treatment: string;
    note_zh: string;
  }[];
}

export interface PitQualityMatrixResponse {
  schema_version: string;
  holdout_cutoff_utc: string;
  mark_tier_summary: {
    source: string;
    total_events: number;
    observed_settlement_mark: number;
    mark_kline_1h_causal_proxy: number;
    unresolved: number;
    observed_pct: number;
    causal_proxy_pct: number;
    unresolved_pct: number;
  };
  phase3_slot_audit: Record<string, number | string>;
  version_index: PitVersionEntry[];
  known_gaps: PitLifecycleResponse['archive_gaps_vs_delistings'];
  symbol_matrix: PitQualityCell[];
  governance_guards: {
    market_coverage_equals_economic_completeness: boolean;
    l2_data_ready_equals_l3_replay_eligible: boolean;
    l3_bindings_signed: number;
    l3_bindings_total: number;
    statement_zh: string;
  };
}

export interface ArchivedLineageNode {
  record_id: string;
  parent_id: string;
  strategy_id: string;
  tier: string;
  universe: string;
  window: string;
  trials: number;
  verdict: string;
  headline: string;
  spec_sha256: string;
  evidence_ref: string;
  data_origin: string;
  metrics_detail?: Record<string, unknown>;
}

export interface HypothesisEvidenceItem {
  id: string;
  title_zh: string;
  title_en: string;
  status: string;
  status_zh: string;
  evidence: string;
  linked_runs: string[];
}

export interface ReplayableRunEntry {
  id: string;
  label: string;
  source_type: string;
  strategy_id: string;
  mode: string;
  data_origin: string;
  spec_sha256: string | null;
  summary: Record<string, unknown>;
  points_count: number;
  equity_curve: {
    date?: string;
    timestamp_ms?: number;
    equity: number;
    drawdown?: number;
    period_return?: number;
    gross_exposure?: number | null;
    turnover?: number | null;
    funding_return?: number | null;
    cost_return?: number | null;
  }[];
  trades_sample: Record<string, unknown>[];
  protocol_disclosures: string[];
}

export interface ResearchEvidenceObservatoryResponse {
  schema_version: string;
  holdout_cutoff_utc: string;
  authorization: WorkbenchGrantInfo;
  archived_campaign_lineage: ArchivedLineageNode[];
  live_workbench_runs: WorkbenchRunItem[];
  hypothesis_evidence_map: HypothesisEvidenceItem[];
  replayable_runs: ReplayableRunEntry[];
  contract_isolation_rules_zh: string[];
}

export interface PortfolioRiskObservatoryResponse {
  schema_version: string;
  holdout_cutoff_utc: string;
  authorization: WorkbenchGrantInfo;
  strategy_correlation_pairs: {
    strategy_a: string;
    strategy_b: string;
    overlap_weeks: number;
    overlap_months: number | null;
    weekly_pearson: number | null;
    weekly_spearman: number | null;
    monthly_pearson: number | null;
    downside_corr_f3_neg: number | null;
    tail_10pct_cooccurrence_pct: number | null;
    independent_tail_baseline_pct: number;
    dual_dd_ge_5pct_pct: number | null;
    bear_regime_note_zh: string;
    risk_cluster: string;
    evidence_tier: string;
  }[];
  risk_fsm_summary: {
    reference_run_id: string;
    total_weeks: number;
    states: {
      state: string;
      weeks: number;
      share_pct: number;
      annualized_vol_pct: number;
      conditional_sharpe: number | null;
      caveat_zh: string;
    }[];
    exogenous_regime_attribution: {
      regime: string;
      label_zh: string;
      sharpe: number;
      net_return_pct?: number;
      tone: 'up' | 'down' | 'tide';
    }[];
  };
  evt_calibration: {
    record_id: string;
    oos_hours: number;
    symbols: number;
    gpd_fit_rate: number;
    ok_rate: number;
    cells: {
      cell: string;
      r02_fz0: number;
      r03_fz0: number;
      delta_fz0: number;
      beats_r02: string;
      kupiec: string;
      christoffersen: string;
    }[];
    horizon_limits: { horizon: string; status: string; note_zh: string }[];
  };
  pending_hypotheses: { id: string; title_zh: string; status: string; warning_zh: string }[];
  local_incubation_files: string[];
  governance_isolation_zh: string;
}

export interface HomeObservatorySummaryResponse {
  schema_version: string;
  timestamp_utc: string;
  holdout_cutoff_utc: string;
  research_authorization: {
    status?: string;
    contract_status?: string;
    budget_frozen: boolean;
    budget_freeze?: WorkbenchGrantInfo['budget_freeze'];
    cumulative_used_trials?: number | null;
    total_campaign_cap?: number | null;
    remaining_trials?: number | null;
    effective_remaining_trials?: number | null;
    owner?: string | null;
  };
  pit_summary: {
    active_mode: string;
    sealed_snapshot_symbols: number;
    sealed_snapshot_weeks: number;
    workbench_pit_wiring_status: string;
    real_pit_runs_count: number;
  };
  recent_research_events: {
    record_id: string;
    strategy_id: string;
    name: string;
    mode: string;
    state: string;
    data_origin: string;
    submitted_at: string;
  }[];
  p5_continuity_state: string;
}

async function parseResp<T>(res: Response): Promise<T> {
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function fetchPitSummary(signal?: AbortSignal): Promise<PitSummaryResponse> {
  return parseResp<PitSummaryResponse>(await apiFetch('/api/research/pit/summary', { signal }));
}

export async function fetchPitEvolution(
  opts?: {
    topN?: number;
    assetClass?: string;
    viewMode?: PitViewMode;
    startUtc?: string;
    endUtc?: string;
    offset?: number;
    limit?: number;
  },
  signal?: AbortSignal,
): Promise<PitEvolutionResponse> {
  const q = new URLSearchParams();
  if (opts?.topN) q.set('top_n', String(opts.topN));
  if (opts?.assetClass) q.set('asset_class', opts.assetClass);
  if (opts?.viewMode) q.set('view_mode', opts.viewMode);
  if (opts?.startUtc) q.set('start_utc', opts.startUtc);
  if (opts?.endUtc) q.set('end_utc', opts.endUtc);
  if (typeof opts?.offset === 'number') q.set('offset', String(opts.offset));
  if (typeof opts?.limit === 'number') q.set('limit', String(opts.limit));
  const qs = q.toString();
  if (!qs) {
    return parseResp<PitEvolutionResponse>(await apiFetch('/api/research/pit/evolution', { signal }));
  }
  return parseResp<PitEvolutionResponse>(
    await apiFetch(`/api/research/pit/evolution?${qs}`, { signal }),
  );
}

export async function fetchPitLifecycle(
  opts?: { status?: string; assetClass?: string; limit?: number },
  signal?: AbortSignal,
): Promise<PitLifecycleResponse> {
  const q = new URLSearchParams();
  if (opts?.status) q.set('status', opts.status);
  if (opts?.assetClass) q.set('asset_class', opts.assetClass);
  if (opts?.limit) q.set('limit', String(opts.limit));
  const qs = q.toString();
  if (!qs) {
    return parseResp<PitLifecycleResponse>(await apiFetch('/api/research/pit/lifecycle', { signal }));
  }
  return parseResp<PitLifecycleResponse>(
    await apiFetch(`/api/research/pit/lifecycle?${qs}`, { signal }),
  );
}

export async function fetchPitQualityMatrix(signal?: AbortSignal): Promise<PitQualityMatrixResponse> {
  return parseResp<PitQualityMatrixResponse>(await apiFetch('/api/research/pit/quality-matrix', { signal }));
}

export async function fetchResearchEvidenceObservatory(
  signal?: AbortSignal,
): Promise<ResearchEvidenceObservatoryResponse> {
  return parseResp<ResearchEvidenceObservatoryResponse>(
    await apiFetch('/api/research/observatory/evidence', { signal }),
  );
}

export async function fetchPortfolioRiskObservatory(
  signal?: AbortSignal,
): Promise<PortfolioRiskObservatoryResponse> {
  return parseResp<PortfolioRiskObservatoryResponse>(
    await apiFetch('/api/research/observatory/risk', { signal }),
  );
}

export async function fetchHomeObservatorySummary(
  signal?: AbortSignal,
): Promise<HomeObservatorySummaryResponse> {
  return parseResp<HomeObservatorySummaryResponse>(
    await apiFetch('/api/research/observatory/home-summary', { signal }),
  );
}
