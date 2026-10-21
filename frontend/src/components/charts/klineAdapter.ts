// Pure adapters from SigForge KlineBar (ms timestamps) to lightweight-charts
// series data (UTC seconds). No rounding: OHLC values pass through unchanged so
// the chart shows exactly what the backend returned.
import type { UTCTimestamp } from 'lightweight-charts';
import type { KlineBar } from '../../types';

export interface CandleDatum {
  time: UTCTimestamp;
  open: number;
  high: number;
  low: number;
  close: number;
}

export interface LineDatum {
  time: UTCTimestamp;
  value: number;
}

export interface VolumeDatum extends LineDatum {
  color: string;
}

export interface NormalizedBar extends KlineBar {
  time: UTCTimestamp;
}

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/**
 * Bars sorted ascending by time (seconds), de-duplicated by time (the later
 * input row wins), rows with a non-finite timestamp or OHLC value dropped.
 * Indicators must be computed on this sequence so they align with the candles.
 */
export function normalizeBars(bars: KlineBar[]): NormalizedBar[] {
  const byTime = new Map<number, NormalizedBar>();
  for (const b of bars) {
    if (!finite(b.timestamp) || !finite(b.open) || !finite(b.high) || !finite(b.low) || !finite(b.close)) {
      continue;
    }
    const time = Math.floor(b.timestamp / 1000) as UTCTimestamp;
    byTime.delete(time); // re-insert so the later row wins
    byTime.set(time, { ...b, time });
  }
  return Array.from(byTime.values()).sort((a, b) => a.time - b.time);
}

export function toCandles(bars: KlineBar[]): CandleDatum[] {
  return normalizeBars(bars).map(({ time, open, high, low, close }) => ({ time, open, high, low, close }));
}

export function toVolume(bars: KlineBar[], upColor: string, downColor: string): VolumeDatum[] {
  return normalizeBars(bars)
    .filter(b => finite(b.volume))
    .map(b => ({ time: b.time, value: b.volume, color: b.close >= b.open ? upColor : downColor }));
}

/** Pairs values with times index-by-index, dropping undefined (warm-up) and non-finite entries. */
export function toLine(times: UTCTimestamp[], values: (number | undefined)[]): LineDatum[] {
  const out: LineDatum[] = [];
  const n = Math.min(times.length, values.length);
  for (let i = 0; i < n; i++) {
    const v = values[i];
    if (finite(v)) out.push({ time: times[i], value: v });
  }
  return out;
}
