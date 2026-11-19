import { describe, expect, it } from 'vitest';

import {
  buildHoldoutBody,
  canCheckHoldout,
  canProposeHoldout,
  emptyHoldoutDraft,
  type HoldoutTargetItem,
} from '../holdoutTests';
import { parseModelConfig } from '../../components/runs/ModelShowcasePanel';

describe('holdoutTests helpers', () => {
  const sampleTarget: HoldoutTargetItem = {
    target_kind: 'intraday_spec',
    record_id: 'IS-20261118-01',
    name: 'BTC DivRev 5m',
    strategy_id: 'divergence_reversal',
    symbol: 'BTCUSDT',
    start: '2026-01-01',
    end: '2026-10-31',
    spec_sha256: 'abc123def456',
    hypothesis_id: null,
    suggested_clean_start: '2026-11-01',
    suggested_clean_end: '2026-11-18',
  };

  it('prefills clean dates from selected exploratory target', () => {
    const d = emptyHoldoutDraft(sampleTarget, 'owner');
    expect(d.target_record_id).toBe('IS-20261118-01');
    expect(d.start).toBe('2026-11-01');
    expect(d.end).toBe('2026-11-18');
    expect(canCheckHoldout(d)).toBe(true);
    expect(canProposeHoldout(d)).toBe(true);
  });

  it('validates window ordering and constructs clean request payload', () => {
    const d = emptyHoldoutDraft(sampleTarget, 'owner');
    expect(canCheckHoldout({ ...d, end: '2026-10-31' })).toBe(false);
    expect(canProposeHoldout({ ...d, submitted_by: '' })).toBe(false);

    const body = buildHoldoutBody({ ...d, symbol: 'SOLUSDT' }, true);
    expect(body).toMatchObject({
      name: 'IS-20261118-01 Holdout',
      target_kind: 'intraday_spec',
      target_record_id: 'IS-20261118-01',
      symbol: 'SOLUSDT',
      start: '2026-11-01',
      end: '2026-11-18',
      isolation_mode: 'forward_clean',
      dry_run: true,
    });
  });
});

describe('parseModelConfig', () => {
  it('extracts readable LightGBM and Ridge parameter pills', () => {
    const gbm = parseModelConfig(
      'lightgbm.LGBMRegressor(n_estimators=300, learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=200, random_state=0)',
    );
    expect(gbm.family).toBe('LightGBM');
    expect(gbm.params).toEqual([
      { key: 'trees', val: '300' },
      { key: 'lr', val: '0.03' },
      { key: 'depth', val: '3' },
      { key: 'leaves', val: '7' },
      { key: 'min_child', val: '200' },
    ]);

    const ridge = parseModelConfig('sklearn.linear_model.Ridge(alpha=1.0)');
    expect(ridge.family).toBe('Ridge');
    expect(ridge.params).toEqual([{ key: 'alpha', val: '1.0' }]);
  });
});
