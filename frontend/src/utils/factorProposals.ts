// Factor proposals (GET/POST /api/research/factor-proposals): the payload shapes and the pure helpers of the
// proposal form, the validation report and the owner's decisions. A missing value stays null; nothing here
// invents a number or turns an unknown code into a pass.
import type { TagTone } from '../components/ui/Tag';
import { isNum } from './researchObjects';

export type ProposalStatus = 'PROPOSED' | 'APPROVED' | 'DECLINED' | 'WITHDRAWN';
export type FieldFamily = 'price' | 'funding' | 'derivative_metrics';

export interface ReportItem {
  code: string;
  message: string;
}

export interface SimilarityRow {
  factor: string;
  entries: string[];
  correlation: number | null;
  weeks: number;
}

export interface ValidationReport {
  ok: boolean;
  static: {
    canonical: string;
    expression_set: string;
    expression_sha256: string;
    fields: string[];
    families: string[];
    family: string;
    lookback_days: number;
    nodes: number;
    window_start: string | null;
  } | null;
  coverage: {
    weeks_total: number;
    weeks_scored: number;
    median_symbols: number | null;
    first_ts: string | null;
    last_ts: string | null;
    min_symbols: number;
    min_weeks: number;
    insufficient: boolean;
  } | null;
  degenerate: { weeks: number; of: number; share: number | null; limit: number; rejected: boolean } | null;
  similarity: {
    rows: SimilarityRow[];
    compared: number;
    max_abs: number | null;
    reject_above: number;
    warn_above: number;
    min_symbols: number;
  } | null;
  truncation: { cuts: { day: string; identical: boolean }[]; identical: boolean | null } | null;
  problems: ReportItem[];
  warnings: ReportItem[];
  note: string;
}

export interface ProposalEntry {
  id: string;
  factor: string;
  family: string;
  panel: string;
  direction: 'long' | 'short';
  expression: string;
  expression_set: string;
  expression_sha256: string;
  families: string[];
  lookback_days: number;
  rationale: string;
  reference: { literature?: string; record?: string };
}

export interface ProposalHistoryItem {
  at: string;
  by: string;
  action: string;
  note: string | null;
}

export interface Proposal {
  proposal_id: string;
  status: ProposalStatus | string;
  submitted_by: string;
  submitted_at: string;
  hypothesis_id?: string | null;
  entry: ProposalEntry;
  validation: ValidationReport | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  history: ProposalHistoryItem[];
}

export interface LanguageField {
  name: string;
  family: FieldFamily | string;
  description: string;
}

export interface LanguageFunction {
  name: string;
  kind: 'elementwise' | 'lag' | 'window' | 'cross_section' | string;
  description: string;
}

export interface ProposalLanguage {
  expression_set: string;
  fields: LanguageField[];
  functions: LanguageFunction[];
  operators: string[];
  limits: { max_chars: number; max_nodes: number; max_depth: number; max_window: number };
  family_start: Record<string, string>;
  window_start: Record<string, string>;
  panel: string;
}

export interface ProposalCost {
  trials_now: number;
  trials_after: number;
  sample_periods: number | null;
  noise_benchmark_now: number | null;
  noise_benchmark_after: number | null;
  library_entries: number | null;
  library_retired: number | null;
  rescreen: string;
  next_full_screen: string | null;
}

export interface FactorProposals {
  proposals: Proposal[];
  pending: number;
  /** Why the store could not be read; null when it could. */
  detail: string | null;
  language: ProposalLanguage;
  /** The language of every operator set a proposal may use, by version; absent from an older backend. */
  languages?: Record<string, ProposalLanguage>;
  thresholds: { reject_above: number; warn_above: number; min_weeks: number; min_symbols: number; degenerate_share: number };
  cost: ProposalCost;
  literature: { paper_id: string; title: string }[];
  validation_note: string;
  stat_kind: string;
  source: string;
}

export interface DecisionResult {
  ok: boolean;
  proposal_id: string;
  status: string;
  entry_id?: string;
  library?: string;
  library_sha256?: string;
  next?: string[];
}

// --- codes and names the page has text for ---------------------------------------------------------------

export const REPORT_CODES = [
  'SYNTAX', 'NOT_ALLOWED', 'UNKNOWN_NAME', 'BAD_ARGUMENT', 'TOO_LONG', 'TOO_COMPLEX', 'NO_FIELD', 'UNKNOWN_SET',
  'ENTRY_ID', 'ENTRY_ID_TAKEN', 'FACTOR_ID', 'FACTOR_ID_TAKEN', 'DIRECTION', 'RATIONALE', 'REFERENCE', 'DUPLICATE_EXPRESSION',
  'NO_VALUES', 'DEGENERATE', 'TOO_SIMILAR', 'TRUNCATION_MISMATCH', 'VALIDATION_UNAVAILABLE',
  'FEW_WEEKS', 'SIMILAR',
] as const;

export const REFUSAL_CODES = [
  'CONFIRM', 'DECIDED_BY', 'NOT_PROPOSED', 'UNKNOWN_PROPOSAL', 'LIBRARY_CONFLICT', 'LIBRARY_BUSY', 'LIBRARY_UNREADABLE',
  'LIBRARY_CHANGED', 'ENTRY_INVALID', 'ALREADY_RETIRED', 'UNKNOWN_FACTOR_ENTRY', 'UNAUTHORIZED', 'BAD_REQUEST',
] as const;

export const KNOWN_CODES: readonly string[] = [...REPORT_CODES, ...REFUSAL_CODES];
export const isKnownCode = (code: string | null | undefined): boolean => !!code && KNOWN_CODES.includes(code);

export const FIELD_NAMES = [
  'close', 'quote_volume', 'funding', 'oi_value', 'oi_value_mean', 'taker_ratio', 'long_short', 'toptrader_ls',
  'open', 'high', 'low', 'volume', 'vwap',
] as const;
export const FUNCTION_NAMES = [
  'log', 'abs', 'sign', 'delay', 'delta', 'ts_sum', 'ts_mean', 'ts_std', 'ts_median', 'ts_min', 'ts_max', 'ts_rank', 'cs_rank', 'cs_zscore',
  'lt', 'le', 'gt', 'ge', 'eq', 'where', 'emin', 'emax', 'power', 'signed_power',
  'ts_skew', 'ts_argmax', 'ts_argmin', 'ts_product', 'ts_decay_linear', 'ts_cov', 'ts_corr', 'ts_beta', 'ts_resid_std',
  'ts_slope', 'ts_rsquare', 'ts_resid', 'ts_quantile',
  'cs_mean', 'cs_demean', 'cs_scale',
] as const;
export const FIELD_FAMILIES = ['price', 'funding', 'derivative_metrics'] as const;
export const FUNCTION_KINDS = ['elementwise', 'lag', 'window', 'cross_section'] as const;
export const STATUSES = ['PROPOSED', 'APPROVED', 'DECLINED', 'WITHDRAWN'] as const;

export const isOneOf = (list: readonly string[], v: string | null | undefined): v is string => !!v && list.includes(v);

/** The id of a just-submitted proposal while it still waits for a decision (or is not listed yet); null once
 *  it is approved, declined or withdrawn, so the "submitted" notice does not outlive the decision. */
export function pendingSubmission(proposals: readonly Proposal[] | null | undefined, id: string | null): string | null {
  if (!id) return null;
  const found = proposals?.find(p => p.proposal_id === id);
  return !found || found.status === 'PROPOSED' ? id : null;
}

export function statusTone(status: string): TagTone {
  switch (status) {
    case 'PROPOSED':
      return 'tide';
    case 'APPROVED':
      return 'up';
    case 'DECLINED':
      return 'down';
    default:
      return 'neutral';
  }
}

// --- the draft form --------------------------------------------------------------------------------------

export type SourceKind = 'literature' | 'record';

export interface Draft {
  entryId: string;
  factorId: string;
  expression: string;
  direction: 'long' | 'short';
  rationale: string;
  sourceKind: SourceKind;
  literature: string;
  record: string;
  submittedBy: string;
  /** The hypothesis record this entry quantifies; empty when none is named. */
  hypothesisId: string;
}

export const emptyDraft: Draft = {
  entryId: '',
  factorId: '',
  expression: '',
  direction: 'long',
  rationale: '',
  sourceKind: 'literature',
  literature: '',
  record: '',
  submittedBy: '',
  hypothesisId: '',
};

const filled = (v: string) => v.trim().length > 0;

/** The one source the draft names: the chosen kind's value, trimmed (empty when not given). */
export const draftSource = (d: Draft): string => (d.sourceKind === 'literature' ? d.literature : d.record).trim();

/** Everything the check and submit need: entry id, factor id, expression, rationale. Source & submitter are optional. */
export function canCheck(d: Draft): boolean {
  return filled(d.entryId) && filled(d.factorId) && filled(d.expression) && filled(d.rationale);
}

export const canSubmit = (d: Draft): boolean => canCheck(d);

export interface ProposalBody {
  entry_id: string;
  factor_id: string;
  expression: string;
  expression_set: string;
  direction: 'long' | 'short';
  rationale: string;
  reference: { literature?: string | null; record?: string | null };
  submitted_by: string;
  hypothesis_id: string | null;
  dry_run: boolean;
}

/** The POST body: trimmed; reference is empty when no literature is chosen; submitter falls back to defaultAuthor. */
export function buildBody(
  d: Draft,
  expressionSet: string,
  dryRun: boolean,
  defaultSubmitter = 'owner',
): ProposalBody {
  const lit = d.literature.trim();
  const rec = d.sourceKind === 'record' ? d.record.trim() : '';
  const reference: ProposalBody['reference'] = lit
    ? { literature: lit, record: null }
    : rec
    ? { literature: null, record: rec }
    : {};
  return {
    entry_id: d.entryId.trim(),
    factor_id: d.factorId.trim(),
    expression: d.expression.trim(),
    expression_set: expressionSet,
    direction: d.direction,
    rationale: d.rationale.trim(),
    reference,
    submitted_by: d.submittedBy.trim() || defaultSubmitter,
    hypothesis_id: d.hypothesisId.trim() || null,
    dry_run: dryRun,
  };
}

function fnv1aHex4(input: string): string {
  let h = 0x811c9dc5;
  for (let i = 0; i < input.length; i += 1) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return (h & 0xffff).toString(16).padStart(4, '0');
}

function semanticToken(expr: string): string {
  const lower = expr.toLowerCase();
  if (lower.includes('funding')) return 'FUND';
  if (lower.includes('oi_value') || /\boi\b/.test(lower)) return 'OI';
  if (lower.includes('taker_ratio')) return 'TAKER';
  if (lower.includes('long_short') || lower.includes('toptrader_ls')) return 'POS';
  if (lower.includes('ts_corr') || lower.includes('ts_cov') || lower.includes('ts_beta')) return 'CORR';
  if (lower.includes('ts_skew')) return 'SKEW';
  if (lower.includes('ts_std') || lower.includes('ts_resid_std')) return 'VOL';
  if (lower.includes('quote_volume') || lower.includes('volume') || lower.includes('vwap')) return 'LIQ';
  if (lower.includes('high') || lower.includes('low') || lower.includes('open')) return 'BAR';
  if (lower.includes('close')) return 'PRICE';
  return 'EXPR';
}

function maxWindowFromExpr(expr: string): number {
  const matches = [...expr.matchAll(/,\s*(\d{1,3})\b/g)];
  let best = 0;
  for (const m of matches) {
    const n = Number(m[1]);
    if (n >= 1 && n <= 365 && n > best) best = n;
  }
  return best > 0 ? best : 7;
}

/**
 * Deterministic ID generator for factor proposals:
 * - `factorId`: `x_<token>_<window>d_<hash4>` (unique against `existingFactorIds`, appending `_2`, `_3` if needed)
 * - `entryId`: `<TOKEN>-<WINDOW>D-1W-<SEQ2>` (first unused two-digit suffix against `existingEntryIds`)
 */
export function generateProposalIds(
  expression: string,
  existingEntryIds?: ReadonlySet<string>,
  existingFactorIds?: ReadonlySet<string>,
): { entryId: string; factorId: string } {
  const norm = expression.trim().replace(/\s+/g, ' ');
  if (!norm) return { entryId: '', factorId: '' };
  const token = semanticToken(norm);
  const win = maxWindowFromExpr(norm);
  const hash4 = fnv1aHex4(norm);

  const baseFactor = `x_${token.toLowerCase()}_${win}d_${hash4}`;
  let factorId = baseFactor;
  let fIdx = 2;
  while (existingFactorIds?.has(factorId)) {
    factorId = `${baseFactor}_${fIdx}`;
    fIdx += 1;
  }

  const prefix = `${token}-${win}D-1W`;
  let seq = 1;
  let entryId = `${prefix}-01`;
  while (existingEntryIds?.has(entryId) && seq < 999) {
    seq += 1;
    entryId = `${prefix}-${String(seq).padStart(2, '0')}`;
  }
  return { entryId, factorId };
}

// --- decisions -------------------------------------------------------------------------------------------

/** The owner's confirmation: the entry id retyped exactly, and a person's name. */
export function decisionReady(entryId: string, typed: string, name: string): boolean {
  return typed.trim() === entryId && name.trim().length > 0;
}

/** Retiring also needs a reason. */
export const retireReady = (entryId: string, typed: string, name: string, reason: string): boolean =>
  decisionReady(entryId, typed, name) && reason.trim().length > 0;

export const decisionBody = (typed: string, name: string, note: string) => ({ confirm: typed.trim(), approved_by: name.trim(), note: note.trim() });
export const withdrawBody = (name: string, note: string) => ({ by: name.trim(), note: note.trim() });
export const retireBody = (typed: string, name: string, reason: string) => ({ confirm: typed.trim(), decided_by: name.trim(), reason: reason.trim() });

// --- refusals --------------------------------------------------------------------------------------------

export interface Refusal {
  status: number;
  code: string | null;
  /** The backend's own wording (English), secondary detail. */
  message: string | null;
  report: ValidationReport | null;
}

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);

/** What a refused request said: an object detail (code, message, report), FastAPI's array detail, or a string. */
export function readRefusal(status: number, body: unknown): Refusal {
  const detail = isRecord(body) ? body.detail : undefined;
  if (isRecord(detail)) {
    return {
      status,
      code: typeof detail.code === 'string' ? detail.code : null,
      message: typeof detail.message === 'string' ? detail.message : null,
      report: isRecord(detail.report) ? (detail.report as unknown as ValidationReport) : null,
    };
  }
  if (Array.isArray(detail)) {
    const parts = detail.map(item => {
      if (!isRecord(item)) return String(item);
      const where = Array.isArray(item.loc) ? item.loc.filter(p => p !== 'body').join('.') : '';
      const msg = typeof item.msg === 'string' ? item.msg : '';
      return where ? `${where}: ${msg}` : msg;
    });
    return { status, code: 'BAD_REQUEST', message: parts.filter(Boolean).join('; ') || null, report: null };
  }
  if (typeof detail === 'string') return { status, code: status === 401 ? 'UNAUTHORIZED' : null, message: detail, report: null };
  return { status, code: status === 401 ? 'UNAUTHORIZED' : null, message: null, report: null };
}

// --- report reading --------------------------------------------------------------------------------------

/** The library factor the expression resembles most (largest absolute correlation); null when none was compared. */
export function topSimilarity(report: ValidationReport | null | undefined): { factor: string; entries: string[]; correlation: number } | null {
  let best: { factor: string; entries: string[]; correlation: number } | null = null;
  for (const row of report?.similarity?.rows ?? []) {
    if (!isNum(row.correlation)) continue;
    if (!best || Math.abs(row.correlation) > Math.abs(best.correlation)) best = { factor: row.factor, entries: row.entries, correlation: row.correlation };
  }
  return best;
}

/** The most similar rows first (by absolute correlation), at most `limit`; rows without a correlation go last. */
export function similarRows(report: ValidationReport | null | undefined, limit = 3): SimilarityRow[] {
  const rows = [...(report?.similarity?.rows ?? [])];
  rows.sort((a, b) => (isNum(b.correlation) ? Math.abs(b.correlation) : -1) - (isNum(a.correlation) ? Math.abs(a.correlation) : -1));
  return rows.slice(0, limit);
}

/** Fields of the family -> the names of a language list, grouped in the given family / kind order. */
export function groupBy<T>(items: readonly T[], key: (item: T) => string, order: readonly string[]): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const item of items) {
    const k = key(item);
    groups.set(k, [...(groups.get(k) ?? []), item]);
  }
  const known = order.filter(k => groups.has(k)).map(k => [k, groups.get(k) as T[]] as [string, T[]]);
  const rest = [...groups.entries()].filter(([k]) => !order.includes(k));
  return [...known, ...rest];
}

export interface CostFigures {
  from: number;
  to: number;
  noiseNow: number | null;
  noiseAfter: number | null;
}

/** The approval's price: cumulative trials N -> N+1 and the noise benchmark before and after (null stays null). */
export function costFigures(cost: ProposalCost | null | undefined): CostFigures | null {
  if (!cost || !isNum(cost.trials_now) || !isNum(cost.trials_after)) return null;
  return {
    from: cost.trials_now,
    to: cost.trials_after,
    noiseNow: isNum(cost.noise_benchmark_now) ? cost.noise_benchmark_now : null,
    noiseAfter: isNum(cost.noise_benchmark_after) ? cost.noise_benchmark_after : null,
  };
}

/** The proposals waiting for the owner, newest first as the backend sent them. */
export const pendingProposals = (proposals: readonly Proposal[]): Proposal[] => proposals.filter(p => p.status === 'PROPOSED');

/** The operator sets the form can choose from: every version the backend lists, or only the default one. */
export function expressionSets(data: FactorProposals | null): string[] {
  const listed = Object.keys(data?.languages ?? {});
  return listed.length > 0 ? listed : [data?.language.expression_set ?? 'v1'];
}

/** The language of one set: the listed one, or the default language when the backend lists none. */
export function languageOf(data: FactorProposals | null, version: string): ProposalLanguage | null {
  return data?.languages?.[version] ?? data?.language ?? null;
}
