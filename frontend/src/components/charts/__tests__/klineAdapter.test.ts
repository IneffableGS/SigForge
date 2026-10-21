import { describe, it, expect } from 'vitest';
import type { UTCTimestamp } from 'lightweight-charts';
import type { KlineBar } from '../../../types';
import { toCandles, toLine, toVolume } from '../klineAdapter';

function bar(timestamp: number, close: number, extra: Partial<KlineBar> = {}): KlineBar {
  return { timestamp, open: close - 1, high: close + 2, low: close - 3, close, volume: 10, ...extra };
}

// Deterministic PRNG (mulberry32) so the OHLC round-trip check is reproducible.
function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

describe('toCandles', () => {
  it('sorts ascending, converts ms to seconds and collapses duplicates to the later bar', () => {
    const H = 3_600_000;
    const t0 = 1_700_000_000_000 - (1_700_000_000_000 % H);
    const input: KlineBar[] = [
      bar(t0 + 2 * H, 103),
      bar(t0, 100),
      bar(t0 + H, 101),
      bar(t0 + 2 * H, 199), // duplicate timestamp, later in input -> wins
    ];
    const out = toCandles(input);
    expect(out.map(c => c.time)).toEqual([t0 / 1000, (t0 + H) / 1000, (t0 + 2 * H) / 1000]);
    for (let i = 1; i < out.length; i++) expect(out[i].time).toBeGreaterThan(out[i - 1].time);
    expect(out[2]).toEqual({ time: (t0 + 2 * H) / 1000, open: 198, high: 201, low: 196, close: 199 });
  });

  it('keeps OHLC values exactly equal to the input for 100 random bars (no rounding)', () => {
    const rand = mulberry32(20261021);
    const t0 = 1_690_000_000_000;
    const input: KlineBar[] = [];
    for (let i = 0; i < 100; i++) {
      const open = rand() * 70000 + 0.0001 * rand();
      const close = rand() * 70000 + 0.0001 * rand();
      const high = Math.max(open, close) + rand() * 123.456789;
      const low = Math.min(open, close) - rand() * 98.7654321;
      input.push({ timestamp: t0 + i * 60_000, open, high, low, close, volume: rand() * 1e6 });
    }
    const out = toCandles(input);
    expect(out).toHaveLength(100);
    out.forEach((c, i) => {
      expect(c.time).toBe(input[i].timestamp / 1000);
      expect(c.open).toBe(input[i].open);
      expect(c.high).toBe(input[i].high);
      expect(c.low).toBe(input[i].low);
      expect(c.close).toBe(input[i].close);
    });
  });

  it('drops rows with a non-finite timestamp or OHLC value', () => {
    const out = toCandles([
      bar(1_000_000, 1),
      bar(2_000_000, NaN),
      { ...bar(3_000_000, 3), high: Infinity },
      bar(NaN, 4),
      bar(5_000_000, 5),
    ]);
    expect(out.map(c => c.time)).toEqual([1000, 5000]);
  });

  it('returns an empty array for empty input', () => {
    expect(toCandles([])).toEqual([]);
  });
});

describe('toVolume', () => {
  it('follows the same ordering/de-duplication as toCandles and colours by direction', () => {
    const out = toVolume(
      [
        { ...bar(2_000_000, 10), open: 12, volume: 7 },
        { ...bar(1_000_000, 10), open: 8, volume: 5 },
        { ...bar(2_000_000, 10), open: 9, volume: 9 },
      ],
      'up',
      'down',
    );
    expect(out).toEqual([
      { time: 1000, value: 5, color: 'up' },
      { time: 2000, value: 9, color: 'up' },
    ]);
  });
});

describe('toLine', () => {
  it('drops undefined warm-up entries and NaN/Infinity values', () => {
    const times = [1, 2, 3, 4, 5, 6] as UTCTimestamp[];
    const out = toLine(times, [undefined, undefined, 50, NaN, 61.5, Infinity]);
    expect(out).toEqual([
      { time: 3, value: 50 },
      { time: 5, value: 61.5 },
    ]);
  });

  it('ignores values beyond the provided times', () => {
    expect(toLine([10 as UTCTimestamp], [1, 2, 3])).toEqual([{ time: 10, value: 1 }]);
  });
});
