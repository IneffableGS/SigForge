import { describe, expect, it } from 'vitest';

import { baseParams, feedbackParams, isGapId, overviewFigures, stageCount, stageNowParams, waitingSummary } from '../researchOverview';
import type { ResearchWorkflow } from '../researchObjects';

const workflow = (over: Partial<ResearchWorkflow> = {}): ResearchWorkflow => ({
  stages: [
    { id: 'hypothesis', counts: { factor_entries: 10, strategy_specs: 9, recorded: 2 } },
    { id: 'factor', counts: { panel_factors: 11, weekly_timestamps: 305, daily_timestamps: 371, panels_built_at: '2026-11-11T01:12:54+00:00' } },
    { id: 'evaluation', counts: { trials_total: 69, quarter: '2026Q4', screened_this_quarter: 10, library_entries: 10, passed: 0, pending_candidates: 0 } },
    { id: 'strategy', counts: { specs: 9, evidence_files: 7 } },
    { id: 'validation', counts: { entered_tier0: 1, not_entered: null, units_waiting: 4 } },
  ],
  base: { price_start: '2021-01-04', derivative_start: '2025-10-27', usage_rows: 37, panels_built_at: '2026-11-11T01:12:54+00:00' },
  feedback: { factors_not_passed: 10, strategies_not_entered: 3, units_withdrawn: 3, hypotheses_dropped: null },
  exits: {
    incubation: { in_scope: [{ sleeve_id: 'S1', rule: 'R', environments: ['demo'] }], scope_path: 'x' },
    certification: { certified_candidates: 0, decisions: [{ path: 'p', decision: 'NOT_CERTIFIED', hypothesis_id: 'H' }] },
  },
  hypotheses: [],
  queue: { pending_candidates: [], pending_proposals: [], pending_runs: [], units_due: [], due_within_days: 30 },
  units_checked_utc: null,
  not_implemented: [],
  source: 's',
  ...over,
});

describe('stageNowParams', () => {
  it('keeps a missing count null instead of defaulting it', () => {
    const p = stageNowParams('validation', workflow().stages[4].counts);
    expect(p.entered).toBe(1);
    expect(p.notEntered).toBeNull();
    expect(p.withdrawn).toBeNull();
    expect(p.tests).toBeNull();
  });

  it('is all null without counts', () => {
    const p = stageNowParams('evaluation', undefined);
    expect(Object.values(p).every(v => v === null)).toBe(true);
  });

  it('shortens the build time to its day and reads the recorded hypotheses', () => {
    expect(stageNowParams('hypothesis', workflow().stages[0].counts).recorded).toBe(2);
    expect(stageNowParams('hypothesis', {}).recorded).toBeNull();
    expect(stageNowParams('factor', workflow().stages[1].counts).built).toBe('2026-11-11');
  });

  it('counts backtest evidence under the strategy stage, not the last one', () => {
    expect(stageNowParams('strategy', workflow().stages[3].counts)).toEqual({ specs: 9, evidence: 7, authored: null });
    expect(stageNowParams('strategy', { specs: 9, evidence_files: 7, authored: 2 }).authored).toBe(2);
    expect(stageNowParams('model', { experiments: 2, trials: 6, authored: 1 }).authored).toBe(1);
    expect(Object.keys(stageNowParams('validation', {}))).not.toContain('evidence');
  });

  it('returns nothing for an unknown stage', () => {
    expect(stageNowParams('future', { a: 1 })).toEqual({});
  });
});

describe('the data base and the feedback line', () => {
  it('reads the window starts, the usage rows and the build day', () => {
    expect(baseParams(workflow())).toEqual({ price: '2021-01-04', derivative: '2025-10-27', rows: 37, built: '2026-11-11' });
  });

  it('keeps an unread count null and is all null without a payload', () => {
    expect(feedbackParams(workflow())).toEqual({ factors: 10, strategies: 3, units: 3, dropped: null });
    expect(Object.values(baseParams(null)).every(v => v === null)).toBe(true);
    expect(Object.values(feedbackParams(workflow({ feedback: undefined }))).every(v => v === null)).toBe(true);
  });
});

describe('overviewFigures', () => {
  it('reads each figure from the payload', () => {
    const f = overviewFigures(workflow());
    expect(f).toMatchObject({ entries: 10, panelFactors: 11, trials: 69, unitsWaiting: 4, sleeves: 1, certified: 0, decisions: 1 });
  });

  it('is null everywhere when the read failed', () => {
    expect(Object.values(overviewFigures(null)).every(v => v === null)).toBe(true);
    expect(stageCount(null, 'factor', 'panel_factors')).toBeNull();
  });
});

describe('waitingSummary', () => {
  it('is all clear only when every source is read and empty', () => {
    expect(waitingSummary(workflow()).allClear).toBe(true);
  });

  it('is not all clear when the workflow could not be read', () => {
    const s = waitingSummary(null);
    expect(s.allClear).toBe(false);
    expect(s.candidates).toBeNull();
    expect(s.days).toBeNull();
  });

  it('lists candidates and due units', () => {
    const w = workflow({ queue: { ...workflow().queue, pending_candidates: ['A'], units_due: [{ unit_id: 'U', projected_completion: '2026-11-20' }] } });
    const s = waitingSummary(w);
    expect(s.allClear).toBe(false);
    expect(s.candidates).toEqual(['A']);
    expect(s.due?.[0].unit_id).toBe('U');
  });

  it('lists runs waiting for approval; an unread run store is unknown, never clear', () => {
    const run = { kind: 'strategy_spec', record_id: 'SP-20261111-01', name: 'book', submitted_by: 'o' };
    const listed = waitingSummary(workflow({ queue: { ...workflow().queue, pending_runs: [run] } }));
    expect(listed.runs).toEqual([run]);
    expect(listed.allClear).toBe(false);
    const unread = waitingSummary(workflow({ queue: { ...workflow().queue, pending_runs: null } }));
    expect(unread.runs).toBeNull();
    expect(unread.allClear).toBe(false);
  });
});

describe('pending factor proposals', () => {
  const pending = { proposal_id: 'FP-1', entry_id: 'X-1', submitted_by: 'a', submitted_at: '2026-11-16T00:00:00Z' };

  it('lists them and is not all clear', () => {
    const s = waitingSummary(workflow({ queue: { ...workflow().queue, pending_proposals: [pending] } }));
    expect(s.proposals).toEqual([pending]);
    expect(s.allClear).toBe(false);
  });

  it('is unknown, never clear, when the store could not be read', () => {
    const s = waitingSummary(workflow({ queue: { ...workflow().queue, pending_proposals: null } }));
    expect(s.proposals).toBeNull();
    expect(s.allClear).toBe(false);
  });

  it('puts the stage counts into the sentences', () => {
    expect(stageNowParams('hypothesis', { factor_entries: 10, pending_proposals: 2 }).proposals).toBe(2);
    expect(stageNowParams('factor', { expression_factors: 3 }).expressions).toBe(3);
    expect(stageNowParams('factor', {}).expressions).toBeNull();
  });
});

describe('isGapId', () => {
  it('knows the declared ids only', () => {
    expect(isGapId('volatility_sizing')).toBe(true);
    expect(isGapId('factor_mining')).toBe(true);
    expect(isGapId('factor_proposal')).toBe(false);
    expect(isGapId('something_new')).toBe(false);
  });
});
