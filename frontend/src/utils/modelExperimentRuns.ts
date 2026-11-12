// Model experiments started in the interface (GET/POST /api/research/model-experiments): the spec, the form's
// choices and the pure parts of the form. The training protocol and the book's cost are fixed and never sent.
import type { RunView } from './runRecords';

export type ModelFamily = 'ridge' | 'gbm';

export interface ModelExperimentSpec {
  protocol: string;
  universe: string;
  features: { panel: string[]; funding: string[]; from_closes: string[] };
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

export interface ModelExperimentForm {
  features: { panel: string[]; funding: string[]; from_closes: string[]; min: number; max: number };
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

export const featureCount = (d: ModelDraft): number => d.panel.length + d.funding.length + d.fromCloses.length;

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
  const n = featureCount(d);
  return d.name.trim().length > 0 && n >= min && n <= max && parseSeed(d.seed, form?.models.max_seed ?? 999) !== null;
}

export const canProposeModel = (d: ModelDraft, form: ModelExperimentForm | null): boolean =>
  canCheckModel(d, form) && d.submittedBy.trim().length > 0;

/** The POST body. Only what a spec may choose is sent: the walk-forward protocol and the cost are fixed. */
export function buildModelBody(d: ModelDraft, form: ModelExperimentForm | null, dryRun: boolean): Record<string, unknown> {
  const model =
    d.family === 'ridge'
      ? { family: 'ridge', alpha: d.alpha }
      : { family: 'gbm', n_estimators: d.nEstimators, learning_rate: d.learningRate, max_depth: d.maxDepth, min_child_samples: d.minChildSamples };
  return {
    name: d.name.trim(),
    features: { panel: d.panel, funding: d.funding, from_closes: d.fromCloses },
    model,
    seed: parseSeed(d.seed, form?.models.max_seed ?? 999) ?? 0,
    per_leg: d.perLeg,
    hypothesis_id: d.hypothesisId.trim() || null,
    submitted_by: d.submittedBy.trim(),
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

export const specFeatures = (spec: ModelExperimentSpec): string[] => [...spec.features.panel, ...spec.features.funding, ...spec.features.from_closes];
