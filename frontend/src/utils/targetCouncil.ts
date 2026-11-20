import { apiFetch } from './api';
import type { GuidedWorkflowState } from './guidedWorkflow';
import type { ReadoutTone } from '../components/ui/Readout';
import type { TagTone } from '../components/ui/Tag';

export type DiscoveryMode = 'deterministic' | 'dual_llm';
export type SourceCoverage = 'FULL' | 'PARTIAL' | 'STALE' | 'UNAVAILABLE';
export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface EvidenceRef {
  id: string;
  label: string;
  summary: string;
  source: string;
}

export interface EvidenceItem {
  evidence_id: string;
  domain: string;
  label: string;
  summary: string;
  source: string;
  fetched_at_utc: string;
  lag_sec: number | null;
  value: unknown;
  polarity: 'support' | 'objection' | 'neutral';
}

export interface SourceProvenance {
  source: string;
  domain: string;
  coverage: SourceCoverage;
  fetched_at_utc: string | null;
  lag_sec: number | null;
  detail: string;
}

export interface SeatAssessment {
  seat_id: string;
  name: string;
  domain: string;
  base_weight: number;
  effective_weight: number;
  score: number | null;
  confidence: number;
  coverage: SourceCoverage;
  method: string;
  rationale: string;
  support_evidence: EvidenceRef[];
  objection_evidence: EvidenceRef[];
  risks: string[];
  cited_evidence_ids: string[];
  signals: Record<string, unknown>;
  veto: boolean;
  risk_level: RiskLevel | null;
  fallback_note: string | null;
}

export interface MinuteCoverage {
  symbol: string;
  db_exists: boolean;
  rows: number;
  first: string | null;
  last: string | null;
  days_covered: number;
  is_fresh_to_yesterday: boolean;
  needs_hydration: boolean;
}

export interface TargetFinalist {
  rank: number;
  symbol: string;
  base_asset: string;
  tick_size: string;
  last_price: number | null;
  quote_volume_24h: number | null;
  price_change_pct_24h: number | null;
  intraday_range_pct_24h: number | null;
  hotspot_score: number;
  composite_score: number;
  base_weighted_score: number;
  disagreement_penalty: number;
  hype_cap_applied: boolean;
  risk_veto: boolean;
  risk_level: RiskLevel;
  evidence_completeness: number;
  available_seats_count: number;
  total_seats_count: number;
  recommended_archetype: string;
  suggested_exec_tf: number;
  suggested_htf: number;
  conflict_notes: string[];
  support_summary: string[];
  objection_summary: string[];
  risks: string[];
  minute_coverage: MinuteCoverage;
  seats: SeatAssessment[];
  evidence_items: EvidenceItem[];
  provenance: SourceProvenance[];
  evidence_bundle_sha256: string;
}

export interface RejectedCandidate {
  symbol: string;
  base_asset: string;
  quote_volume_24h: number | null;
  last_price: number | null;
  price_change_pct_24h: number | null;
  hotspot_score: number | null;
  rejection_codes: string[];
  rejection_reasons: string[];
}

export interface UniverseStats {
  total_fapi_perps: number;
  non_crypto_excluded: number;
  scanned_hotspots: number;
  finalists_count: number;
  rejected_count: number;
}

export interface BacktestHandoffPayload {
  selection_id: string;
  symbol: string;
  recommended_archetype: string;
  ready_for_backtest: boolean;
  minute_coverage: MinuteCoverage;
  selection_bias_warning: string;
  intraday_spec_prefill: Record<string, unknown>;
  hypothesis_prefill: Record<string, unknown>;
}

export interface TargetSelectionRun {
  selection_id: string;
  scorer_version: string;
  research_only: boolean;
  authorizes_orders: boolean;
  selection_bias_warning: string;
  created_at_utc: string;
  as_of_utc: string;
  requested_mode: DiscoveryMode;
  actual_mode: DiscoveryMode;
  llm_model: string | null;
  parameters: {
    scan_limit: number;
    finalist_limit: number;
    min_quote_vol_24h: number;
    max_spread_bps: number;
    min_top10_depth_usdt: number;
  };
  universe_stats: UniverseStats;
  winner_status: 'SELECTED' | 'ALL_VETOED' | 'NO_CANDIDATES';
  winner_symbol: string | null;
  winner: TargetFinalist | null;
  finalists: TargetFinalist[];
  rejected: RejectedCandidate[];
  handoff_preview: BacktestHandoffPayload | null;
}

export interface FormDefaultsView {
  scorer_version: string;
  research_only: boolean;
  authorizes_orders: boolean;
  selection_bias_warning: string;
  defaults: {
    mode: DiscoveryMode;
    scan_limit: number;
    finalist_limit: number;
    min_quote_vol_24h: number;
    max_spread_bps: number;
    min_top10_depth_usdt: number;
  };
  environment: {
    llm_available: boolean;
    coinalyze_configured: boolean;
    announcements_db: boolean;
    news_archive_db: boolean;
    free_sources_db: boolean;
    hyperliquid: { available: boolean; snapshots: number; latest_ts_utc: string | null };
    minute_klines: { available: boolean; symbol_count: number; symbols: string[] };
  };
}

export interface TargetCouncilOverview {
  form_defaults: FormDefaultsView;
  runs: TargetSelectionRun[];
  latest: TargetSelectionRun | null;
}

export interface DiscoverTargetsRequest {
  mode: DiscoveryMode;
  scan_limit: number;
  finalist_limit: number;
  min_quote_vol_24h: number;
  max_spread_bps: number;
  min_top10_depth_usdt: number;
}

export interface PrepareBacktestResponse {
  selection_id: string;
  symbol: string;
  winner_status: string | null;
  risk_veto: boolean;
  minute_coverage: MinuteCoverage;
  hydration: {
    hydrated: boolean;
    downloaded: { monthly_vision: number; daily_vision: number; daily_rest: number };
    malformed_dropped: number;
    errors: { period: string; error: string }[];
  } | null;
  hypothesis: { hypothesis_id: string } | null;
  handoff: BacktestHandoffPayload;
}

export async function fetchTargetCouncilOverview(): Promise<TargetCouncilOverview> {
  const res = await apiFetch('/api/research/target-council');
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function fetchTargetSelection(selectionId: string): Promise<TargetSelectionRun> {
  const res = await apiFetch(`/api/research/target-council/${encodeURIComponent(selectionId)}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function runTargetDiscovery(body: DiscoverTargetsRequest): Promise<TargetSelectionRun> {
  const res = await apiFetch('/api/research/target-council/discover', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => null);
    const msg = err?.detail?.message || err?.detail || `HTTP ${res.status}`;
    throw new Error(String(msg));
  }
  return res.json();
}

export async function prepareTargetBacktest(
  selectionId: string,
  body: { symbol?: string; hydrate: boolean; create_hypothesis: boolean; author: string },
): Promise<PrepareBacktestResponse> {
  const res = await apiFetch(`/api/research/target-council/${encodeURIComponent(selectionId)}/prepare-backtest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => null);
    const msg = err?.detail?.message || err?.detail || `HTTP ${res.status}`;
    throw new Error(String(msg));
  }
  return res.json();
}

export function seatScoreTone(
  score: number | null,
  veto: boolean,
  coverage: SourceCoverage,
): TagTone {
  if (coverage === 'UNAVAILABLE' || score === null) return 'neutral';
  if (veto || score < 40) return 'down';
  if (score >= 70) return 'up';
  return 'warn';
}

export function riskLevelTone(level: RiskLevel | null | undefined): TagTone {
  if (level === 'CRITICAL' || level === 'HIGH') return 'down';
  if (level === 'LOW') return 'up';
  return 'warn';
}

export function coverageTone(cov: SourceCoverage): TagTone {
  if (cov === 'FULL') return 'up';
  if (cov === 'UNAVAILABLE') return 'neutral';
  return 'warn';
}

export function scoreReadoutTone(score: number | null | undefined, veto?: boolean): ReadoutTone {
  if (veto || (typeof score === 'number' && score < 40)) return 'down';
  if (typeof score === 'number' && score >= 70) return 'up';
  return 'warn';
}

export function formatUsdCompact(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '--';
  const abs = Math.abs(value);
  if (abs >= 1e9) return `$${(value / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `$${(value / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `$${(value / 1e3).toFixed(1)}K`;
  return `$${value.toFixed(0)}`;
}

export function formatSignedPct(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '--';
  const sign = value > 0 ? '+' : '';
  return `${sign}${value.toFixed(2)}%`;
}

export function formatLagSeconds(lagSec: number | null | undefined): string {
  if (typeof lagSec !== 'number' || !Number.isFinite(lagSec)) return '--';
  if (lagSec < 60) return `${Math.round(lagSec)}s`;
  if (lagSec < 3600) return `${Math.round(lagSec / 60)}m`;
  return `${(lagSec / 3600).toFixed(1)}h`;
}

export function selectFinalist(
  run: TargetSelectionRun | null | undefined,
  symbol: string | null | undefined,
): TargetFinalist | null {
  if (!run) return null;
  const list = run.finalists ?? [];
  if (symbol) {
    const found = list.find(c => c.symbol === symbol);
    if (found) return found;
  }
  return run.winner ?? list[0] ?? null;
}

export function buildGuidedWorkflowFromPrepare(
  resp: PrepareBacktestResponse,
  run: TargetSelectionRun,
): GuidedWorkflowState {
  const pre = resp.handoff.intraday_spec_prefill ?? {};
  const nestedParams =
    typeof pre.params === 'object' && pre.params !== null ? (pre.params as Record<string, unknown>) : {};
  const inst =
    typeof pre.instrument === 'object' && pre.instrument !== null
      ? (pre.instrument as Record<string, unknown>)
      : {};
  const finalist = selectFinalist(run, resp.symbol);

  return {
    ideaText: `${resp.symbol} (${resp.selection_id}): ${finalist?.recommended_archetype ?? 'generic_strategy'}`,
    hypothesisId: resp.hypothesis?.hypothesis_id ?? (typeof pre.hypothesis_id === 'string' ? pre.hypothesis_id : null),
    statement: String(resp.handoff.hypothesis_prefill?.statement ?? ''),
    direction: 'both',
    target: 'intraday_spec',
    rationale: finalist ? finalist.support_summary.slice(0, 2).join('; ') : '',
    missingItems: [],
    suggestions: finalist?.risks ?? [],
    prefill: {
      ...nestedParams,
      ...pre,
      tick_size: inst.tick_size != null ? String(inst.tick_size) : undefined,
    },
    mode: run.actual_mode === 'dual_llm' ? 'llm' : 'rule_fallback',
    model: run.llm_model,
    updatedAt: new Date().toISOString(),
    sourceRecord: {
      id: resp.selection_id,
      stage: 'council',
      verdict: `${resp.symbol} ${finalist?.composite_score ?? '--'}`,
    },
  };
}
