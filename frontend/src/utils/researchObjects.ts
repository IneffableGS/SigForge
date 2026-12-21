// Shapes of the research-object reads (api/bridge_research_catalog.py) and the small pure helpers the
// research and model workbenches share. Values are shown as the backend sent them: a missing one is "--",
// an exploratory figure is never turned into a verdict here.
import type { TagTone } from '../components/ui/Tag';

export const NO_DATA = '--';

// --- factor library ---------------------------------------------------------------------------------

export interface FactorDefinition {
  factor_id: string;
  family: string;
  formula: string;
  inputs: string[];
  lookback_days: number;
  min_data: string;
  module: string;
}

export interface ScreenCard {
  batch_id: string | null;
  generated_at: string | null;
  spec_sha256: string | null;
  status: string | null;
  reason: string | null;
  n_periods: number | null;
  first_ts: string | null;
  last_ts: string | null;
  rank_ic_mean: number | null;
  rank_ic_t: number | null;
  direction_rank_ic_mean: number | null;
  incremental_rank_ic_mean: number | null;
  incremental_rank_ic_t: number | null;
  gross_bps: number | null;
  mean_turnover: number | null;
  net_turnover_scaled_bps: number | null;
  scaled_net_boot_lo_bps: number | null;
  scaled_net_boot_hi_bps: number | null;
  deflated_sharpe_probability: number | null;
  leg_liquidity_usdt: number | null;
  cost_bps_round_trip: number | null;
  quantile: number | null;
  weighting: string | null;
  baselines: string[] | null;
  number_of_trials: number | null;
  quarter: string | null;
  period: [string, string] | null;
}

export type EntryStatus = 'IN_LIBRARY' | 'SCREENED' | 'PENDING_PREREGISTRATION' | 'PREREGISTERED' | 'LAPSED' | 'DECLINED';

/** The expression an entry is defined by (null for an entry implemented in the panel code). */
export interface EntryExpression {
  text: string;
  expression_set: string;
  sha256: string;
  families: string[];
  family_start: Record<string, string>;
  proposal: { id: string; approved_by: string; approved_at: string } | null;
}

export interface EntryRetirement {
  at: string;
  by: string;
  reason: string;
}

export interface FactorPhaseStats {
  phaseCount: number;
  positiveNetPhaseShare: number | null;
  minPhaseNetBps: number | null;
  maxPhaseNetBps: number | null;
  meanPhaseNetBps: number | null;
  meanPhasePriceBps: number | null;
  meanPhaseFundingBps: number | null;
}

export interface FactorM1Audit {
  role?: string;
  unit?: string;
  availability?: string;
  missingPolicy?: string;
  pitTaxonomyStatus?: string;
  primaryHorizonBars?: number;
  primaryHorizonDays?: number;
  pearsonIcMean?: number | null;
  signedRankIcMean?: number | null;
  hacTStat?: number | null;
  hacPValue?: number | null;
  bhFdrQValue?: number | null;
  globalFamilyBhFdrQValue?: number | null;
  nonOverlappingIcirAnn?: number | null;
  priceSpreadBps?: number | null;
  fundingSpreadBps?: number | null;
  grossEconomicSpreadBps?: number | null;
  netEconomicSpreadBps?: number | null;
  meanFundingCoveragePct?: number | null;
  phaseStats?: FactorPhaseStats;
  quantileMonotonicity?: number | null;
  vif?: number | null;
  redundantFlag?: boolean;
  maxAbsCorrPeer?: { factorId: string; corr: number } | null;
  coveragePct?: number;
  meanCrossSectionN?: number;
  lag1Autocorr?: number | null;
  statisticalPass?: boolean;
  economicNetPositive?: boolean;
  gateStatus?: 'EXPLORATORY_PASS' | 'EXPLORATORY_FAIL' | 'CONTROL_ONLY' | 'INSUFFICIENT_DATA' | string;
  empiricalDirectionNote?: string;
}

export interface ReversalHypothesisSummary {
  factorId: string;
  name: string;
  sourceFactorId?: string;
  signedRankIcMean: number | null;
  hacTStat: number | null;
  bhFdrQValue: number | null;
  globalFamilyBhFdrQValue: number | null;
  priceSpreadBps: number | null;
  fundingSpreadBps: number | null;
  grossEconomicSpreadBps: number | null;
  netEconomicSpreadBps: number | null;
  phaseStats?: FactorPhaseStats;
  gateStatus: string;
  empiricalDirectionNote?: string;
}

export interface M1BaselineDiffEntry {
  factorId: string;
  m1NetBps: number | null;
  m1rNetBps: number | null;
  deltaNetBps: number | null;
  m1Gate: string | null;
  m1rGate: string;
}

export interface FactorDecayPoint {
  horizonBars: number;
  horizonDays: number;
  nPeriods: number;
  nonOverlappingPeriods: number;
  pearsonIcMean: number | null;
  rankIcMean: number | null;
  signedRankIcMean: number | null;
  hacTStat: number | null;
  hacPValue: number | null;
  nonOverlappingIcirAnn: number | null;
  priceSpreadBps?: number | null;
  fundingSpreadBps?: number | null;
  grossSpreadBps: number | null;
  netSpreadBps: number | null;
  meanTurnover: number | null;
}

export interface FactorRegimeSlice {
  regime: string;
  periods: number;
  signedRankIcMean: number | null;
  priceSpreadBps?: number | null;
  fundingSpreadBps?: number | null;
  grossSpreadBps: number | null;
  netSpreadBps: number | null;
}

export interface FactorSplitSummary {
  label: string;
  startUtc: string;
  endUtc: string;
  periods: number;
  signedRankIcMean: number | null;
  hacTStat: number | null;
  hacPValue: number | null;
  nonOverlappingIcirAnn: number | null;
  priceSpreadBps?: number | null;
  fundingSpreadBps?: number | null;
  grossSpreadBps: number | null;
  netSpreadBps: number | null;
  meanTurnover: number | null;
}

export interface FactorEntryBase {
  id: string;
  factor: string;
  family: string;
  panel: string;
  direction: 'long' | 'short';
  role?: string;
  name?: string;
  version?: string;
  pit_taxonomy_status?: string;
  failure_conditions?: string;
  rationale: string | null;
  reference: { literature?: string; record?: string };
  reference_title: string | null;
  definition: FactorDefinition | null;
  latest_screen: ScreenCard | null;
  status: EntryStatus | string;
  passed: boolean | null;
  unit_id: string | null;
  expression: EntryExpression | null;
  /** Retired entries stay on record and are no longer screened. */
  retired: EntryRetirement | null;
  /** false: in the library but the panel build has not computed it yet; null: no panel build on record. */
  in_panel: boolean | null;
  m1_audit?: FactorM1Audit;
}

export interface FactorEntry extends FactorEntryBase {
  screens: number;
}

export interface PanelStatus {
  path?: string;
  timestamps?: number;
  forward_rows?: number;
  first?: string;
  last?: string;
  /** Factor id -> its coverage in the panel (the build script's own counts). */
  factors?: Record<string, unknown>;
}

export interface FactorCatalog {
  library: { library_id: string | null; declared_at: string | null; library_sha256: string | null; path: string; detail: string | null };
  entries: FactorEntry[];
  reversal_hypotheses?: ReversalHypothesisSummary[];
  m1_baseline_diff?: {
    baselineAvailable?: boolean;
    entries?: M1BaselineDiffEntry[];
    summary?: string;
  } | null;
  unlisted_factors: FactorDefinition[];
  correlation: {
    ids: string[];
    matrix: (number | null)[][];
    batch_id: string;
    high_corr_pairs?: { a: string; b: string; corr: number }[];
  } | null;
  panels: {
    finished_utc?: string;
    library_sha256?: string;
    price_start?: string;
    derivative_start?: Record<string, string>;
    panels?: Record<string, PanelStatus>;
  } | null;
  trials_total: number;
  retired: number;
  selection_rule: string;
  stat_kind: string;
  source: string;
  runtime_meta?: {
    runtime_mode: string;
    authoritative_kernel_attached: boolean;
    production_authority: string;
    engine_version?: string;
    elapsed_ms?: number | null;
    active_interval: '1d' | '4h' | string;
    available_intervals: string[];
    archive_ready: boolean;
    archive_root_sha256: string | null;
    pit_status: string;
    universe_summary: {
      totalContracts: number;
      activeContracts: number;
      delistedContracts: number;
      delistedSymbols?: string[];
    } | null;
    holdout_governance?: {
      prospectiveHoldoutLock?: {
        lockedFromUtc?: string;
        policy?: string;
      };
    };
    trial_accounting?: {
      totalCandidateFactors: number;
      effectiveIndependentFactors: number;
      eigenvalueEffectiveDof?: number | null;
      globalFamilyTestsCount?: number | null;
      fdrAlpha: number;
    } | null;
  };
}

export interface DiagnosticsPoint {
  ts: string;
  rank_ic: number | null;
  gross_bps: number;
  turnover: number;
  net_bps: number;
  symbols: number;
}

export type DiagnosticsStatus = 'RECONCILED' | 'NOT_RECONCILED' | 'NOT_AVAILABLE';

export interface FactorDiagnostics {
  status: DiagnosticsStatus | string;
  reason: string | null;
  batch_id?: string;
  generated_at?: string;
  window?: [string, string];
  recorded_net_bps?: number | null;
  recomputed_net_bps?: number | null;
  cost_bps_round_trip?: number;
  series?: DiagnosticsPoint[];
  buckets_bps?: (number | null)[];
  decile_buckets_bps?: (number | null)[] | null;
  by_year?: Record<string, { periods: number; mean_net_bps: number; signed_rank_ic?: number | null }>;
  decay_curve?: FactorDecayPoint[];
  regime_breakdown?: FactorRegimeSlice[];
  exploratory_split?: FactorSplitSummary;
  internal_oos_split?: FactorSplitSummary;
  bootstrap_ic_95_ci?: [number, number] | null;
  bootstrap_net_95_ci_bps?: [number, number] | null;
}

export interface FactorDetail extends FactorEntryBase {
  screens: ScreenCard[];
  diagnostics: FactorDiagnostics;
  data_window: { start: string; reason: 'PRICE_FULLY_USED' | 'EARLIER_HISTORY_RESERVED' | string };
  forward_return: string | null;
  links: { units: { unit_id: string; via: 'discovered_unit' | 'declared_factor' | string }[]; models: string[]; strategies: string[] };
  stat_kind: string;
}

// --- exploration ledger -----------------------------------------------------------------------------

export interface LedgerBatch {
  unit_id: string;
  first_day: string | null;
  trials: number;
  cumulative: number;
  kind: 'discovery' | 'unit' | 'strategy' | string;
  spec_sha256: string | null;
  noise_benchmark_sharpe: number | null;
}

export interface WeeklyStatus {
  ran_at?: string;
  quarter?: string;
  batch_id?: string | null;
  screened?: number;
  new_candidates?: string[];
  passed?: string[];
  outcome?: string | null;
  reason?: string | null;
  number_of_trials?: number;
}

export interface ExplorationLedger {
  total: number;
  batches: LedgerBatch[];
  noise_benchmark: { sample_periods: number | null; periods_per_year: number; assumption: string };
  weekly: WeeklyStatus | null;
  selection_rule: string;
  quarter: string;
  next_full_screen: string;
  stat_kind: string;
  source: string;
}

// --- strategies and model experiments ----------------------------------------------------------------

export type StrategyKind = 'weekly_book' | 'event' | 'model' | 'exit_rule';

export interface StrategyHeadline {
  trial: string | null;
  mean: number | null;
  mean_2x_cost: number | null;
  sharpe_annualized: number | null;
  p_positive_2x_cost: number | null;
  mean_turnover: number | null;
}

export interface StrategyEvidence {
  file: string;
  evaluated_at: string | null;
  nature: 'holdout' | 'exploratory' | null;
  spec_matches: boolean | null;
  sample: { unit: 'week' | 'event'; n: number } | null;
  headline: StrategyHeadline | null;
  decision: string | null;
  decision_rule: string | null;
  adopted: string | null;
  chosen_trial: string | null;
}

export interface StrategyRow {
  strategy_id: string;
  name: string | null;
  kind: StrategyKind | string;
  declared_at: string | null;
  spec: string | null;
  spec_sha256: string | null;
  literature: string[];
  signal: string | null;
  factor_ids: string[];
  evidence: StrategyEvidence | null;
  scope: { sleeve_id: string; environments: string[] } | null;
  unit_id: string | null;
}

export interface StrategyTable {
  strategies: StrategyRow[];
  scope_path: string;
  stat_kind: string;
  source: string;
}

export interface SeriesPoint {
  day: string | null;
  net: number | null;
  net_2x_cost: number | null;
}

export type Summary = Record<string, number | null | undefined>;

export interface StrategyDetail extends StrategyRow {
  spec_fields: Record<string, unknown>;
  series: { unit: 'week'; value_unit: 'return' | 'usdt'; trial: string | null; points: SeriesPoint[] } | null;
  trials: { trial: string; model: string | null; role: string | null; summary: Summary | null; rank_ic_mean: number | null; rank_ic_weeks: number | null; per_year_net: Record<string, { weeks?: number; mean?: number }> | null }[];
  variants: { variant: string; model: string | null; summary: Summary | null; mean_turnover_usdt: number | null }[];
  events: { by_kind: unknown; by_year: unknown; funding_coverage: number | null; hit_rate_2x_cost: number | null } | null;
  expectation: Record<string, unknown> | null;
  ledger: Record<string, unknown> | null;
  confirmatory: { verdict: string | null; evaluated: string | null } | null;
}

export interface ModelTrial {
  trial: string;
  model: string | null;
  role: string | null;
  summary: Summary | null;
  rank_ic_mean: number | null;
  rank_ic_weeks: number | null;
  per_year_net: Record<string, { weeks?: number; mean?: number }> | null;
  correlation: Record<string, { weeks?: number; correlation?: number }> | null;
  importance_gain: Record<string, number> | null;
  retrainings: { retrained_on?: string; training_weeks?: number; training_rows?: number }[] | null;
  value_unit: 'return' | 'usdt';
  series: SeriesPoint[];
}

export interface ModelExperiment {
  strategy_id: string;
  name: string | null;
  kind: StrategyKind | string;
  spec: string;
  spec_sha256: string | null;
  declared_at: string | null;
  literature: string[];
  evidence_file: string | null;
  evaluated_at: string | null;
  nature: 'holdout' | 'exploratory' | null;
  spec_matches: boolean | null;
  decision: string | null;
  decision_rule: string | null;
  chosen_trial: string | null;
  dataset: Record<string, unknown>;
  feature_factor_ids: string[];
  samples: { weeks_with_rows: number | null; mean_symbols: number | null; oos_weeks: number | null; rows: number | null };
  trials: ModelTrial[];
}

export interface ModelExperiments {
  experiments: ModelExperiment[];
  volatility: { file: string; generated_at: string | null; kind: string | null; summary: Record<string, number> | null } | null;
  stat_kind: string;
  source: string;
}

// --- research main line -----------------------------------------------------------------------------

export type StageId = 'hypothesis' | 'factor' | 'evaluation' | 'model' | 'strategy' | 'validation';

export interface WorkflowHypothesis {
  id: string;
  kind: 'factor' | 'strategy' | 'unit';
  statement: string | null;
  literature: string[];
  /** Sources of a recorded hypothesis that are not papers of the literature library. */
  other_sources?: { note: string; url: string | null }[];
  record: string | null;
  /** null: a recorded hypothesis that nothing quantifies yet. */
  quantified_as: { type: 'factor_entry' | 'factor_proposal' | 'strategy' | 'unit' | string; id: string } | null;
  stage: string | null;
  verdict: string | null;
  /** True for a hypothesis record (written on the page); absent for a row derived from an entry, a spec or a unit. */
  recorded?: boolean;
  plan?: string[];
  falsification?: string;
}

export interface ResearchWorkflow {
  stages: { id: StageId; counts: Record<string, number | string | null>; optional?: boolean }[];
  /** The data every stage rests on: where each family's discovery window starts and how many uses are registered. */
  base?: { price_start: string; derivative_start: string; usage_rows: number | null; panels_built_at: string | null };
  /** What was refuted or given up; it goes back to the hypothesis stage. A count that cannot be read is null. */
  feedback?: {
    factors_not_passed: number | null;
    strategies_not_entered: number | null;
    units_withdrawn: number | null;
    hypotheses_dropped: number | null;
  };
  exits: {
    incubation: { in_scope: { sleeve_id: string; rule: string; environments: string[] }[]; scope_path: string };
    certification: { certified_candidates: number; decisions: { path: string; decision: string | null; hypothesis_id: string | null }[] };
  };
  hypotheses: WorkflowHypothesis[];
  queue: {
    pending_candidates: string[];
    /** null: the proposal store could not be read. */
    pending_proposals: { proposal_id: string; entry_id: string; submitted_by: string; submitted_at: string }[] | null;
    /** Model experiments, strategy specs and mining runs waiting for approval; null: a store could not be read. */
    pending_runs?: { kind: string; record_id: string; name: string | null; submitted_by: string | null }[] | null;
    units_due: { unit_id: string; projected_completion: string }[];
    due_within_days: number;
  };
  units_checked_utc: string | null;
  /** `waiting_hypotheses`: open hypothesis records that no path can take until this capability exists. */
  not_implemented: { id: string; current_practice: string; waiting_hypotheses?: number }[];
  source: string;
}

// --- helpers ----------------------------------------------------------------------------------------

export const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** A plain number with fixed digits, or "--". */
export function num(v: unknown, digits = 2): string {
  return isNum(v) ? v.toFixed(digits) : NO_DATA;
}

/** A signed number ("+12.3" / "-4.0"), or "--". */
export function signed(v: unknown, digits = 1): string {
  if (!isNum(v)) return NO_DATA;
  return `${v > 0 ? '+' : ''}${v.toFixed(digits)}`;
}

/** A fraction as a signed percentage ("+0.32%"), or "--". */
export function pct(v: unknown, digits = 2): string {
  if (!isNum(v)) return NO_DATA;
  return `${v > 0 ? '+' : ''}${(v * 100).toFixed(digits)}%`;
}

/** A USDT amount in thousands or millions ("16.4 M"), or "--". */
export function usdtCompact(v: unknown): string {
  if (!isNum(v)) return NO_DATA;
  return v >= 1e6 ? `${(v / 1e6).toFixed(1)} M` : `${(v / 1e3).toFixed(0)} K`;
}

/** The text class of a signed figure: gain, loss, or none for zero and missing. */
export function signClass(v: unknown): string {
  if (!isNum(v) || v === 0) return '';
  return v > 0 ? 'text-up' : 'text-down';
}

/**
 * A rank IC (or its t value) read in the entry's declared direction: the screen records it against the raw
 * factor, so an entry that holds the factor's low end long (`short`) flips the sign. Missing stays missing.
 */
export function directional(v: unknown, direction: string | null | undefined): number | null {
  if (!isNum(v)) return null;
  return direction === 'short' ? -v : v;
}

/** Running sum; a missing value keeps the gap and does not reset the sum. */
export function cumulative(values: readonly (number | null | undefined)[]): (number | null)[] {
  let sum = 0;
  return values.map(v => (isNum(v) ? (sum += v) : null));
}

export function shortHash(hash: string | null | undefined, length = 12): string {
  return hash ? `${hash.slice(0, length)}…` : NO_DATA;
}

/** The day of an ISO timestamp ("2026-11-08"), or "--". */
export function isoDay(ts: string | null | undefined): string {
  return ts ? ts.slice(0, 10) : NO_DATA;
}

/** Date and minute of an ISO timestamp in UTC ("2026-11-08 02:00"), or "--". */
export function isoMinute(ts: string | null | undefined): string {
  return ts ? ts.slice(0, 16).replace('T', ' ') : NO_DATA;
}

export function entryStatusTone(status: string | null | undefined): TagTone {
  if (status === 'PENDING_PREREGISTRATION') return 'tide';
  if (status === 'PREREGISTERED') return 'up';
  if (status === 'DECLINED' || status === 'LAPSED') return 'warn';
  return 'neutral';
}

export type DecisionKind = 'entered' | 'notEntered' | 'adopted' | 'notAdopted' | 'kept' | 'other';

/** The family of a recorded decision string (the scripts write a code, sometimes followed by a sentence). */
export function decisionKind(decision: string | null | undefined): DecisionKind | null {
  if (!decision) return null;
  if (decision.startsWith('ENTER_TIER0')) return 'entered';
  if (decision.startsWith('NOT_ENTERED')) return 'notEntered';
  if (decision.startsWith('NONE_ADOPTED')) return 'notAdopted';
  if (decision.startsWith('ADOPT')) return 'adopted';
  if (decision.startsWith('KEEP')) return 'kept';
  return 'other';
}

export function decisionTone(kind: DecisionKind | null): TagTone {
  if (kind === 'entered' || kind === 'adopted') return 'up';
  if (kind === 'notEntered') return 'down';
  return 'neutral';
}

/** The weekly mean of a trial or variant summary, whichever unit the script recorded. */
export function summaryMean(summary: Summary | null | undefined): number | null {
  if (!summary) return null;
  const v = summary.mean_weekly ?? summary.mean_weekly_return ?? summary.mean_net;
  return isNum(v) ? v : null;
}

/** In-app address of a factor entry or a strategy (see utils/routes.ts: the third path segment). */
export const factorHref = (entryId: string) => `#/research/factors/${encodeURIComponent(entryId)}`;
export const strategyHref = (strategyId: string) => `#/models/backtests/${encodeURIComponent(strategyId)}`;

/** Target route for any quantified object linked from a hypothesis or workflow row. */
export function linkedObjectHref(type: string, id: string | null | undefined): string | null {
  if (!id) return null;
  switch (type) {
    case 'factor_entry':
      return factorHref(id);
    case 'strategy':
      return strategyHref(id);
    case 'factor_proposal':
    case 'mining_run':
      return '#/research/discovery';
    case 'strategy_spec':
    case 'intraday_spec':
      return '#/models/backtests';
    case 'model_experiment':
      return '#/research/experiments';
    case 'unit':
      return '#/research/validation';
    default:
      return null;
  }
}

/** Route for a model or strategy id listed in FactorDetail links (incubation ids vs authored run ids). */
export function factorUseHref(id: string): string {
  if (id.startsWith('MX-')) return '#/research/experiments';
  if (id.startsWith('SP-') || id.startsWith('IS-')) return '#/models/backtests';
  return strategyHref(id);
}
