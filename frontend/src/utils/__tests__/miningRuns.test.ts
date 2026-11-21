import { describe, expect, it } from 'vitest';

import { buildMiningBody, canCheckMining, canProposeMining, clearsPlacebo, emptyMiningDraft, isMiningVerdict, miningSeed, type MiningDraft, type MiningForm } from '../miningRuns';

const form = { max_seed: 999 } as MiningForm;
const draft = (over: Partial<MiningDraft> = {}): MiningDraft => ({ ...emptyMiningDraft, name: ' price templates ', submittedBy: ' owner ', ...over });

describe('the mining form', () => {
  it('needs a name and a whole-number seed in range', () => {
    expect(canCheckMining(draft(), form)).toBe(true);
    expect(canCheckMining(draft({ name: ' ' }), form)).toBe(false);
    expect(canCheckMining(draft({ seed: 'abc' }), form)).toBe(false);
    expect(canCheckMining(draft({ seed: '1000' }), form)).toBe(false);
    expect(canProposeMining(draft({ submittedBy: '' }), form)).toBe(true);
    expect(canProposeMining(draft(), form)).toBe(true);
    expect(miningSeed(' 12 ', 999)).toBe(12);
    expect(miningSeed('-1', 999)).toBeNull();
  });

  it('sends searcher mode and protocol choices with defaulted submitter', () => {
    const body = buildMiningBody(draft({ budget: 100, seed: '5', placeboRepeats: 50, hypothesisId: ' HY-1 ', submittedBy: '' }), form, true, 'Lyn');
    expect(body).toEqual({
      name: 'price templates',
      searcher: 'genetic',
      generations: 4,
      budget: 100,
      seed: 5,
      placebo_repeats: 50,
      hypothesis_id: 'HY-1',
      submitted_by: 'Lyn',
      dry_run: true,
    });
    const llmBody = buildMiningBody(draft({ searcher: 'llm_guided', prompt: ' volume divergence ' }), form, false);
    expect(llmBody.searcher).toBe('llm_guided');
    expect(llmBody.prompt).toBe('volume divergence');
    expect(llmBody.generations).toBeUndefined();
    for (const fixed of ['fields', 'windows', 'start', 'end', 'survivors', 'controls', 'correlation_cap']) {
      expect(Object.keys(body)).not.toContain(fixed);
    }
  });
});

describe('reading a mining summary', () => {
  it('says whether the best find clears the placebo, and nothing when the p value is missing', () => {
    expect(clearsPlacebo({ p_of_best: 0.048 }, 0.05)).toBe(true);
    expect(clearsPlacebo({ p_of_best: 0.6 }, 0.05)).toBe(false);
    expect(clearsPlacebo({ p_of_best: null }, 0.05)).toBeNull();
    expect(clearsPlacebo(null, 0.05)).toBeNull();
  });

  it('knows the two verdicts only', () => {
    expect(isMiningVerdict('NO_CANDIDATE')).toBe(true);
    expect(isMiningVerdict('CANDIDATES_FOR_FORWARD')).toBe(true);
    expect(isMiningVerdict('PASSED')).toBe(false);
    expect(isMiningVerdict(null)).toBe(false);
  });
});
