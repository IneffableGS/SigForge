// Hypothesis records (GET/POST /api/research/hypotheses): types and the pure parts of the form. A record is a
// note that is never edited: the page offers "record" and "drop", nothing else.

export type HypothesisKind = 'factor' | 'strategy';
export type HypothesisDirection = 'long' | 'short' | 'unspecified';
export type PlanPath = 'factor_screen' | 'forward_unit' | 'exploration_backtest' | 'incubation';

export const PLAN_PATHS: readonly PlanPath[] = ['factor_screen', 'forward_unit', 'exploration_backtest', 'incubation'];
export const DATA_FAMILIES = ['price', 'funding', 'derivative_metrics'] as const;
export type DataFamily = (typeof DATA_FAMILIES)[number];
export const LINK_TYPES = ['factor_proposal', 'strategy_spec', 'model_experiment', 'mining_run'] as const;

export interface HypothesisLink {
  type: string;
  id: string | null;
  status: string | null;
  entry_id?: string | null;
}

export interface HypothesisRecord {
  hypothesis_id: string;
  status: 'OPEN' | 'DROPPED' | string;
  kind: HypothesisKind | string;
  statement: string;
  mechanism: string;
  direction: HypothesisDirection | string;
  literature: string[];
  data_families: string[];
  falsification: string;
  plan: string[];
  supersedes: string | null;
  created_by: string;
  source: string;
  created_at: string;
  dropped_by: string | null;
  dropped_at: string | null;
  drop_reason: string | null;
  links: HypothesisLink[];
  stage: 'OPEN' | 'QUANTIFIED' | 'DROPPED' | string;
}

export interface HypothesisView {
  hypotheses: HypothesisRecord[];
  open: number;
  dropped: number;
  /** Why the store could not be read; null when it was. */
  detail: string | null;
  kinds: string[];
  directions: string[];
  sources: string[];
  families: { family: string; discovery_start: string; usage_rows: number | null }[];
  plan_paths: { id: string; rule: string }[];
  literature: { paper_id: string; title: string }[];
  source: string;
}

export interface HypothesisDraft {
  kind: HypothesisKind;
  statement: string;
  mechanism: string;
  direction: HypothesisDirection;
  literature: string[];
  families: DataFamily[];
  falsification: string;
  /** The chosen validation paths in the order they were picked. */
  plan: PlanPath[];
  supersedes: string;
  createdBy: string;
}

export const emptyHypothesisDraft: HypothesisDraft = {
  kind: 'factor',
  statement: '',
  mechanism: '',
  direction: 'long',
  literature: [],
  families: [],
  falsification: '',
  plan: [],
  supersedes: '',
  createdBy: '',
};

/** Every required part is filled: the three texts, a data family, a validation path and the author. */
export function canRecord(d: HypothesisDraft): boolean {
  return [d.statement, d.mechanism, d.falsification, d.createdBy].every(v => v.trim() !== '') && d.families.length > 0 && d.plan.length > 0;
}

/** Add or remove one item, keeping the order in which the others were picked. */
export function toggle<T>(list: readonly T[], item: T): T[] {
  return list.includes(item) ? list.filter(v => v !== item) : [...list, item];
}

/** The request body. A person fills the form, so the source is "human"; an AI session posts its own body. */
export function buildHypothesisBody(d: HypothesisDraft): Record<string, unknown> {
  return {
    kind: d.kind,
    statement: d.statement.trim(),
    mechanism: d.mechanism.trim(),
    direction: d.direction,
    literature: d.literature,
    data_families: d.families,
    falsification: d.falsification.trim(),
    plan: d.plan,
    supersedes: d.supersedes.trim() || null,
    created_by: d.createdBy.trim(),
    source: 'human',
  };
}

/** The open records, for a form that lets an object name the hypothesis it quantifies. */
export function openHypotheses(view: HypothesisView | null): HypothesisRecord[] {
  return (view?.hypotheses ?? []).filter(h => h.status === 'OPEN');
}

export const isPlanPath = (v: string): v is PlanPath => (PLAN_PATHS as readonly string[]).includes(v);
export const isDataFamily = (v: string): v is DataFamily => (DATA_FAMILIES as readonly string[]).includes(v);
export const isLinkType = (v: string): v is (typeof LINK_TYPES)[number] => (LINK_TYPES as readonly string[]).includes(v);
