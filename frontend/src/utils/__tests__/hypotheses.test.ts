import { describe, expect, it } from 'vitest';
import { hypothesisFromLedger } from '../hypotheses';

// Shape of a real GET /api/research/pre-registered item (workspace ledger, H06).
const H06 = {
  hypothesis_id: 'H06',
  name: 'Phase13 Real Momentum H1',
  source: 'ret_4h',
  expected_direction: 'long',
  effective_regime: 'all',
  falsifiable_ic_range: [-0.02, 0.02],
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
};

describe('hypothesisFromLedger', () => {
  it('maps a ledger item and keeps what the ledger does not record as null', () => {
    const h = hypothesisFromLedger(H06)!;
    expect(h.id).toBe('H06');
    expect(h.status).toBe('killed');
    expect(h.targetSymbol).toBe('BTC/USDT');
    expect(h.timeframe).toBeNull();
    expect(h.author).toBeNull();
    expect(h.regimeTarget).toEqual(['all']);
    expect(Object.values(h.scorecard).every(v => v === null)).toBe(true);
    expect(Object.values(h.gates).some(Boolean)).toBe(false);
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
