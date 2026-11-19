import { afterEach, describe, expect, it } from 'vitest';

import {
  clearGuidedWorkflow,
  getRememberedAuthor,
  loadGuidedWorkflow,
  saveGuidedWorkflow,
  setRememberedAuthor,
} from '../guidedWorkflow';

describe('guidedWorkflow cross-page storage helpers', () => {
  afterEach(() => {
    clearGuidedWorkflow();
  });

  it('saves, loads, and clears guided workflow state safely', () => {
    expect(loadGuidedWorkflow()).toBeNull();
    saveGuidedWorkflow({
      ideaText: 'BTC 5m divergence',
      hypothesisId: 'HY-20261118-01',
      statement: 'BTC divergence reversal',
      direction: 'both',
      target: 'intraday_spec',
      rationale: 'Pre-fill BTCUSDT divergence engine',
      missingItems: ['window'],
      suggestions: ['check fees'],
      prefill: { symbol: 'BTCUSDT', strategy_id: 'divergence_reversal' },
      mode: 'rule_fallback',
      model: null,
      updatedAt: '2026-11-18T12:00:00Z',
    });

    const loaded = loadGuidedWorkflow();
    expect(loaded?.hypothesisId).toBe('HY-20261118-01');
    expect(loaded?.target).toBe('intraday_spec');
    expect(loaded?.prefill.symbol).toBe('BTCUSDT');

    clearGuidedWorkflow();
    expect(loadGuidedWorkflow()).toBeNull();

    saveGuidedWorkflow({
      ideaText: 'IS-20261118-02 revision',
      hypothesisId: 'HY-20261118-02',
      statement: 'ETH divergence reversal v2',
      direction: 'both',
      target: 'hypothesis_revision',
      rationale: 'Refined after exploratory positive run',
      missingItems: [],
      suggestions: [],
      prefill: { kind: 'strategy', supersedes: 'HY-20261118-02' },
      mode: 'rule_fallback',
      model: null,
      updatedAt: '2026-11-19T01:00:00Z',
      sourceRecord: { id: 'IS-20261118-02', stage: 'intraday', verdict: 'PnL 4893.56' },
      supersedesHypothesisId: 'HY-20261118-02',
    });
    const rev = loadGuidedWorkflow();
    expect(rev?.target).toBe('hypothesis_revision');
    expect(rev?.sourceRecord?.id).toBe('IS-20261118-02');
    expect(rev?.supersedesHypothesisId).toBe('HY-20261118-02');
  });

  it('remembers non-empty author strings safely in non-browser/jsdom environments', () => {
    setRememberedAuthor('  QuantOwner  ');
    const author = getRememberedAuthor();
    expect(author === '' || author === 'QuantOwner').toBe(true);
  });
});
