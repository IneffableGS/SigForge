// Run-once objects of the research workbench (strategy specs, model experiments, mining runs): the shapes the
// backend sends and the pure parts of the owner controls. A run is exploration evidence; a value that was not
// sent stays null and is printed as "--".

export type RunState = 'PROPOSED' | 'DECLINED' | 'WITHDRAWN' | 'QUEUED' | 'RUNNING' | 'DONE' | 'FAILED';
export const RUN_STATES: readonly RunState[] = ['PROPOSED', 'DECLINED', 'WITHDRAWN', 'QUEUED', 'RUNNING', 'DONE', 'FAILED'];
export const isRunState = (v: string): v is RunState => (RUN_STATES as readonly string[]).includes(v);

export interface RunSummary {
  weeks?: number | null;
  weeks_held?: number | null;
  mean_weekly?: number | null;
  std_weekly?: number | null;
  sharpe_annualized?: number | null;
  t_stat?: number | null;
  mean_weekly_2x_cost?: number | null;
  p_positive?: number | null;
  p_positive_2x_cost?: number | null;
  max_drawdown?: number | null;
  total_return?: number | null;
  mean_turnover?: number | null;
  mean_cost?: number | null;
  mean_funding?: number | null;
  mean_gross?: number | null;
  mean_symbols?: number | null;
  rank_ic_mean?: number | null;
  rank_ic_weeks?: number | null;
}

export interface RunStatus {
  state: string;
  error?: string | null;
  queued_at?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  has_result?: boolean;
  time_limit_seconds?: number;
  record_id?: string;
}

export interface RunBudget {
  quarter: string;
  used: number;
  limit: number;
  hard: boolean;
  exceeded: boolean;
}

export interface TrialCost {
  trials_now: number;
  trials_after: number;
  sample_periods: number | null;
  noise_benchmark_now: number | null;
  noise_benchmark_after: number | null;
}

export interface RunChecks {
  coverage?: { weeks_in_window: number; weeks_with_signal: number; median_symbols: number } | null;
  budget?: RunBudget;
  cost?: TrialCost;
  spec?: Record<string, unknown>;
  spec_sha256?: string;
  note?: string;
  [key: string]: unknown;
}

export interface RunRecord<S = Record<string, unknown>> {
  record_id: string;
  kind: string;
  status: string;
  /** PROPOSED / DECLINED / WITHDRAWN from the record; QUEUED / RUNNING / DONE / FAILED from its run. */
  state: RunState | string;
  name: string;
  spec: S;
  spec_sha256: string;
  archived?: boolean;
  checks: RunChecks | null;
  hypothesis_id: string | null;
  submitted_by: string;
  submitted_at: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  run: RunStatus | null;
  summary?: (RunSummary & Record<string, unknown>) | null;
  log_tail?: string[];
  result?: RunResult | null;
}

export interface RunResult {
  summary?: RunSummary | null;
  per_year?: Record<string, { weeks?: number; mean_weekly?: number; std_weekly?: number; sharpe_annualized?: number | null; max_drawdown?: number }>;
  evaluated_at?: string;
  symbols_held?: number;
  ledger?: { entries?: number; tests_conducted?: number };
  [key: string]: unknown;
}

export interface RunView<S = Record<string, unknown>, F = Record<string, unknown>> {
  kind: string;
  records: RunRecord<S>[];
  pending: number;
  /** Why the store could not be read; null when it was. */
  detail: string | null;
  form: F;
  budget: RunBudget;
  cost: TrialCost;
  active_run: RunStatus | null;
  stat_kind: string;
  source: string;
}

/** A run is on its way: the page keeps re-reading until it is not. */
export const isBusy = (state: string): boolean => state === 'QUEUED' || state === 'RUNNING';

export function anyBusy(view: { records: { state: string }[] } | null): boolean {
  return (view?.records ?? []).some(r => isBusy(r.state));
}

/** The owner's confirmation: the record id retyped exactly, and a person's name. */
export function ownerReady(recordId: string, typed: string, name: string): boolean {
  return typed.trim() === recordId && name.trim().length > 0;
}

export type RunAction = 'approve' | 'decline' | 'withdraw' | 'retry';

/** What can be done to a record in a state. A finished or refused record offers nothing: it never runs again. */
export function actionsFor(state: string, hasResult: boolean): RunAction[] {
  if (state === 'PROPOSED') return ['approve', 'decline', 'withdraw'];
  if (state === 'FAILED' && !hasResult) return ['retry'];
  return [];
}

export type Tone = 'neutral' | 'up' | 'down' | 'warn' | 'sim';

export function stateTone(state: string): Tone {
  switch (state) {
    case 'DONE':
      return 'up';
    case 'FAILED':
      return 'down';
    case 'PROPOSED':
    case 'QUEUED':
    case 'RUNNING':
      return 'warn';
    default:
      return 'neutral';
  }
}

export const RUN_CODES = [
  'NAME', 'SUBMITTED_BY', 'UNIVERSE', 'RULE', 'SIGNAL', 'WINDOW', 'ENGINE', 'DUPLICATE_SPEC', 'CONFIRM', 'DECIDED_BY',
  'NOT_PROPOSED', 'SPEC_CHANGED', 'BUDGET', 'RUN_BUSY', 'ALREADY_RUN', 'NOT_RETRIABLE', 'UNKNOWN_RECORD',
  'STORE_UNREADABLE', 'HYPOTHESIS_NOT_OPEN', 'FEATURES', 'MODEL', 'WALK_FORWARD', 'BOOK', 'PROTOCOL', 'UNAUTHORIZED',
  'BAD_REQUEST', 'RUN_START', 'SYMBOL', 'STRATEGY', 'TIMEFRAME', 'PARAMS', 'INSTRUMENT', 'RISK',
] as const;
export const isRunCode = (code: string | null | undefined): boolean => !!code && (RUN_CODES as readonly string[]).includes(code);
