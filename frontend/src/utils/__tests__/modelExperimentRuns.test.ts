import { describe, expect, it } from 'vitest';

import {
  buildModelBody,
  canCheckModel,
  canProposeModel,
  emptyModelDraft,
  featureCount,
  modelFacts,
  parseSeed,
  specFeatures,
  type ModelDraft,
  type ModelExperimentForm,
  type ModelExperimentSpec,
} from '../modelExperimentRuns';

const form = {
  features: { panel: ['ret_7d', 'ret_28d', 'vol_28d'], funding: ['funding_7d'], from_closes: ['ret_84d', 'max_ret_28d'], min: 2, max: 20 },
  models: { families: ['ridge', 'gbm'], ridge_alphas: [0.1, 1, 10], gbm: { n_estimators: [100, 300], learning_rate: [0.03, 0.1], max_depth: [2, 3], min_child_samples: [100, 200, 400] }, gbm_fixed: {}, max_seed: 999 },
} as unknown as ModelExperimentForm;

const draft = (over: Partial<ModelDraft> = {}): ModelDraft => ({
  ...emptyModelDraft,
  name: ' ridge on price factors ',
  panel: ['ret_7d', 'ret_28d'],
  submittedBy: ' owner ',
  ...over,
});

describe('the model experiment form', () => {
  it('needs a name, enough features and a whole-number seed', () => {
    expect(canCheckModel(draft(), form)).toBe(true);
    expect(canCheckModel(draft({ name: '' }), form)).toBe(false);
    expect(canCheckModel(draft({ panel: ['ret_7d'] }), form)).toBe(false);
    expect(canCheckModel(draft({ panel: ['ret_7d'], fromCloses: ['ret_84d'] }), form)).toBe(true);
    expect(canCheckModel(draft({ seed: '1.5' }), form)).toBe(false);
    expect(canCheckModel(draft({ seed: '1000' }), form)).toBe(false);
    expect(canProposeModel(draft({ submittedBy: ' ' }), form)).toBe(false);
    expect(canProposeModel(draft(), form)).toBe(true);
    expect(featureCount(draft({ funding: ['funding_7d'] }))).toBe(3);
  });

  it('reads a seed only when it is a whole number in range', () => {
    expect(parseSeed(' 42 ', 999)).toBe(42);
    expect(parseSeed('0', 999)).toBe(0);
    expect(parseSeed('-1', 999)).toBeNull();
    expect(parseSeed('1e2', 999)).toBeNull();
    expect(parseSeed('', 999)).toBeNull();
  });

  it('sends only what a spec may choose', () => {
    const ridge = buildModelBody(draft({ seed: '7', hypothesisId: ' HY-1 ' }), form, true);
    expect(ridge).toEqual({
      name: 'ridge on price factors',
      features: { panel: ['ret_7d', 'ret_28d'], funding: [], from_closes: [] },
      model: { family: 'ridge', alpha: 1 },
      seed: 7,
      per_leg: 10,
      hypothesis_id: 'HY-1',
      submitted_by: 'owner',
      dry_run: true,
    });
    for (const fixed of ['walk_forward', 'oos_start', 'retrain_every_weeks', 'cost_bps_per_side', 'num_leaves']) {
      expect(JSON.stringify(ridge)).not.toContain(fixed);
    }
    const gbm = buildModelBody(draft({ family: 'gbm', maxDepth: 2, nEstimators: 100, learningRate: 0.1, minChildSamples: 400 }), form, false);
    expect(gbm.model).toEqual({ family: 'gbm', n_estimators: 100, learning_rate: 0.1, max_depth: 2, min_child_samples: 400 });
    expect(gbm.dry_run).toBe(false);
  });
});

describe('describing a stored experiment', () => {
  const spec = {
    features: { panel: ['ret_7d'], funding: ['funding_7d'], from_closes: ['ret_84d'] },
    model: { family: 'gbm', max_depth: 3, n_estimators: 300, learning_rate: 0.03, min_child_samples: 200 },
  } as unknown as ModelExperimentSpec;

  it('lists the features in the stored order and the parts of the model', () => {
    expect(specFeatures(spec)).toEqual(['ret_7d', 'funding_7d', 'ret_84d']);
    expect(modelFacts(spec)).toEqual({ family: 'gbm', parts: [3, 300, 0.03, 200] });
    expect(modelFacts({ ...spec, model: { family: 'ridge', alpha: 10 } })).toEqual({ family: 'ridge', parts: [10] });
  });
});
