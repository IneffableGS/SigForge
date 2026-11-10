import { describe, expect, it } from 'vitest';
import { hypothesisFromLedger, nextCliStep, validationFromLedger } from '../hypotheses';

// Shape of a real GET /api/research/pre-registered item (workspace ledger + evaluation ledger, H06).
const H06 = {
  hypothesis_id: 'H06',
  name: 'Phase13 Real Momentum H1',
  source: 'ret_4h',
  expected_direction: 'long',
  effective_regime: 'all',
  falsifiable_ic_range: [-0.02, 0.02],
  invalidation_condition: 'IC inside the falsifiable range over the OOS window',
  symbol: 'BTC/USDT',
  status: 'killed',
  description: '4h momentum factor, Global Baseline claim candidate',
  pre_registered_at_utc: '2026-08-05T08:06:00.328129+00:00',
  hypothesis_text: '4h momentum factor, Global Baseline claim candidate',
  formula_expression: null,
  target_symbol: 'BTC/USDT',
  target_timeframe: null,
  target_regimes: ['all'],
  max_allowable_tuning_trials: null,
  consumed_tuning_trials: null,
  author: null,
  event_count: 3,
  lifecycle_events: [
    { hypothesis_id: 'H06', from_status: null, to_status: 'backlog', reason_primary: 'REGISTERED', evidence: 'phase13-runner', timestamp: '2026-08-05T08:06:00+00:00' },
    { hypothesis_id: 'H06', from_status: 'backlog', to_status: 'validating', reason_primary: 'SAMPLE_INSUFFICIENT', evidence: '', timestamp: '2026-09-20T02:54:33+00:00' },
    { hypothesis_id: 'H06', from_status: 'validating', to_status: 'killed', reason_primary: 'IC_BELOW_RANGE', evidence: 'gate verdict=killed', timestamp: '2026-09-20T02:54:33+00:00' },
  ],
  validation: {
    timestamp: '2026-09-20T02:54:33.011689+00:00',
    verdict_status: 'killed',
    judgment: 'falsified',
    failed_checks: ['falsifiable_ic_range', 'ic_mean', 'ic_ir', 'sharpe', 'calmar'],
    ic_mean: -0.006917771579175004,
    ic_ir: -0.019428010873755168,
    normalized_ic_mean: -0.006917771579175004,
    normalized_ic_ir: -0.019428010873755168,
    sample_n: 210,
    falsifiable_ic_range: [-0.02, 0.02],
    ic_method: 'cross_sectional_pearson',
    factor_id: 'ret_4h',
    signal_spec: null,
    horizon: '4h',
    declared_regime: 'all',
    measured_regime: 'all',
    measurement_source: 'measured',
    window_returns_source: 'equal_weight_cross_sectional_v0.1',
    ic_series_n: 210,
    window_returns_n: 210,
    evidence_type: null,
    annualization: null,
  },
  validation_count: 1,
};

describe('hypothesisFromLedger', () => {
  it('maps the pre-registration elements, the transitions and the latest validation', () => {
    const h = hypothesisFromLedger(H06)!;
    expect(h).toMatchObject({
      id: 'H06',
      status: 'killed',
      targetSymbol: 'BTC/USDT',
      timeframe: null,
      author: null,
      regimeTarget: ['all'],
      source: 'ret_4h',
      direction: 'long',
      falsifiableIcRange: [-0.02, 0.02],
      registeredAt: '2026-08-05T08:06:00.328129+00:00',
      validationCount: 1,
    });
    expect(h.events.map(e => e.to)).toEqual(['backlog', 'validating', 'killed']);
    expect(h.events[0]).toMatchObject({ from: null, reason: 'REGISTERED' });
    expect(h.events[1].evidence).toBeNull();
    expect(h.validation).toMatchObject({ icMean: -0.006917771579175004, sampleN: 210, verdictStatus: 'killed', horizon: '4h', icSeriesN: 210 });
    expect(h.validation!.failedChecks).toHaveLength(5);
  });

  it('keeps an unvalidated hypothesis unmeasured, never zero', () => {
    const h = hypothesisFromLedger({ ...H06, validation: null, validation_count: 0, lifecycle_events: undefined })!;
    expect(h.validation).toBeNull();
    expect(h.validationCount).toBe(0);
    expect(h.events).toEqual([]);
  });

  it('drops items without an id or with a status outside the lifecycle vocabulary', () => {
    expect(hypothesisFromLedger({ ...H06, hypothesis_id: undefined })).toBeNull();
    expect(hypothesisFromLedger({ ...H06, status: 'certified' })).toBeNull();
    expect(hypothesisFromLedger(null)).toBeNull();
  });

  it('falls back to the id and the hypothesis text when name and description are empty', () => {
    const h = hypothesisFromLedger({ ...H06, name: '', description: '' })!;
    expect(h.name).toBe('H06');
    expect(h.description).toBe(H06.hypothesis_text);
  });
});

describe('validationFromLedger', () => {
  it('reads non-numbers as null and a bad range as null', () => {
    const v = validationFromLedger({ ic_mean: 'x', sample_n: null, falsifiable_ic_range: [0.1], failed_checks: 'ic' })!;
    expect(v).toMatchObject({ icMean: null, sampleN: null, falsifiableIcRange: null, failedChecks: [], icSeriesN: 0 });
    expect(validationFromLedger(null)).toBeNull();
  });
});

describe('nextCliStep', () => {
  it('names the validate command for open hypotheses and nothing for killed ones', () => {
    expect(nextCliStep({ id: 'H02', status: 'backlog' })).toBe('sf alpha validate --hypothesis H02 --dry-run');
    expect(nextCliStep({ id: 'H02', status: 'validating' })).toContain('sf alpha validate');
    expect(nextCliStep({ id: 'H06', status: 'killed' })).toBeNull();
  });
});
