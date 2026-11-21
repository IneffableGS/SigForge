// Model experiments started in the interface (GET/POST /api/research/model-experiments): the spec, the form's
// choices and the pure parts of the form. The training protocol and the book's cost are fixed and never sent.
import type { RunView } from './runRecords';

export type ModelFamily = 'ridge' | 'gbm';

export interface ModelExperimentSpec {
  protocol: string;
  universe: string;
  features: { panel: string[]; funding: string[]; from_closes: string[]; feature_sets?: { name: string; sha256: string; features: number }[] };
  model: { family: ModelFamily | string; alpha?: number; n_estimators?: number; learning_rate?: number; max_depth?: number; min_child_samples?: number };
  seed: number;
  walk_forward: { first_training_week: string; oos_start: string; oos_end: string; retrain_every_weeks: number };
  book: { rule: { kind: string; direction: string; per_leg: number }; cost_bps_per_side: number };
}

export interface PriorLooks {
  /** null: the earlier evidence is not on this machine, so the count is unknown (never zero). */
  s5_configurations: number | null;
  approved_here: number;
  total: number | null;
  oos_start: string;
}

export interface FeatureSetInfo {
  name: string;
  expression_set: string;
  features: number;
  sha256: string;
  fields: string[];
  lookback_days: number;
  description: string;
  left_out: string;
  examples: { id: string; expression: string }[];
}

export interface BarStoreStatus {
  available: boolean;
  coverage: number | null;
  finished_utc: string | null;
  rows_left_out_as_differing: number | null;
}

export interface ModelExperimentForm {
  features: {
    panel: string[];
    funding: string[];
    from_closes: string[];
    min: number;
    max: number;
    feature_sets?: FeatureSetInfo[];
    bar_store?: BarStoreStatus;
  };
  models: {
    families: string[];
    ridge_alphas: number[];
    gbm: { n_estimators: number[]; learning_rate: number[]; max_depth: number[]; min_child_samples: number[] };
    gbm_fixed: Record<string, number>;
    max_seed: number;
  };
  walk_forward: { first_training_week: string; oos_start: string; oos_end: string; retrain_every_weeks: number };
  per_leg: number[];
  cost_bps_per_side: number;
  protocol: string;
  universe: string;
  prior_looks: PriorLooks;
  anchors: string[];
}

export type ModelExperimentView = RunView<ModelExperimentSpec, ModelExperimentForm>;

export interface ModelDraft {
  name: string;
  panel: string[];
  funding: string[];
  fromCloses: string[];
  featureSets: string[];
  family: ModelFamily;
  alpha: number;
  nEstimators: number;
  learningRate: number;
  maxDepth: number;
  minChildSamples: number;
  seed: string;
  perLeg: number;
  hypothesisId: string;
  submittedBy: string;
}

export const emptyModelDraft: ModelDraft = {
  name: '',
  panel: [],
  funding: [],
  fromCloses: [],
  featureSets: [],
  family: 'ridge',
  alpha: 1,
  nEstimators: 300,
  learningRate: 0.03,
  maxDepth: 3,
  minChildSamples: 200,
  seed: '0',
  perLeg: 10,
  hypothesisId: '',
  submittedBy: '',
};

/** The features picked one by one (a feature set is counted apart). */
export const featureCount = (d: ModelDraft): number => d.panel.length + d.funding.length + d.fromCloses.length;

/** Every feature the model would get: the ones picked one by one plus all the features of the chosen sets. */
export function totalFeatures(d: ModelDraft, form: ModelExperimentForm | null): number {
  const sets = form?.features.feature_sets ?? [];
  return featureCount(d) + d.featureSets.reduce((n, name) => n + (sets.find(s => s.name === name)?.features ?? 0), 0);
}

/** The feature sets whose description the interface has in both languages; any other shows the backend's text. */
export const DESCRIBED_FEATURE_SETS = ['alpha158_v1', 'alpha101_v1'] as const;
export const isDescribedFeatureSet = (name: string): name is (typeof DESCRIBED_FEATURE_SETS)[number] =>
  (DESCRIBED_FEATURE_SETS as readonly string[]).includes(name);

/** The share of the close store's bars the bar store holds, never rounded up: 0.99999 reads 99.999%, not 100%. */
export function coverageText(coverage: number | null | undefined): string | null {
  if (coverage === null || coverage === undefined || !Number.isFinite(coverage)) return null;
  if (coverage >= 1) return '100%';
  return `${(Math.floor(Math.max(coverage, 0) * 100000) / 1000).toFixed(3)}%`;
}

/** The feature names a check returned (it lists the first thirty) and how many features the model gets in all. */
export function checkedFeatures(report: Record<string, unknown>): { names: string[]; count: number } {
  const names = Array.isArray(report.features) ? report.features.filter((v): v is string => typeof v === 'string') : [];
  const count = typeof report.feature_count === 'number' && report.feature_count > names.length ? report.feature_count : names.length;
  return { names, count };
}

/** A whole number from 0 to `max`, or null when the text is anything else. */
export function parseSeed(text: string, max: number): number | null {
  if (!/^\d{1,4}$/.test(text.trim())) return null;
  const n = Number(text.trim());
  return n <= max ? n : null;
}

/** The parts the backend needs to check an experiment: a name, enough features, a valid seed. */
export function canCheckModel(d: ModelDraft, form: ModelExperimentForm | null): boolean {
  const min = form?.features.min ?? 2;
  const max = form?.features.max ?? 20;
  const picked = featureCount(d);
  return d.name.trim().length > 0 && picked <= max && totalFeatures(d, form) >= min && parseSeed(d.seed, form?.models.max_seed ?? 999) !== null;
}

export const canProposeModel = (d: ModelDraft, form: ModelExperimentForm | null): boolean =>
  canCheckModel(d, form);

/** The POST body. Only what a spec may choose is sent: the walk-forward protocol and the cost are fixed. */
export function buildModelBody(
  d: ModelDraft,
  form: ModelExperimentForm | null,
  dryRun: boolean,
  defaultSubmitter = 'owner',
): Record<string, unknown> {
  const model =
    d.family === 'ridge'
      ? { family: 'ridge', alpha: d.alpha }
      : { family: 'gbm', n_estimators: d.nEstimators, learning_rate: d.learningRate, max_depth: d.maxDepth, min_child_samples: d.minChildSamples };
  return {
    name: d.name.trim(),
    features: { panel: d.panel, funding: d.funding, from_closes: d.fromCloses, feature_sets: d.featureSets },
    model,
    seed: parseSeed(d.seed, form?.models.max_seed ?? 999) ?? 0,
    per_leg: d.perLeg,
    hypothesis_id: d.hypothesisId.trim() || null,
    submitted_by: d.submittedBy.trim() || defaultSubmitter,
    dry_run: dryRun,
  };
}

/** The model of a spec in a few words: "ridge alpha 1" / "gbm depth 3, 300 trees, rate 0.03, leaf 200". */
export function modelFacts(spec: ModelExperimentSpec): { family: string; parts: (string | number)[] } {
  const m = spec.model;
  return m.family === 'ridge'
    ? { family: 'ridge', parts: [m.alpha ?? '--'] }
    : { family: String(m.family), parts: [m.max_depth ?? '--', m.n_estimators ?? '--', m.learning_rate ?? '--', m.min_child_samples ?? '--'] };
}

/** The features of a stored spec; a feature set is one item, "<name> (<count>)". */
export const specFeatures = (spec: ModelExperimentSpec): string[] => [
  ...spec.features.panel,
  ...spec.features.funding,
  ...spec.features.from_closes,
  ...(spec.features.feature_sets ?? []).map(s => `${s.name} (${s.features})`),
];
