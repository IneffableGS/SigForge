import { describe, it, expect } from 'vitest';
import type { KlineBar } from '../../types';
import {
  HISTORY_PAGE_BARS,
  fullHistoryAvailable,
  mergeKlines,
  olderPageEndTime,
  pageBackToListing,
  parseKlineRows,
  reachedListing,
  type KlinePage,
} from '../klineHistory';

const H = 3_600_000;
const T0 = 1_700_000_000_000 - (1_700_000_000_000 % H);

function bar(i: number, close = 100 + i): KlineBar {
  return { timestamp: T0 + i * H, open: close, high: close + 1, low: close - 1, close, volume: 10 };
}

function range(from: number, to: number): KlineBar[] {
  return Array.from({ length: to - from }, (_, k) => bar(from + k));
}

describe('parseKlineRows', () => {
  it('reads the bridge rows (timestamp, else the legacy time) and drops rows without finite OHLC', () => {
    const bars = parseKlineRows([
      { timestamp: T0, open: '1', high: '2', low: '0.5', close: '1.5', volume: '10' },
      { time: T0 + H, open: 2, high: 3, low: 1, close: 2.5, volume: 4 },
      { timestamp: T0 + 2 * H, open: 'x', high: 3, low: 1, close: 2, volume: 1 },
    ]);
    expect(bars.map(b => [b.timestamp, b.close, b.volume])).toEqual([
      [T0, 1.5, 10],
      [T0 + H, 2.5, 4],
    ]);
  });

  it('returns no bars for a payload that is not a list', () => {
    expect(parseKlineRows(undefined)).toEqual([]);
  });
});

describe('mergeKlines', () => {
  it('keeps one bar per time in ascending order, the incoming bar replacing the stored one', () => {
    const live = { ...bar(2), close: 999 };
    const merged = mergeKlines([bar(1), bar(2)], [live, bar(3)]);
    expect(merged.map(b => b.timestamp)).toEqual([T0 + H, T0 + 2 * H, T0 + 3 * H]);
    expect(merged[1].close).toBe(999);
  });

  it('computes MA20 across a page boundary from the merged closes, not from a page alone', () => {
    const newer = range(30, 60).map(b => ({ ...b, ma20: -1 })); // a page's own MA20 is wrong at its start
    const older = range(0, 30);
    const merged = mergeKlines(newer, older);
    const at30 = merged.find(b => b.timestamp === T0 + 30 * H)!;
    const closes = merged.slice(11, 31).map(b => b.close);
    expect(at30.ma20).toBeCloseTo(closes.reduce((a, c) => a + c, 0) / 20, 10);
  });
});

describe('paging helpers', () => {
  it('asks for the page that ends one millisecond before the oldest stored bar', () => {
    expect(olderPageEndTime([bar(5), bar(6)])).toBe(T0 + 5 * H - 1);
    expect(olderPageEndTime([])).toBeNull();
  });

  it('treats a short page as the listing day', () => {
    expect(reachedListing(HISTORY_PAGE_BARS - 1, HISTORY_PAGE_BARS)).toBe(true);
    expect(reachedListing(HISTORY_PAGE_BARS, HISTORY_PAGE_BARS)).toBe(false);
  });

  it('offers the whole history in one go from 1h up, never for minute bars', () => {
    expect(['1h', '4h', '1d', '1w', '1M', '6M', '12M'].every(tf => fullHistoryAvailable(tf as never))).toBe(true);
    expect(['1s', '1m', '5m', '15m'].some(tf => fullHistoryAvailable(tf as never))).toBe(false);
  });
});

describe('pageBackToListing', () => {
  // A listing 3,200 bars before the newest stored one: two full pages, then a short one.
  const listing = -3200;
  const fetchOlder = (calls: number[]) => async (endTime: number): Promise<KlinePage> => {
    calls.push(endTime);
    const last = Math.floor((endTime - T0) / H); // newest index opened at or before endTime
    const first = Math.max(listing, last - HISTORY_PAGE_BARS + 1);
    return { bars: range(first, last + 1), error: null };
  };

  it('pages back until a short page and reports the history complete', async () => {
    const calls: number[] = [];
    const seen: number[] = [];
    const out = await pageBackToListing(range(0, 100), fetchOlder(calls), {
      maxPages: 10,
      stillWanted: () => true,
      onPage: bars => seen.push(bars.length),
    });
    expect(out.complete).toBe(true);
    expect(out.error).toBeNull();
    expect(out.bars.length).toBe(3300);
    expect(out.bars[0].timestamp).toBe(T0 + listing * H);
    expect(calls[0]).toBe(T0 - 1);
    expect(seen).toEqual([1600, 3100, 3300]);
  });

  it('stops at the first failed page and keeps what it loaded', async () => {
    let n = 0;
    const out = await pageBackToListing(range(0, 100), async endTime => {
      n += 1;
      return n === 2 ? { bars: [], error: 'ConnectError' } : fetchOlder([])(endTime);
    }, { maxPages: 10, stillWanted: () => true });
    expect(out).toMatchObject({ complete: false, error: 'ConnectError' });
    expect(out.bars.length).toBe(1600);
  });

  it('stops with NO_OLDER_BARS when a page brings nothing older (a backend that ignores endTime)', async () => {
    const newest = range(-1400, 100); // the newest page, already loaded
    let calls = 0;
    const out = await pageBackToListing(newest, async () => {
      calls += 1;
      return { bars: newest, error: null }; // the newest page again, whatever endTime asked
    }, { maxPages: 10, stillWanted: () => true });
    expect(calls).toBe(1);
    expect(out).toMatchObject({ complete: false, error: 'NO_OLDER_BARS' });
    expect(out.bars[0].timestamp).toBe(T0 - 1400 * H);
  });

  it('stops when the chart moved to another symbol or interval, and at the page cap', async () => {
    const calls: number[] = [];
    const gone = await pageBackToListing(range(0, 100), fetchOlder(calls), { maxPages: 10, stillWanted: () => false });
    expect(calls).toEqual([]);
    expect(gone.complete).toBe(false);

    const capped = await pageBackToListing(range(0, 100), fetchOlder([]), { maxPages: 1, stillWanted: () => true });
    expect(capped).toMatchObject({ complete: false, error: null });
    expect(capped.bars.length).toBe(1600);
  });
});
