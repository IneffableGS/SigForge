import { beforeEach, describe, it, expect } from 'vitest';
import { sortByDistance, stateClass, stateLabel, type RegimeRow } from '../regimeBoard';
import { setLocale } from '../../i18n';

// Labels are rendered in the active UI language; these assertions pin the Simplified Chinese copy.
beforeEach(() => setLocale('zh-CN'));

const row = (symbol: string, state: string, extra: Partial<RegimeRow> = {}): RegimeRow => ({
  symbol,
  state,
  bars: 100,
  last_bar_ts: null,
  ...extra,
});

describe('regimeBoard', () => {
  it('labels states and keeps warm-up distinct', () => {
    expect(stateLabel(row('a', 'trending', { direction: 'up' }))).toBe('趋势上行');
    expect(stateLabel(row('a', 'trending', { direction: 'down' }))).toBe('趋势下行');
    expect(stateLabel(row('a', 'WARMUP'))).toBe('预热中');
    setLocale('en');
    expect(stateLabel(row('a', 'trending', { direction: 'up' }))).toBe('Trending up');
    expect(stateLabel(row('a', 'WARMUP'))).toBe('Warming up');
    expect(stateClass(row('a', 'WARMUP'))).toBe('bg-slate-800 text-slate-400');
  });

  it('sorts by distance to the invalidation threshold, warm-up last', () => {
    const inv = (distance: number | null) => ({ condition: '', metric: 'trend_gap', value: 0, threshold: 0.02, distance });
    const sorted = sortByDistance([
      row('w', 'WARMUP'),
      row('far', 'ranging', { invalidation: inv(0.015) }),
      row('near', 'trending', { invalidation: inv(-0.001) }),
    ]);
    expect(sorted.map(r => r.symbol)).toEqual(['near', 'far', 'w']);
  });
});
