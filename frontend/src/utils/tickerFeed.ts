import type { MarketSnapshot } from '../types';

/** Health of the /api/binance/tickers poll: last successful update and the last error since. */
export interface TickerFeedStatus {
  updatedAt: number | null;
  error: string | null;
}

/** A quote older than this (five missed 3 s polls) no longer counts as live for drafting. */
export const QUOTE_MAX_AGE_MS = 15_000;

export type QuoteProblem = 'NO_MARK' | 'FEED_ERROR' | 'STALE';

/**
 * Why the snapshot's mark price must not size a draft, or null when it is a live mark:
 * no premiumIndex mark, the ticker feed is failing, or the symbol's last quote is too old.
 */
export function quoteProblem(
  snapshot: Pick<MarketSnapshot, 'markPrice' | 'quotedAt'> | null | undefined,
  feed: TickerFeedStatus,
  now: number,
): QuoteProblem | null {
  if (!snapshot || snapshot.markPrice === null || !Number.isFinite(snapshot.markPrice) || snapshot.markPrice <= 0) {
    return 'NO_MARK';
  }
  if (feed.error !== null) return 'FEED_ERROR';
  if (snapshot.quotedAt === null || now - snapshot.quotedAt > QUOTE_MAX_AGE_MS) return 'STALE';
  return null;
}
