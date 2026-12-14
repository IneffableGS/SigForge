import type { KlineBar, TimeFrame } from '../types';
import { isNum, NO_DATA } from './math';
import { INTERVAL_MS } from './klineFreshness';

export const receipt = (at: number | null | undefined, now: number, ttl: number, error?: string | null) =>
  !isNum(at) ? 'missing' : error || now < at || now - at > ttl ? 'stale' : 'received';

export function utcTime(at?: number | null, date = false) {
  if (!isNum(at) || !Number.isFinite(new Date(at).valueOf())) return NO_DATA;
  return new Date(at).toISOString().slice(date ? 0 : 11, 19).replace('T', ' ');
}

/** Require a successor bar. An idle browser clock cannot finalize the last observation.
 * The fixed-duration check intentionally excludes calendar months. */
export function closedReturns(bars: KlineBar[], frame: TimeFrame) {
  const step = INTERVAL_MS[frame];
  const out: { time: number; value: number }[] = [];
  if (!step || frame.endsWith('M')) return out;
  for (let i = 1; i < bars.length; i++) {
    const prev = bars[i - 1];
    const cur = bars[i];
    if (!Number.isSafeInteger(prev.timestamp) || !Number.isSafeInteger(cur.timestamp) || cur.timestamp <= prev.timestamp) return [];
    if (i === bars.length - 1 || cur.timestamp - prev.timestamp !== step || bars[i+1].timestamp - cur.timestamp !== step) continue;
    if (!isNum(prev.close) || !isNum(cur.close) || prev.close <= 0 || cur.close <= 0) continue;
    const value = cur.close / prev.close - 1;
    if (Number.isFinite(value)) out.push({ time: cur.timestamp, value });
  }
  return out;
}

/** Descriptive Pearson on matched one-period returns only. A small visualization
 * minimum guards against two-point perfect correlations, not a significance test. */
export function compareBars(left: KlineBar[], right: KlineBar[], frame: TimeFrame) {
  return matchedReturns(closedReturns(left,frame), closedReturns(right,frame));
}

type ReturnPoint = {time:number; value:number};
export function matchedReturns(left: ReturnPoint[], right: ReturnPoint[]) {
  const lookup = new Map(right.map(p => [p.time, p.value]));
  const pairs = left.filter(p => lookup.has(p.time)).slice(-60)
    .map(p => ({ time: p.time, x: p.value, y: lookup.get(p.time)! }));
  const n = pairs.length;
  if (n < 10) return { n, r: null, pairs };
  const mx = pairs.reduce((acc, pair) => acc + pair.x, 0) / n;
  const my = pairs.reduce((acc, pair) => acc + pair.y, 0) / n;
  let xx = 0, yy = 0, xy = 0;
  for (const { x, y } of pairs) {
    xx += (x - mx) ** 2;
    yy += (y - my) ** 2;
    xy += (x - mx) * (y - my);
  }
  const value = xy / Math.sqrt(xx * yy);
  const flat = pairs.every(p => p.x === pairs[0].x) || pairs.every(p => p.y === pairs[0].y);
  return { n, r: !flat && Number.isFinite(value) ? Math.max(-1, Math.min(1, value)) : null, pairs };
}

export function histogram(values: number[]): number[] {
  if (!values.length) return [];
  const extent = Math.max(...values.map(Math.abs)) || 1;
  const bins = Array<number>(13).fill(0);
  for (const v of values) bins[Math.min(12, Math.floor((v / extent + 1) * 6.5))]++;
  return bins;
}
