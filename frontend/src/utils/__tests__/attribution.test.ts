import { describe, it, expect, vi, afterEach } from 'vitest';
import { formatCell, fetchAttribution } from '../attribution';

describe('formatCell', () => {
  it('renders null/undefined/non-finite as --', () => {
    expect(formatCell(null, 'pct')).toBe('--');
    expect(formatCell(undefined, 'ratio')).toBe('--');
    expect(formatCell(NaN, 'usdt')).toBe('--');
    expect(formatCell(Infinity, 'int')).toBe('--');
  });
  it('formats finite values by kind', () => {
    expect(formatCell(0.0123, 'pct')).toBe('1.23%');
    expect(formatCell(12.3456, 'usdt')).toBe('12.35');
    expect(formatCell(3, 'int')).toBe('3');
    expect(formatCell(0, 'pct')).toBe('0.00%');
  });
});

describe('fetchAttribution', () => {
  afterEach(() => vi.unstubAllGlobals());
  it('hits the dimension route with kind and returns the body', async () => {
    const body = { dimension: 'by-symbol', kind: 'paper_alpha', truth: 'paper', rows: null,
      total_records: 0, skipped: 0, source: 'none', available: false, reason: 'NO_RECORDS' };
    const f = vi.fn().mockResolvedValue({ ok: true, json: async () => body });
    vi.stubGlobal('fetch', f);
    const r = await fetchAttribution('by-symbol', 'paper_alpha');
    expect(f.mock.calls[0][0]).toBe('/api/attribution/by-symbol?kind=paper_alpha');
    expect(r).toEqual(body);
  });
  it('throws on non-ok', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => ({}) }));
    await expect(fetchAttribution('by-alpha', 'live_alpha')).rejects.toThrow();
  });
});
