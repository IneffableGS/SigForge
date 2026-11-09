import { describe, expect, it } from 'vitest';

import { klineFreshness } from '../klineFreshness';

const NOW = Date.parse('2026-11-09T04:30:00Z');
const H = 3_600_000;

describe('klineFreshness', () => {
  it('calls a forming or just-closed bar fresh', () => {
    expect(klineFreshness(NOW - 0.5 * H, '1h', NOW)).toBe('fresh');
    expect(klineFreshness(NOW - 2 * H, '1h', NOW)).toBe('fresh');
  });

  it('calls a feed stale once two intervals pass without a new bar', () => {
    expect(klineFreshness(NOW - 2 * H - 120_000, '1h', NOW)).toBe('stale');
    expect(klineFreshness(NOW - 10 * 60_000, '1m', NOW)).toBe('stale');
  });

  it('claims nothing for an unknown interval or a missing bar', () => {
    expect(klineFreshness(NOW, '7x', NOW)).toBe('unknown');
    expect(klineFreshness(undefined, '1h', NOW)).toBe('unknown');
    expect(klineFreshness(Number.NaN, '1h', NOW)).toBe('unknown');
  });
});
