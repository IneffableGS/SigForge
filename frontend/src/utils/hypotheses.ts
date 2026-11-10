import type { AlphaHypothesis, HypothesisEvent, HypothesisValidation, MarketSymbol } from '../types';

export const HYPOTHESIS_STATUSES: AlphaHypothesis['status'][] = [
  'backlog',
  'validating',
  'passed',
  'shadow',
  'small_capital',
  'production',
  'killed',
];

const text = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const range = (v: unknown): [number, number] | null =>
  Array.isArray(v) && v.length === 2 && num(v[0]) !== null && num(v[1]) !== null ? [v[0], v[1]] : null;

function eventFromLedger(e: any): HypothesisEvent | null {
  if (!e || typeof e.to_status !== 'string') return null;
  return {
    from: text(e.from_status),
    to: e.to_status,
    reason: text(e.reason_primary),
    evidence: text(e.evidence),
    timestamp: text(e.timestamp),
  };
}

/** The bridge's `validation` block (latest alpha_validation record) as-is; null when absent or malformed. */
export function validationFromLedger(v: any): HypothesisValidation | null {
  if (!v || typeof v !== 'object') return null;
  return {
    timestamp: text(v.timestamp),
    verdictStatus: text(v.verdict_status),
    judgment: text(v.judgment),
    failedChecks: Array.isArray(v.failed_checks) ? v.failed_checks.filter((c: unknown) => typeof c === 'string') : [],
    icMean: num(v.ic_mean),
    icIr: num(v.ic_ir),
    normalizedIcMean: num(v.normalized_ic_mean),
    normalizedIcIr: num(v.normalized_ic_ir),
    sampleN: num(v.sample_n),
    falsifiableIcRange: range(v.falsifiable_ic_range),
    icMethod: text(v.ic_method),
    factorId: text(v.factor_id),
    signalSpec: text(v.signal_spec),
    horizon: text(v.horizon),
    declaredRegime: text(v.declared_regime),
    measuredRegime: text(v.measured_regime),
    measurementSource: text(v.measurement_source),
    windowReturnsSource: text(v.window_returns_source),
    icSeriesN: num(v.ic_series_n) ?? 0,
  };
}

/**
 * One GET /api/research/pre-registered item as an AlphaHypothesis: the Alpha Lifecycle Ledger
 * (pre-registration elements, status, transitions) plus the latest `sf alpha validate` record.
 * Fields neither store holds stay null (shown as "--"). Items without an id or with an unknown
 * status are dropped.
 */
export function hypothesisFromLedger(item: any): AlphaHypothesis | null {
  if (!item || typeof item.hypothesis_id !== 'string' || !HYPOTHESIS_STATUSES.includes(item.status)) return null;
  const events = Array.isArray(item.lifecycle_events)
    ? item.lifecycle_events.map(eventFromLedger).filter((e: HypothesisEvent | null): e is HypothesisEvent => e !== null)
    : [];
  return {
    id: item.hypothesis_id,
    name: text(item.name) ?? item.hypothesis_id,
    author: text(item.author),
    targetSymbol: text(item.target_symbol) as MarketSymbol | null,
    timeframe: text(item.target_timeframe),
    description: text(item.description) ?? text(item.hypothesis_text) ?? '',
    status: item.status,
    regimeTarget: Array.isArray(item.target_regimes) ? item.target_regimes.filter((r: unknown) => typeof r === 'string') : [],
    source: text(item.source),
    direction: text(item.expected_direction),
    falsifiableIcRange: range(item.falsifiable_ic_range),
    invalidation: text(item.invalidation_condition),
    registeredAt: text(item.pre_registered_at_utc),
    events,
    validation: validationFromLedger(item.validation),
    validationCount: num(item.validation_count) ?? 0,
  };
}

/** The next human step for a hypothesis in this stage: the CLI command that moves it, or null. */
export function nextCliStep(h: Pick<AlphaHypothesis, 'id' | 'status'>): string | null {
  if (h.status === 'backlog' || h.status === 'validating') return `sf alpha validate --hypothesis ${h.id} --dry-run`;
  if (h.status === 'passed') return `sf alpha claim assess --hypothesis ${h.id} --help`;
  return null;
}
