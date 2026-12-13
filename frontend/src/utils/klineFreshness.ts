// Whether the newest kline still backs a "live" claim (DESIGN.md: The Bound-Indicator Rule).
// The last bar from Binance is the one still forming: its open time is at most one interval
// old. Two intervals (plus a minute of grace for polling) without a newer bar means the feed
// has stopped, so the chart must not keep calling itself live.

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

export const INTERVAL_MS: Readonly<Record<string, number>> = {
  '1s': 1000,
  '1m': MINUTE,
  '3m': 3 * MINUTE,
  '5m': 5 * MINUTE,
  '15m': 15 * MINUTE,
  '30m': 30 * MINUTE,
  '1h': HOUR,
  '2h': 2 * HOUR,
  '4h': 4 * HOUR,
  '6h': 6 * HOUR,
  '8h': 8 * HOUR,
  '12h': 12 * HOUR,
  '1d': DAY,
  '3d': 3 * DAY,
  '1w': 7 * DAY,
  '1M': 31 * DAY,
  '6M': 184 * DAY,
  '12M': 366 * DAY,
};

export type Freshness = 'fresh' | 'stale' | 'unknown';

export function klineFreshness(lastOpenMs: number | null | undefined, timeframe: string, nowMs: number): Freshness {
  const interval = INTERVAL_MS[timeframe];
  if (!interval || typeof lastOpenMs !== 'number' || !Number.isFinite(lastOpenMs)) return 'unknown';
  return nowMs - lastOpenMs <= 2 * interval + MINUTE ? 'fresh' : 'stale';
}
