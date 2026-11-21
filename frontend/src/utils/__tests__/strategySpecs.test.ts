import { describe, expect, it } from 'vitest';

import { actionsFor, anyBusy, isBusy, isRunCode, ownerReady, stateTone } from '../runRecords';
import {
  buildSpecBody,
  canCheckSpec,
  canProposeSpec,
  emptySpecDraft,
  universeFor,
  windowFloor,
  type SpecDraft,
  type StrategySpecForm,
} from '../strategySpecs';

const form: StrategySpecForm = {
  universes: ['u100', 'index20'],
  panel_universe: 'u100',
  rules: { kinds: ['quantile_long_short', 'count_long_short', 'trend_sign'], directions: ['long', 'short'], quantiles: [0.1, 0.2, 0.3, 0.5], per_leg: [5, 10, 20], lookbacks_days: [7, 14, 28, 56, 84, 182], max_lookbacks: 3 },
  panel_factors: [
    { factor: 'ret_28d', family: 'price' },
    { factor: 'funding_7d', family: 'funding' },
  ],
  model_experiments: [{ record_id: 'MX-20261111-01', oos_start: '2023-01-02' }],
  window: { family_start: { price: '2021-01-04', funding: '2025-10-27', derivative_metrics: '2025-10-27' }, last_complete_monday: '2026-11-02', min_weeks: 26 },
  cost_bps_per_side: 8.5,
  statistics: { block_weeks: 4, n_boot: 2000, seed: 0 },
  engine: 'weekly_backtest/1',
  anchors: [],
};

const draft = (over: Partial<SpecDraft> = {}): SpecDraft => ({
  ...emptySpecDraft,
  name: ' momentum book ',
  factor: 'ret_28d',
  start: '2021-01-04',
  end: '2026-10-26',
  submittedBy: ' owner ',
  ...over,
});

describe('the strategy spec form', () => {
  it('needs a name, a window and the signal its rule reads', () => {
    expect(canCheckSpec(draft())).toBe(true);
    expect(canCheckSpec(draft({ name: ' ' }))).toBe(false);
    expect(canCheckSpec(draft({ start: '2021-1-4' }))).toBe(false);
    expect(canCheckSpec(draft({ factor: '' }))).toBe(false);
    expect(canCheckSpec(draft({ signalSource: 'model_experiment' }))).toBe(false);
    expect(canCheckSpec(draft({ signalSource: 'model_experiment', experiment: 'MX-20261111-01' }))).toBe(true);
    expect(canCheckSpec(draft({ rule: 'trend_sign', factor: '' }))).toBe(true);
    expect(canCheckSpec(draft({ rule: 'trend_sign', lookbacks: [] }))).toBe(false);
    expect(canProposeSpec(draft({ submittedBy: '' }))).toBe(true);
    expect(canProposeSpec(draft())).toBe(true);
    expect(buildSpecBody(draft({ submittedBy: '' }), form, true).submitted_by).toBe('owner');
  });

  it('builds a quantile book and never sends the cost or the statistics', () => {
    const body = buildSpecBody(draft({ direction: 'short', quantile: 0.2 }), form, true);
    expect(body).toEqual({
      name: 'momentum book',
      universe: 'u100',
      signal: { source: 'panel_factor', factor: 'ret_28d' },
      rule: { kind: 'quantile_long_short', direction: 'short', quantile: 0.2 },
      start: '2021-01-04',
      end: '2026-10-26',
      hypothesis_id: null,
      submitted_by: 'owner',
      dry_run: true,
    });
    expect(Object.keys(body)).not.toContain('cost_bps_per_side');
    expect(Object.keys(body)).not.toContain('statistics');
  });

  it('builds a count book on model scores and a trend book without a signal', () => {
    const count = buildSpecBody(draft({ rule: 'count_long_short', perLeg: 10, signalSource: 'model_experiment', experiment: 'MX-20261111-01', hypothesisId: ' HY-1 ' }), form, false);
    expect(count.rule).toEqual({ kind: 'count_long_short', direction: 'long', per_leg: 10 });
    expect(count.signal).toEqual({ source: 'model_experiment', record_id: 'MX-20261111-01' });
    expect(count.hypothesis_id).toBe('HY-1');
    const trend = buildSpecBody(draft({ rule: 'trend_sign', lookbacks: [84, 28], universe: 'index20' }), form, false);
    expect(trend.rule).toEqual({ kind: 'trend_sign', lookbacks_days: [28, 84] });
    expect(trend.signal).toBeNull();
    expect(trend.universe).toBe('index20');
    expect(trend.symbols).toBeUndefined();

    const customTrend = buildSpecBody(draft({ rule: 'trend_sign', lookbacks: [28], universe: 'u100', symbols: ['BTCUSDT', 'ETHUSDT'] }), form, true);
    expect(customTrend.symbols).toEqual(['BTCUSDT', 'ETHUSDT']);
  });

  it('keeps a cross-sectional rule on the panel universe whatever was picked', () => {
    expect(universeFor(draft({ universe: 'index20' }), form)).toBe('u100');
    expect(universeFor(draft({ rule: 'trend_sign', universe: 'index20' }), form)).toBe('index20');
  });

  it('starts no earlier than the signal family window or the first scored week of a model', () => {
    expect(windowFloor(draft(), form)).toBe('2021-01-04');
    expect(windowFloor(draft({ factor: 'funding_7d' }), form)).toBe('2025-10-27');
    expect(windowFloor(draft({ signalSource: 'model_experiment', experiment: 'MX-20261111-01' }), form)).toBe('2023-01-02');
    expect(windowFloor(draft({ rule: 'trend_sign', factor: 'funding_7d' }), form)).toBe('2021-01-04');
    expect(windowFloor(draft(), null)).toBeNull();
  });
});

describe('the owner controls of a run-once record', () => {
  it('offers approval only while proposed and a restart only after a failure without a result', () => {
    expect(actionsFor('PROPOSED', false)).toEqual(['approve', 'decline', 'withdraw']);
    expect(actionsFor('FAILED', false)).toEqual(['retry']);
    expect(actionsFor('FAILED', true)).toEqual([]);
    for (const state of ['DONE', 'RUNNING', 'QUEUED', 'DECLINED', 'WITHDRAWN']) expect(actionsFor(state, state === 'DONE')).toEqual([]);
  });

  it('needs the record id typed exactly and a name', () => {
    expect(ownerReady('SP-20261111-01', ' SP-20261111-01 ', 'owner')).toBe(true);
    expect(ownerReady('SP-20261111-01', 'sp-20261111-01', 'owner')).toBe(false);
    expect(ownerReady('SP-20261111-01', 'SP-20261111-01', ' ')).toBe(false);
  });

  it('knows when to keep re-reading', () => {
    expect(isBusy('QUEUED') && isBusy('RUNNING')).toBe(true);
    expect(isBusy('DONE')).toBe(false);
    expect(anyBusy({ records: [{ state: 'DONE' }, { state: 'RUNNING' }] })).toBe(true);
    expect(anyBusy({ records: [{ state: 'PROPOSED' }] })).toBe(false);
    expect(anyBusy(null)).toBe(false);
  });

  it('tones states and recognises refusal codes', () => {
    expect([stateTone('DONE'), stateTone('FAILED'), stateTone('PROPOSED'), stateTone('WITHDRAWN')]).toEqual(['up', 'down', 'warn', 'neutral']);
    expect(isRunCode('DUPLICATE_SPEC')).toBe(true);
    expect(isRunCode('SOMETHING_NEW')).toBe(false);
    expect(isRunCode(null)).toBe(false);
  });
});
