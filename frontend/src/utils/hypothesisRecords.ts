// Hypothesis records (GET/POST /api/research/hypotheses): types and the pure parts of the form. A record is a
// note that is never edited: the page offers "record" and "drop", nothing else.

export type HypothesisKind = 'factor' | 'strategy';
// A factor ranks contracts (which end is bought); a strategy takes positions (which sides it trades).
export const DIRECTIONS_BY_KIND = {
  factor: ['long', 'short', 'unspecified'],
  strategy: ['both', 'long_only', 'short_only', 'unspecified'],
} as const;
export type HypothesisDirection = (typeof DIRECTIONS_BY_KIND)[HypothesisKind][number];
export const FREQUENCIES = ['weekly', 'daily', 'intraday'] as const;
export type Frequency = (typeof FREQUENCIES)[number];
export const SHAPES = ['cross_section', 'single_asset_timing', 'event'] as const;
export type Shape = (typeof SHAPES)[number];
export const EXTRA_DATA = ['intraday_bars', 'order_book', 'classification_or_fundamentals', 'other'] as const;
export type ExtraData = (typeof EXTRA_DATA)[number];
/** Capabilities an idea may need and the system does not have (the backend names them in a record's fit). */
export const CAPABILITY_IDS = [
  'daily_rebalance_backtest', 'intraday_backtest', 'event_strategy_backtest', 'data_intraday_bars', 'data_order_book',
  'data_classification_or_fundamentals', 'data_other',
] as const;
export type CapabilityId = (typeof CAPABILITY_IDS)[number];
export const MAX_OTHER_SOURCES = 5;
export type PlanPath = 'factor_screen' | 'forward_unit' | 'exploration_backtest' | 'incubation';

export const PLAN_PATHS: readonly PlanPath[] = ['factor_screen', 'forward_unit', 'exploration_backtest', 'incubation'];
export const DATA_FAMILIES = ['price', 'funding', 'derivative_metrics'] as const;
export type DataFamily = (typeof DATA_FAMILIES)[number];
export const LINK_TYPES = ['factor_proposal', 'strategy_spec', 'intraday_spec', 'model_experiment', 'mining_run'] as const;

export interface HypothesisLink {
  type: string;
  id: string | null;
  status: string | null;
  entry_id?: string | null;
}

export interface OtherSource {
  note: string;
  url: string | null;
}

/** Which validation paths can take an idea, and which capabilities it lacks (one missing closes every path). */
export interface Fit {
  paths: string[];
  missing: string[];
}

export interface HypothesisRecord {
  hypothesis_id: string;
  status: 'OPEN' | 'DROPPED' | string;
  kind: HypothesisKind | string;
  statement: string;
  mechanism: string;
  direction: HypothesisDirection | string;
  literature: string[];
  /** Sources that are not papers of the literature registry. */
  other_sources: OtherSource[];
  data_families: string[];
  /** null on a record written before the fit questions existed. */
  frequency: string | null;
  shape: string | null;
  extra_data: string[];
  fit: Fit | null;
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
  stage: 'OPEN' | 'QUANTIFIED' | 'NO_PATH' | 'DROPPED' | string;
}

export interface HypothesisView {
  hypotheses: HypothesisRecord[];
  open: number;
  dropped: number;
  /** Open hypotheses no validation path can take yet. */
  no_path: number;
  /** Missing capability -> how many open hypotheses wait for it. */
  waiting: { capability: string; hypotheses: number }[];
  /** Why the store could not be read; null when it was. */
  detail: string | null;
  kinds: string[];
  directions: string[];
  directions_by_kind: Record<string, string[]>;
  frequencies: string[];
  shapes: string[];
  extra_data: string[];
  fit_table: ({ frequency: string; shape: string } & Fit)[];
  missing_capabilities: { id: string; current_practice: string }[];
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
  /** Sources that are not registry papers; a row left empty is not sent. */
  otherSources: { note: string; url: string }[];
  families: DataFamily[];
  /** '' until chosen: the form does not guess how often an idea trades or what it decides on. */
  frequency: Frequency | '';
  shape: Shape | '';
  extraData: ExtraData[];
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
  otherSources: [],
  families: [],
  frequency: '',
  shape: '',
  extraData: [],
  falsification: '',
  plan: [],
  supersedes: '',
  createdBy: '',
};

/**
 * Which paths can take the draft, from the backend's table: null until the frequency and the shape are chosen.
 * Data the research stores do not hold closes every path, as in the backend.
 */
export function fitOf(view: HypothesisView | null, d: Pick<HypothesisDraft, 'frequency' | 'shape' | 'extraData'>): Fit | null {
  const row = view?.fit_table.find(r => r.frequency === d.frequency && r.shape === d.shape);
  if (!row) return null;
  const extraMissing = EXTRA_DATA.filter(x => {
    if (!d.extraData.includes(x)) return false;
    if (x === 'intraday_bars' && d.frequency === 'intraday' && d.shape !== 'cross_section') return false;
    return true;
  }).map(x => `data_${x}`);
  const missing = [...row.missing, ...extraMissing];
  return missing.length > 0 ? { paths: [], missing } : { paths: row.paths, missing: [] };
}

/** The validation paths of the draft that its fit still allows, in the order they were picked. */
export const allowedPlan = (d: HypothesisDraft, fit: Fit | null): PlanPath[] => d.plan.filter(p => !!fit && fit.paths.includes(p));

const sourceRows = (d: HypothesisDraft) => d.otherSources.filter(s => s.note.trim() !== '' || s.url.trim() !== '');
const sourceOk = (s: { note: string; url: string }) => s.note.trim() !== '' && (s.url.trim() === '' || /^https?:\/\//.test(s.url.trim()));

/**
 * Every required part is filled: the three texts, the author, a data family, the two fit questions, sources that
 * are a note with an optional http(s) link, and a validation path when the fit offers one. An idea no path can
 * take is recorded with an empty plan.
 */
export function canRecord(d: HypothesisDraft, fit: Fit | null): boolean {
  if (![d.statement, d.mechanism, d.falsification, d.createdBy].every(v => v.trim() !== '')) return false;
  if (d.families.length === 0 || !fit || !sourceRows(d).every(sourceOk)) return false;
  if (!(DIRECTIONS_BY_KIND[d.kind] as readonly string[]).includes(d.direction)) return false;
  return fit.paths.length === 0 || allowedPlan(d, fit).length > 0;
}

export type MissingHypothesisField =
  | 'statement'
  | 'mechanism'
  | 'direction'
  | 'falsification'
  | 'frequency'
  | 'shape'
  | 'families'
  | 'plan'
  | 'otherSources'
  | 'createdBy';

/** Required or invalid fields still keeping the draft from being submitted. */
export function missingHypothesisFields(d: HypothesisDraft, fit: Fit | null): MissingHypothesisField[] {
  const missing: MissingHypothesisField[] = [];
  if (d.statement.trim() === '') missing.push('statement');
  if (d.mechanism.trim() === '') missing.push('mechanism');
  if (!(DIRECTIONS_BY_KIND[d.kind] as readonly string[]).includes(d.direction)) missing.push('direction');
  if (d.falsification.trim() === '') missing.push('falsification');
  if (d.frequency === '') missing.push('frequency');
  if (d.shape === '') missing.push('shape');
  if (d.families.length === 0) missing.push('families');
  if (fit && fit.paths.length > 0 && allowedPlan(d, fit).length === 0) missing.push('plan');
  if (!sourceRows(d).every(sourceOk)) missing.push('otherSources');
  if (d.createdBy.trim() === '') missing.push('createdBy');
  return missing;
}

/** Add or remove one item, keeping the order in which the others were picked. */
export function toggle<T>(list: readonly T[], item: T): T[] {
  return list.includes(item) ? list.filter(v => v !== item) : [...list, item];
}

/** The request body. A person fills the form, so the source is "human"; an AI session posts its own body. */
export function buildHypothesisBody(d: HypothesisDraft, fit: Fit | null): Record<string, unknown> {
  return {
    kind: d.kind,
    statement: d.statement.trim(),
    mechanism: d.mechanism.trim(),
    direction: d.direction,
    literature: d.literature,
    other_sources: sourceRows(d).map(s => ({ note: s.note.trim(), url: s.url.trim() || null })),
    data_families: d.families,
    frequency: d.frequency,
    shape: d.shape,
    extra_data: EXTRA_DATA.filter(x => d.extraData.includes(x)),
    falsification: d.falsification.trim(),
    plan: allowedPlan(d, fit),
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
export const isCapabilityId = (v: string): v is CapabilityId => (CAPABILITY_IDS as readonly string[]).includes(v);
export const isFrequency = (v: string): v is Frequency => (FREQUENCIES as readonly string[]).includes(v);
export const isShape = (v: string): v is Shape => (SHAPES as readonly string[]).includes(v);
export const isLinkType = (v: string): v is (typeof LINK_TYPES)[number] => (LINK_TYPES as readonly string[]).includes(v);
