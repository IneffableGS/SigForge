import { describe, expect, it } from 'vitest';
import {
  changeFill,
  compact,
  fearGreedBand,
  fearGreedDay,
  hourRanges,
  parseFunding,
  parseLiquidations,
  parseLongShort,
  parseOptions,
  sortFunding,
  squarify,
  stampDateTime,
  strikesFor,
  visibleStrikes,
} from '../marketOverview';

describe('stampDateTime (owner 2026-11-11: the update time carries the year)', () => {
  it('writes the local date and time with the year', () => {
    const at = new Date(2026, 10, 11, 10, 51, 12).getTime();  // local 2026-11-11 10:51:12
    expect(stampDateTime(at)).toBe('2026-11-11 10:51:12');
    expect(stampDateTime(new Date(2027, 0, 2, 3, 4, 5).getTime())).toBe('2027-01-02 03:04:05');
  });

  it('has no stamp without a time', () => {
    expect(stampDateTime(null)).toBeNull();
    expect(stampDateTime(Number.NaN)).toBeNull();
  });
});

describe('fearGreedDay', () => {
  it('names the UTC day of the index reading, not the moment the page read it', () => {
    expect(fearGreedDay(Date.UTC(2026, 10, 11))).toBe('2026-11-11');
    expect(fearGreedDay(undefined)).toBeNull();
  });
});

describe('squarify', () => {
  it('fills the box with areas proportional to the values, in input order', () => {
    const values = [6, 6, 4, 3, 2, 2, 1];
    const rects = squarify(values, 6, 4);
    const total = values.reduce((a, b) => a + b, 0);
    rects.forEach((r, i) => expect(r.w * r.h).toBeCloseTo((values[i] / total) * 24, 6));
    for (const r of rects) {
      expect(r.x).toBeGreaterThanOrEqual(-1e-9);
      expect(r.y).toBeGreaterThanOrEqual(-1e-9);
      expect(r.x + r.w).toBeLessThanOrEqual(6 + 1e-9);
      expect(r.y + r.h).toBeLessThanOrEqual(4 + 1e-9);
    }
  });

  it('gives zero rects for zero values and an empty box', () => {
    expect(squarify([0, 5], 10, 10)[0]).toEqual({ x: 0, y: 0, w: 0, h: 0 });
    expect(squarify([1], 0, 10)[0].w).toBe(0);
  });
});

describe('changeFill', () => {
  it('maps polarity and size to diverging steps with readable ink', () => {
    expect(changeFill(0.2).fill).toBe('#e6e6e6');
    expect(changeFill(9).ink).toBe('#ffffff');
    expect(changeFill(1).ink).toBe('#141414');
    expect(changeFill(-9).fill).not.toBe(changeFill(9).fill);
    expect(changeFill(null).fill).toBe('#e6e6e6');
  });
});

describe('funding', () => {
  const rows = parseFunding({
    rates: [
      { symbol: 'BTCUSDT', fundingRate8h: 0.0001, fundingRateAnnualizedPct: 10.95, fundingIntervalHours: 8, nextFundingTime: 1, markPrice: 1 },
      { symbol: 'XUSDT', fundingRate8h: -0.002, fundingIntervalHours: 4 },
      { symbol: 'YUSDT', fundingRate8h: 0.0005 },
      { symbol: 'BAD', fundingRate8h: null },
    ],
  });
  it('drops rows without a rate and sorts by the chosen key', () => {
    expect(rows.map(r => r.symbol)).toEqual(['BTCUSDT', 'XUSDT', 'YUSDT']);
    expect(sortFunding(rows, 'high', '').map(r => r.symbol)).toEqual(['YUSDT', 'BTCUSDT', 'XUSDT']);
    expect(sortFunding(rows, 'low', '').map(r => r.symbol)).toEqual(['XUSDT', 'BTCUSDT', 'YUSDT']);
    expect(sortFunding(rows, 'abs', '').map(r => r.symbol)).toEqual(['XUSDT', 'YUSDT', 'BTCUSDT']);
    expect(sortFunding(rows, 'abs', 'btc').map(r => r.symbol)).toEqual(['BTCUSDT']);
  });
});

describe('liquidations', () => {
  it('keeps absent venues absent, not zero', () => {
    const l = parseLiquidations({
      hours: 24,
      long_usd: 25.2,
      short_usd: 31.7,
      venues: [
        { venue: 'binance', available: true, long_usd: 22, short_usd: 28, events: 19, markets_covered: 20, coverage: 'Coinalyze: 20 USDT perpetuals' },
        { venue: 'bybit', available: false, long_usd: null, short_usd: null, events: null },
      ],
      hourly: [{ t: 1, long_usd: 2, short_usd: 3 }],
      top_symbols: [{ symbol: 'BTCUSDT', long_usd: 4.5, short_usd: 7.9 }],
    });
    expect(l.venues[0]).toMatchObject({ available: true, events: 19, marketsCovered: 20 });
    expect(l.venues[1]).toMatchObject({ available: false, longUsd: null, events: null });
    expect(l.hourly[0]).toEqual({ t: 1, longUsd: 2, shortUsd: 3, events: null });
    expect(l.gapHours).toEqual([]);
    expect(parseLiquidations(null)).toMatchObject({ longUsd: null, venues: [], hourly: [] });
  });
});

it('folds consecutive gap hours into ranges', () => {
  const H = 3_600_000;
  expect(hourRanges([3 * H, 4 * H, 5 * H, 9 * H])).toEqual([[3 * H, 6 * H], [9 * H, 10 * H]]);
  expect(hourRanges([])).toEqual([]);
});

describe('long/short', () => {
  it('reads each series and its error per symbol', () => {
    const ls = parseLongShort({
      symbols: {
        BTCUSDT: { series: { global_account: [{ t: 1, value: 2.8, long_share: 0.74 }], taker_volume: [] }, errors: { taker_volume: 'HTTP 429' } },
      },
    });
    expect(ls.BTCUSDT.series.global_account).toEqual([{ t: 1, value: 2.8, longShare: 0.74 }]);
    expect(ls.BTCUSDT.series.top_position).toEqual([]);
    expect(ls.BTCUSDT.errors).toEqual({ taker_volume: 'HTTP 429' });
  });
});

describe('options', () => {
  const data = parseOptions({
    currency: 'BTC',
    summary: {
      index_price: 75000,
      call_oi: 3,
      put_oi: 2,
      oi_usd: 375000,
      put_call_oi_ratio: 0.6667,
      expiries: [
        { expiry: '2026-11-11', days_to_expiry: 1, call_oi: 1, put_oi: 1, max_pain: 75000, strikes: [{ strike: 70000, call_oi: 1, put_oi: 0 }, { strike: 80000, call_oi: 0, put_oi: 1 }] },
        { expiry: '2026-12-25', days_to_expiry: 45, call_oi: 2, put_oi: 1, max_pain: null, strikes: [{ strike: 80000, call_oi: 2, put_oi: 1 }, { strike: 200000, call_oi: 9, put_oi: 0 }] },
      ],
    },
    ratio: { options_oi_usd: 375000, futures_oi_usd: 750000, ratio: 0.5, venues: [{ venue: 'okx_swap', contract: 'BTC-USDT-SWAP', oi_usd: null, error: 'down' }] },
  })!;

  it('parses the summary, expiries and the futures venues', () => {
    expect(data.expiries.map(e => e.expiry)).toEqual(['2026-11-11', '2026-12-25']);
    expect(data.ratio).toMatchObject({ ratio: 0.5, futuresUsd: 750000 });
    expect(data.ratio.venues[0]).toEqual({ venue: 'okx_swap', contract: 'BTC-USDT-SWAP', oiUsd: null, error: 'down' });
    expect(parseOptions({})).toBeNull();
  });

  it('sums strikes across expiries for "all" and limits the drawn band', () => {
    expect(strikesFor(data, 'all')).toEqual([
      { strike: 70000, callOi: 1, putOi: 0 },
      { strike: 80000, callOi: 2, putOi: 2 },
      { strike: 200000, callOi: 9, putOi: 0 },
    ]);
    expect(strikesFor(data, '2026-11-11')).toHaveLength(2);
    expect(visibleStrikes(strikesFor(data, 'all'), 75000).map(k => k.strike)).toEqual([70000, 80000]);
    expect(visibleStrikes(strikesFor(data, 'all'), 75000, 0.5, 1).map(k => k.strike)).toEqual([80000]);
  });
});

it('bands the fear & greed value and formats compact amounts', () => {
  expect([10, 30, 50, 60, 90].map(fearGreedBand)).toEqual(['extremeFear', 'fear', 'neutral', 'greed', 'extremeGreed']);
  expect(compact(25_450_000_000)).toBe('25.45B');
  expect(compact(1234)).toBe('1.2K');
  expect(compact(null)).toBe('--');
});
