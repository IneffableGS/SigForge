// K-line history paging for the chart: the newest page first, older pages on demand back to the listing day,
// and the live refresh merged into what is already loaded (GET /api/binance/klines with endTime).
import type { KlineBar, TimeFrame } from '../types';
import { enrichKlinesWithIndicators } from './math';

/** Bars per request: Binance's maximum for USDⓈ-M klines. */
export const HISTORY_PAGE_BARS = 1500;
/** Bars per live refresh: the forming bar and the one before it, plus one in case a bar just closed. */
export const LIVE_REFRESH_BARS = 3;
/** Upper bound of pages for "since listing" (60 x 1500 1h bars is about ten years). */
export const MAX_FULL_HISTORY_PAGES = 60;

// Minute bars since listing are thousands of pages: those load page by page while scrolling left only.
const FULL_HISTORY_INTERVALS: ReadonlySet<TimeFrame> = new Set<TimeFrame>(['1h', '4h', '1d', '1w', '1M', '6M', '12M']);

/** pageBackToListing's error when a page brought no bar older than the stored ones. */
export const NO_OLDER_BARS = 'NO_OLDER_BARS';

export interface KlinePage {
  bars: KlineBar[];
  /** Why no bars came back (HTTP status, upstream error); null when the request succeeded. */
  error: string | null;
}

/** Bridge rows -> bars; indicators are not taken from a page (they are computed on the merged series). */
export function parseKlineRows(rows: unknown): KlineBar[] {
  if (!Array.isArray(rows)) return [];
  return rows
    .map((k: any) => ({
      timestamp: Number(k?.timestamp ?? k?.time),
      open: Number(k?.open),
      high: Number(k?.high),
      low: Number(k?.low),
      close: Number(k?.close),
      volume: Number(k?.volume),
    }))
    .filter(b => [b.timestamp, b.open, b.high, b.low, b.close].every(Number.isFinite));
}

/**
 * One bar per open time, ascending; an incoming bar replaces the stored one (the forming bar of a live
 * refresh). MA20 / MA50 / RSI(14) are recomputed on the whole merged series so they stay right across
 * page boundaries.
 */
export function mergeKlines(existing: KlineBar[], incoming: KlineBar[]): KlineBar[] {
  const byTime = new Map<number, KlineBar>();
  for (const b of existing) byTime.set(b.timestamp, b);
  for (const b of incoming) byTime.set(b.timestamp, b);
  const sorted = Array.from(byTime.values())
    .sort((a, b) => a.timestamp - b.timestamp)
    .map(({ ma20: _ma20, ma50: _ma50, rsi: _rsi, ...ohlcv }) => ohlcv);
  return enrichKlinesWithIndicators(sorted);
}

/** `endTime` of the page just before the oldest stored bar; null without bars. */
export function olderPageEndTime(bars: KlineBar[]): number | null {
  return bars.length > 0 ? bars[0].timestamp - 1 : null;
}

/** Fewer bars than asked: nothing older exists, the listing day is loaded. */
export function reachedListing(received: number, requested: number): boolean {
  return received < requested;
}

/** Whether "since listing" is offered for this interval (a bounded number of pages). */
export function fullHistoryAvailable(tf: TimeFrame): boolean {
  return FULL_HISTORY_INTERVALS.has(tf);
}

/**
 * Loads older pages until the listing day, a failed page, the page cap, or until the chart no longer
 * wants them (another symbol or interval). `onPage` sees the merged series after every page.
 */
export async function pageBackToListing(
  bars: KlineBar[],
  fetchOlder: (endTime: number) => Promise<KlinePage>,
  opts: { maxPages: number; stillWanted: () => boolean; onPage?: (bars: KlineBar[]) => void },
): Promise<{ bars: KlineBar[]; complete: boolean; error: string | null }> {
  let current = bars;
  for (let page = 0; page < opts.maxPages; page++) {
    const endTime = olderPageEndTime(current);
    if (endTime === null || !opts.stillWanted()) break;
    const result = await fetchOlder(endTime);
    if (!opts.stillWanted()) break;
    if (result.error) return { bars: current, complete: false, error: result.error };
    // Bars but none before the oldest stored one: the backend ignored endTime (one not restarted since
    // paging was added); asking again would fetch the same page forever.
    if (result.bars.length > 0 && !result.bars.some(b => b.timestamp <= endTime)) {
      return { bars: current, complete: false, error: NO_OLDER_BARS };
    }
    current = mergeKlines(current, result.bars);
    opts.onPage?.(current);
    if (reachedListing(result.bars.length, HISTORY_PAGE_BARS)) return { bars: current, complete: true, error: null };
  }
  return { bars: current, complete: false, error: null };
}
