import { describe, expect, it } from 'vitest';

import { isGapId, overviewFigures, pendingDrafts, stageCount, stageNowParams, waitingSummary } from '../researchOverview';
import type { ResearchWorkflow } from '../researchObjects';

const workflow = (over: Partial<ResearchWorkflow> = {}): ResearchWorkflow => ({
  stages: [
    { id: 'hypothesis', counts: { factor_entries: 10, strategy_specs: 9 } },
    { id: 'factor', counts: { panel_factors: 11, weekly_timestamps: 305, daily_timestamps: 371, panels_built_at: '2026-11-11T01:12:54+00:00' } },
    { id: 'evaluation', counts: { trials_total: 69, quarter: '2026Q4', screened_this_quarter: 10, library_entries: 10, passed: 0, pending_candidates: 0 } },
    { id: 'validation', counts: { entered_tier0: 1, not_entered: null, units_waiting: 4 } },
  ],
  exits: {
    incubation: { in_scope: [{ sleeve_id: 'S1', rule: 'R', environments: ['demo'] }], scope_path: 'x' },
    certification: { certified_candidates: 0, decisions: [{ path: 'p', decision: 'NOT_CERTIFIED', hypothesis_id: 'H' }] },
  },
  hypotheses: [],
  queue: { pending_candidates: [], pending_proposals: [], units_due: [], due_within_days: 30 },
  units_checked_utc: null,
  not_implemented: [],
  source: 's',
  ...over,
});

describe('stageNowParams', () => {
  it('keeps a missing count null instead of defaulting it', () => {
    const p = stageNowParams('validation', workflow().stages[3].counts, null);
    expect(p.entered).toBe(1);
    expect(p.notEntered).toBeNull();
    expect(p.withdrawn).toBeNull();
    expect(p.tests).toBeNull();
  });

  it('is all null without counts', () => {
    const p = stageNowParams('evaluation', undefined, null);
    expect(Object.values(p).every(v => v === null)).toBe(true);
  });

  it('passes the draft count through and shortens the build time to its day', () => {
    expect(stageNowParams('hypothesis', workflow().stages[0].counts, 3).drafts).toBe(3);
    expect(stageNowParams('hypothesis', workflow().stages[0].counts, null).drafts).toBeNull();
    expect(stageNowParams('factor', workflow().stages[1].counts, null).built).toBe('2026-11-11');
  });

  it('returns nothing for an unknown stage', () => {
    expect(stageNowParams('future', { a: 1 }, null)).toEqual({});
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
    expect(waitingSummary(workflow(), 0).allClear).toBe(true);
  });

  it('is not all clear when drafts could not be read', () => {
    expect(waitingSummary(workflow(), null).allClear).toBe(false);
  });

  it('is not all clear when the workflow could not be read', () => {
    const s = waitingSummary(null, 0);
    expect(s.allClear).toBe(false);
    expect(s.candidates).toBeNull();
    expect(s.days).toBeNull();
  });

  it('lists candidates and due units', () => {
    const w = workflow({ queue: { pending_candidates: ['A'], pending_proposals: [], units_due: [{ unit_id: 'U', projected_completion: '2026-11-20' }], due_within_days: 30 } });
    const s = waitingSummary(w, 0);
    expect(s.allClear).toBe(false);
    expect(s.candidates).toEqual(['A']);
    expect(s.due?.[0].unit_id).toBe('U');
  });
});

describe('pending factor proposals', () => {
  const pending = { proposal_id: 'FP-1', entry_id: 'X-1', submitted_by: 'a', submitted_at: '2026-11-16T00:00:00Z' };

  it('lists them and is not all clear', () => {
    const s = waitingSummary(workflow({ queue: { ...workflow().queue, pending_proposals: [pending] } }), 0);
    expect(s.proposals).toEqual([pending]);
    expect(s.allClear).toBe(false);
  });

  it('is unknown, never clear, when the store could not be read', () => {
    const s = waitingSummary(workflow({ queue: { ...workflow().queue, pending_proposals: null } }), 0);
    expect(s.proposals).toBeNull();
    expect(s.allClear).toBe(false);
  });

  it('puts the new stage counts into the sentences', () => {
    expect(stageNowParams('hypothesis', { factor_entries: 10, pending_proposals: 2 }, 0).proposals).toBe(2);
    expect(stageNowParams('factor', { expression_factors: 3 }, null).expressions).toBe(3);
    expect(stageNowParams('factor', {}, null).expressions).toBeNull();
  });
});

describe('pendingDrafts', () => {
  it('counts only drafts that wait for a human', () => {
    expect(pendingDrafts({ recommendations: [{ approval_status: 'PENDING_HUMAN_APPROVAL' }, { approval_status: 'APPROVED' }] })).toBe(1);
    expect(pendingDrafts({ recommendations: [] })).toBe(0);
  });

  it('is null when the body is not a list', () => {
    expect(pendingDrafts(null)).toBeNull();
    expect(pendingDrafts({ source: 'HTTP 500' })).toBeNull();
  });
});

describe('isGapId', () => {
  it('knows the declared ids only', () => {
    expect(isGapId('volatility_sizing')).toBe(true);
    expect(isGapId('factor_proposal')).toBe(false);
    expect(isGapId('something_new')).toBe(false);
  });
});
