import { describe, expect, it } from 'vitest';
import { EMPTY_DRAFT, draftBody, errorDetail, parseDraftResult } from '../alphaDrafts';

describe('draftBody', () => {
  it('sends the five elements and authorship, trimmed', () => {
    const body = draftBody(
      { ...EMPTY_DRAFT, name: ' Funding extremes ', author: ' owner ', source: 'funding_zscore ', direction: 'short', regime: 'trending',
        icLo: '-0.01', icHi: '0.01', invalidation: ' IC inside range ', extendsPrior: 'H01' },
      true,
    );
    expect(body).toMatchObject({
      name: 'Funding extremes',
      author_of_record: 'owner',
      source: 'funding_zscore',
      expected_direction: 'short',
      effective_regime: 'trending',
      falsifiable_ic_range: [-0.01, 0.01],
      invalidation_condition: 'IC inside range',
      extends_prior: 'H01',
      dry_run: true,
    });
  });

  it('sends no IC range when a bound is blank or not a number', () => {
    expect(draftBody({ ...EMPTY_DRAFT, icLo: '-0.01', icHi: '' }, false).falsifiable_ic_range).toBeNull();
    expect(draftBody({ ...EMPTY_DRAFT, icLo: 'abc', icHi: '0.01' }, false).falsifiable_ic_range).toBeNull();
    expect(draftBody(EMPTY_DRAFT, false).extends_prior).toBeNull();
  });
});

describe('parseDraftResult', () => {
  // Shape of a real POST /api/lifecycle/drafts answer (memory collision with a killed hypothesis).
  const BLOCKED = {
    saved: false,
    dry_run: false,
    draft_id: null,
    draft: {},
    contract: { ok: true, failed: [] },
    memory: { collides: true, killed_hypothesis_ids: ['H01'], allowed: false, reason_primary: null, message: 'death-cause collision' },
    memory_hypotheses: 7,
    blocked_by: ['memory'],
    saved_to: null,
    next_steps: [],
    source: 'alpha-draft-store',
  };

  it('reads the contract, the memory check and what blocked the save', () => {
    const r = parseDraftResult(BLOCKED)!;
    expect(r).toMatchObject({ saved: false, draftId: null, contractOk: true, blockedBy: ['memory'], memoryHypotheses: 7 });
    expect(r.memory).toEqual({ collides: true, killedIds: ['H01'], allowed: false, reason: null, message: 'death-cause collision' });
  });

  it('reads a saved draft with its next CLI steps', () => {
    const r = parseDraftResult({ ...BLOCKED, saved: true, draft_id: 'DR-1', blocked_by: [], memory: { collides: false, killed_hypothesis_ids: [], allowed: true },
      next_steps: ['sf alpha approve DR-1 --author "owner"'], saved_to: 'D:/data/alpha_drafts.json' })!;
    expect(r).toMatchObject({ saved: true, draftId: 'DR-1', savedTo: 'D:/data/alpha_drafts.json' });
    expect(r.nextSteps[0]).toContain('sf alpha approve DR-1');
  });

  it('rejects bodies that are not a draft answer', () => {
    expect(parseDraftResult({ detail: 'x' })).toBeNull();
    expect(parseDraftResult(null)).toBeNull();
  });
});

describe('errorDetail', () => {
  it('reads string and validation details', () => {
    expect(errorDetail(401, { detail: 'Unauthorized' })).toBe('HTTP 401: Unauthorized');
    expect(errorDetail(422, { detail: [{ loc: ['body', 'falsifiable_ic_range'], msg: 'List should have at least 2 items' }] }))
      .toBe('HTTP 422: falsifiable_ic_range: List should have at least 2 items');
    expect(errorDetail(500, null)).toBe('HTTP 500');
  });
});
