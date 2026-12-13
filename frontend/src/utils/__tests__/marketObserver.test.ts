import { describe, expect, it } from 'vitest';
import type { KlineBar } from '../../types';
import { closedReturns, compareBars, histogram, receipt, utcTime } from '../marketObserver';
import { parseRoute } from '../routes';

const minute = 60_000;
const bars = (closes: number[]): KlineBar[] => closes.map((close, n) =>
  ({ timestamp: n * minute, close, open: close, low: close, high: close, volume: 1 }));

describe('Market observer', () => {
  it('has a direct route independent of the trading desk', () => {
    expect(parseRoute('#/trading/observe')).toEqual({ tab: 'trading', sub: 'observe' });
  });
  it('does not promote a fetched forming bar to a final observation by waiting', () => {
    const data = bars([1, 2, 3, 9]);
    expect(closedReturns(data, '1m').map(x => x.time)).toEqual([minute, 2 * minute]);
    expect(closedReturns(data, '1m')[1].value).toBeCloseTo(.5);
    expect(closedReturns(data, '1M')).toEqual([]);
  });
  it('rejects duplicate or decreasing keys and skips gaps, invalid prices and their neighbours', () => {
    const data = bars([1, 2, 3, 4, 5, 6]);
    expect(closedReturns([...data, data[0]], '1m')).toEqual([]);
    expect(closedReturns([data[0], ...data.slice(2)], '1m').map(r => r.time)).toEqual([minute * 3, minute * 4]);
    expect(closedReturns(bars([1, 0, 2, 3, 4]), '1m').map(r => r.time)).toEqual([minute * 3]);
  });
  it('aligns adjacent returns on the same clock and refuses insufficient overlap or flat variance', () => {
    const data = bars(Array.from({ length: 70 }, (_, i) => 100 + i % 7));
    const other = data.slice(20);
    expect(compareBars(data, other, '1m').n).toBe(48);
    expect(compareBars(data, other, '1m').r).toBeCloseTo(1);
    expect(compareBars(data, data.slice(65), '1m').r).toBeNull();
    expect(compareBars(data, bars(Array(70).fill(100)), '1m').r).toBeNull();
    expect(compareBars(data, data, '1m').n).toBe(60);
    expect(compareBars(data, data.map(b => ({ ...b, timestamp: b.timestamp + 100 * minute })), '1m').n).toBe(0);
  });
  it('keeps exact extremes and zero in one bucket each', () => {
    const counts = histogram([-2, -1, 0, 1, 2]);
    expect(counts[0]).toBe(1);
    expect(counts.at(-1)).toBe(1);
    expect(counts.reduce((a,b) => a+b, 0)).toBe(5);
    expect(histogram([0,0,0]).reduce((a,b) => a+b, 0)).toBe(3);
    expect(histogram([])).toEqual([]);
  });
  it('separates local receipt time, stale reads, clock reversal and source errors', () => {
    expect(receipt(null, 45_000, 15_000)).toBe('missing');
    expect(receipt(20_000, 45_000, 15_000)).toBe('stale');
    expect(receipt(45_001, 45_000, 15_000)).toBe('stale');
    expect(receipt(44_999, 45_000, 15_000, 'offline')).toBe('stale');
    expect(receipt(44_999, 45_000, 15_000)).toBe('received');
    expect(utcTime(NaN)).toBe('--');
    expect(utcTime(0)).toBe('00:00:00');
  });
});
