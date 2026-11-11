// Pure builders for the research main-line page: the figures of each stage's "now" sentence, the readout
// rail and the "waiting for you" list. A missing figure stays null (the i18n layer prints null as "--");
// nothing here invents or defaults a number.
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

/**
 * The placeholders of a stage's "now" sentence (flow.stages.<id>.now). `drafts` is the number of pending
 * hypothesis drafts from the lifecycle read (null when that read failed).
 */
export function stageNowParams(id: StageId | string, counts: Stage['counts'] | undefined, drafts: number | null): Record<string, Fig> {
  switch (id) {
    case 'hypothesis':
      return { factors: count(counts, 'factor_entries'), specs: count(counts, 'strategy_specs'), drafts, proposals: count(counts, 'pending_proposals') };
    case 'factor': {
      const built = text(counts, 'panels_built_at');
      return {
        factors: count(counts, 'panel_factors'),
        weekly: count(counts, 'weekly_timestamps'),
        daily: count(counts, 'daily_timestamps'),
        expressions: count(counts, 'expression_factors'),
        built: built === null ? null : isoDay(String(built)),
      };
    }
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
      return { experiments: count(counts, 'experiments'), trials: count(counts, 'trials'), volatility: count(counts, 'volatility_models') };
    case 'strategy':
      return { specs: count(counts, 'specs') };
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

/** The number of hypothesis drafts waiting for a human (GET /api/lifecycle/recommendations); null when unreadable. */
export function pendingDrafts(body: unknown): number | null {
  const list = (body as { recommendations?: unknown } | null | undefined)?.recommendations;
  if (!Array.isArray(list)) return null;
  return list.filter(d => (d as { approval_status?: unknown } | null)?.approval_status === 'PENDING_HUMAN_APPROVAL').length;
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
  due: { unit_id: string; projected_completion: string }[] | null;
  days: number | null;
  drafts: number | null;
  /** True only when every source was read and none of them holds anything. An unreadable source is never "nothing". */
  allClear: boolean;
}

export function waitingSummary(workflow: ResearchWorkflow | null, drafts: number | null): WaitingSummary {
  const queue = workflow?.queue;
  const candidates = Array.isArray(queue?.pending_candidates) ? queue.pending_candidates : null;
  const proposals = Array.isArray(queue?.pending_proposals) ? queue.pending_proposals : null;
  const due = Array.isArray(queue?.units_due) ? queue.units_due : null;
  const days = isNum(queue?.due_within_days) ? queue.due_within_days : null;
  const allClear =
    candidates !== null && proposals !== null && due !== null && drafts !== null && candidates.length === 0 && proposals.length === 0 && due.length === 0 && drafts === 0;
  return { candidates, proposals, due, days, drafts, allClear };
}

export const GAP_IDS = ['model_training_ui', 'strategy_backtest_ui', 'unified_backtest_engine', 'volatility_sizing'] as const;
export type GapId = (typeof GAP_IDS)[number];

export const isGapId = (id: string): id is GapId => (GAP_IDS as readonly string[]).includes(id);
