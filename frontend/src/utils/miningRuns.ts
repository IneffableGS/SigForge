// Factor mining runs (GET/POST /api/research/mining-runs): the protocol, the evidence package and the pure parts
// of the form. A protocol chooses a budget, a seed and the number of placebo repeats; everything else is fixed.
import type { RunSummary, RunView } from './runRecords';

export type MiningSearcher = 'genetic' | 'llm_guided' | 'random';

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
  generations?: number;
  prompt?: string;
  universe: string;
  start: string;
  end: string;
  controls: string[];
}

export interface MiningForm {
  protocol: string;
  searchers: string[];
  budgets: number[];
  generations?: number[];
  llm_configured?: boolean;
  placebo_repeats: number[];
  max_seed: number;
  expression_set: string;
  fields: string[];
  v2_fields?: string[];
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
  searcher?: string | null;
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
  rationale?: string;
  excluded?: string;
  backtest?: RunSummary;
}

export interface MiningEvolutionStep {
  generation: number;
  evaluated: number;
  best_train_fitness: number | null;
  best_expression: string;
}

export interface MiningLlmMeta {
  configured: boolean;
  model: string | null;
  rounds: { round: number; proposed: number; accepted: number; syntax_errors: number; best_train_fitness: number | null }[];
  fallback: boolean;
  reason: string | null;
}

export interface MiningResult {
  verdict: string;
  searcher?: string;
  weeks: { total: number; direction_setting: number; evaluation: number; first_evaluation_week: string | null };
  counts: { space: number; drawn: number; scored: number; not_scored: number; effective: number; survivor_backtests: number };
  best: MiningCandidate | null;
  placebo: { repeats: number; best_t_median: number | null; best_t_p95: number | null; best_t_max: number | null; p_of_best: number | null };
  overfit_probability: number | null;
  top: MiningCandidate[];
  survivors: MiningCandidate[];
  controls_used: string[];
  evolution?: MiningEvolutionStep[];
  llm?: MiningLlmMeta;
}

export interface MiningDraft {
  name: string;
  searcher: MiningSearcher;
  budget: number;
  generations: number;
  prompt: string;
  seed: string;
  placeboRepeats: number;
  hypothesisId: string;
  submittedBy: string;
}

export const emptyMiningDraft: MiningDraft = {
  name: '',
  searcher: 'genetic',
  budget: 50,
  generations: 4,
  prompt: '',
  seed: '0',
  placeboRepeats: 20,
  hypothesisId: '',
  submittedBy: '',
};

/** A whole number from 0 to `max`, or null when the text is anything else. */
export function miningSeed(text: string, max: number): number | null {
  if (!/^\d{1,4}$/.test(text.trim())) return null;
  const n = Number(text.trim());
  return n <= max ? n : null;
}

export const canCheckMining = (d: MiningDraft, form: MiningForm | null): boolean =>
  d.name.trim().length > 0 && miningSeed(d.seed, form?.max_seed ?? 999) !== null;

export const canProposeMining = (d: MiningDraft, form: MiningForm | null): boolean => canCheckMining(d, form);

/** The POST body: searcher mode plus the protocol choices and who/why. */
export function buildMiningBody(
  d: MiningDraft,
  form: MiningForm | null,
  dryRun: boolean,
  defaultSubmitter = 'owner',
): Record<string, unknown> {
  return {
    name: d.name.trim(),
    searcher: d.searcher,
    budget: d.budget,
    ...(d.searcher === 'genetic' ? { generations: d.generations } : {}),
    ...(d.searcher === 'llm_guided' ? { prompt: d.prompt.trim() } : {}),
    seed: miningSeed(d.seed, form?.max_seed ?? 999) ?? 0,
    placebo_repeats: d.placeboRepeats,
    hypothesis_id: d.hypothesisId.trim() || null,
    submitted_by: d.submittedBy.trim() || defaultSubmitter,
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
