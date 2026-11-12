import { describe, expect, it } from 'vitest';

import {
  buildHypothesisBody,
  canRecord,
  emptyHypothesisDraft,
  openHypotheses,
  toggle,
  type HypothesisDraft,
  type HypothesisRecord,
  type HypothesisView,
} from '../hypothesisRecords';

const draft = (over: Partial<HypothesisDraft> = {}): HypothesisDraft => ({
  ...emptyHypothesisDraft,
  statement: ' Two-week winners keep winning. ',
  mechanism: 'Slow diffusion.',
  falsification: 'Net lower bound not above zero.',
  families: ['price'],
  plan: ['factor_screen', 'forward_unit'],
  createdBy: 'owner',
  ...over,
});

describe('the hypothesis form', () => {
  it('needs the three texts, a data family, a validation path and the author', () => {
    expect(canRecord(draft())).toBe(true);
    expect(canRecord(emptyHypothesisDraft)).toBe(false);
    expect(canRecord(draft({ statement: '  ' }))).toBe(false);
    expect(canRecord(draft({ mechanism: '' }))).toBe(false);
    expect(canRecord(draft({ falsification: '' }))).toBe(false);
    expect(canRecord(draft({ families: [] }))).toBe(false);
    expect(canRecord(draft({ plan: [] }))).toBe(false);
    expect(canRecord(draft({ createdBy: ' ' }))).toBe(false);
    expect(canRecord(draft({ literature: [] }))).toBe(true); // an own idea needs no literature
  });

  it('keeps the order in which the validation paths were picked', () => {
    expect(toggle(['factor_screen'], 'incubation')).toEqual(['factor_screen', 'incubation']);
    expect(toggle(['incubation', 'factor_screen'], 'incubation')).toEqual(['factor_screen']);
    expect(toggle(toggle([], 'forward_unit'), 'factor_screen')).toEqual(['forward_unit', 'factor_screen']);
  });

  it('builds the body as the backend reads it and never sends a rule of its own', () => {
    const body = buildHypothesisBody(draft({ supersedes: ' HY-20261111-01 ' }));
    expect(body).toEqual({
      kind: 'factor',
      statement: 'Two-week winners keep winning.',
      mechanism: 'Slow diffusion.',
      direction: 'long',
      literature: [],
      data_families: ['price'],
      falsification: 'Net lower bound not above zero.',
      plan: ['factor_screen', 'forward_unit'],
      supersedes: 'HY-20261111-01',
      created_by: 'owner',
      source: 'human',
    });
    expect(buildHypothesisBody(draft()).supersedes).toBeNull();
    expect(Object.keys(body)).not.toContain('rule');
  });
});

describe('openHypotheses', () => {
  const record = (id: string, status: string): HypothesisRecord => ({ hypothesis_id: id, status }) as HypothesisRecord;

  it('lists only the open records and nothing while unread', () => {
    const view = { hypotheses: [record('HY-1', 'OPEN'), record('HY-2', 'DROPPED')] } as HypothesisView;
    expect(openHypotheses(view).map(h => h.hypothesis_id)).toEqual(['HY-1']);
    expect(openHypotheses(null)).toEqual([]);
  });
});
