// Factor mining runs (GET/POST /api/research/mining-runs): the protocol, the evidence package and the pure parts
// of the form. A protocol chooses a budget, a seed and the number of placebo repeats; everything else is fixed.
import type { RunSummary, RunView } from './runRecords';

export interface MiningSpec {
  protocol: string;
  searcher: string;
  expression_set: string;
  fields: string[];
  windows: number[];
  space_size: number;
  space_sha256: string;
  budget: number;
  seed: number;
  placebo_repeats: number;
  universe: string;
  start: string;
  end: string;
  controls: string[];
}

export interface MiningForm {
  protocol: string;
  searchers: string[];
  budgets: number[];
  placebo_repeats: number[];
  max_seed: number;
  expression_set: string;
  fields: string[];
  windows: number[];
  space_size: number;
  space_sha256: string;
  examples: string[];
  controls: string[];
  window: { start: string; end: string; direction_share: number; min_evaluation_weeks: number };
  survivors: { max: number; p: number; correlation_cap: number; quantile: number };
  cost_bps_per_side: number;
  universe: string;
}

export type MiningRunView = RunView<MiningSpec, MiningForm>;

export interface MiningSummary {
  verdict?: string | null;
  scored?: number | null;
  effective?: number | null;
  best_t?: number | null;
  placebo_best_t_p95?: number | null;
  p_of_best?: number | null;
  overfit_probability?: number | null;
  survivors?: number | null;
  evaluation_weeks?: number | null;
}

export interface MiningCandidate {
  expression: string;
  direction: string;
  t: number | null;
  ic_mean_evaluation: number | null;
  weeks_with_ic: number;
  lookback_days: number;
  library_correlation: number | null;
  p_against_placebo_best?: number | null;
  excluded?: string;
  backtest?: RunSummary;
}

export interface MiningResult {
  verdict: string;
  weeks: { total: number; direction_setting: number; evaluation: number; first_evaluation_week: string | null };
  counts: { space: number; drawn: number; scored: number; not_scored: number; effective: number; survivor_backtests: number };
  best: MiningCandidate | null;
  placebo: { repeats: number; best_t_median: number | null; best_t_p95: number | null; best_t_max: number | null; p_of_best: number | null };
  overfit_probability: number | null;
  top: MiningCandidate[];
  survivors: MiningCandidate[];
  controls_used: string[];
}

export interface MiningDraft {
  name: string;
  budget: number;
  seed: string;
  placeboRepeats: number;
  hypothesisId: string;
  submittedBy: string;
}

export const emptyMiningDraft: MiningDraft = { name: '', budget: 50, seed: '0', placeboRepeats: 20, hypothesisId: '', submittedBy: '' };

/** A whole number from 0 to `max`, or null when the text is anything else. */
export function miningSeed(text: string, max: number): number | null {
  if (!/^\d{1,4}$/.test(text.trim())) return null;
  const n = Number(text.trim());
  return n <= max ? n : null;
}

export const canCheckMining = (d: MiningDraft, form: MiningForm | null): boolean =>
  d.name.trim().length > 0 && miningSeed(d.seed, form?.max_seed ?? 999) !== null;

export const canProposeMining = (d: MiningDraft, form: MiningForm | null): boolean => canCheckMining(d, form) && d.submittedBy.trim().length > 0;

/** The POST body: only the three things a protocol may choose, plus who and why. */
export function buildMiningBody(d: MiningDraft, form: MiningForm | null, dryRun: boolean): Record<string, unknown> {
  return {
    name: d.name.trim(),
    budget: d.budget,
    seed: miningSeed(d.seed, form?.max_seed ?? 999) ?? 0,
    placebo_repeats: d.placeboRepeats,
    hypothesis_id: d.hypothesisId.trim() || null,
    submitted_by: d.submittedBy.trim(),
    dry_run: dryRun,
  };
}

/** Whether the best expression stands clear of what the same search finds on shuffled returns. */
export function clearsPlacebo(s: MiningSummary | null | undefined, p: number): boolean | null {
  if (s?.p_of_best == null) return null;
  return s.p_of_best <= p;
}

export const isMiningVerdict = (v: string | null | undefined): v is 'NO_CANDIDATE' | 'CANDIDATES_FOR_FORWARD' =>
  v === 'NO_CANDIDATE' || v === 'CANDIDATES_FOR_FORWARD';
