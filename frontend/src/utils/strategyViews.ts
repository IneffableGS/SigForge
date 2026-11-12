// Pure logic of the model-experiment and strategy pages: row counts, tier lookup, series to chart points and
// spec-field flattening. Values are shown as the backend sent them; a missing value stays null and renders "--".
import {
  cumulative,
  decisionKind,
  isNum,
  type ModelExperiment,
  type SeriesPoint,
  type StrategyRow,
} from './researchObjects';

// --- rails ---------------------------------------------------------------------------------------------

export interface StrategyCounts {
  specs: number;
  entered: number;
  notEntered: number;
  exitRules: number;
  inScope: number;
}

/** The rail of the strategy page, counted from the table rows: declared specs, decisions, exit rules, scope rows. */
export function strategyCounts(rows: readonly StrategyRow[]): StrategyCounts {
  return {
    specs: rows.filter(r => r.spec).length,
    entered: rows.filter(r => decisionKind(r.evidence?.decision) === 'entered').length,
    notEntered: rows.filter(r => decisionKind(r.evidence?.decision) === 'notEntered').length,
    exitRules: rows.filter(r => r.kind === 'exit_rule').length,
    inScope: rows.filter(r => r.scope).length,
  };
}

export interface ExperimentCounts {
  experiments: number;
  trials: number;
  entered: number;
}

export function experimentCounts(experiments: readonly Pick<ModelExperiment, 'decision' | 'trials'>[]): ExperimentCounts {
  return {
    experiments: experiments.length,
    trials: experiments.reduce((n, e) => n + e.trials.length, 0),
    entered: experiments.filter(e => decisionKind(e.decision) === 'entered').length,
  };
}

// --- tiers ---------------------------------------------------------------------------------------------

export interface TierReading {
  env: string;
  /** The trader's tier of the sleeve in this environment; null when the read failed or the sleeve is not listed. */
  tier: number | null;
}

/**
 * The tier of a scope sleeve per environment it is declared for. `views` maps an environment to the body of
 * GET /api/experimental/{env}/strategies, or null when that read failed. A sleeve matches by its `id`.
 */
export function tierReadings(
  scope: { sleeve_id: string; environments: string[] } | null | undefined,
  views: Record<string, { strategies?: { id: string; tier?: number }[] } | null | undefined>,
): TierReading[] {
  if (!scope) return [];
  return scope.environments.map(env => {
    const row = views[env]?.strategies?.find(s => s.id === scope.sleeve_id);
    return { env, tier: row && isNum(row.tier) ? row.tier : null };
  });
}

// --- series --------------------------------------------------------------------------------------------

export interface ChartPoint {
  t: number;
  v: number;
}

export interface CumulativeSeries {
  net: ChartPoint[];
  /** Null when no week carries a cost-2x figure. */
  net2x: ChartPoint[] | null;
}

/**
 * The running sum of the weekly figures the backend sent (additive, not compounded). A return series is
 * scaled to percent; a USDT series stays in USDT. A week without a day or a figure leaves a gap, never a zero.
 */
export function cumulativeSeries(points: readonly SeriesPoint[], valueUnit: string): CumulativeSeries {
  const scale = valueUnit === 'return' ? 100 : 1;
  const build = (pick: (p: SeriesPoint) => number | null): ChartPoint[] => {
    const sums = cumulative(points.map(p => {
      const v = pick(p);
      return isNum(v) ? v * scale : null;
    }));
    const out: ChartPoint[] = [];
    points.forEach((p, i) => {
      const v = sums[i];
      const t = p.day ? Date.parse(p.day) : NaN;
      if (v !== null && Number.isFinite(t)) out.push({ t, v });
    });
    return out;
  };
  const net = build(p => p.net);
  const has2x = points.some(p => isNum(p.net_2x_cost));
  return { net, net2x: has2x ? build(p => p.net_2x_cost) : null };
}

/** First and last day of a series, or null when it has no dated point. */
export function seriesRange(points: readonly SeriesPoint[] | null | undefined): { first: string; last: string } | null {
  const days = (points ?? []).map(p => p.day).filter((d): d is string => !!d);
  return days.length ? { first: days[0], last: days[days.length - 1] } : null;
}

// --- feature importance and retraining ------------------------------------------------------------------

export interface ImportanceBar {
  name: string;
  value: number;
  /** Share of the largest value, 0..1, for the bar length. */
  share: number;
}

export function importanceBars(importance: Record<string, number> | null | undefined): ImportanceBar[] {
  const entries = Object.entries(importance ?? {}).filter(([, v]) => isNum(v));
  if (!entries.length) return [];
  const max = Math.max(...entries.map(([, v]) => v));
  return entries
    .sort((a, b) => b[1] - a[1])
    .map(([name, value]) => ({ name, value, share: max > 0 ? value / max : 0 }));
}

export interface RetrainSummary {
  count: number;
  first: { on: string | null; rows: number | null };
  last: { on: string | null; rows: number | null };
}

export function retrainSummary(
  retrainings: { retrained_on?: string; training_rows?: number }[] | null | undefined,
): RetrainSummary | null {
  if (!retrainings || !retrainings.length) return null;
  const pick = (r: { retrained_on?: string; training_rows?: number }) => ({
    on: r.retrained_on ?? null,
    rows: isNum(r.training_rows) ? r.training_rows : null,
  });
  return { count: retrainings.length, first: pick(retrainings[0]), last: pick(retrainings[retrainings.length - 1]) };
}

// --- spec fields ---------------------------------------------------------------------------------------

export type SpecValue =
  | { kind: 'text'; text: string }
  | { kind: 'list'; items: string[]; more: number }
  | { kind: 'object'; entries: SpecEntry[] };

export interface SpecEntry {
  key: string;
  value: SpecValue;
}

const LIST_LIMIT = 12;
const MAX_DEPTH = 2;

const scalarText = (v: unknown): string => (v === null || v === undefined ? '--' : typeof v === 'string' ? v : String(v));

/** A compact one-line form of anything nested too deep to list. */
function compact(v: unknown): string {
  if (Array.isArray(v)) return v.map(compact).join(', ');
  if (v && typeof v === 'object') {
    return Object.entries(v as Record<string, unknown>)
      .map(([k, x]) => `${k}: ${compact(x)}`)
      .join('; ');
  }
  return scalarText(v);
}

/** One spec value as text, a short list or a key-value group; never a JSON dump. */
export function specValue(v: unknown, depth = 0): SpecValue {
  if (Array.isArray(v)) {
    const scalars = v.every(x => x === null || typeof x !== 'object');
    return {
      kind: 'list',
      items: v.slice(0, LIST_LIMIT).map(scalars ? scalarText : compact),
      more: Math.max(0, v.length - LIST_LIMIT),
    };
  }
  if (v && typeof v === 'object') {
    if (depth >= MAX_DEPTH) return { kind: 'text', text: compact(v) };
    return { kind: 'object', entries: specEntries(v as Record<string, unknown>, depth + 1) };
  }
  return { kind: 'text', text: scalarText(v) };
}

export function specEntries(fields: Record<string, unknown> | null | undefined, depth = 0): SpecEntry[] {
  return Object.entries(fields ?? {}).map(([key, value]) => ({ key, value: specValue(value, depth) }));
}

export function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

// --- small tables of the event study ----------------------------------------------------------------------

export interface GroupRow {
  key: string;
  n: number | null;
  mean: number | null;
}

/** `by_year` / `by_kind` of an event study: { group: { n, mean_net_2x_cost } }. Unknown shapes give no rows. */
export function groupRows(group: unknown): GroupRow[] {
  if (!group || typeof group !== 'object' || Array.isArray(group)) return [];
  return Object.entries(group as Record<string, unknown>).map(([key, raw]) => {
    const r = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>;
    const mean = r.mean_net_2x_cost ?? r.mean_net ?? r.mean;
    return { key, n: isNum(r.n) ? r.n : null, mean: isNum(mean) ? mean : null };
  });
}
