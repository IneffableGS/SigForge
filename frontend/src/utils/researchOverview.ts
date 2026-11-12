// Pure builders for the research main-line page: the figures of each stage's "now" sentence, the readout
// rail, the data base, the feedback line and the "waiting for you" list. A missing figure stays null (the
// i18n layer prints null as "--"); nothing here invents or defaults a number.
import type { ResearchWorkflow, StageId } from './researchObjects';
import { isNum, isoDay } from './researchObjects';

export type Fig = number | string | null;

export const STAGE_ORDER: readonly StageId[] = ['hypothesis', 'factor', 'evaluation', 'model', 'strategy', 'validation'];

type Stage = ResearchWorkflow['stages'][number];

/** One count of a stage, or null when the stage, the key or the value is missing. */
export function stageCount(workflow: ResearchWorkflow | null, id: StageId, key: string): number | null {
  const v = workflow?.stages.find(s => s.id === id)?.counts?.[key];
  return isNum(v) ? v : null;
}

const count = (counts: Stage['counts'] | undefined, key: string): Fig => {
  const v = counts?.[key];
  return isNum(v) ? v : null;
};
const text = (counts: Stage['counts'] | undefined, key: string): Fig => {
  const v = counts?.[key];
  return typeof v === 'string' && v ? v : null;
};
const day = (v: unknown): Fig => (typeof v === 'string' && v ? isoDay(v) : null);

/** The placeholders of a stage's "now" sentence (flow.stages.<id>.now). */
export function stageNowParams(id: StageId | string, counts: Stage['counts'] | undefined): Record<string, Fig> {
  switch (id) {
    case 'hypothesis':
      return {
        recorded: count(counts, 'recorded'),
        factors: count(counts, 'factor_entries'),
        specs: count(counts, 'strategy_specs'),
        proposals: count(counts, 'pending_proposals'),
      };
    case 'factor':
      return {
        factors: count(counts, 'panel_factors'),
        weekly: count(counts, 'weekly_timestamps'),
        daily: count(counts, 'daily_timestamps'),
        expressions: count(counts, 'expression_factors'),
        built: day(counts?.panels_built_at),
      };
    case 'evaluation':
      return {
        trials: count(counts, 'trials_total'),
        quarter: text(counts, 'quarter'),
        screened: count(counts, 'screened_this_quarter'),
        entries: count(counts, 'library_entries'),
        passed: count(counts, 'passed'),
        pending: count(counts, 'pending_candidates'),
      };
    case 'model':
      return {
        experiments: count(counts, 'experiments'),
        trials: count(counts, 'trials'),
        volatility: count(counts, 'volatility_models'),
        authored: count(counts, 'authored'),
      };
    case 'strategy':
      return { specs: count(counts, 'specs'), evidence: count(counts, 'evidence_files'), authored: count(counts, 'authored') };
    case 'validation':
      return {
        entered: count(counts, 'entered_tier0'),
        notEntered: count(counts, 'not_entered'),
        waiting: count(counts, 'units_waiting'),
        withdrawn: count(counts, 'units_withdrawn'),
        tests: count(counts, 'confirmatory_tests'),
      };
    default:
      return {};
  }
}

/** The data every stage rests on (flow.base.body): window starts as sent, the build time cut to its day. */
export function baseParams(workflow: ResearchWorkflow | null): Record<string, Fig> {
  const base = workflow?.base;
  return {
    price: day(base?.price_start),
    derivative: day(base?.derivative_start),
    rows: isNum(base?.usage_rows) ? base.usage_rows : null,
    built: day(base?.panels_built_at),
  };
}

/** What was refuted or given up (flow.feedback.body); each count null when it could not be read. */
export function feedbackParams(workflow: ResearchWorkflow | null): Record<string, Fig> {
  const f = workflow?.feedback;
  const n = (v: unknown): Fig => (isNum(v) ? v : null);
  return { factors: n(f?.factors_not_passed), strategies: n(f?.strategies_not_entered), units: n(f?.units_withdrawn), dropped: n(f?.hypotheses_dropped) };
}

export interface OverviewFigures {
  entries: number | null;
  panelFactors: number | null;
  trials: number | null;
  unitsWaiting: number | null;
  sleeves: number | null;
  certified: number | null;
  decisions: number | null;
}

/** The readout rail: each figure from the payload as sent, null when the payload (or the field) is missing. */
export function overviewFigures(workflow: ResearchWorkflow | null): OverviewFigures {
  const inScope = workflow?.exits?.incubation?.in_scope;
  const cert = workflow?.exits?.certification;
  return {
    entries: stageCount(workflow, 'hypothesis', 'factor_entries'),
    panelFactors: stageCount(workflow, 'factor', 'panel_factors'),
    trials: stageCount(workflow, 'evaluation', 'trials_total'),
    unitsWaiting: stageCount(workflow, 'validation', 'units_waiting'),
    sleeves: Array.isArray(inScope) ? inScope.length : null,
    certified: isNum(cert?.certified_candidates) ? cert.certified_candidates : null,
    decisions: Array.isArray(cert?.decisions) ? cert.decisions.length : null,
  };
}

export interface WaitingSummary {
  candidates: string[] | null;
  /** Pending factor proposals; null when the proposal store could not be read. */
  proposals: { proposal_id: string; entry_id: string; submitted_by: string; submitted_at: string }[] | null;
  /** Model experiments, strategy specs and mining runs waiting for approval; null when a store could not be read. */
  runs: { kind: string; record_id: string; name: string | null; submitted_by: string | null }[] | null;
  due: { unit_id: string; projected_completion: string }[] | null;
  days: number | null;
  /** True only when every source was read and none of them holds anything. An unreadable source is never "nothing". */
  allClear: boolean;
}

export function waitingSummary(workflow: ResearchWorkflow | null): WaitingSummary {
  const queue = workflow?.queue;
  const candidates = Array.isArray(queue?.pending_candidates) ? queue.pending_candidates : null;
  const proposals = Array.isArray(queue?.pending_proposals) ? queue.pending_proposals : null;
  const runs = Array.isArray(queue?.pending_runs) ? queue.pending_runs : null;
  const due = Array.isArray(queue?.units_due) ? queue.units_due : null;
  const days = isNum(queue?.due_within_days) ? queue.due_within_days : null;
  const allClear =
    candidates !== null && proposals !== null && runs !== null && due !== null &&
    candidates.length === 0 && proposals.length === 0 && runs.length === 0 && due.length === 0;
  return { candidates, proposals, runs, due, days, allClear };
}

export const GAP_IDS = [
  'model_training_ui',
  'strategy_backtest_ui',
  'unified_backtest_engine',
  'volatility_sizing',
  'holdout_test_ui',
  'deep_models',
  'factor_mining',
  'event_strategy_backtest',
] as const;
export type GapId = (typeof GAP_IDS)[number];

export const isGapId = (id: string): id is GapId => (GAP_IDS as readonly string[]).includes(id);
