import { describe, expect, it } from 'vitest';

import {
  CAPABILITY_IDS,
  allowedPlan,
  buildHypothesisBody,
  canRecord,
  emptyHypothesisDraft,
  fitOf,
  isCapabilityId,
  missingHypothesisFields,
  openHypotheses,
  toggle,
  type HypothesisDraft,
  type HypothesisRecord,
  type HypothesisView,
} from '../hypothesisRecords';

const EVERY = ['factor_screen', 'forward_unit', 'exploration_backtest', 'incubation'];
// the backend's table, as GET /api/research/hypotheses returns it
const view = {
  fit_table: [
    { frequency: 'weekly', shape: 'cross_section', paths: EVERY, missing: [] },
    { frequency: 'weekly', shape: 'single_asset_timing', paths: ['exploration_backtest', 'incubation'], missing: [] },
    { frequency: 'weekly', shape: 'event', paths: [], missing: ['event_strategy_backtest'] },
    { frequency: 'intraday', shape: 'cross_section', paths: [], missing: ['intraday_backtest'] },
    { frequency: 'intraday', shape: 'event', paths: ['exploration_backtest'], missing: [] },
  ],
} as unknown as HypothesisView;

const draft = (over: Partial<HypothesisDraft> = {}): HypothesisDraft => ({
  ...emptyHypothesisDraft,
  statement: ' Two-week winners keep winning. ',
  mechanism: 'Slow diffusion.',
  falsification: 'Net lower bound not above zero.',
  families: ['price'],
  frequency: 'weekly',
  shape: 'cross_section',
  plan: ['factor_screen', 'forward_unit'],
  createdBy: 'owner',
  ...over,
});
const can = (d: HypothesisDraft) => canRecord(d, fitOf(view, d));

describe('what an idea can be tested with', () => {
  it('is unknown until the frequency and the shape are chosen', () => {
    expect(fitOf(view, emptyHypothesisDraft)).toBeNull();
    expect(fitOf(view, draft({ shape: '' }))).toBeNull();
    expect(fitOf(null, draft())).toBeNull();
  });

  it('follows the backend table, and data the stores do not hold closes every path', () => {
    expect(fitOf(view, draft())).toEqual({ paths: EVERY, missing: [] });
    expect(fitOf(view, draft({ shape: 'single_asset_timing' }))?.paths).toEqual(['exploration_backtest', 'incubation']);
    expect(fitOf(view, draft({ frequency: 'intraday', shape: 'event', extraData: ['intraday_bars'] }))).toEqual({
      paths: ['exploration_backtest'],
      missing: [],
    });
    expect(fitOf(view, draft({ frequency: 'intraday', shape: 'cross_section', extraData: ['intraday_bars'] }))).toEqual({
      paths: [],
      missing: ['intraday_backtest', 'data_intraday_bars'],
    });
    expect(fitOf(view, draft({ extraData: ['other', 'order_book'] }))).toEqual({ paths: [], missing: ['data_order_book', 'data_other'] });
    expect(CAPABILITY_IDS.every(isCapabilityId)).toBe(true);
    expect(isCapabilityId('deep_models')).toBe(false);
  });
});

describe('the hypothesis form', () => {
  it('needs the three texts, a data family, the two fit answers and a path the fit offers', () => {
    expect(can(draft())).toBe(true);
    expect(can(emptyHypothesisDraft)).toBe(false);
    expect(can(draft({ statement: '  ' }))).toBe(false);
    expect(can(draft({ mechanism: '' }))).toBe(false);
    expect(can(draft({ falsification: '' }))).toBe(false);
    expect(can(draft({ families: [] }))).toBe(false);
    expect(can(draft({ plan: [] }))).toBe(false);
    expect(can(draft({ createdBy: ' ' }))).toBe(true);
    expect(buildHypothesisBody(draft({ createdBy: ' ' }), fitOf(view, draft())).created_by).toBe('owner');
    expect(can(draft({ frequency: '' }))).toBe(false);
    expect(can(draft({ literature: [] }))).toBe(true); // an own idea needs no source
    expect(can(draft({ shape: 'single_asset_timing' }))).toBe(false); // neither picked path is offered any more
    expect(can(draft({ shape: 'single_asset_timing', plan: ['factor_screen', 'incubation'] }))).toBe(true);
  });

  it('records an idea no path can take, with an empty plan', () => {
    const reversal = draft({ kind: 'strategy', direction: 'both', frequency: 'intraday', shape: 'event', extraData: ['order_book'] });
    expect(can(reversal)).toBe(true); // the paths picked earlier are simply not sent
    expect(buildHypothesisBody(reversal, fitOf(view, reversal)).plan).toEqual([]);
    expect(allowedPlan(reversal, fitOf(view, reversal))).toEqual([]);
  });

  it('speaks of direction in the words of the kind', () => {
    expect(can(draft({ kind: 'strategy' }))).toBe(false); // "long" is a factor's word
    expect(can(draft({ kind: 'strategy', direction: 'long_only' }))).toBe(true);
    expect(can(draft({ direction: 'both' }))).toBe(false);
  });

  it('takes sources that are not papers: a note each, with an optional http link', () => {
    expect(can(draft({ otherSources: [{ note: 'a video', url: '' }] }))).toBe(true);
    expect(can(draft({ otherSources: [{ note: 'a video', url: 'https://example.test/v' }] }))).toBe(true);
    expect(can(draft({ otherSources: [{ note: '', url: 'https://example.test/v' }] }))).toBe(false);
    expect(can(draft({ otherSources: [{ note: 'a video', url: 'example.test' }] }))).toBe(false);
    expect(can(draft({ otherSources: [{ note: ' ', url: ' ' }] }))).toBe(true); // an empty row is not a source
    const body = buildHypothesisBody(draft({ otherSources: [{ note: ' a video ', url: ' ' }, { note: '', url: '' }] }), fitOf(view, draft()));
    expect(body.other_sources).toEqual([{ note: 'a video', url: null }]);
  });

  it('keeps the order in which the validation paths were picked', () => {
    expect(toggle(['factor_screen'], 'incubation')).toEqual(['factor_screen', 'incubation']);
    expect(toggle(['incubation', 'factor_screen'], 'incubation')).toEqual(['factor_screen']);
    expect(toggle(toggle([], 'forward_unit'), 'factor_screen')).toEqual(['forward_unit', 'factor_screen']);
  });

  it('builds the body as the backend reads it and never sends a rule of its own', () => {
    const d = draft({ supersedes: ' HY-20261111-01 ', extraData: [] });
    const body = buildHypothesisBody(d, fitOf(view, d));
    expect(body).toEqual({
      kind: 'factor',
      statement: 'Two-week winners keep winning.',
      mechanism: 'Slow diffusion.',
      direction: 'long',
      literature: [],
      other_sources: [],
      data_families: ['price'],
      frequency: 'weekly',
      shape: 'cross_section',
      extra_data: [],
      falsification: 'Net lower bound not above zero.',
      plan: ['factor_screen', 'forward_unit'],
      supersedes: 'HY-20261111-01',
      created_by: 'owner',
      source: 'human',
    });
    expect(buildHypothesisBody(draft(), fitOf(view, draft())).supersedes).toBeNull();
    expect(Object.keys(body)).not.toContain('rule');
  });
});

describe('openHypotheses', () => {
  const record = (id: string, status: string): HypothesisRecord => ({ hypothesis_id: id, status }) as HypothesisRecord;

  it('lists only the open records and nothing while unread', () => {
    const listed = { hypotheses: [record('HY-1', 'OPEN'), record('HY-2', 'DROPPED')] } as HypothesisView;
    expect(openHypotheses(listed).map(h => h.hypothesis_id)).toEqual(['HY-1']);
    expect(openHypotheses(null)).toEqual([]);
  });
});

describe('missingHypothesisFields', () => {
  it('lists every unfilled required field accurately', () => {
    expect(missingHypothesisFields(emptyHypothesisDraft, null)).toEqual([
      'statement',
      'mechanism',
      'falsification',
      'frequency',
      'shape',
      'families',
    ]);
    const partial = draft({ plan: [] });
    expect(missingHypothesisFields(partial, fitOf(view, partial))).toEqual(['plan']);
    expect(missingHypothesisFields(draft(), fitOf(view, draft()))).toEqual([]);
  });
});
