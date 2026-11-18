// Strategy specs (GET/POST /api/research/strategy-specs): the spec a backtest runs on, the form's choices and
// the pure parts of the form. The cost and the statistics are fixed by the engine and are not part of a draft.
import type { RunView } from './runRecords';

export type RuleKind = 'quantile_long_short' | 'count_long_short' | 'trend_sign';
export const RULE_KINDS: readonly RuleKind[] = ['quantile_long_short', 'count_long_short', 'trend_sign'];
export const isRuleKind = (v: string): v is RuleKind => (RULE_KINDS as readonly string[]).includes(v);

export type SpecSignal = { source: 'panel_factor'; factor: string } | { source: 'model_experiment'; record_id: string } | null;

export interface StrategySpec {
  engine: string;
  universe: string;
  symbols?: string[] | null;
  signal: SpecSignal;
  rule: { kind: RuleKind | string; direction?: string; quantile?: number; per_leg?: number; lookbacks_days?: number[] };
  start: string;
  end: string;
  cost_bps_per_side: number;
  statistics: { block_weeks: number; n_boot: number; seed: number };
  data_family: string;
}

export interface StrategySpecForm {
  universes: string[];
  panel_universe: string;
  symbols_by_universe?: Record<string, string[]>;
  rules: { kinds: string[]; directions: string[]; quantiles: number[]; per_leg: number[]; lookbacks_days: number[]; max_lookbacks: number };
  panel_factors: { factor: string; family: string }[];
  model_experiments: { record_id: string; oos_start: string }[];
  window: { family_start: Record<string, string>; last_complete_monday: string; min_weeks: number };
  cost_bps_per_side: number;
  statistics: { block_weeks: number; n_boot: number; seed: number };
  engine: string;
  anchors: string[];
}

export type StrategySpecView = RunView<StrategySpec, StrategySpecForm>;

export interface SpecDraft {
  name: string;
  universe: string;
  symbols: string[];
  rule: RuleKind;
  direction: 'long' | 'short';
  quantile: number;
  perLeg: number;
  lookbacks: number[];
  signalSource: 'panel_factor' | 'model_experiment';
  factor: string;
  experiment: string;
  start: string;
  end: string;
  hypothesisId: string;
  submittedBy: string;
}

export const emptySpecDraft: SpecDraft = {
  name: '',
  universe: 'u100',
  symbols: [],
  rule: 'quantile_long_short',
  direction: 'long',
  quantile: 0.3,
  perLeg: 10,
  lookbacks: [28, 84],
  signalSource: 'panel_factor',
  factor: '',
  experiment: '',
  start: '',
  end: '',
  hypothesisId: '',
  submittedBy: '',
};

const filled = (v: string) => v.trim().length > 0;
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

/** The parts the backend needs to check a spec: a name, a window, and the signal its rule reads. */
export function canCheckSpec(d: SpecDraft): boolean {
  if (!filled(d.name) || !ISO_DAY.test(d.start) || !ISO_DAY.test(d.end)) return false;
  if (d.rule === 'trend_sign') return d.lookbacks.length > 0;
  return d.signalSource === 'panel_factor' ? filled(d.factor) : filled(d.experiment);
}

export const canProposeSpec = (d: SpecDraft): boolean => canCheckSpec(d) && filled(d.submittedBy);

/** A trend rule reads the closes only; a cross-sectional rule needs the factor panel of the research universe. */
export function universeFor(d: SpecDraft, form: StrategySpecForm | null): string {
  return d.rule === 'trend_sign' ? d.universe : (form?.panel_universe ?? 'u100');
}

/** The POST body. The cost and the statistics are never sent: the engine fixes them. */
export function buildSpecBody(d: SpecDraft, form: StrategySpecForm | null, dryRun: boolean): Record<string, unknown> {
  const rule =
    d.rule === 'trend_sign'
      ? { kind: d.rule, lookbacks_days: [...d.lookbacks].sort((a, b) => a - b) }
      : d.rule === 'quantile_long_short'
      ? { kind: d.rule, direction: d.direction, quantile: d.quantile }
      : { kind: d.rule, direction: d.direction, per_leg: d.perLeg };
  const signal =
    d.rule === 'trend_sign'
      ? null
      : d.signalSource === 'panel_factor'
      ? { source: 'panel_factor', factor: d.factor }
      : { source: 'model_experiment', record_id: d.experiment };
  return {
    name: d.name.trim(),
    universe: universeFor(d, form),
    ...(d.symbols.length > 0 ? { symbols: d.symbols } : {}),
    signal,
    rule,
    start: d.start,
    end: d.end,
    hypothesis_id: d.hypothesisId.trim() || null,
    submitted_by: d.submittedBy.trim(),
    dry_run: dryRun,
  };
}

/** The earliest allowed start of a draft: its signal family's discovery window, or a model's first scored week. */
export function windowFloor(d: SpecDraft, form: StrategySpecForm | null): string | null {
  if (!form) return null;
  if (d.rule !== 'trend_sign' && d.signalSource === 'model_experiment') {
    return form.model_experiments.find(m => m.record_id === d.experiment)?.oos_start ?? null;
  }
  const family = d.rule === 'trend_sign' ? 'price' : (form.panel_factors.find(f => f.factor === d.factor)?.family ?? 'price');
  return form.window.family_start[family] ?? null;
}
